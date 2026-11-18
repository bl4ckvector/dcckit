"""Bridge tests for the eFX publish HDA integration.

Runs without Houdini: ``fx_naming.houdini`` imports ``hou`` lazily and only
inside ``assert_approved``, so everything else is exercised against a fake node.
The full in-Houdini pass lives in ``tests/hython_itest.py`` (hython only).
"""
from __future__ import annotations

import pytest

from fx_naming import houdini as bridge
from fx_naming.core import FIELDS
from fx_naming.core.database import NamingDatabase
from fx_naming.core.paths import database_path
from fx_naming.core.schema import NamingConvention

SHOW = "A-Lib"


# ---------------------------------------------------------------------------
# Fakes
# ---------------------------------------------------------------------------

class FakeParm:
    def __init__(self, value: str = "") -> None:
        self.value = value

    def evalAsString(self) -> str:  # noqa: N802 (Houdini API name)
        return self.value

    def set(self, value) -> None:
        self.value = str(value)


class FakeNode:
    """Minimal stand-in for the HDA node: just parm() lookups."""

    def __init__(self, **values: str) -> None:
        defaults = {name: "" for name in bridge.PARM_TO_FIELD}
        defaults["package_name"] = ""
        defaults["naming_status"] = ""
        defaults.update(values)
        self._parms = {k: FakeParm(v) for k, v in defaults.items()}

    def parm(self, name: str):
        return self._parms.get(name)


APPROVED = dict(type="char", element="smoke", layer="fg", variant="010", kind="volume")
APPROVED_NAME = "charSmokeFgVolume_010"


@pytest.fixture(autouse=True)
def isolated_root(tmp_path, monkeypatch):
    monkeypatch.delenv("FX_NAMING_DB", raising=False)
    monkeypatch.setenv("FX_NAMING_ROOT", str(tmp_path))
    monkeypatch.setenv("JOB_PATH", "{}/projects/{}/Production/Shots/S/S010/efx".format(tmp_path, SHOW))
    # metal_api would otherwise answer with this machine's real METAL job.
    monkeypatch.setattr("fx_naming.core.paths.import_metal_api", lambda: None)
    return tmp_path


@pytest.fixture
def db(isolated_root) -> NamingDatabase:
    database = NamingDatabase(database_path(SHOW), show=SHOW)
    database.initialize()
    database.save_sheet(
        [
            NamingConvention(asset_type="char", element="smoke", lod="fg",
                             variation="010", cache_type="volume"),
            NamingConvention(asset_type="char", element="debris", lod="bg",
                             variation="020", cache_type="geo"),
        ],
        user="supe",
    )
    return database


# ---------------------------------------------------------------------------
# Field mapping
# ---------------------------------------------------------------------------

class TestParmMapping:
    def test_covers_every_field_exactly_once(self):
        assert sorted(bridge.PARM_TO_FIELD.values()) == sorted(FIELDS)

    def test_parm_order_matches_the_composed_name(self):
        # Composed-name order, not FIELDS order: `kind` is the last token of the
        # camelCase head and `variant` is the tail after the separator.
        assert bridge.PARM_ORDER == ("type", "element", "layer", "kind", "variant")

    def test_hda_parm_names_are_the_legacy_ones(self):
        # Renaming these would orphan the parms in every saved scene and break
        # the internal package_path references.
        assert set(bridge.PARM_TO_FIELD) == {"type", "element", "layer", "variant", "kind"}

    def test_round_trips(self):
        for parm, field in bridge.PARM_TO_FIELD.items():
            assert bridge.FIELD_TO_PARM[field] == parm


class TestReadTokens:
    def test_maps_parms_to_fields(self):
        tokens = bridge.read_tokens(FakeNode(**APPROVED))
        assert tokens == {
            "asset_type": "char", "element": "smoke", "lod": "fg",
            "variation": "010", "cache_type": "volume",
        }

    def test_missing_parm_reads_as_empty(self):
        node = FakeNode(**APPROVED)
        del node._parms["layer"]
        assert bridge.read_tokens(node)["lod"] == ""

    def test_strips_whitespace(self):
        assert bridge.read_tokens(FakeNode(element="  smoke  "))["element"] == "smoke"

    def test_package_name_composes_in_field_order(self):
        assert bridge.package_name(FakeNode(**APPROVED)) == APPROVED_NAME


