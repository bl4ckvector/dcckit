"""Unit tests for the ShotGrid -> project_config.yaml sync path.

Regression cover for the bug where shots added to an existing project in
ShotGrid never appeared after pressing Sync: ShotGridSource.list_sequences()
treated its name->id cache as an "already seen" filter, so every call after the
first returned an empty list, and the caller silently substituted a filesystem
scan (which cannot know about a shot that has no folder on disk yet).

ShotGrid is faked at the wrapper-module boundary; no network, no shotgun_api3.
"""
from __future__ import annotations

import sys
import types

import pytest

import framerange_manager.project.source as source_mod
from framerange_manager.project.project_config import (
    ProjectConfig, SequenceEntry, ShotEntry,
    config_path_for_project, load_config, save_config, sync_from_shotgrid,
)
from framerange_manager.project.source import (
    FileSource, ShotGridSource, natural_key, sort_stubs,
)

_ENV = {"SHOTGUN": True, "ROOT_PATH": "Q:/METAL"}


# ── ShotGrid fake ─────────────────────────────────────────────

class FakeSG:
    """Stands in for both the utils.shotgun wrapper module and the raw client."""

    def __init__(self, projects: dict, sequences: dict, shots: dict):
        # projects:  {name: id}
        # sequences: {project_id: {seq_name: seq_id}}
        # shots:     {seq_id: [shot dict, ...]}
        self._projects = projects
        self._sequences = sequences
        self._shots = shots
        self.sequence_calls = 0

    # wrapper-module API
    def get_projects_from_shotgrid(self):
        return [{"name": n, "id": i} for n, i in self._projects.items()]

    def get_sequences_from_shotgrid(self, project_id):
        self.sequence_calls += 1
        return [
            {"name": n, "id": i}
            for n, i in self._sequences.get(project_id, {}).items()
        ]

    # raw client API
    def _get_sg(self):
        return self

    def find(self, entity, filters, fields):
        assert entity == "Shot"
        seq_id = next(
            f[2]["id"] for f in filters if f[0] == "sg_sequence"
        )
        return list(self._shots.get(seq_id, []))


def _shot(code: str, sg_id: int) -> dict:
    return {
        "id": sg_id, "code": code,
        "sg_cut_in": 1001, "sg_cut_out": 1048,
        "sg_head_in": None, "sg_tail_out": None,
        "sg_frame_rate": 24.0, "sg_status_list": "ip",
        "sg_cut_frame_range": "1001-1048", "sg_full_frame_range": "993-1056",
    }


def _install(monkeypatch, fake: FakeSG) -> FakeSG:
    """Route both ShotGridSource._connect() and the direct `from utils import
    shotgun` in list_shots() at *fake*."""
    monkeypatch.setattr(ShotGridSource, "_connect", staticmethod(lambda env: fake))
    utils_pkg = types.ModuleType("utils")
    utils_pkg.shotgun = fake            # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "utils", utils_pkg)
    monkeypatch.setitem(sys.modules, "utils.shotgun", fake)
    return fake


@pytest.fixture
def fake_sg(monkeypatch) -> FakeSG:
    return _install(monkeypatch, FakeSG(
        projects  = {"OSS": 1},
        sequences = {1: {"EP001": 11, "EP002": 12}},
        shots     = {
            11: [_shot("EP001_0010", 101), _shot("EP001_0020", 102)],
            12: [_shot("EP002_0010", 103)],
        },
    ))


# ── ShotGridSource listing ────────────────────────────────────

def test_list_sequences_returns_same_names_on_every_call(fake_sg):
    """The regression: the second call used to come back empty."""
    src = ShotGridSource(_ENV)
    src.list_projects()

    first  = src.list_sequences("OSS")
    second = src.list_sequences("OSS")

    assert first == ["EP001", "EP002"]
    assert second == first
    assert src.last_error is None
    assert fake_sg.sequence_calls == 2   # re-queried, not served from cache


def test_list_sequences_resolves_project_without_priming(fake_sg):
    # No list_projects() call first — a fresh source inside sync_from_shotgrid
    # is exactly this case.
    assert ShotGridSource(_ENV).list_sequences("OSS") == ["EP001", "EP002"]


