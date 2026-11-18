"""Database tests — schema, vocabulary, sheet save semantics, audit log."""
from __future__ import annotations

import sqlite3

import pytest

from fx_naming.core.database import (
    SCHEMA_VERSION,
    NamingDatabase,
    NamingDBSchemaError,
    export_csv,
)
from fx_naming.core.schema import FIELDS, NamingConvention


def make(**overrides) -> NamingConvention:
    base = dict(asset_type="chr", element="smoke", lod="hi", variation="A", cache_type="vdb")
    base.update(overrides)
    return NamingConvention(**base)


@pytest.fixture
def db(tmp_path) -> NamingDatabase:
    database = NamingDatabase(tmp_path / "A-Lib" / "Data" / "fx_naming.db", show="A-Lib")
    database.initialize()
    return database


class TestInitialize:
    def test_creates_the_data_folder_and_file(self, tmp_path):
        path = tmp_path / "projects" / "A-Lib" / "Data" / "fx_naming.db"
        database = NamingDatabase(path, show="A-Lib")
        assert database.initialize() is True
        assert path.is_file()

    def test_seeds_the_default_vocabulary(self, db):
        fields = {t.field for t in db.tokens()}
        assert fields == set(FIELDS)

    def test_is_idempotent(self, db):
        before = len(db.tokens())
        assert db.initialize() is False
        assert len(db.tokens()) == before

    def test_does_not_reseed_retired_defaults(self, db):
        db.retire_token("element", "smoke")
        db.initialize()
        assert "smoke" not in {t.value for t in db.tokens("element")}

    def test_records_show_and_schema_version(self, db):
        meta = db.meta()
        assert meta["schema_version"] == str(SCHEMA_VERSION)
        assert meta["show"] == "A-Lib"
        assert meta["tool"] == "FXNamingManager"

    def test_can_skip_seeding(self, tmp_path):
        database = NamingDatabase(tmp_path / "fx_naming.db", show="X")
        database.initialize(seed_defaults=False)
        assert database.tokens() == []


class TestSchemaGuard:
    def test_rejects_a_foreign_sqlite_file(self, tmp_path):
        path = tmp_path / "fx_naming.db"
        with sqlite3.connect(str(path)) as conn:
            conn.execute("CREATE TABLE something (x INTEGER)")
        database = NamingDatabase(path, show="A-Lib")
        with pytest.raises(NamingDBSchemaError, match="not written by this tool"):
            database.meta()

    def test_rejects_a_mismatched_schema_version(self, db):
        db.set_meta("schema_version", "99")
        with pytest.raises(NamingDBSchemaError, match="schema v99"):
            db.meta()

    def test_reads_return_empty_when_the_file_is_absent(self, tmp_path):
        database = NamingDatabase(tmp_path / "missing.db", show="A-Lib")
        assert database.conventions() == []
        assert database.tokens() == []
        assert database.meta() == {}
        assert database.exists() is False


class TestVocabulary:
    def test_add_token(self, db):
        db.add_token("element", "vortex", "Vortex")
        token = next(t for t in db.tokens("element") if t.value == "vortex")
        assert token.label == "Vortex"
        assert token.active is True

    def test_add_token_appends_sort_order(self, db):
        before = max(t.sort_order for t in db.tokens("element"))
        db.add_token("element", "vortex")
        added = next(t for t in db.tokens("element") if t.value == "vortex")
        assert added.sort_order == before + 1

    def test_retire_token_hides_it_from_the_active_list(self, db):
        db.retire_token("element", "smoke")
        assert "smoke" not in {t.value for t in db.tokens("element")}
        assert "smoke" in {t.value for t in db.tokens("element", include_retired=True)}

    def test_retire_reports_rows_still_using_the_token(self, db):
        db.save_sheet([make()])
        assert db.retire_token("element", "smoke") == 1

    def test_retire_reports_zero_when_unused(self, db):
        assert db.retire_token("element", "smoke") == 0

    def test_re_adding_a_retired_token_reactivates_it(self, db):
        db.retire_token("element", "smoke")
        db.add_token("element", "smoke")
        assert "smoke" in {t.value for t in db.tokens("element")}

    def test_reactivating_keeps_the_existing_label_when_none_given(self, db):
        original = next(t for t in db.tokens("element") if t.value == "smoke")
        db.retire_token("element", "smoke")
        db.add_token("element", "smoke")
        restored = next(t for t in db.tokens("element") if t.value == "smoke")
        assert restored.label == original.label

    def test_tokens_are_ordered_by_field_then_sort_order(self, db):
        elements = db.tokens("element")
        assert [t.sort_order for t in elements] == sorted(t.sort_order for t in elements)


