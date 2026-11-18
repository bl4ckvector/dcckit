from pathlib import Path
import json

import pytest

from fakes import FakeSource, make_hip, make_master, touch
from seqr.core import jobgraph, paths
from seqr.core.renders import render_summary
from seqr.core.session import MetalSource, SequenceSession


@pytest.fixture
def session(tmp_path):
    make_master(tmp_path, "A6", "EP001", "EP001_0010")
    make_master(tmp_path, "A6", "EP001", "EP001_0020")
    return SequenceSession(FakeSource(), root=tmp_path)


def test_load_builds_view_in_cut_order(session, tmp_path):
    view = session.load("A6", "EP001", ["beauty"])
    assert view.shot_names() == ["EP001_0010", "EP001_0020", "EP001_0030"]
    assert not view.manifest_on_disk and view.hip is None
    assert view.manifest_path == paths.manifest_path("A6", "EP001", tmp_path)
    assert [n for n, s in view.manifest["shots"].items() if s["enabled"]] == ["EP001_0010", "EP001_0020"]


def test_toggle_is_immutable_and_survives_write_and_reload(session):
    view = session.load("A6", "EP001", ["beauty"])
    toggled = session.set_enabled(view, "EP001_0010", False)
    assert view.manifest["shots"]["EP001_0010"]["enabled"] is True
    assert toggled.manifest["shots"]["EP001_0010"]["enabled"] is False
    written = session.write(toggled)
    assert written.manifest_on_disk
    again = session.load("A6", "EP001", ["beauty"])
    assert again.manifest["shots"]["EP001_0010"]["enabled"] is False


def test_cannot_enable_a_shot_with_problems(session):
    view = session.load("A6", "EP001", ["beauty"])
    with pytest.raises(ValueError, match="no frame range"):
        session.set_enabled(view, "EP001_0030", True)


def test_latest_hip_is_picked_numerically(session, tmp_path):
    for v in (2, 10, 9):
        make_hip(tmp_path, "A6", "EP001", v)
    touch(paths.seq_hip_dir("A6", "EP001", tmp_path) / "EP001_lighting_v011.hip.bak")
    touch(paths.seq_hip_dir("A6", "EP001", tmp_path) / "EP002_lighting_v099.hip")
    assert session.load("A6", "EP001", ["beauty"]).hip.name == "EP001_lighting_v010.hip"


def test_plan_needs_a_hip_and_a_selection(session, tmp_path):
    view = session.load("A6", "EP001", ["beauty"])
    with pytest.raises(ValueError, match="No sequence hip"):
        session.plan(view, ["EP001_0010"])
    make_hip(tmp_path, "A6", "EP001", 1)
    view = session.load("A6", "EP001", ["beauty"])
    with pytest.raises(ValueError, match="at least one"):
        session.plan(view, [])


def test_plan_versions_each_shot_on_its_own(session, tmp_path):
    make_hip(tmp_path, "A6", "EP001", 1)
    shot_path = paths.shot_root("A6", "EP001", "EP001_0010", tmp_path)
    (paths.shot_render_root(shot_path) / "v003").mkdir(parents=True)
    view = session.load("A6", "EP001", ["beauty", "util"])
    planned = session.plan(view, ["EP001_0010", "EP001_0020"])
    assert [(p.shot, p.version, len(p.jobs)) for p in planned] == [
        ("EP001_0010", 4, 3), ("EP001_0020", 1, 3)]
    batches = {p.jobs[0].job_info["BatchName"] for p in planned}
    assert len(batches) == 1


def test_plan_refuses_wrong_houdini(tmp_path):
    make_master(tmp_path, "A6", "EP001", "EP001_0010")
    make_hip(tmp_path, "A6", "EP001", 1)
    session = SequenceSession(FakeSource({"HOUDINI_PATH": "C:/SideFX/Houdini 21.0.559"}), root=tmp_path)
    view = session.load("A6", "EP001", ["beauty"])
    with pytest.raises(jobgraph.JobGraphError, match="20.5"):
        session.plan(view, ["EP001_0010"])


# ---- renders ------------------------------------------------------------------

def test_render_summary_counts_latest_version(tmp_path):
    shot = tmp_path / "EP001_0010"
    assert render_summary(shot, ["beauty"], [1001, 1004]).label == "none"
    for f in (1001, 1002):
        touch(paths.render_version_dir(shot, 1) / "beauty" / f"b.{f}.exr")
    for f in range(1001, 1005):
        touch(paths.render_version_dir(shot, 2) / "beauty" / f"b.{f}.exr")
    touch(paths.render_version_dir(shot, 2) / "beauty" / "notes.txt")
    summary = render_summary(shot, ["beauty", "util"], [1001, 1004])
    assert summary.version == 2
    assert summary.frames_by_pass == {"beauty": 4, "util": 0}
    assert summary.label == "v002  0/4" and not summary.complete
    assert render_summary(shot, ["beauty"], [1001, 1004]).complete


def test_render_summary_without_frame_range(tmp_path):
    shot = tmp_path / "S"
    touch(paths.render_version_dir(shot, 1) / "beauty" / "b.1.exr")
    summary = render_summary(shot, ["beauty"], None)
    assert summary.label == "v001  1 fr" and not summary.complete


# ---- MetalSource against the 0.2.0 surface -----------------------------------------

class OldApi:
    """metal_api 0.2.0: no show_resolution."""
    def get_projects(self): return [{"name": "A6"}]
    def get_sequences(self, show): return [{"name": "PVZ"}]
    def get_shots(self, show, seq): return [{"name": "SPG_4541"}]
    def get_env(self, key): raise KeyError(key)
    def synced_at(self): return None


def test_metal_source_tolerates_old_sdk():
    source = MetalSource(OldApi())
    assert source.projects() == ["A6"] and source.sequences("A6") == ["PVZ"]
    assert source.show_resolution("A6") is None
    assert source.get_env("HOUDINI_PATH") is None


def test_submit_snapshots_the_manifest_and_points_jobs_at_it(session, tmp_path):
    make_hip(tmp_path, "A6", "EP001", 1)
    view = session.load("A6", "EP001", ["beauty"])
    calls = []

    def runner(argv):
        calls.append(Path(argv[2]).read_text())
        return 0, f"JobID=id{len(calls)}\n", ""

    first = session.submit(view, ["EP001_0010"], runner=runner)
    second = session.submit(view, ["EP001_0020"], runner=runner)
    assert first[0].manifest_snapshot.name == "seqr_manifest_v001.json"
    assert second[0].manifest_snapshot.name == "seqr_manifest_v002.json"
    assert json.loads(first[0].manifest_snapshot.read_text()) == view.manifest
    assert [s.job_id for s in first[0].jobs] == ["id1", "id2"]
    assert "seqr_manifest_v001.json" in calls[0]  # the export job reads the snapshot


def test_submit_validates_every_shot_before_writing(session, tmp_path):
    make_hip(tmp_path, "A6", "EP001", 1)
    view = session.load("A6", "EP001", ["beauty"])
    with pytest.raises(jobgraph.JobGraphError, match="EP001_0030"):
        session.submit(view, ["EP001_0010", "EP001_0030"], runner=lambda argv: (0, "JobID=x", ""))
    assert not paths.manifest_archive_dir("A6", "EP001", tmp_path).exists()
