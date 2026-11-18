"""
database.py — SQLite persistence for the per-show FX naming sheet.

    {ROOT_PATH}/projects/{SHOW}/Data/fx_naming.db

SMB rules (copied from metal/utils/pipeline_data/schema.py — do not "improve"
them without reading its notes):

* no WAL — it does not work over SMB; the journal mode is DELETE
* ``busy_timeout`` always set; lock acquisition over SMB is slow
* readers connect read-only so they can never block the writer

Tables
------
``meta``                key/value: schema_version, show, tool, created_at
``tokens``              controlled vocabulary, one row per allowed token value
``naming_conventions``  the authored sheet; ``full_name`` is stored so
                        downstream tools can query by name directly. It is a
                        denormalised copy of what ``compose_name`` derives from
                        the token columns, refreshed by ``_backfill_full_names``
                        whenever the two disagree
``audit_log``           who added/edited/retired what, and when

Rows are retired (``active = 0``), never deleted: a name that shipped in a
cache path must stay resolvable even after the supe drops it from the sheet.
"""
from __future__ import annotations

import getpass
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from contextlib import contextmanager
from typing import Iterable, Iterator, Sequence

from .schema import (
    FIELDS,
    NamingConvention,
    compose_name,
    TokenEntry,
    default_vocabulary,
)

SCHEMA_VERSION = 1
TOOL_NAME = "FXNamingManager"

#: ``meta['kind']`` values. Show sheets and the studio defaults share one schema:
#: the defaults database simply carries vocabulary and no conventions, which is
#: what the deprecated ``naming_convention.json`` held.
KIND_SHOW = "show"
KIND_DEFAULTS = "defaults"

_BUSY_TIMEOUT_MS = 15000
_CONNECT_TIMEOUT_S = 15.0

_TOKEN_COLUMNS = "id, field, value, label, sort_order, active"
_CONVENTION_COLUMNS = (
    "id, " + ", ".join(FIELDS) + ", full_name, notes, department, "
    "created_by, created_at, updated_at, active"
)

_DDL = """
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS tokens (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    field      TEXT    NOT NULL,
    value      TEXT    NOT NULL,
    label      TEXT    NOT NULL DEFAULT '',
    sort_order INTEGER NOT NULL DEFAULT 0,
    active     INTEGER NOT NULL DEFAULT 1,
    UNIQUE (field, value)
);

CREATE TABLE IF NOT EXISTS naming_conventions (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_type TEXT NOT NULL,
    element    TEXT NOT NULL,
    lod        TEXT NOT NULL,
    variation  TEXT NOT NULL,
    cache_type TEXT NOT NULL,
    full_name  TEXT NOT NULL,
    notes      TEXT NOT NULL DEFAULT '',
    department TEXT NOT NULL DEFAULT 'fx',
    created_by TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT '',
    active     INTEGER NOT NULL DEFAULT 1,
    UNIQUE (asset_type, element, lod, variation, cache_type)
);

CREATE INDEX IF NOT EXISTS idx_conventions_full_name ON naming_conventions (full_name);
CREATE INDEX IF NOT EXISTS idx_conventions_active    ON naming_conventions (active);
CREATE INDEX IF NOT EXISTS idx_tokens_field          ON tokens (field, active);

CREATE TABLE IF NOT EXISTS audit_log (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    ts     TEXT NOT NULL,
    user   TEXT NOT NULL DEFAULT '',
    action TEXT NOT NULL,
    target TEXT NOT NULL DEFAULT '',
    detail TEXT NOT NULL DEFAULT ''
);
"""


class NamingDBSchemaError(RuntimeError):
    """The on-disk database was not written by a compatible tool version."""


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def current_user() -> str:
    try:
        return os.environ.get("USERNAME") or getpass.getuser()
    except Exception:
        return "unknown"


# ---------------------------------------------------------------------------
# Row mapping
# ---------------------------------------------------------------------------

def _to_token(row: sqlite3.Row) -> TokenEntry:
    return TokenEntry(
        id         = row["id"],
        field      = row["field"],
        value      = row["value"],
        label      = row["label"],
        sort_order = row["sort_order"],
        active     = bool(row["active"]),
    )


