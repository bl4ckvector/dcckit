"""
defaults.py — the studio-wide fallback vocabulary, as a database.

This replaces the hand-maintained ``Q:/METAL/data/naming_convention.json`` that
the eFX publish HDA used to read. That file is deprecated: nothing reads it at
runtime any more, and ``migrate_legacy_json()`` exists to import it once.

    {ROOT_PATH}/data/fx_naming_defaults.db      <- studio defaults (vocabulary)
    {ROOT_PATH}/projects/{SHOW}/Data/fx_naming.db  <- per-show sheet

Both use the same schema; the defaults database carries vocabulary and no
conventions, which is exactly what the JSON held. ``meta['kind']`` tells them
apart.

Resolution order for a vocabulary (``resolve_vocabulary``):

1. the studio defaults database, when it exists
2. ``schema.DEFAULT_VOCABULARY`` — the hardcoded last resort, present only so a
   studio with no defaults database yet still gets working menus

A new show sheet is seeded from whatever (1)/(2) resolves to, so shows start from
what the studio actually uses rather than from a constant in this repo.
"""
from __future__ import annotations

import json
from pathlib import Path

from .database import KIND_DEFAULTS, KIND_SHOW, NamingDatabase, NamingDBSchemaError
from .paths import database_path, defaults_database_path, legacy_json_path
from .schema import FIELDS, TokenEntry, default_vocabulary

#: JSON key -> fx_naming field. The JSON used the HDA's parm names.
LEGACY_KEY_TO_FIELD: dict[str, str] = {
    "type":    "asset_type",
    "element": "element",
    "layer":   "lod",
    "variant": "variation",
    "kind":    "cache_type",
}


# ---------------------------------------------------------------------------
# Source description
# ---------------------------------------------------------------------------

#: Where a vocabulary came from, for status lines and console messages.
SOURCE_SHOW = "show sheet"
SOURCE_DEFAULTS = "studio defaults"
SOURCE_BUILTIN = "built-in defaults"


# ---------------------------------------------------------------------------
# Defaults database
# ---------------------------------------------------------------------------

def open_defaults(root: Path | str | None = None) -> NamingDatabase:
    """Handle on the studio defaults database. Creates nothing."""
    return NamingDatabase(defaults_database_path(root), show="")


def ensure_defaults(root: Path | str | None = None) -> tuple[NamingDatabase, bool]:
    """Create the studio defaults database if absent. Returns ``(db, created)``.

    Seeded from the deprecated JSON when one is present, so a studio upgrading
    to this tool keeps its existing vocabulary without a manual step; otherwise
    from ``schema.DEFAULT_VOCABULARY``.
    """
    db = open_defaults(root)
    if db.exists():
        return db, False

    legacy = read_legacy_json(root)
    seed = legacy or default_vocabulary()
    db.initialize(vocabulary=seed, kind=KIND_DEFAULTS)
    return db, True


def defaults_vocabulary(root: Path | str | None = None) -> list[TokenEntry]:
    """Active vocabulary from the studio defaults database, or [] if unavailable."""
    db = open_defaults(root)
    try:
        if not db.exists():
            return []
        return db.tokens()
    except (OSError, NamingDBSchemaError):
        return []


def resolve_vocabulary(root: Path | str | None = None) -> tuple[list[TokenEntry], str]:
    """Return ``(tokens, source)`` for the studio-level fallback vocabulary."""
    tokens = defaults_vocabulary(root)
    if tokens:
        return tokens, SOURCE_DEFAULTS
    return default_vocabulary(), SOURCE_BUILTIN


# ---------------------------------------------------------------------------
# Show creation
# ---------------------------------------------------------------------------

def create_show_database(
    show: str,
    root: Path | str | None = None,
) -> tuple[NamingDatabase, bool, str]:
    """Create (if needed) and return the show's sheet database.

    Returns ``(db, created, seed_source)``. A brand-new sheet is seeded from the
    studio defaults so the supe starts from the studio's real vocabulary.
    """
    db = NamingDatabase(database_path(show, root), show=show)
    if db.exists():
        return db, False, SOURCE_SHOW

    vocabulary, source = resolve_vocabulary(root)
    db.initialize(vocabulary=vocabulary, kind=KIND_SHOW)
    return db, True, source


#: Resync modes for ``resync_show_vocabulary``.
MODE_MERGE = "merge"
MODE_REPLACE = "replace"