# ---------------------------------------------------------------------------
# Show resolution
# ---------------------------------------------------------------------------

class TestCurrentShow:
    def test_parses_the_show_out_of_job_path(self):
        assert bridge.current_show() == SHOW

    def test_returns_none_without_any_context(self, monkeypatch):
        for var in ("JOB_PATH", "JOB_INFO", "HIP"):
            monkeypatch.delenv(var, raising=False)
        assert bridge.current_show() is None

    def test_handles_backslash_paths(self, monkeypatch):
        monkeypatch.setenv("JOB_PATH", r"Q:\METAL\projects\Kantara\Production\Shots\A\A010\efx")
        assert bridge.current_show() == "Kantara"

    def test_metal_api_wins_when_available(self, monkeypatch):
        monkeypatch.setattr("fx_naming.core.paths.current_show", lambda: "FromAPI")
        assert bridge.current_show() == "FromAPI"


class TestOpenShowDb:
    def test_none_and_a_reason_when_no_sheet(self, isolated_root):
        db, note = bridge.open_show_db()
        assert db is None
        assert "No FX naming sheet" in note

    def test_opens_an_authored_sheet(self, db):
        opened, note = bridge.open_show_db()
        assert opened is not None
        assert opened.show == SHOW
        assert "loaded" in note

    def test_none_and_a_reason_without_a_show(self, monkeypatch):
        for var in ("JOB_PATH", "JOB_INFO", "HIP"):
            monkeypatch.delenv(var, raising=False)
        opened, note = bridge.open_show_db()
        assert opened is None
        assert "No show context" in note

    def test_reports_an_incompatible_sheet_instead_of_raising(self, db):
        db.set_meta("schema_version", "99")
        opened, note = bridge.open_show_db()
        assert opened is None
        assert "unusable" in note


# ---------------------------------------------------------------------------
# Menus
# ---------------------------------------------------------------------------

class TestTokenMenu:
    def test_flat_token_label_pairs(self, db):
        menu = bridge.token_menu(FakeNode(), "type")
        assert menu[0::2] == ["char", "env"]
        assert all(isinstance(x, str) for x in menu)
        assert len(menu) % 2 == 0

    def test_offers_the_show_vocabulary_not_just_used_values(self, db):
        # 'fire' is in the vocabulary but on no authored convention; it must
        # still be selectable, or the supe could never author a name with it.
        assert "fire" in bridge.token_menu(FakeNode(), "element")[0::2]

    def test_excludes_retired_tokens(self, db):
        db.retire_token("element", "smoke")
        assert "smoke" not in bridge.token_menu(FakeNode(), "element")[0::2]

    def test_new_tokens_are_appended_so_indices_stay_stable(self, db):
        before = bridge.token_menu(FakeNode(), "element")[0::2]
        db.add_token("element", "vortex")
        after = bridge.token_menu(FakeNode(), "element")[0::2]
        assert after[: len(before)] == before
        assert after[-1] == "vortex"

    def test_does_not_narrow_by_sibling_parms(self, db):
        """The menu must NOT depend on the other token parms.

        Reading a sibling from a menu script evaluates that parm, which builds
        its menu, which reads its siblings - an unbounded cycle that hangs
        Houdini with RecursionError. It would also repoint saved scenes, since
        these parms store a menu index rather than the token.
        """
        wide = bridge.token_menu(FakeNode(), "element")
        narrowed = bridge.token_menu(FakeNode(type="char", layer="fg"), "element")
        assert wide == narrowed

    def test_unknown_parm_gives_an_empty_menu(self, db):
        assert bridge.token_menu(FakeNode(), "not_a_parm") == []

    def test_no_sheet_falls_back_to_the_studio_vocabulary(self, isolated_root):
        """A show that has not adopted a sheet must still get usable menus -
        that is what replaced the studio-wide naming_convention.json."""
        menu = bridge.token_menu(FakeNode(), "type")
        assert menu[0::2] == ["char", "env"]

    def test_no_sheet_prefers_the_studio_defaults_db_over_the_constants(
        self, isolated_root, monkeypatch
    ):
        from fx_naming.core.database import KIND_DEFAULTS, NamingDatabase
        from fx_naming.core.paths import defaults_database_path
        from fx_naming.core.schema import TokenEntry

        db = NamingDatabase(defaults_database_path(), show="")
        db.initialize(
            vocabulary=[TokenEntry(field="asset_type", value="studioonly")],
            kind=KIND_DEFAULTS,
        )
        assert bridge.token_menu(FakeNode(), "type")[0::2] == ["studioonly"]

    def test_show_sheet_wins_over_the_studio_defaults(self, db):
        from fx_naming.core.database import KIND_DEFAULTS, NamingDatabase
        from fx_naming.core.paths import defaults_database_path
        from fx_naming.core.schema import TokenEntry

        defaults = NamingDatabase(defaults_database_path(), show="")
        defaults.initialize(
            vocabulary=[TokenEntry(field="asset_type", value="studioonly")],
            kind=KIND_DEFAULTS,
        )
        assert "studioonly" not in bridge.token_menu(FakeNode(), "type")[0::2]
        assert bridge.token_menu(FakeNode(), "type")[0::2] == ["char", "env"]


