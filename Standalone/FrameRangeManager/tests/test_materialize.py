"""Unit tests for framerange_manager.api.materialize_shot_meta — the shot-init
auto-stamp hook. ShotGrid is faked; no network or DCC required."""
from __future__ import annotations

import framerange_manager.project.source as source_mod
from framerange_manager.api import materialize_shot_meta
from framerange_manager.core.schema import ShotFrameRange
from framerange_manager.core.usd_reader import meta_path_for_shot, read_shot_meta


def _fr(shot: str = "EP001_0010") -> ShotFrameRange:
    # OSS-style full-range convention: start/end include 8-frame handles.
    return ShotFrameRange(
        project="OSS", sequence="EP001", shot=shot,
        start_frame=993, end_frame=1056,
        handle_in=8, handle_out=8, fps=24.0,
        cut_frame_range="1001-1048", full_frame_range="993-1056",
    )


class _FakeSource:
    """Stand-in for ShotGridSource that never touches the network."""
    def __init__(self, env):
        self.env = env

    def pull_frame_range(self, sg_id, *, project, sequence, shot):
        return _fr(shot)


class _NoneSource(_FakeSource):
    def pull_frame_range(self, sg_id, *, project, sequence, shot):
        return None


class _RaisingSource:
    def __init__(self, env):
        raise RuntimeError("ShotGrid credentials unavailable")


_KW = dict(sg_id=123, project="OSS", sequence="EP001", shot="EP001_0010")


def test_writes_when_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(source_mod, "ShotGridSource", _FakeSource)
    shot_root = tmp_path / "EP001_0010"

    written = materialize_shot_meta(shot_root, env={"SHOTGUN": True}, **_KW)

    assert written == meta_path_for_shot(shot_root)
    assert written.exists()
    fr = read_shot_meta(written)
    assert (fr.start_frame, fr.end_frame) == (993, 1056)
    assert (fr.handle_in, fr.handle_out) == (8, 8)
    assert (fr.cut_in, fr.cut_out) == (1001, 1048)


def test_skips_when_exists(tmp_path, monkeypatch):
    monkeypatch.setattr(source_mod, "ShotGridSource", _FakeSource)
    shot_root = tmp_path / "EP001_0010"
    meta = meta_path_for_shot(shot_root)
    meta.parent.mkdir(parents=True)
    meta.write_text("PRE-EXISTING", encoding="utf-8")

    result = materialize_shot_meta(shot_root, env={"SHOTGUN": True}, **_KW)

    assert result is None
    assert meta.read_text(encoding="utf-8") == "PRE-EXISTING"


def test_overwrite_true_rewrites(tmp_path, monkeypatch):
    monkeypatch.setattr(source_mod, "ShotGridSource", _FakeSource)
    shot_root = tmp_path / "EP001_0010"
    meta = meta_path_for_shot(shot_root)
    meta.parent.mkdir(parents=True)
    meta.write_text("PRE-EXISTING", encoding="utf-8")

    result = materialize_shot_meta(
        shot_root, env={"SHOTGUN": True}, overwrite=True, **_KW
    )

    assert result == meta
    assert "startTimeCode" in meta.read_text(encoding="utf-8")


def test_none_sg_id_skips_without_touching_source(tmp_path, monkeypatch):
    # If sg_id is None the source must not even be constructed.
    monkeypatch.setattr(source_mod, "ShotGridSource", _RaisingSource)
    shot_root = tmp_path / "EP001_0010"

    result = materialize_shot_meta(
        shot_root, env={"SHOTGUN": True},
        sg_id=None, project="OSS", sequence="EP001", shot="EP001_0010",
    )

    assert result is None
    assert not meta_path_for_shot(shot_root).exists()


def test_no_remote_data_skips(tmp_path, monkeypatch):
    monkeypatch.setattr(source_mod, "ShotGridSource", _NoneSource)
    shot_root = tmp_path / "EP001_0010"

    result = materialize_shot_meta(shot_root, env={"SHOTGUN": False}, **_KW)

    assert result is None
    assert not meta_path_for_shot(shot_root).exists()


def test_source_construction_failure_skips(tmp_path, monkeypatch):
    monkeypatch.setattr(source_mod, "ShotGridSource", _RaisingSource)
    shot_root = tmp_path / "EP001_0010"

    result = materialize_shot_meta(shot_root, env={"SHOTGUN": True}, **_KW)

    assert result is None
    assert not meta_path_for_shot(shot_root).exists()