def resync_show_vocabulary(
    show: str,
    root: Path | str | None = None,
    *,
    mode: str = MODE_MERGE,
    dry_run: bool = False,
    user: str = "",
) -> dict:
    """Pull the studio defaults into an EXISTING show sheet.

    ``initialize()`` seeds only a brand-new database, on purpose: reseeding on
    every launch would undo a supe's retirements. So a show created before the
    studio defaults changed keeps its original vocabulary forever unless this is
    called.

    ``mode``:

    * ``merge`` (default, safe) — add values missing from the show, refresh
      labels/order, retire nothing. A show that added its own values keeps them.
    * ``replace`` — also retire show values that are not in the studio defaults,
      making the show match the studio exactly. Use when a show was seeded from a
      vocabulary that was simply wrong.

    Nothing is ever deleted; ``replace`` retires. ``dry_run=True`` reports the
    plan without writing, including ``in_use`` — active conventions that would be
    left referencing a retired token.

    Returns a report dict with ``show``, ``source``, ``mode``, ``plan``, and
    (unless dry_run) ``added``/``updated``/``retired``.
    """
    if mode not in (MODE_MERGE, MODE_REPLACE):
        raise ValueError(f"mode must be {MODE_MERGE!r} or {MODE_REPLACE!r}, got {mode!r}")

    db = NamingDatabase(database_path(show, root), show=show)
    report: dict = {"show": show, "path": str(db.db_path), "mode": mode, "dry_run": dry_run}

    if not db.exists():
        report["error"] = (
            f"No sheet for '{show}' at {db.db_path}. Nothing to resync - open the "
            f"show in FXNamingManager to create it (a new sheet is seeded from the "
            f"studio defaults already)."
        )
        return report

    vocabulary, source = resolve_vocabulary(root)
    report["source"] = source
    if not vocabulary:
        report["error"] = "No studio defaults or built-in vocabulary to sync from."
        return report

    retire_missing = mode == MODE_REPLACE
    try:
        report["plan"] = db.vocabulary_plan(vocabulary, retire_missing=retire_missing)
        if dry_run:
            return report
        report.update(
            db.replace_vocabulary(vocabulary, user=user, retire_missing=retire_missing)
        )
        # Stamp the marker on sheets created before it existed, so `kind` stops
        # reading as "unknown" on an older database.
        if not db.meta().get("kind"):
            db.set_meta("kind", KIND_SHOW)
    except (OSError, NamingDBSchemaError) as exc:
        report["error"] = str(exc)
    return report


def vocabulary_for_show(
    show: str,
    field: str | None = None,
    root: Path | str | None = None,
) -> tuple[list[TokenEntry], str]:
    """Vocabulary to offer for *show*, with the source it came from.

    This is the read path every consumer should use — the HDA menus included:

    * the show's own sheet, when the show has one
    * otherwise the studio defaults
    * otherwise the built-in constants

    So a show that has not adopted the sheet yet still gets the studio
    vocabulary instead of empty menus.
    """
    db = NamingDatabase(database_path(show, root), show=show) if show else None
    if db is not None:
        try:
            if db.exists():
                tokens = db.tokens(field)
                if tokens:
                    return tokens, SOURCE_SHOW
        except (OSError, NamingDBSchemaError):
            pass  # fall through to the studio defaults

    tokens, source = resolve_vocabulary(root)
    if field:
        tokens = [t for t in tokens if t.field == field]
    return tokens, source


# ---------------------------------------------------------------------------
# Legacy JSON import (one-time)
# ---------------------------------------------------------------------------

def read_legacy_json(root: Path | str | None = None) -> list[TokenEntry]:
    """Parse the deprecated naming_convention.json into TokenEntry rows.

    Shape:

        {"type": ["char", "env"], "element": [...], "layer": [...],
         "variant": [...], "kind": [...]}

    Returns [] when the file is absent or unreadable — this is a convenience
    import path, not something a caller should fail over. Unknown keys are
    ignored; the five mapped keys are all the HDA ever used.
    """
    path = legacy_json_path(root)
    try:
        if not path.is_file():
            return []
        with open(path, "r", encoding="utf-8") as fh:
            raw = json.load(fh)
    except (OSError, ValueError):
        return []

    if not isinstance(raw, dict):
        return []

    entries: list[TokenEntry] = []
    for key, field in LEGACY_KEY_TO_FIELD.items():
        values = raw.get(key)
        if not isinstance(values, list):
            continue
        order = 0
        seen: set[str] = set()
        for value in values:
            value = str(value).strip()
            # The JSON carried bare values with no labels, and the HDA's menu
            # script emitted each one twice to fake (token, label) pairs -- so
            # duplicates are expected and are collapsed here.
            if not value or value in seen:
                continue
            seen.add(value)
            entries.append(TokenEntry(field=field, value=value, label="", sort_order=order))
            order += 1
    return entries


def migrate_legacy_json(
    root: Path | str | None = None,
    *,
    user: str = "",
) -> dict:
    """Import naming_convention.json into the studio defaults database.

    Idempotent: re-running reconciles the defaults against the JSON rather than
    duplicating. Values in the database but no longer in the JSON are retired,
    not deleted.

    Returns a report dict: ``source``, ``target``, ``found``, and the
    ``added``/``updated``/``retired`` counts (or ``error``).
    """
    source = legacy_json_path(root)
    target = defaults_database_path(root)
    report: dict = {"source": str(source), "target": str(target), "found": 0}

    tokens = read_legacy_json(root)
    report["found"] = len(tokens)
    if not tokens:
        report["error"] = (
            "No usable data in {}. Expected a JSON object with any of {} keys.".format(
                source, sorted(LEGACY_KEY_TO_FIELD)
            )
        )
        return report

    db = open_defaults(root)
    try:
        db.initialize(seed_defaults=False, kind=KIND_DEFAULTS)
        report.update(db.replace_vocabulary(tokens, user=user))
    except (OSError, NamingDBSchemaError) as exc:
        report["error"] = str(exc)
        return report

    missing = sorted(set(FIELDS) - {t.field for t in tokens})
    if missing:
        report["missing_fields"] = missing
    return report