class TestVocabularySource:
    def test_reports_the_show_sheet(self, db):
        _, source = bridge.vocabulary("element")
        assert source == "show sheet"

    def test_reports_the_built_in_defaults_without_any_db(self, isolated_root):
        tokens, source = bridge.vocabulary("element")
        assert source == "built-in defaults"
        assert tokens

    def test_reports_the_studio_defaults_when_present(self, isolated_root):
        from fx_naming.core.defaults import ensure_defaults

        ensure_defaults()
        _, source = bridge.vocabulary("element")
        assert source == "studio defaults"

    def test_status_names_the_fallback_source_when_not_enforced(self, isolated_root):
        status = bridge.check(FakeNode(**APPROVED))
        assert status.enforced is False
        assert any("built-in defaults" in m for m in status.messages)


# ---------------------------------------------------------------------------
# Validation / gate
# ---------------------------------------------------------------------------

class TestCheck:
    def test_approved_combination(self, db):
        status = bridge.check(FakeNode(**APPROVED))
        assert status.approved is True
        assert status.enforced is True
        assert status.ok is True
        assert status.name == APPROVED_NAME
        assert status.summary().startswith("OK")

    def test_unapproved_combination_of_legal_tokens(self, db):
        status = bridge.check(FakeNode(**{**APPROVED, "layer": "mg"}))
        assert status.approved is False
        assert status.enforced is True
        assert status.ok is False
        assert "not an approved element" in " ".join(status.messages)

    def test_no_sheet_is_not_enforced(self, isolated_root):
        status = bridge.check(FakeNode(**APPROVED))
        assert status.approved is False
        assert status.enforced is False
        assert status.ok is True          # nothing to enforce -> publish allowed
        assert status.summary().startswith("NOT ENFORCED")

    def test_package_name_override_is_what_gets_checked(self, db):
        node = FakeNode(**APPROVED, package_name="rogue_folder")
        status = bridge.check(node)
        assert status.approved is False
        assert status.name == "rogue_folder"
        assert "overridden" in " ".join(status.messages)

    def test_an_override_equal_to_the_tokens_is_not_flagged(self, db):
        node = FakeNode(**APPROVED, package_name=APPROVED_NAME)
        status = bridge.check(node)
        assert status.approved is True
        assert not any("overridden" in m for m in status.messages)

    def test_retiring_a_convention_un_approves_it(self, db):
        assert bridge.check(FakeNode(**APPROVED)).approved is True
        db.save_sheet([], user="supe")
        assert bridge.check(FakeNode(**APPROVED)).approved is False

    def test_status_label_is_a_single_line(self, db):
        assert "\n" not in bridge.status_label(FakeNode(**APPROVED))