class TestSaveSheet:
    def test_inserts_new_conventions(self, db):
        counts = db.save_sheet([make(), make(element="fire")])
        assert counts == {"added": 2, "updated": 0, "retired": 0}
        assert {c.full_name for c in db.conventions()} == {
            "chrSmokeHiVdb_A", "chrFireHiVdb_A"
        }

    def test_stores_the_composed_full_name(self, db):
        db.save_sheet([make()])
        assert db.conventions()[0].full_name == "chrSmokeHiVdb_A"

    def test_stamps_author_and_timestamps(self, db):
        db.save_sheet([make()], user="supe")
        conv = db.conventions()[0]
        assert conv.created_by == "supe"
        assert conv.created_at.endswith("Z")
        assert conv.updated_at.endswith("Z")

    def test_re_saving_an_unchanged_sheet_changes_nothing(self, db):
        db.save_sheet([make()])
        assert db.save_sheet([make()]) == {"added": 0, "updated": 0, "retired": 0}

    def test_updates_notes_in_place(self, db):
        db.save_sheet([make()])
        counts = db.save_sheet([make(notes="hero element")])
        assert counts["updated"] == 1
        assert db.conventions()[0].notes == "hero element"

    def test_retires_rows_missing_from_the_sheet(self, db):
        db.save_sheet([make(), make(element="fire")])
        counts = db.save_sheet([make()])
        assert counts["retired"] == 1
        assert {c.full_name for c in db.conventions()} == {"chrSmokeHiVdb_A"}

    def test_retired_rows_are_kept_not_deleted(self, db):
        db.save_sheet([make()])
        db.save_sheet([])
        retired = db.conventions(include_retired=True)
        assert len(retired) == 1
        assert retired[0].active is False

    def test_a_retired_row_can_be_reactivated_by_re_adding_it(self, db):
        db.save_sheet([make()])
        db.save_sheet([])
        counts = db.save_sheet([make()])
        assert counts["updated"] == 1
        assert db.conventions()[0].active is True

    def test_retiring_an_already_retired_row_is_not_recounted(self, db):
        db.save_sheet([make()])
        db.save_sheet([])
        assert db.save_sheet([])["retired"] == 0

    def test_an_explicitly_inactive_row_is_saved_as_retired(self, db):
        db.save_sheet([make().with_meta(active=False)])
        assert db.conventions() == []
        assert db.conventions(include_retired=True)[0].active is False

    def test_conventions_are_returned_in_token_order(self, db):
        db.save_sheet([make(element="water"), make(element="dust"), make(element="fire")])
        assert [c.element for c in db.conventions()] == ["dust", "fire", "water"]

    def test_save_is_atomic_on_failure(self, db):
        """A row that violates the UNIQUE constraint must not leave the
        earlier rows of the same save committed."""
        db.save_sheet([make(element="fire")])
        with pytest.raises(sqlite3.IntegrityError):
            with db._write() as conn:
                conn.execute(
                    f"INSERT INTO naming_conventions ({', '.join(FIELDS)}, full_name) "
                    f"VALUES ('chr', 'dust', 'hi', 'A', 'vdb', 'chrDustHiVdb_A')"
                )
                conn.execute(
                    f"INSERT INTO naming_conventions ({', '.join(FIELDS)}, full_name) "
                    f"VALUES ('chr', 'fire', 'hi', 'A', 'vdb', 'chrFireHiVdb_A')"
                )
        assert "chrDustHiVdb_A" not in {c.full_name for c in db.conventions()}


class TestRenameToken:
    """Renaming a vocabulary value, carrying the sheet with it.

    Exists for the camelCase migration: the studio defaults shipped
    `lod=lowRes` / `lod=highRes`, which cannot appear in a composed name.
    """

    def test_renames_the_vocabulary_value(self, db):
        db.add_token("lod", "lowRes")
        db.rename_token("lod", "lowRes", "lowres")
        values = {t.value for t in db.tokens(field="lod")}
        assert "lowres" in values and "lowRes" not in values

    def test_carries_conventions_across(self, db):
        db.add_token("lod", "lowRes")
        db.save_sheet([make(lod="lowRes")])

        result = db.rename_token("lod", "lowRes", "lowres")

        assert result == {"conventions": 1}
        assert [c.lod for c in db.conventions()] == ["lowres"]

    def test_recomposes_the_stored_full_name(self, db):
        db.add_token("lod", "lowRes")
        db.save_sheet([make(lod="lowRes")])
        db.rename_token("lod", "lowRes", "lowres")
        with db._write() as conn:
            stored = {r["full_name"] for r in conn.execute("SELECT full_name FROM naming_conventions")}
        assert stored == {"chrSmokeLowresVdb_A"}

    def test_reports_a_rename_with_no_users(self, db):
        db.add_token("lod", "lowRes")
        assert db.rename_token("lod", "lowRes", "lowres") == {"conventions": 0}

    def test_rejects_an_unknown_value(self, db):
        with pytest.raises(ValueError, match="not in the lod vocabulary"):
            db.rename_token("lod", "nosuch", "lowres")

    def test_rejects_renaming_onto_an_existing_value(self, db):
        db.add_token("lod", "lowRes")
        db.add_token("lod", "lowres")
        with pytest.raises(ValueError, match="already in the lod vocabulary"):
            db.rename_token("lod", "lowRes", "lowres")

    def test_a_rejected_rename_changes_nothing(self, db):
        db.add_token("lod", "lowRes")
        db.add_token("lod", "lowres")
        with pytest.raises(ValueError):
            db.rename_token("lod", "lowRes", "lowres")
        assert {"lowRes", "lowres"} <= {t.value for t in db.tokens(field="lod")}

    def test_records_the_rename_in_the_audit_log(self, db):
        db.add_token("lod", "lowRes")
        db.rename_token("lod", "lowRes", "lowres", user="supe")
        entry = next(r for r in db.audit_log() if r["action"] == "token.rename")
        assert entry["target"] == "lod:lowRes"
        assert "lowres" in entry["detail"]

    def test_the_renamed_value_is_usable_in_a_name(self, db):
        # The whole point: lowRes could not compose, lowres can.
        from fx_naming.core.validator import unusable_tokens

        db.add_token("lod", "lowRes")
        assert [t.value for t in unusable_tokens(db.tokens())] == ["lowRes"]

        db.rename_token("lod", "lowRes", "lowres")

        assert unusable_tokens(db.tokens()) == []