def test_list_shots_resolves_ids_without_priming(fake_sg):
    stubs = ShotGridSource(_ENV).list_shots("OSS", "EP001")

    assert [s.shot_id for s in stubs] == ["EP001_0010", "EP001_0020"]
    assert [s.sg_id for s in stubs] == [101, 102]


def test_list_sequences_reports_unknown_project(fake_sg):
    src = ShotGridSource(_ENV)
    assert src.list_sequences("NOPE") == []
    assert "not resolved" in (src.last_error or "")


# ── sync_from_shotgrid ────────────────────────────────────────

def _seed_config(config_root, shots=(("EP001", "EP001_0010", 101),)) -> None:
    cfg = ProjectConfig(project="OSS", root="Q:/METAL/projects/OSS")
    for seq_id, shot_id, sg_id in shots:
        seq = cfg.get_sequence(seq_id)
        if seq is None:
            seq = SequenceEntry(id=seq_id)
            cfg.sequences.append(seq)
        seq.shots.append(ShotEntry(id=shot_id, name=shot_id, sg_id=sg_id))
    save_config(cfg, config_root)


def test_sync_adds_new_shots_to_existing_project(fake_sg, tmp_path):
    """The reported symptom: production adds shots to a project that already
    has a project_config.yaml, and a sync must pick them up."""
    _seed_config(tmp_path)

    result = sync_from_shotgrid("OSS", _ENV, tmp_path)

    assert sorted(result.new_shots) == ["EP001/EP001_0020", "EP002/EP002_0010"]
    assert result.new_sequences == ["EP002"]

    written = load_config("OSS", tmp_path)
    assert sorted(s.id for s in written.sequences) == ["EP001", "EP002"]
    assert sorted(s.id for s in written.get_sequence("EP001").shots) == [
        "EP001_0010", "EP001_0020",
    ]
    assert written.get_shot("EP001", "EP001_0020").sg_id == 102
    assert written.last_synced_from_shotgrid is not None


def test_sync_is_idempotent(fake_sg, tmp_path):
    sync_from_shotgrid("OSS", _ENV, tmp_path)
    again = sync_from_shotgrid("OSS", _ENV, tmp_path)

    assert again.new_shots == []
    assert again.new_sequences == []
    assert len(again.config.get_sequence("EP001").shots) == 2


def test_sync_backfills_missing_sg_id_without_overwriting(fake_sg, tmp_path):
    _seed_config(tmp_path, shots=(("EP001", "EP001_0010", None),))

    sync_from_shotgrid("OSS", _ENV, tmp_path)

    written = load_config("OSS", tmp_path)
    assert written.get_shot("EP001", "EP001_0010").sg_id == 101


def test_sync_preserves_shots_absent_from_shotgrid(fake_sg, tmp_path):
    _seed_config(tmp_path, shots=(("EP001", "EP001_9999", 999),))

    sync_from_shotgrid("OSS", _ENV, tmp_path)

    assert load_config("OSS", tmp_path).get_shot("EP001", "EP001_9999") is not None


def test_sync_raises_and_writes_nothing_when_shotgrid_returns_nothing(monkeypatch, tmp_path):
    _install(monkeypatch, FakeSG(projects={"OSS": 1}, sequences={}, shots={}))
    _seed_config(tmp_path)
    before = config_path_for_project("OSS", tmp_path).read_bytes()

    with pytest.raises(RuntimeError, match="Sync aborted"):
        sync_from_shotgrid("OSS", _ENV, tmp_path)

    # No partial write, and no last_synced stamp claiming a successful sync.
    assert config_path_for_project("OSS", tmp_path).read_bytes() == before
    assert load_config("OSS", tmp_path).last_synced_from_shotgrid is None


