"""Path resolution tests — show Data folder and root fallback chain."""
from __future__ import annotations

from pathlib import Path

import pytest

from fx_naming.core import paths


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for key in ("FX_NAMING_ROOT", "FX_NAMING_DB", "ROOT_PATH"):
        monkeypatch.delenv(key, raising=False)
    # metal_api reads the real env.json when importable; stub it out so these
    # tests assert the fallback chain rather than this machine's METAL install.
    monkeypatch.setattr(paths, "import_metal_api", lambda: None)


class TestProductionRoot:
    def test_fx_naming_root_wins(self, monkeypatch):
        monkeypatch.setenv("FX_NAMING_ROOT", r"D:\local\METAL")
        assert paths.production_root() == Path("D:/local/METAL")

    def test_falls_back_to_root_path_env(self, monkeypatch):
        monkeypatch.setenv("ROOT_PATH", r"Q:\METAL")
        assert paths.production_root() == Path("Q:/METAL")

    def test_falls_back_to_canonical_share(self):
        assert paths.production_root() == paths.CANONICAL_ROOT

    def test_metal_api_root_is_preferred_over_root_path_env(self, monkeypatch):
        monkeypatch.setenv("ROOT_PATH", r"Q:\METAL")

        class FakeAPI:
            @staticmethod
            def root_path():
                return Path("R:/from_metal_api")

        monkeypatch.setattr(paths, "import_metal_api", lambda: FakeAPI)
        assert paths.production_root() == Path("R:/from_metal_api")

    def test_metal_api_failure_falls_through(self, monkeypatch):
        class BrokenAPI:
            @staticmethod
            def root_path():
                raise FileNotFoundError("no env.json")

        monkeypatch.setattr(paths, "import_metal_api", lambda: BrokenAPI)
        monkeypatch.setenv("ROOT_PATH", r"Q:\METAL")
        assert paths.production_root() == Path("Q:/METAL")


class TestShowDataDir:
    def test_is_the_show_data_folder(self, monkeypatch):
        monkeypatch.setenv("FX_NAMING_ROOT", r"Q:\METAL")
        assert paths.show_data_dir("A-Lib") == Path("Q:/METAL/projects/A-Lib/Data")

    def test_accepts_an_explicit_root(self):
        assert paths.show_data_dir("A-Lib", r"X:\alt") == Path("X:/alt/projects/A-Lib/Data")

    def test_strips_whitespace_from_the_show(self):
        assert paths.show_data_dir("  A-Lib  ", "X:/alt").name == "Data"
        assert paths.show_data_dir("  A-Lib  ", "X:/alt").parent.name == "A-Lib"

    @pytest.mark.parametrize("show", ["", "   ", None])
    def test_rejects_a_missing_show(self, show):
        with pytest.raises(ValueError, match="show name is required"):
            paths.show_data_dir(show)  # type: ignore[arg-type]


class TestDatabasePath:
    def test_is_fx_naming_db_inside_the_show_data_folder(self, monkeypatch):
        monkeypatch.setenv("FX_NAMING_ROOT", r"Q:\METAL")
        assert paths.database_path("A-Lib") == Path("Q:/METAL/projects/A-Lib/Data/fx_naming.db")

    def test_fx_naming_db_override_bypasses_show_resolution(self, monkeypatch):
        monkeypatch.setenv("FX_NAMING_DB", r"C:\tmp\local.db")
        assert paths.database_path("ignored") == Path("C:/tmp/local.db")

    def test_filename_is_stable(self):
        # Downstream tools hardcode this name; changing it breaks them.
        assert paths.DB_FILENAME == "fx_naming.db"
        assert paths.DATA_DIR_NAME == "Data"


class TestListShows:
    def test_prefers_metal_api_projects(self, monkeypatch):
        class FakeAPI:
            @staticmethod
            def get_projects():
                return [{"name": "Zeta"}, {"name": "alpha"}, {"name": ""}]

        monkeypatch.setattr(paths, "import_metal_api", lambda: FakeAPI)
        assert paths.list_shows() == ["alpha", "Zeta"]

    def test_falls_back_to_scanning_the_projects_folder(self, monkeypatch, tmp_path):
        (tmp_path / "projects" / "ShowB").mkdir(parents=True)
        (tmp_path / "projects" / "ShowA").mkdir(parents=True)
        (tmp_path / "projects" / ".hidden").mkdir(parents=True)
        monkeypatch.setenv("FX_NAMING_ROOT", str(tmp_path))
        assert paths.list_shows() == ["ShowA", "ShowB"]

    def test_returns_empty_when_nothing_is_reachable(self, monkeypatch, tmp_path):
        monkeypatch.setenv("FX_NAMING_ROOT", str(tmp_path / "missing"))
        assert paths.list_shows() == []

    def test_projectdb_failure_falls_back_to_the_filesystem(self, monkeypatch, tmp_path):
        class BrokenAPI:
            @staticmethod
            def get_projects():
                raise RuntimeError("schema mismatch")

        (tmp_path / "projects" / "ShowA").mkdir(parents=True)
        monkeypatch.setattr(paths, "import_metal_api", lambda: BrokenAPI)
        monkeypatch.setenv("FX_NAMING_ROOT", str(tmp_path))
        assert paths.list_shows() == ["ShowA"]


class TestCurrentShow:
    def test_none_without_metal_api(self):
        assert paths.current_show() is None

    def test_reads_the_job_context(self, monkeypatch):
        class Job:
            show = "A-Lib"

        class FakeAPI:
            @staticmethod
            def current_job():
                return Job()

        monkeypatch.setattr(paths, "import_metal_api", lambda: FakeAPI)
        assert paths.current_show() == "A-Lib"

    def test_none_when_the_job_context_fails(self, monkeypatch):
        class FakeAPI:
            @staticmethod
            def current_job():
                raise RuntimeError("no JOB_INFO")

        monkeypatch.setattr(paths, "import_metal_api", lambda: FakeAPI)
        assert paths.current_show() is None
