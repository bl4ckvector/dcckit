"""API tests — the read-only surface DCC tools use to validate cache names."""
from __future__ import annotations

import pytest

from fx_naming import api
from fx_naming.core.database import NamingDatabase
from fx_naming.core.schema import NamingConvention
from fx_naming.core.validator import has_errors


def make(**overrides) -> NamingConvention:
    base = dict(asset_type="char", element="smoke", lod="fg", variation="010", cache_type="volume")
    base.update(overrides)
    return NamingConvention(**base)


@pytest.fixture
def show(tmp_path, monkeypatch):
    """An authored show at {tmp_path}/projects/A-Lib/Data/fx_naming.db."""
    monkeypatch.delenv("FX_NAMING_DB", raising=False)
    monkeypatch.setenv("FX_NAMING_ROOT", str(tmp_path))
    path = tmp_path / "projects" / "A-Lib" / "Data" / "fx_naming.db"
    db = NamingDatabase(path, show="A-Lib")
    db.initialize()
    db.save_sheet([make(), make(element="fire", lod="bg")], user="supe")
    return "A-Lib"


class TestOpenShow:
    def test_resolves_the_show_data_folder(self, show, tmp_path):
        db = api.open_show(show)
        assert db.db_path == tmp_path / "projects" / "A-Lib" / "Data" / "fx_naming.db"
        assert db.exists()

    def test_does_not_create_anything_for_an_unauthored_show(self, tmp_path, monkeypatch):
        monkeypatch.delenv("FX_NAMING_DB", raising=False)
        monkeypatch.setenv("FX_NAMING_ROOT", str(tmp_path))
        db = api.open_show("NoSuchShow")
        assert not db.exists()
        assert not db.db_path.parent.exists()


class TestElements:
    def test_lists_approved_names(self, show):
        assert set(api.elements(show)) == {"charSmokeFgVolume_010", "charFireBgVolume_010"}

    def test_excludes_retired_names(self, show):
        api.open_show(show).save_sheet([make()], user="supe")
        assert api.elements(show) == ["charSmokeFgVolume_010"]

    def test_empty_for_an_unauthored_show(self, tmp_path, monkeypatch):
        monkeypatch.delenv("FX_NAMING_DB", raising=False)
        monkeypatch.setenv("FX_NAMING_ROOT", str(tmp_path))
        assert api.elements("NoSuchShow") == []


class TestCheck:
    def test_approved_name_passes(self, show):
        assert api.check(show, "charSmokeFgVolume_010") == []
        assert api.is_approved(show, "charSmokeFgVolume_010")

    def test_malformed_name_fails(self, show):
        assert not api.is_approved(show, "chr_smoke")

    def test_legal_but_unauthored_combination_fails(self, show):
        issues = api.check(show, "charSmokeBgGeo_020")
        assert has_errors(issues)
        assert "not an approved element" in issues[0].message

    def test_off_vocabulary_token_fails(self, show):
        assert not api.is_approved(show, "charUnicornFgVolume_010")

    def test_retired_name_fails(self, show):
        api.open_show(show).save_sheet([], user="supe")
        assert not api.is_approved(show, "charSmokeFgVolume_010")

    def test_missing_database_reports_the_expected_path(self, tmp_path, monkeypatch):
        monkeypatch.delenv("FX_NAMING_DB", raising=False)
        monkeypatch.setenv("FX_NAMING_ROOT", str(tmp_path))
        issues = api.check("NoSuchShow", "charSmokeFgVolume_010")
        assert has_errors(issues)
        assert "No FX naming database" in issues[0].message
        assert "fx_naming.db" in issues[0].message


class TestVocabulary:
    def test_returns_every_field_by_default(self, show):
        fields = {t.field for t in api.vocabulary(show)}
        assert fields == {"asset_type", "element", "lod", "variation", "cache_type"}

    def test_filters_by_field(self, show):
        assert all(t.field == "cache_type" for t in api.vocabulary(show, "cache_type"))


class TestQtFree:
    def test_api_import_does_not_pull_in_qt(self):
        """DCC-side code imports this module; a Qt import here would break
        inside Houdini/Maya, which bundle PySide2 rather than PySide6."""
        import subprocess
        import sys
        from pathlib import Path

        root = Path(__file__).resolve().parent.parent
        result = subprocess.run(
            [
                sys.executable, "-c",
                "import sys; import fx_naming.api; "
                "assert not [m for m in sys.modules if m.startswith('PySide')], "
                "'fx_naming.api imported Qt'",
            ],
            cwd=str(root),
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0, result.stderr