def _to_convention(row: sqlite3.Row) -> NamingConvention:
    return NamingConvention(
        id         = row["id"],
        asset_type = row["asset_type"],
        element    = row["element"],
        lod        = row["lod"],
        variation  = row["variation"],
        cache_type = row["cache_type"],
        notes      = row["notes"],
        department = row["department"],
        created_by = row["created_by"],
        created_at = row["created_at"],
        updated_at = row["updated_at"],
        active     = bool(row["active"]),
    )


# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------

class NamingDatabase:
    """Read/write access to one show's FX naming database.

    Writes open a short-lived connection per transaction rather than holding
    one open: the DB lives on a network share and an idle handle from an app
    left running all day would block every other supe's save.
    """

    def __init__(self, db_path: Path | str, show: str = "") -> None:
        path = Path(str(db_path).replace("\\", "/"))
        # os.path.abspath, NOT Path.resolve(): resolve() can rewrite mapped
        # drives (Q:) into \\?\ or UNC forms that as_uri() turns into URIs
        # sqlite rejects.
        self.db_path = path if path.is_absolute() else Path(os.path.abspath(path))
        self.show = show

    # ---- connections -------------------------------------------------------

    @contextmanager
    def _write(self) -> Iterator[sqlite3.Connection]:
        """Open a write connection, commit on success, and ALWAYS close.

        Use this, never a bare ``with sqlite3.connect(...)``: sqlite3's own
        connection context manager commits but does **not** close, so every
        write would leak an open handle. Over SMB that is exactly the harm this
        class documents avoiding — a leaked writer holds the database lock, and
        subsequent readers stall for the full busy_timeout (15s each) before
        failing. It reads as a hang, not as an error.
        """
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.db_path), timeout=_CONNECT_TIMEOUT_S)
        try:
            conn.row_factory = sqlite3.Row
            conn.execute(f"PRAGMA busy_timeout={_BUSY_TIMEOUT_MS};")
            conn.execute("PRAGMA journal_mode=DELETE;")  # WAL is unusable over SMB
            conn.execute("PRAGMA foreign_keys=ON;")
            with conn:  # commit on clean exit, roll back on exception
                yield conn
        finally:
            conn.close()

    def _read_conn(self) -> sqlite3.Connection | None:
        """Read-only connection, or None when the database does not exist yet."""
        if not self.exists():
            return None
        uri = self.db_path.as_uri() + "?mode=ro"
        conn = sqlite3.connect(uri, uri=True, timeout=_CONNECT_TIMEOUT_S)
        conn.row_factory = sqlite3.Row
        conn.execute(f"PRAGMA busy_timeout={_BUSY_TIMEOUT_MS};")
        self._check_schema(conn)
        return conn

    def _check_schema(self, conn: sqlite3.Connection) -> None:
        try:
            row = conn.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone()
        except sqlite3.OperationalError:  # no meta table: not our DB
            row = None
        on_disk = int(row["value"]) if row else None
        if on_disk == SCHEMA_VERSION:
            return
        conn.close()
        if on_disk is None:
            raise NamingDBSchemaError(
                f"{self.db_path} has no {TOOL_NAME} schema marker - it was not "
                f"written by this tool."
            )
        raise NamingDBSchemaError(
            f"{self.db_path} is schema v{on_disk}; this {TOOL_NAME} supports "
            f"v{SCHEMA_VERSION}. Update the tool (schema newer) or re-create "
            f"the database (schema older)."
        )

    def exists(self) -> bool:
        try:
            return self.db_path.is_file()
        except OSError:  # transient SMB error — treat as unavailable
            return False

    # ---- lifecycle ---------------------------------------------------------

    def initialize(
        self,
        *,
        seed_defaults: bool = True,
        vocabulary: Sequence[TokenEntry] | None = None,
        kind: str = KIND_SHOW,
    ) -> bool:
        """Create the schema if absent. Returns True when a new DB was created.

        Idempotent: safe to call on every launch. The vocabulary is seeded only
        into a brand-new database, so a supe who retired a token does not get it
        back on the next launch.

        *vocabulary* is the seed. Pass the studio defaults
        (``defaults.resolve_vocabulary()``) to make a new show start from what
        the studio actually uses; leaving it None falls back to the hardcoded
        ``schema.DEFAULT_VOCABULARY``, which exists only to bootstrap a studio
        with no defaults database yet.

        *kind* marks the database as a show sheet or the studio defaults, so a
        reader can tell them apart — they share one schema.
        """
        created = not self.exists()
        seed = list(vocabulary) if vocabulary is not None else default_vocabulary()
        with self._write() as conn:
            conn.executescript(_DDL)
            conn.execute(
                "INSERT OR IGNORE INTO meta (key, value) VALUES ('schema_version', ?)",
                (str(SCHEMA_VERSION),),
            )
            for key, value in (
                ("tool", TOOL_NAME),
                ("kind", kind),
                ("show", self.show),
                ("created_at", utc_now()),
                ("created_by", current_user()),
            ):
                conn.execute("INSERT OR IGNORE INTO meta (key, value) VALUES (?, ?)", (key, value))

            if created and seed_defaults and seed:
                conn.executemany(
                    "INSERT OR IGNORE INTO tokens (field, value, label, sort_order, active) "
                    "VALUES (?, ?, ?, ?, 1)",
                    [(t.field, t.value, t.label, t.sort_order) for t in seed],
                )
                self._log(
                    conn, "create", str(self.db_path),
                    "seeded {} vocabulary value(s)".format(len(seed)),
                )

            self._backfill_full_names(conn)
        return created

    def _backfill_full_names(self, conn: sqlite3.Connection) -> int:
        """Rewrite any stored ``full_name`` that disagrees with its tokens.

        The stored column is a denormalised convenience for downstream tools
        querying by name; the token columns are the truth, and every
        NamingConvention read back out recomputes ``full_name`` from them. So a
        stale column never affects validation — but it does leave the wrong
        name in an external query and in the audit log.

        It goes stale for one reason: the composed format changed. Sheets
        authored before the move to camelCase hold
        ``char_smoke_fg_010_volume`` where the tokens now compose
        ``charSmokeFgVolume_010``. Rather than gate those databases behind a
        SCHEMA_VERSION bump — which would tell a supe to "re-create the
        database" and throw away an authored sheet — the columns are unchanged
        and the values are simply rewritten in place.

        Called from ``initialize()``, which runs on every launch, so an existing
        sheet self-heals the first time it is opened. Returns the row count
        changed, which is 0 on every launch after the first.
        """
        rows = conn.execute(
            f"SELECT id, {', '.join(FIELDS)}, full_name FROM naming_conventions"
        ).fetchall()

        stale = [
            (expected, row["id"])
            for row in rows
            for expected in (compose_name({f: row[f] for f in FIELDS}),)
            if row["full_name"] != expected
        ]
        if not stale:
            return 0

        conn.executemany(
            "UPDATE naming_conventions SET full_name = ? WHERE id = ?", stale
        )
        self._log(
            conn, "schema.backfill", str(self.db_path),
            "recomposed {} full_name value(s) into camelCase".format(len(stale)),
        )
        return len(stale)

    @property
    def kind(self) -> str:
        """``show`` or ``defaults``. Older databases predate the marker and
        report ``show``, which is what they are."""
        return self.meta().get("kind", KIND_SHOW)

    def vocabulary_plan(
        self,
        tokens: Sequence[TokenEntry],
        *,
        retire_missing: bool = True,
    ) -> dict:
        """What ``replace_vocabulary``/``merge_vocabulary`` would change.

        Read-only. Returns ``{"add": [...], "update": [...], "retire": [...],
        "in_use": {value: count}}`` where *in_use* counts ACTIVE conventions that
        would be left referencing a retired token — the caller must be able to
        warn about that before touching a production sheet.
        """
        plan: dict = {"add": [], "update": [], "retire": [], "in_use": {}}
        conn = self._read_conn()
        if conn is None:
            plan["add"] = [(t.field, t.value) for t in tokens]
            return plan
        try:
            existing = {
                (row["field"], row["value"]): row
                for row in conn.execute(f"SELECT {_TOKEN_COLUMNS} FROM tokens")
            }
            seen: set[tuple[str, str]] = set()
            for token in tokens:
                key = (token.field, token.value)
                seen.add(key)
                row = existing.get(key)
                if row is None:
                    plan["add"].append(key)
                elif (
                    row["label"] != token.label
                    or row["sort_order"] != token.sort_order
                    or not row["active"]
                ):
                    plan["update"].append(key)

            if retire_missing:
                for (field, value), row in existing.items():
                    if (field, value) in seen or not row["active"]:
                        continue
                    plan["retire"].append((field, value))
                    count = conn.execute(
                        f"SELECT COUNT(*) AS n FROM naming_conventions "
                        f"WHERE active = 1 AND {field} = ?",
                        (value,),
                    ).fetchone()["n"]
                    if count:
                        plan["in_use"][f"{field}:{value}"] = int(count)
            return plan
        finally:
            conn.close()

    def merge_vocabulary(self, tokens: Sequence[TokenEntry], *, user: str = "") -> dict[str, int]:
        """Add/refresh *tokens* without retiring anything else.

        This is the safe direction: a show that added its own values keeps them.
        """
        return self.replace_vocabulary(tokens, user=user, retire_missing=False)

    def replace_vocabulary(
        self,
        tokens: Sequence[TokenEntry],
        *,
        user: str = "",
        retire_missing: bool = True,
    ) -> dict[str, int]:
        """Make the vocabulary match *tokens*, in one transaction.

        Used by the legacy-JSON import and by a show resync. Values absent from
        *tokens* are retired rather than deleted, for the same reason conventions
        are — a name already on disk must stay explicable.

        ``retire_missing=False`` turns this into a merge; see
        ``merge_vocabulary``.
        """
        user = user or current_user()
        added = updated = retired = 0
        with self._write() as conn:
            existing = {
                (row["field"], row["value"]): row
                for row in conn.execute(f"SELECT {_TOKEN_COLUMNS} FROM tokens")
            }
            seen: set[tuple[str, str]] = set()
            for token in tokens:
                key = (token.field, token.value)
                seen.add(key)
                row = existing.get(key)
                if row is None:
                    conn.execute(
                        "INSERT INTO tokens (field, value, label, sort_order, active) "
                        "VALUES (?, ?, ?, ?, 1)",
                        (token.field, token.value, token.label, token.sort_order),
                    )
                    added += 1
                elif (
                    row["label"] != token.label
                    or row["sort_order"] != token.sort_order
                    or not row["active"]
                ):
                    conn.execute(
                        "UPDATE tokens SET label = ?, sort_order = ?, active = 1 WHERE id = ?",
                        (token.label, token.sort_order, row["id"]),
                    )
                    updated += 1

            if retire_missing:
                for key, row in existing.items():
                    if key in seen or not row["active"]:
                        continue
                    conn.execute("UPDATE tokens SET active = 0 WHERE id = ?", (row["id"],))
                    retired += 1

            self._log(
                conn,
                "vocabulary.replace" if retire_missing else "vocabulary.merge",
                str(self.db_path),
                f"{added} added, {updated} updated, {retired} retired",
                user=user,
            )
        return {"added": added, "updated": updated, "retired": retired}

    # ---- meta --------------------------------------------------------------

    def meta(self) -> dict[str, str]:
        conn = self._read_conn()
        if conn is None:
            return {}
        try:
            return {r["key"]: r["value"] for r in conn.execute("SELECT key, value FROM meta")}
        finally:
            conn.close()

    def set_meta(self, key: str, value: str) -> None:
        with self._write() as conn:
            conn.execute(
                "INSERT INTO meta (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, value),
            )

    # ---- vocabulary --------------------------------------------------------

    def tokens(self, field: str | None = None, *, include_retired: bool = False) -> list[TokenEntry]:
        conn = self._read_conn()
        if conn is None:
            return []
        try:
            sql = f"SELECT {_TOKEN_COLUMNS} FROM tokens"
            clauses, params = [], []
            if field:
                clauses.append("field = ?")
                params.append(field)
            if not include_retired:
                clauses.append("active = 1")
            if clauses:
                sql += " WHERE " + " AND ".join(clauses)
            sql += " ORDER BY field, sort_order, value COLLATE NOCASE"
            return [_to_token(r) for r in conn.execute(sql, params)]
        finally:
            conn.close()

    def add_token(self, field: str, value: str, label: str = "") -> TokenEntry:
        """Add (or re-activate) a vocabulary entry. Returns the stored entry."""
        value, label = value.strip(), label.strip()
        with self._write() as conn:
            row = conn.execute(
                "SELECT id, active FROM tokens WHERE field = ? AND value = ?", (field, value)
            ).fetchone()
            if row is not None:
                conn.execute(
                    "UPDATE tokens SET active = 1, label = CASE WHEN ? != '' THEN ? ELSE label END "
                    "WHERE id = ?",
                    (label, label, row["id"]),
                )
                self._log(conn, "token.reactivate", f"{field}:{value}", label)
                token_id = row["id"]
            else:
                order = conn.execute(
                    "SELECT COALESCE(MAX(sort_order), -1) + 1 AS next FROM tokens WHERE field = ?",
                    (field,),
                ).fetchone()["next"]
                cur = conn.execute(
                    "INSERT INTO tokens (field, value, label, sort_order, active) VALUES (?, ?, ?, ?, 1)",
                    (field, value, label, order),
                )
                self._log(conn, "token.add", f"{field}:{value}", label)
                token_id = cur.lastrowid
        return TokenEntry(id=token_id, field=field, value=value, label=label)

    def rename_token(
        self, field: str, old_value: str, new_value: str, *, user: str = ""
    ) -> dict:
        """Rename a vocabulary value in place, carrying every row that uses it.

        Add + retire is not a rename: it leaves the old value referenced by
        every convention that used it, which then reads as off-vocabulary. This
        updates the vocabulary row AND the sheet rows in one transaction, then
        recomposes the affected ``full_name`` values.

        Raises ValueError when *old_value* is absent or *new_value* is already
        in the field's vocabulary — the UNIQUE constraint would reject the
        second case anyway, but not with a message naming the clash.

        Returns ``{"conventions": n}``: how many sheet rows were carried across.
        """
        user = user or current_user()
        with self._write() as conn:
            row = conn.execute(
                "SELECT id FROM tokens WHERE field = ? AND value = ?", (field, old_value)
            ).fetchone()
            if row is None:
                raise ValueError(
                    f"'{old_value}' is not in the {field} vocabulary of {self.db_path}"
                )
            clash = conn.execute(
                "SELECT id FROM tokens WHERE field = ? AND value = ?", (field, new_value)
            ).fetchone()
            if clash is not None:
                raise ValueError(
                    f"'{new_value}' is already in the {field} vocabulary - "
                    f"retire one of the two instead of renaming onto it"
                )

            conn.execute("UPDATE tokens SET value = ? WHERE id = ?", (new_value, row["id"]))
            carried = conn.execute(
                f"UPDATE naming_conventions SET {field} = ? WHERE {field} = ?",
                (new_value, old_value),
            ).rowcount
            # The tokens moved, so the denormalised names are now stale.
            self._backfill_full_names(conn)
            self._log(
                conn, "token.rename", f"{field}:{old_value}",
                f"renamed to '{new_value}'; {carried} convention(s) carried across",
                user=user,
            )
        return {"conventions": int(carried)}

    def retire_token(self, field: str, value: str) -> int:
        """Retire a vocabulary entry. Returns how many sheet rows still use it.

        The count is the point of the return value: retiring a token that is
        still referenced leaves those rows off-vocabulary, and the caller must
        be able to warn instead of reporting a clean retire.
        """
        with self._write() as conn:
            conn.execute("UPDATE tokens SET active = 0 WHERE field = ? AND value = ?", (field, value))
            in_use = conn.execute(
                f"SELECT COUNT(*) AS n FROM naming_conventions WHERE active = 1 AND {field} = ?",
                (value,),
            ).fetchone()["n"]
            self._log(conn, "token.retire", f"{field}:{value}", f"{in_use} active row(s) still use it")
        return int(in_use)

    # ---- conventions -------------------------------------------------------

    def conventions(self, *, include_retired: bool = False) -> list[NamingConvention]:
        conn = self._read_conn()
        if conn is None:
            return []
        try:
            sql = f"SELECT {_CONVENTION_COLUMNS} FROM naming_conventions"
            if not include_retired:
                sql += " WHERE active = 1"
            sql += " ORDER BY " + ", ".join(f"{f} COLLATE NOCASE" for f in FIELDS)
            return [_to_convention(r) for r in conn.execute(sql)]
        finally:
            conn.close()

    def save_sheet(self, conventions: Sequence[NamingConvention], *, user: str = "") -> dict[str, int]:
        """Persist the whole authored sheet in one transaction.

        This is the tool's Save: the sheet in the UI becomes the database
        content. Rows are matched on the five tokens (their identity), so:

        * a token combination not in the DB is inserted
        * one already there has its notes/active state updated
        * one in the DB but absent from the sheet is retired, not deleted

        Returns counts of ``added`` / ``updated`` / ``retired``.

        All-or-nothing on purpose: a partially written sheet over SMB is worse
        than a failed save the supe can retry.
        """
        user = user or current_user()
        now = utc_now()
        added = updated = retired = 0

        with self._write() as conn:
            existing = {
                tuple(row[f] for f in FIELDS): row
                for row in conn.execute(
                    f"SELECT {_CONVENTION_COLUMNS} FROM naming_conventions"
                )
            }
            seen: set[tuple] = set()

            for conv in conventions:
                key = tuple(getattr(conv, f) for f in FIELDS)
                seen.add(key)
                row = existing.get(key)
                if row is None:
                    conn.execute(
                        f"INSERT INTO naming_conventions "
                        f"({', '.join(FIELDS)}, full_name, notes, department, "
                        f"created_by, created_at, updated_at, active) "
                        f"VALUES ({', '.join('?' * len(FIELDS))}, ?, ?, ?, ?, ?, ?, ?)",
                        (
                            *key, conv.full_name, conv.notes, conv.department,
                            conv.created_by or user, conv.created_at or now, now,
                            int(conv.active),
                        ),
                    )
                    self._log(conn, "convention.add", conv.full_name, conv.notes, user=user, ts=now)
                    added += 1
                    continue

                changed = (
                    row["notes"] != conv.notes
                    or bool(row["active"]) != conv.active
                    or row["department"] != conv.department
                )
                if changed:
                    conn.execute(
                        "UPDATE naming_conventions SET notes = ?, department = ?, "
                        "active = ?, updated_at = ? WHERE id = ?",
                        (conv.notes, conv.department, int(conv.active), now, row["id"]),
                    )
                    self._log(conn, "convention.update", conv.full_name, conv.notes, user=user, ts=now)
                    updated += 1

            for key, row in existing.items():
                if key in seen or not row["active"]:
                    continue
                conn.execute(
                    "UPDATE naming_conventions SET active = 0, updated_at = ? WHERE id = ?",
                    (now, row["id"]),
                )
                self._log(
                    conn, "convention.retire", row["full_name"],
                    "removed from sheet", user=user, ts=now,
                )
                retired += 1

            self._log(
                conn, "sheet.save", self.show or str(self.db_path),
                f"{added} added, {updated} updated, {retired} retired",
                user=user, ts=now,
            )

        return {"added": added, "updated": updated, "retired": retired}

    # ---- audit -------------------------------------------------------------

    def audit_log(self, limit: int = 200) -> list[dict]:
        conn = self._read_conn()
        if conn is None:
            return []
        try:
            rows = conn.execute(
                "SELECT ts, user, action, target, detail FROM audit_log "
                "ORDER BY id DESC LIMIT ?",
                (limit,),
            )
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def _log(
        self,
        conn: sqlite3.Connection,
        action: str,
        target: str = "",
        detail: str = "",
        *,
        user: str = "",
        ts: str = "",
    ) -> None:
        conn.execute(
            "INSERT INTO audit_log (ts, user, action, target, detail) VALUES (?, ?, ?, ?, ?)",
            (ts or utc_now(), user or current_user(), action, target, detail),
        )


# ---------------------------------------------------------------------------
# CSV export (for supe sign-off / production paperwork)
# ---------------------------------------------------------------------------

def export_csv(conventions: Iterable[NamingConvention], csv_path: Path | str) -> Path:
    """Write the sheet to CSV next to the database. Returns the written path."""
    import csv

    path = Path(str(csv_path).replace("\\", "/"))
    path.parent.mkdir(parents=True, exist_ok=True)
    header = [*FIELDS, "full_name", "notes", "department", "created_by", "created_at", "active"]
    with open(path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(header)
        for conv in conventions:
            writer.writerow([
                *(getattr(conv, f) for f in FIELDS),
                conv.full_name, conv.notes, conv.department,
                conv.created_by, conv.created_at, int(conv.active),
            ])
    return path
