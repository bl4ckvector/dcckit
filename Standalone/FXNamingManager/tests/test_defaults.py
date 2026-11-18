"""Studio defaults tests — the database that replaces naming_convention.json."""
from __future__ import annotations

import json

import pytest

from fx_naming.core import defaults
from fx_naming.core.database import KIND_DEFAULTS, KIND_SHOW, NamingDatabase
from fx_naming.core.paths import (
    defaults_database_path,
    legacy_json_path,
    studio_data_dir,
)
from fx_naming.core.schema import (
    DEFAULT_VOCABULARY,
    FIELDS,
    NamingConvention,
    TokenEntry,
)

SHOW = "A-Lib"

#: The real shape of Q:/METAL/data/naming_convention.json.
LEGACY_JSON = {
    "type": ["char", "env"],
    "element": ["water", "whitewater", "magic", "debris", "smoke", "fire",
                "leaves", "mud", "ground", "dripping"],
    "layer": ["default", "large", "fg", "mg", "bg"],
    "variant": ["010", "020", "030", "040", "050"],
    "kind": ["geo", "points", "volume"],
}


@pytest.fixture(autouse=True)
def isolated_root(tmp_path, monkeypatch):
    for var in ("FX_NAMING_DB", "FX_NAMING_DEFAULTS_DB", "FX_NAMING_LEGACY_JSON"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("FX_NAMING_ROOT", str(tmp_path))
    monkeypatch.setattr("fx_naming.core.paths.import_metal_api", lambda: None)
    return tmp_path


def write_legacy_json(root, data=None):
    path = legacy_json_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(LEGACY_JSON if data is None else data, fh)
    return path


# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

class TestPaths:
    def test_defaults_live_beside_project_data_db(self, isolated_root):
        assert defaults_database_path() == isolated_root / "data" / "fx_naming_defaults.db"

    def test_studio_data_dir(self, isolated_root):
        assert studio_data_dir() == isolated_root / "data"

    def test_legacy_json_path(self, isolated_root):
        assert legacy_json_path() == isolated_root / "data" / "naming_convention.json"

    def test_env_overrides(self, monkeypatch, tmp_path):
        monkeypatch.setenv("FX_NAMING_DEFAULTS_DB", r"C:\tmp\d.db")
        monkeypatch.setenv("FX_NAMING_LEGACY_JSON", r"C:\tmp\n.json")
        from pathlib import Path

        assert defaults_database_path() == Path("C:/tmp/d.db")
        assert legacy_json_path() == Path("C:/tmp/n.json")


# ---------------------------------------------------------------------------
# Legacy JSON import
# ---------------------------------------------------------------------------

class TestReadLegacyJson:
    def test_maps_the_hda_parm_names_to_fields(self, isolated_root):
        write_legacy_json(isolated_root)
        tokens = defaults.read_legacy_json()
        assert {t.field for t in tokens} == set(FIELDS)

    def test_preserves_json_order_as_sort_order(self, isolated_root):
        write_legacy_json(isolated_root)
        lods = [t for t in defaults.read_legacy_json() if t.field == "lod"]
        assert [t.value for t in lods] == ["default", "large", "fg", "mg", "bg"]
        assert [t.sort_order for t in lods] == [0, 1, 2, 3, 4]

    def test_collapses_the_duplicated_values_the_hda_menu_emitted(self, isolated_root):
        write_legacy_json(isolated_root, {"type": ["char", "char", "env", "env"]})
        assert [t.value for t in defaults.read_legacy_json()] == ["char", "env"]

    def test_ignores_unknown_keys(self, isolated_root):
        write_legacy_json(isolated_root, {"type": ["char"], "nonsense": ["x"]})
        assert [t.field for t in defaults.read_legacy_json()] == ["asset_type"]

    def test_skips_blank_values(self, isolated_root):
        write_legacy_json(isolated_root, {"type": ["char", "  ", ""]})
        assert [t.value for t in defaults.read_legacy_json()] == ["char"]

    def test_empty_when_absent(self, isolated_root):
        assert defaults.read_legacy_json() == []

    def test_empty_on_malformed_json(self, isolated_root):
        path = legacy_json_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{not json", encoding="utf-8")
        assert defaults.read_legacy_json() == []

    def test_empty_when_the_json_is_not_an_object(self, isolated_root):
        write_legacy_json(isolated_root, ["char", "env"])
        assert defaults.read_legacy_json() == []

    def test_non_list_value_is_ignored(self, isolated_root):
        write_legacy_json(isolated_root, {"type": "char", "kind": ["geo"]})
        assert [t.field for t in defaults.read_legacy_json()] == ["cache_type"]


class TestMigrateLegacyJson:
    def test_creates_the_defaults_db_from_the_json(self, isolated_root):
        write_legacy_json(isolated_root)
        report = defaults.migrate_legacy_json()
        assert "error" not in report
        assert report["found"] == 25
        assert report["added"] == 25
        assert defaults_database_path().is_file()

    def test_marks_the_db_as_defaults(self, isolated_root):
        write_legacy_json(isolated_root)
        defaults.migrate_legacy_json()
        assert defaults.open_defaults().kind == KIND_DEFAULTS

    def test_is_idempotent(self, isolated_root):
        write_legacy_json(isolated_root)
        defaults.migrate_legacy_json()
        again = defaults.migrate_legacy_json()
        assert (again["added"], again["updated"], again["retired"]) == (0, 0, 0)

    def test_retires_values_dropped_from_the_json(self, isolated_root):
        write_legacy_json(isolated_root)
        defaults.migrate_legacy_json()
        write_legacy_json(isolated_root, {**LEGACY_JSON, "type": ["char"]})
        report = defaults.migrate_legacy_json()
        assert report["retired"] == 1
        assert "env" not in {t.value for t in defaults.open_defaults().tokens()}
        # retired, not deleted
        assert "env" in {t.value for t in defaults.open_defaults().tokens(include_retired=True)}

    def test_re_adding_a_value_reactivates_it(self, isolated_root):
        write_legacy_json(isolated_root, {"type": ["char", "env"]})
        defaults.migrate_legacy_json()
        write_legacy_json(isolated_root, {"type": ["char"]})
        defaults.migrate_legacy_json()
        write_legacy_json(isolated_root, {"type": ["char", "env"]})
        defaults.migrate_legacy_json()
        assert "env" in {t.value for t in defaults.open_defaults().tokens()}

    def test_reports_an_error_when_there_is_nothing_to_import(self, isolated_root):
        report = defaults.migrate_legacy_json()
        assert "error" in report
        assert not defaults_database_path().exists()

    def test_reports_fields_the_json_never_carried(self, isolated_root):
        write_legacy_json(isolated_root, {"type": ["char"]})
        report = defaults.migrate_legacy_json()
        assert set(report["missing_fields"]) == set(FIELDS) - {"asset_type"}

    def test_writes_an_audit_entry(self, isolated_root):
        write_legacy_json(isolated_root)
        defaults.migrate_legacy_json(user="td")
        log = defaults.open_defaults().audit_log()
        assert any(r["action"] == "vocabulary.replace" and r["user"] == "td" for r in log)


# ---------------------------------------------------------------------------
# ensure_defaults / resolution
# ---------------------------------------------------------------------------

class TestEnsureDefaults:
    def test_seeds_from_the_legacy_json_when_present(self, isolated_root):
        write_legacy_json(isolated_root)
        db, created = defaults.ensure_defaults()
        assert created is True
        assert {t.value for t in db.tokens("asset_type")} == {"char", "env"}

    def test_seeds_from_the_constants_without_a_json(self, isolated_root):
        db, created = defaults.ensure_defaults()
        assert created is True
        expected = {v for v, _ in DEFAULT_VOCABULARY["asset_type"]}
        assert {t.value for t in db.tokens("asset_type")} == expected

    def test_is_idempotent(self, isolated_root):
        defaults.ensure_defaults()
        _, created = defaults.ensure_defaults()
        assert created is False

    def test_does_not_reseed_a_retired_value(self, isolated_root):
        db, _ = defaults.ensure_defaults()
        db.retire_token("asset_type", "char")
        defaults.ensure_defaults()
        assert "char" not in {t.value for t in db.tokens("asset_type")}


class TestResolveVocabulary:
    def test_prefers_the_defaults_database(self, isolated_root):
        db = NamingDatabase(defaults_database_path(), show="")
        db.initialize(vocabulary=[TokenEntry(field="asset_type", value="only")],
                      kind=KIND_DEFAULTS)
        tokens, source = defaults.resolve_vocabulary()
        assert source == defaults.SOURCE_DEFAULTS
        assert [t.value for t in tokens] == ["only"]

    def test_falls_back_to_the_constants(self, isolated_root):
        tokens, source = defaults.resolve_vocabulary()
        assert source == defaults.SOURCE_BUILTIN
        assert {t.field for t in tokens} == set(FIELDS)

    def test_a_retired_only_defaults_db_falls_back(self, isolated_root):
        db, _ = defaults.ensure_defaults()
        for token in db.tokens():
            db.retire_token(token.field, token.value)
        _, source = defaults.resolve_vocabulary()
        assert source == defaults.SOURCE_BUILTIN

    def test_an_unusable_defaults_db_falls_back(self, isolated_root):
        db, _ = defaults.ensure_defaults()
        db.set_meta("schema_version", "99")
        _, source = defaults.resolve_vocabulary()
        assert source == defaults.SOURCE_BUILTIN


# ---------------------------------------------------------------------------
# Show creation + per-show resolution
# ---------------------------------------------------------------------------

class TestCreateShowDatabase:
    def test_seeds_a_new_show_from_the_studio_defaults(self, isolated_root):
        write_legacy_json(isolated_root, {"type": ["studioA", "studioB"]})
        defaults.migrate_legacy_json()
        db, created, source = defaults.create_show_database(SHOW)
        assert created is True
        assert source == defaults.SOURCE_DEFAULTS
        assert {t.value for t in db.tokens("asset_type")} == {"studioA", "studioB"}

    def test_marks_the_db_as_a_show_sheet(self, isolated_root):
        db, _, _ = defaults.create_show_database(SHOW)
        assert db.kind == KIND_SHOW

    def test_falls_back_to_the_constants(self, isolated_root):
        _, created, source = defaults.create_show_database(SHOW)
        assert created is True
        assert source == defaults.SOURCE_BUILTIN

    def test_does_not_touch_an_existing_show(self, isolated_root):
        db, _, _ = defaults.create_show_database(SHOW)
        db.add_token("asset_type", "showlocal")
        again, created, source = defaults.create_show_database(SHOW)
        assert created is False
        assert source == defaults.SOURCE_SHOW
        assert "showlocal" in {t.value for t in again.tokens("asset_type")}

    def test_later_defaults_edits_do_not_leak_into_an_existing_show(self, isolated_root):
        defaults.create_show_database(SHOW)
        db, _ = defaults.ensure_defaults()
        db.add_token("asset_type", "addedlater")
        show_db = NamingDatabase(
            defaults.database_path(SHOW), show=SHOW
        )
        assert "addedlater" not in {t.value for t in show_db.tokens("asset_type")}


class TestVocabularyForShow:
    def test_show_sheet_wins(self, isolated_root):
        defaults.ensure_defaults()
        db, _, _ = defaults.create_show_database(SHOW)
        db.add_token("asset_type", "showonly")
        tokens, source = defaults.vocabulary_for_show(SHOW, "asset_type")
        assert source == defaults.SOURCE_SHOW
        assert "showonly" in {t.value for t in tokens}

    def test_falls_back_to_studio_defaults_for_an_unadopted_show(self, isolated_root):
        write_legacy_json(isolated_root, {"type": ["fromjson"]})
        defaults.migrate_legacy_json()
        tokens, source = defaults.vocabulary_for_show("NoSheetShow", "asset_type")
        assert source == defaults.SOURCE_DEFAULTS
        assert [t.value for t in tokens] == ["fromjson"]

    def test_falls_back_to_constants_with_nothing_at_all(self, isolated_root):
        tokens, source = defaults.vocabulary_for_show("NoSheetShow", "asset_type")
        assert source == defaults.SOURCE_BUILTIN
        assert tokens

    def test_filters_by_field(self, isolated_root):
        tokens, _ = defaults.vocabulary_for_show("NoSheetShow", "cache_type")
        assert {t.field for t in tokens} == {"cache_type"}

    def test_no_field_returns_everything(self, isolated_root):
        tokens, _ = defaults.vocabulary_for_show("NoSheetShow")
        assert {t.field for t in tokens} == set(FIELDS)

    def test_an_unusable_show_sheet_falls_back_instead_of_raising(self, isolated_root):
        defaults.ensure_defaults()
        db, _, _ = defaults.create_show_database(SHOW)
        db.set_meta("schema_version", "99")
        tokens, source = defaults.vocabulary_for_show(SHOW, "asset_type")
        assert source == defaults.SOURCE_DEFAULTS
        assert tokens


class TestResyncShowVocabulary:
    """The path that fixes a show seeded before the studio defaults changed.

    initialize() never reseeds on purpose (it would undo a supe's retirements),
    so without this a stale show keeps its original vocabulary forever.
    """

    @pytest.fixture
    def stale_show(self, isolated_root):
        """A show seeded from a wrong vocabulary, with the studio defaults right."""
        db = NamingDatabase(defaults.database_path(SHOW), show=SHOW)
        db.initialize(
            vocabulary=[
                TokenEntry(field="asset_type", value="chr", sort_order=0),
                TokenEntry(field="asset_type", value="prp", sort_order=1),
                TokenEntry(field="lod", value="hi", sort_order=0),
            ],
        )
        write_legacy_json(isolated_root, {"type": ["char", "env"], "layer": ["fg", "bg"]})
        defaults.migrate_legacy_json()
        return db

    def test_dry_run_writes_nothing(self, stale_show):
        report = defaults.resync_show_vocabulary(SHOW, mode=defaults.MODE_REPLACE, dry_run=True)
        assert report["dry_run"] is True
        assert "added" not in report
        assert {t.value for t in stale_show.tokens("asset_type")} == {"chr", "prp"}

    def test_dry_run_reports_the_plan(self, stale_show):
        plan = defaults.resync_show_vocabulary(
            SHOW, mode=defaults.MODE_REPLACE, dry_run=True
        )["plan"]
        assert ("asset_type", "char") in plan["add"]
        assert ("asset_type", "chr") in plan["retire"]
        assert ("asset_type", "prp") in plan["retire"]

    def test_merge_adds_without_retiring(self, stale_show):
        report = defaults.resync_show_vocabulary(SHOW, mode=defaults.MODE_MERGE)
        assert report["retired"] == 0
        values = {t.value for t in stale_show.tokens("asset_type")}
        assert {"char", "env"} <= values      # studio values arrived
        assert {"chr", "prp"} <= values       # show values kept

    def test_replace_retires_the_stale_values(self, stale_show):
        report = defaults.resync_show_vocabulary(SHOW, mode=defaults.MODE_REPLACE)
        assert report["retired"] == 3         # chr, prp, hi
        assert {t.value for t in stale_show.tokens("asset_type")} == {"char", "env"}
        assert {t.value for t in stale_show.tokens("lod")} == {"fg", "bg"}

    def test_replace_retires_rather_than_deletes(self, stale_show):
        defaults.resync_show_vocabulary(SHOW, mode=defaults.MODE_REPLACE)
        assert "chr" in {t.value for t in stale_show.tokens("asset_type", include_retired=True)}

    def test_reports_the_source(self, stale_show):
        report = defaults.resync_show_vocabulary(SHOW, dry_run=True)
        assert report["source"] == defaults.SOURCE_DEFAULTS

    def test_is_idempotent(self, stale_show):
        defaults.resync_show_vocabulary(SHOW, mode=defaults.MODE_REPLACE)
        again = defaults.resync_show_vocabulary(SHOW, mode=defaults.MODE_REPLACE)
        assert (again["added"], again["updated"], again["retired"]) == (0, 0, 0)

    def test_warns_when_an_authored_convention_uses_a_retired_value(self, stale_show):
        stale_show.save_sheet(
            [NamingConvention(asset_type="chr", element="smoke", lod="hi",
                              variation="010", cache_type="geo")],
            user="supe",
        )
        plan = defaults.resync_show_vocabulary(
            SHOW, mode=defaults.MODE_REPLACE, dry_run=True
        )["plan"]
        assert plan["in_use"].get("asset_type:chr") == 1
        assert plan["in_use"].get("lod:hi") == 1

    def test_merge_never_reports_in_use(self, stale_show):
        stale_show.save_sheet(
            [NamingConvention(asset_type="chr", element="smoke", lod="hi",
                              variation="010", cache_type="geo")],
            user="supe",
        )
        plan = defaults.resync_show_vocabulary(SHOW, dry_run=True)["plan"]
        assert plan["in_use"] == {}
        assert plan["retire"] == []

    def test_errors_on_a_show_with_no_sheet(self, isolated_root):
        report = defaults.resync_show_vocabulary("NoSuchShow")
        assert "error" in report
        assert "Nothing to resync" in report["error"]

    def test_rejects_an_unknown_mode(self, stale_show):
        with pytest.raises(ValueError, match="mode must be"):
            defaults.resync_show_vocabulary(SHOW, mode="nonsense")

    def test_stamps_the_kind_marker_on_an_older_sheet(self, isolated_root):
        db = NamingDatabase(defaults.database_path(SHOW), show=SHOW)
        db.initialize()
        db.set_meta("kind", "")
        defaults.resync_show_vocabulary(SHOW)
        assert db.meta()["kind"] == KIND_SHOW

    def test_writes_an_audit_entry(self, stale_show):
        defaults.resync_show_vocabulary(SHOW, mode=defaults.MODE_REPLACE, user="td")
        log = stale_show.audit_log()
        assert any(r["action"] == "vocabulary.replace" and r["user"] == "td" for r in log)

    def test_merge_is_logged_as_a_merge(self, stale_show):
        defaults.resync_show_vocabulary(SHOW, mode=defaults.MODE_MERGE, user="td")
        assert any(r["action"] == "vocabulary.merge" for r in stale_show.audit_log())


class TestVocabularyPlan:
    def test_all_new_when_the_db_does_not_exist(self, isolated_root):
        db = NamingDatabase(isolated_root / "missing.db", show=SHOW)
        plan = db.vocabulary_plan([TokenEntry(field="asset_type", value="char")])
        assert plan["add"] == [("asset_type", "char")]
        assert plan["retire"] == []

    def test_retire_is_empty_when_not_requested(self, isolated_root):
        db = NamingDatabase(isolated_root / "x.db", show=SHOW)
        db.initialize(vocabulary=[TokenEntry(field="asset_type", value="chr")])
        plan = db.vocabulary_plan(
            [TokenEntry(field="asset_type", value="char")], retire_missing=False
        )
        assert plan["retire"] == []
        assert plan["add"] == [("asset_type", "char")]

    def test_a_retired_value_is_an_update_not_an_add(self, isolated_root):
        db = NamingDatabase(isolated_root / "x.db", show=SHOW)
        db.initialize(vocabulary=[TokenEntry(field="asset_type", value="char")])
        db.retire_token("asset_type", "char")
        plan = db.vocabulary_plan([TokenEntry(field="asset_type", value="char")])
        assert plan["update"] == [("asset_type", "char")]
        assert plan["add"] == []

    def test_plan_writes_nothing(self, isolated_root):
        db = NamingDatabase(isolated_root / "x.db", show=SHOW)
        db.initialize(vocabulary=[TokenEntry(field="asset_type", value="chr")])
        before = {t.value for t in db.tokens("asset_type")}
        db.vocabulary_plan([TokenEntry(field="asset_type", value="char")])
        assert {t.value for t in db.tokens("asset_type")} == before


class TestSharedSchema:
    def test_a_defaults_db_and_a_show_db_are_distinguishable(self, isolated_root):
        show_db, _, _ = defaults.create_show_database(SHOW)
        defaults_db, _ = defaults.ensure_defaults()
        assert show_db.kind == KIND_SHOW
        assert defaults_db.kind == KIND_DEFAULTS

    def test_a_db_without_the_marker_reports_as_a_show(self, isolated_root):
        db = NamingDatabase(isolated_root / "old.db", show=SHOW)
        db.initialize()
        db.set_meta("kind", "")
        assert db.kind in (KIND_SHOW, "")

    def test_defaults_db_carries_no_conventions(self, isolated_root):
        db, _ = defaults.ensure_defaults()
        assert db.conventions() == []
