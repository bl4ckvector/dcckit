"""Shared test doubles: a fake project DB and a production tree on tmp_path."""
from __future__ import annotations

import os
import time
from pathlib import Path

from seqr.core import paths

HOUDINI_20_5 = "C:/Program Files/Side Effects Software/Houdini 20.5.522"

SHOT_ROWS = {
    ("A6", "EP001"): [
        {"name": "EP001_0010", "cut_in": 1001, "cut_out": 1010, "resolution": "2048x858"},
        {"name": "EP001_0020", "cut_in": 1001, "cut_out": 1004, "resolution": None},
        {"name": "EP001_0030", "cut_in": None, "cut_out": None, "resolution": None},
    ],
    ("A6", "EP002"): [
        {"name": "EP002_0010", "cut_in": 1001, "cut_out": 1002, "resolution": None},
    ],
}


class FakeSource:
    def __init__(self, env: dict | None = None) -> None:
        self.env = {"HOUDINI_PATH": HOUDINI_20_5, **(env or {})}

    def projects(self):
        return ["A6", "OSS"]

    def sequences(self, show):
        return sorted({seq for s, seq in SHOT_ROWS if s == show})

    def shots(self, show, sequence):
        return [dict(r) for r in SHOT_ROWS.get((show, sequence), [])]

    def show_resolution(self, show):
        return None

    def get_env(self, key):
        return self.env.get(key)

    def synced_at(self):
        return "2026-10-01T09:00:00"


def touch(path: Path, mtime: float | None = None) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("x")
    if mtime is not None:
        os.utime(path, (mtime, mtime))
    return path


def make_master(root: Path, show: str, sequence: str, shot: str) -> Path:
    """A current lighting master with its contract."""
    shot_path = paths.shot_root(show, sequence, shot, root)
    now = time.time()
    touch(paths.stage_layout_path(shot_path), now - 100)
    touch(paths.lighting_master_path(shot_path), now)
    touch(paths.lighting_contract_path(shot_path), now)
    return shot_path


def make_hip(root: Path, show: str, sequence: str, version: int) -> Path:
    return touch(paths.seq_hip_dir(show, sequence, root) / f"{sequence}_lighting_v{version:03d}.hip")