def test_sync_reports_failed_sequence_query(monkeypatch, tmp_path):
    fake = _install(monkeypatch, FakeSG(
        projects  = {"OSS": 1},
        sequences = {1: {"EP001": 11, "EP002": 12}},
        shots     = {11: [_shot("EP001_0010", 101)]},
    ))

    def _boom(entity, filters, fields):
        seq_id = next(f[2]["id"] for f in filters if f[0] == "sg_sequence")
        if seq_id == 12:
            raise RuntimeError("SG timeout")
        return list(fake._shots.get(seq_id, []))

    monkeypatch.setattr(fake, "find", _boom)

    result = sync_from_shotgrid("OSS", _ENV, tmp_path)

    assert result.new_shots == ["EP001/EP001_0010"]
    assert any("SG timeout" in e for e in result.errors)
    assert load_config("OSS", tmp_path).get_sequence("EP002") is None


# ── Shot ordering ─────────────────────────────────────────────

def test_natural_key_orders_shot_numbers_numerically():
    codes = ["SPG_10000", "SPG_4430", "SPG_900", "SPG_4200", "SPG_4190"]
    assert sorted(codes, key=natural_key) == [
        "SPG_900", "SPG_4190", "SPG_4200", "SPG_4430", "SPG_10000",
    ]
    # Lexical sorting would have put SPG_10000 second and SPG_900 last.
    assert sorted(codes) != sorted(codes, key=natural_key)


def test_list_shots_sorted_despite_shotgrid_creation_order(monkeypatch):
    """ShotGrid returns creation order, so shots added mid-show come back last.
    Unsorted, they render at the bottom of the tree instead of at their number,
    which is indistinguishable from 'the new shot did not sync'."""
    _install(monkeypatch, FakeSG(
        projects  = {"OSS": 1},
        sequences = {1: {"SPG": 11}},
        # SPG_4200/SPG_4430 created after SPG_8220 — exactly the reported case.
        shots     = {11: [
            _shot("SPG_4190", 101), _shot("SPG_8220", 102),
            _shot("SPG_4200", 103), _shot("SPG_4430", 104),
        ]},
    ))

    codes = [s.shot_id for s in ShotGridSource(_ENV).list_shots("OSS", "SPG")]

    assert codes == ["SPG_4190", "SPG_4200", "SPG_4430", "SPG_8220"]


def test_sync_writes_shots_in_shot_number_order(monkeypatch, tmp_path):
    _install(monkeypatch, FakeSG(
        projects  = {"OSS": 1},
        sequences = {1: {"SPG": 11}},
        shots     = {11: [_shot("SPG_8220", 102), _shot("SPG_4200", 103)]},
    ))
    _seed_config(tmp_path, shots=(("SPG", "SPG_9990", 99),))

    sync_from_shotgrid("OSS", _ENV, tmp_path)

    written = load_config("OSS", tmp_path)
    assert [s.id for s in written.get_sequence("SPG").shots] == [
        "SPG_4200", "SPG_8220", "SPG_9990",
    ]


def test_filesource_sorts_shots_read_from_yaml(tmp_path):
    _seed_config(tmp_path, shots=(
        ("SPG", "SPG_8220", 1), ("SPG", "SPG_4200", 2), ("SPG", "SPG_4430", 3),
    ))

    codes = [s.shot_id for s in FileSource(tmp_path).list_shots("OSS", "SPG")]

    assert codes == ["SPG_4200", "SPG_4430", "SPG_8220"]


def test_sort_stubs_returns_new_list(fake_sg):
    stubs = ShotGridSource(_ENV).list_shots("OSS", "EP001")
    assert sort_stubs(stubs) is not stubs


# ── FileSource cache ──────────────────────────────────────────

def test_filesource_invalidate_picks_up_synced_shots(fake_sg, tmp_path):
    _seed_config(tmp_path)
    src = FileSource(tmp_path)
    assert [s.shot_id for s in src.list_shots("OSS", "EP001")] == ["EP001_0010"]

    sync_from_shotgrid("OSS", _ENV, tmp_path)

    assert [s.shot_id for s in src.list_shots("OSS", "EP001")] == ["EP001_0010"]
    src.invalidate("OSS")
    assert [s.shot_id for s in src.list_shots("OSS", "EP001")] == [
        "EP001_0010", "EP001_0020",
    ]
