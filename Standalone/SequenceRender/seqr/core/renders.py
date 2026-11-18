"""renders.py — what SEQR has already rendered for a shot, read from disk.

Feeds the grid's "Last render" column. Reads the newest ``v###`` under
``{shot}/lighting/publish/seqr/`` and counts EXRs per pass against the frame
range. Never raises for a missing folder: no renders is a normal state.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from . import paths


@dataclass(frozen=True)
class RenderSummary:
    version: int | None
    expected_frames: int
    frames_by_pass: dict = field(default_factory=dict)   # pass -> EXR count on disk

    @property
    def label(self) -> str:
        if self.version is None:
            return "none"
        return f"{paths.format_version(self.version)}  {self.progress_text}"

    @property
    def progress_text(self) -> str:
        if not self.frames_by_pass:
            return "(no passes)"
        done = min(self.frames_by_pass.values())
        return f"{done}/{self.expected_frames}" if self.expected_frames else f"{done} fr"

    @property
    def complete(self) -> bool:
        return (
            self.version is not None
            and self.expected_frames > 0
            and bool(self.frames_by_pass)
            and all(n >= self.expected_frames for n in self.frames_by_pass.values())
        )


def _count_exrs(folder: Path) -> int:
    try:
        return sum(1 for f in folder.iterdir() if f.suffix.lower() == ".exr")
    except OSError:
        return 0


def render_summary(shot_path: Path | str, passes: list[str], frame_range: list[int] | None) -> RenderSummary:
    expected = (frame_range[1] - frame_range[0] + 1) if frame_range else 0
    versions = paths.existing_versions(paths.shot_render_root(shot_path))
    if not versions:
        return RenderSummary(None, expected)
    latest = versions[-1]
    folder = paths.render_version_dir(shot_path, latest)
    counts = {p: _count_exrs(folder / p) for p in passes}
    return RenderSummary(latest, expected, counts)
