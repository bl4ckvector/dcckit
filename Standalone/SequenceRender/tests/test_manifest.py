import json
from datetime import datetime

import pytest

from seqr.core import manifest as mf
from seqr.core.status import MasterStatus

ROWS = [
    {"name": "EP001_0020", "cut_in": 1001, "cut_out": 1040, "resolution": "2048x858"},
    {"name": "EP001_0010", "cut_in": 1001, "cut_out": 1096, "resolution": None},
    {"name": "EP001_0030", "cut_in": None, "cut_out": None, "resolution": "2048x858"},
    {"name": "_seq", "cut_in": 1, "cut_out": 2},
]
NOW = datetime(2026, 10, 1, 12, 0, 0)


def _build(tmp_path, status=MasterStatus.CURRENT, **kw):
    kw.setdefault("default_resolution", (1920, 1080))
    return mf.build_manifest("A6", "EP001", ROWS, root=tmp_path,
                             status_fn=lambda _p: status, now=NOW, **kw)


def test_shots_are_in_cut_order_and_seq_folder_is_skipped(tmp_path):
    data = _build(tmp_path)
    assert list(data["shots"]) == ["EP001_0010", "EP001_0020", "EP001_0030"]
    assert [s["cut_order"] for s in data["shots"].values()] == [0, 1, 2]
    assert data["built_at"] == "2026-10-01T12:00:00"
    assert data["renderer"] == "karma" and data["passes"] == ["beauty"]


def test_resolution_falls_back_to_show_default(tmp_path):
    shots = _build(tmp_path)["shots"]
    assert shots["EP001_0020"]["resolution"] == [2048, 858]
    assert shots["EP001_0010"]["resolution"] == [1920, 1080]


def test_missing_resolution_warns_but_still_renders(tmp_path):
    shot = _build(tmp_path, default_resolution=None)["shots"]["EP001_0010"]
    assert shot["resolution"] is None and shot["enabled"] is True
    assert shot["problems"] == [] and shot["warnings"]


def test_shot_without_frame_range_is_disabled_with_reason(tmp_path):
    shot = _build(tmp_path)["shots"]["EP001_0030"]
    assert shot["enabled"] is False
    assert shot["frame_range"] is None
    assert "no frame range (cut_in/cut_out)" in shot["problems"]


def test_missing_master_disables_every_shot(tmp_path):
    data = _build(tmp_path, status=MasterStatus.MISSING)
    assert mf.enabled_shots(data) == []
    assert all("no lighting master" in s["problems"] for s in data["shots"].values())


def test_behind_master_still_renders(tmp_path):
    data = _build(tmp_path, status=MasterStatus.BEHIND)
    assert mf.enabled_shots(data) == ["EP001_0010", "EP001_0020"]
    assert data["shots"]["EP001_0010"]["master_status"] == "behind"


def test_artist_toggle_survives_a_rebuild(tmp_path):
    first = _build(tmp_path)
    first["shots"]["EP001_0010"]["enabled"] = False
    again = _build(tmp_path, previous=first)
    assert mf.enabled_shots(again) == ["EP001_0020"]


def test_paths_are_forward_slash(tmp_path):
    shot = _build(tmp_path)["shots"]["EP001_0010"]
    assert "\\" not in shot["lighting_master"]
    assert shot["lighting_master"].endswith("EP001_0010/publish/master/lighting/EP001_0010_lighting.usda")


@pytest.mark.parametrize("passes", [[], ["beauty", "beauty"], ["a/b"]])
def test_bad_pass_lists_are_rejected(tmp_path, passes):
    with pytest.raises(ValueError):
        _build(tmp_path, passes=passes)


@pytest.mark.parametrize("value,expected", [
    ("2048x858", (2048, 858)), ("2048 858", (2048, 858)), ([4096, 2304], (4096, 2304)),
    ("0x10", None), ("wide", None), (None, None), ([1], None),
])
def test_parse_resolution(value, expected):
    assert mf.parse_resolution(value) == expected


def test_write_then_load_round_trips(tmp_path):
    data = _build(tmp_path)
    target = tmp_path / "out" / "seqr_manifest.json"
    mf.write_manifest(data, target)
    assert mf.load_manifest(target) == data
    assert [p.name for p in target.parent.iterdir()] == ["seqr_manifest.json"]


def test_failed_write_leaves_the_old_manifest(tmp_path):
    target = tmp_path / "seqr_manifest.json"
    mf.write_manifest({"schema": 1, "shots": {}}, target)
    with pytest.raises(TypeError):
        mf.write_manifest({"schema": 1, "bad": object()}, target)
    assert json.loads(target.read_text()) == {"schema": 1, "shots": {}}
    assert [p.name for p in tmp_path.iterdir()] == ["seqr_manifest.json"]


def test_load_rejects_missing_corrupt_and_foreign_schema(tmp_path):
    with pytest.raises(mf.ManifestError, match="No SEQR manifest"):
        mf.load_manifest(tmp_path / "nope.json")
    bad = tmp_path / "bad.json"
    bad.write_text("{not json")
    with pytest.raises(mf.ManifestError, match="Unreadable"):
        mf.load_manifest(bad)
    bad.write_text('{"schema": 99}')
    with pytest.raises(mf.ManifestError, match="schema 99"):
        mf.load_manifest(bad)