class TestAssertApproved:
    def test_returns_for_an_approved_name(self, db):
        assert bridge.assert_approved(FakeNode(**APPROVED)).approved is True

    def test_returns_when_not_enforced(self, isolated_root):
        """A show with no sheet must still be able to publish - this is what
        makes the rollout show-by-show instead of all-or-nothing."""
        assert bridge.assert_approved(FakeNode(**APPROVED)).enforced is False

    def test_raises_for_an_unapproved_name(self, db, monkeypatch):
        # hou is only imported at the raise site; stub it so this runs
        # outside Houdini.
        import sys
        import types

        class NodeError(Exception):
            pass

        fake_hou = types.ModuleType("hou")
        fake_hou.NodeError = NodeError
        monkeypatch.setitem(sys.modules, "hou", fake_hou)

        with pytest.raises(NodeError) as exc:
            bridge.assert_approved(FakeNode(**{**APPROVED, "layer": "mg"}))
        message = str(exc.value)
        assert "not an approved element" in message
        assert "charSmokeMgVolume_010" in message
        assert "FX supervisor" in message


class TestOnTokenChanged:
    def test_writes_the_status_parm(self, db):
        node = FakeNode(**APPROVED)
        bridge.on_token_changed(node)
        assert node.parm("naming_status").value.startswith("OK")

    def test_survives_a_node_without_the_status_parm(self, db):
        node = FakeNode(**APPROVED)
        del node._parms["naming_status"]
        bridge.on_token_changed(node)  # must not raise


class TestToolRoot:
    def test_finds_the_tool_from_an_env_var(self, monkeypatch):
        from pathlib import Path

        root = Path(__file__).resolve().parent.parent
        monkeypatch.setenv("FX_NAMING_PATH", str(root))
        assert bridge.tool_root() == str(root)

    def test_accepts_a_pipelinetools_checkout(self, monkeypatch):
        from pathlib import Path

        root = Path(__file__).resolve().parent.parent      # .../Standalone/FXNamingManager
        pipelinetools = root.parent.parent                  # .../PIPELINETOOLS
        monkeypatch.delenv("FX_NAMING_PATH", raising=False)
        monkeypatch.setenv("PIPELINETOOLS_PATH", str(pipelinetools))
        assert bridge.tool_root() == str(root)

    def test_none_when_nothing_resolves(self, monkeypatch, tmp_path):
        for var in ("FX_NAMING_PATH", "PIPELINETOOLS_PATH", "DEV_PIPELINETOOLS_PATH"):
            monkeypatch.setenv(var, str(tmp_path / "nope"))
        monkeypatch.setattr(bridge, "_TOOL_ROOT_FALLBACKS", (str(tmp_path / "also-nope"),))
        assert bridge.tool_root() is None


class TestQtFree:
    def test_bridge_import_does_not_pull_in_qt(self):
        """This module is imported inside Houdini, which bundles PySide2."""
        import subprocess
        import sys
        from pathlib import Path

        root = Path(__file__).resolve().parent.parent
        result = subprocess.run(
            [
                sys.executable, "-c",
                "import sys; import fx_naming.houdini; "
                "assert not [m for m in sys.modules if m.startswith('PySide')], "
                "'fx_naming.houdini imported Qt'",
            ],
            cwd=str(root), capture_output=True, text=True,
        )
        assert result.returncode == 0, result.stderr

    def test_bridge_import_does_not_require_hou(self):
        import subprocess
        import sys
        from pathlib import Path

        root = Path(__file__).resolve().parent.parent
        result = subprocess.run(
            [sys.executable, "-c", "import fx_naming.houdini"],
            cwd=str(root), capture_output=True, text=True,
        )
        assert result.returncode == 0, result.stderr