class TestFullNameBackfill:
    """A sheet authored before the move to camelCase must keep working.

    The token columns are the truth and every NamingConvention recomputes
    full_name from them, so validation was never affected — but the stored
    column is what downstream tools query by name, and it goes stale when the
    composed format changes.
    """

    def _write_legacy_row(self, db, **tokens):
        """Insert a row holding the OLD underscore-joined full_name."""
        conv = make(**tokens)
        legacy = "_".join(getattr(conv, f) for f in FIELDS)
        with db._write() as conn:
            conn.execute(
                f"INSERT INTO naming_conventions ({', '.join(FIELDS)}, full_name) "
                f"VALUES ({', '.join('?' * len(FIELDS))}, ?)",
                (*(getattr(conv, f) for f in FIELDS), legacy),
            )
        return legacy

    def _stored_names(self, db):
        with db._write() as conn:
            return {r["full_name"] for r in conn.execute("SELECT full_name FROM naming_conventions")}

    def test_initialize_rewrites_a_stale_full_name(self, db):
        legacy = self._write_legacy_row(db)
        assert legacy == "chr_smoke_hi_A_vdb"
        assert self._stored_names(db) == {legacy}

        db.initialize()

        assert self._stored_names(db) == {"chrSmokeHiVdb_A"}

    def test_the_backfill_is_recorded_in_the_audit_log(self, db):
        self._write_legacy_row(db)
        db.initialize()
        assert "schema.backfill" in [row["action"] for row in db.audit_log()]

    def test_a_second_launch_changes_nothing(self, db):
        self._write_legacy_row(db)
        db.initialize()
        before = len(db.audit_log())

        db.initialize()

        assert self._stored_names(db) == {"chrSmokeHiVdb_A"}
        assert len(db.audit_log()) == before, "backfill must be a no-op once applied"

    def test_the_sheet_itself_was_never_wrong(self, db):
        # The point of not bumping SCHEMA_VERSION: the authored rows are intact
        # and readable throughout, before the backfill as well as after.
        self._write_legacy_row(db)
        assert [c.full_name for c in db.conventions()] == ["chrSmokeHiVdb_A"]

    def test_backfill_does_not_disturb_up_to_date_rows(self, db):
        db.save_sheet([make(element="fire")])
        self._write_legacy_row(db)

        db.initialize()

        assert self._stored_names(db) == {"chrFireHiVdb_A", "chrSmokeHiVdb_A"}


class TestAuditLog:
    def test_records_the_save(self, db):
        db.save_sheet([make()], user="supe")
        actions = [row["action"] for row in db.audit_log()]
        assert "sheet.save" in actions
        assert "convention.add" in actions

    def test_records_the_user(self, db):
        db.save_sheet([make()], user="supe")
        assert all(row["user"] == "supe" for row in db.audit_log() if row["action"] != "create")

    def test_records_vocabulary_edits(self, db):
        db.add_token("element", "vortex")
        db.retire_token("element", "vortex")
        actions = [row["action"] for row in db.audit_log()]
        assert "token.add" in actions
        assert "token.retire" in actions

    def test_newest_first(self, db):
        db.add_token("element", "one")
        db.add_token("element", "two")
        assert db.audit_log()[0]["target"] == "element:two"

    def test_respects_the_limit(self, db):
        for index in range(5):
            db.add_token("element", f"e{index}")
        assert len(db.audit_log(limit=3)) == 3


class TestExportCsv:
    def test_writes_a_header_and_one_row_per_convention(self, tmp_path):
        path = export_csv([make(), make(element="fire")], tmp_path / "sheet.csv")
        lines = path.read_text(encoding="utf-8").splitlines()
        assert lines[0].startswith("asset_type,element,lod,variation,cache_type,full_name")
        assert len(lines) == 3

    def test_includes_the_composed_name(self, tmp_path):
        path = export_csv([make()], tmp_path / "sheet.csv")
        assert "chrSmokeHiVdb_A" in path.read_text(encoding="utf-8")

    def test_creates_missing_parent_directories(self, tmp_path):
        path = export_csv([make()], tmp_path / "nested" / "dir" / "sheet.csv")
        assert path.is_file()
