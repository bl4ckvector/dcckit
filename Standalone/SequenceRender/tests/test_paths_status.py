import os
import time
from pathlib import Path

import pytest

from seqr.core import paths
from seqr.core.status import MasterStatus, master_status


@pytest.fixture
def shot(tmp_path):
    return paths.shot_root("A6", "EP001", "EP001_0010", tmp_path)


def _touch(path: Path, mtime: float | None = None) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("x")
    if mtime is not None:
        os.utime(path, (mtime, mtime))
    return path


def test_shot_root_follows_production_layout(tmp_path):
    got = paths.shot_root("A6", "EP001", "EP001_0010", tmp_path)
    assert got == tmp_path / "projects/A6/Production/Shots/EP001/EP001_0010"


def test_seq_folder_sits_beside_the_shots(tmp_path):
    manifest = paths.manifest_path("A6", "EP001", tmp_path)
    assert manifest == tmp_path / "projects/A6/Production/Shots/EP001/_seq/lighting/publish/seqr/seqr_manifest.json"
    assert not paths.is_shot_folder(paths.SEQ_DIR_NAME)
    assert paths.is_shot_folder("EP001_0010")


@pytest.mark.parametrize("bad", ["", "  ", "a/b", "a\\b", "..", "."])
def test_folder_names_are_validated(tmp_path, bad):
    with pytest.raises(ValueError):
        paths.shot_root("A6", "EP001", bad, tmp_path)


def test_master_paths_mirror_usdmanager(shot):
    assert paths.lighting_master_path(shot).name == "EP001_0010_lighting.usda"
    assert paths.lighting_contract_path(shot).name == "EP001_0010_lighting_contract.json"
    assert paths.stage_layout_path(shot) == shot / "publish/master/stage/EP001_0010_stage_layout.usda"


def test_render_paths_use_padded_versions(shot):
    assert paths.render_usd_path(shot, 3).name == "EP001_0010_render_v003.usd"
    pattern = paths.pass_output_pattern(shot, 12, "beauty")
    assert pattern == shot / "lighting/publish/seqr/v012/beauty/EP001_0010_beauty_v012.$F4.exr"


def test_versions_sort_numerically(tmp_path):
    for name in ("v009", "v010", "v002", "notes", "v1"):
        (tmp_path / name).mkdir()
    (tmp_path / "v011").write_text("a file, not a version")
    assert paths.existing_versions(tmp_path) == [2, 9, 10]
    assert paths.next_version(tmp_path) == 11
    assert paths.next_version(tmp_path / "missing") == 1


def test_format_version_rejects_zero():
    with pytest.raises(ValueError):
        paths.format_version(0)


def test_root_override_wins(monkeypatch, tmp_path):
    monkeypatch.setenv("SEQR_ROOT", str(tmp_path))
    assert paths.production_root() == tmp_path


# ---- status ---------------------------------------------------------------

def test_status_missing_without_master(shot):
    assert master_status(shot) is MasterStatus.MISSING
    assert not MasterStatus.MISSING.renderable


def test_status_unknown_without_contract(shot):
    _touch(paths.lighting_master_path(shot))
    assert master_status(shot) is MasterStatus.UNKNOWN
    assert MasterStatus.UNKNOWN.renderable


def test_status_behind_when_layout_is_newer(shot):
    now = time.time()
    _touch(paths.lighting_master_path(shot), now - 100)
    _touch(paths.lighting_contract_path(shot), now - 100)
    _touch(paths.stage_layout_path(shot), now)
    assert master_status(shot) is MasterStatus.BEHIND


def test_status_current(shot):
    now = time.time()
    _touch(paths.stage_layout_path(shot), now - 100)
    _touch(paths.lighting_master_path(shot), now)
    _touch(paths.lighting_contract_path(shot), now)
    assert master_status(shot) is MasterStatus.CURRENT
