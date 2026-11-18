"""
Public pipeline API for frame range data.

No UI imports — safe to call from Houdini, Nuke, Maya, and render scripts.

Usage:
    from framerange_manager.api import get_frame_range

    fr = get_frame_range("/path/to/shot")
    hou.setFps(fr.fps)
    hou.playbar.setFrameRange(fr.start_frame, fr.end_frame)
    hou.playbar.setPlaybackRange(fr.cut_in, fr.cut_out)
"""
from __future__ import annotations

from pathlib import Path

from framerange_manager.core.schema import ShotFrameRange
from framerange_manager.core.usd_reader import read_from_master, meta_path_for_shot


def get_frame_range(shot_path: str | Path) -> ShotFrameRange:
    """Return the ShotFrameRange for the shot at *shot_path*.

    Reads from shot_meta.usda when present; falls back to shot_data.json metadata
    for shots not yet migrated to this tool.

    Raises RuntimeError if no timing data is found for the shot.
    """
    result = read_from_master(Path(shot_path))
    if result is None:
        raise RuntimeError(
            f"No frame range data found for shot at '{shot_path}'. "
            "Ensure a layout has been published or run the Frame Range Manager tool."
        )
    return result


def get_start_frame(shot_path: str | Path) -> int:
    return get_frame_range(shot_path).start_frame


def get_end_frame(shot_path: str | Path) -> int:
    return get_frame_range(shot_path).end_frame


def get_cut_in(shot_path: str | Path) -> int:
    return get_frame_range(shot_path).cut_in


def get_cut_out(shot_path: str | Path) -> int:
    return get_frame_range(shot_path).cut_out


def get_fps(shot_path: str | Path) -> float:
    return get_frame_range(shot_path).fps


def materialize_shot_meta(
    shot_path: str | Path,
    *,
    sg_id: int | None,
    project: str,
    sequence: str,
    shot: str,
    env: dict,
    overwrite: bool = False,
) -> Path | None:
    """Write shot_meta.usda from ShotGrid when it is missing (gap-fill).

    Intended as the automatic materialization hook: METAL calls this at
    shot-init / job-in time so a shot's frame range lands on disk without a
    human opening the Frame Range Manager and clicking Save per shot.

    Behaviour:
      * If shot_meta.usda already exists and *overwrite* is False, returns None
        immediately — an existing file is never touched (a saved shot is the
        source of truth).
      * If *sg_id* is None, or ShotGrid is disabled/unreachable/erroring, or the
        shot has no usable range data, returns None (skips silently).
      * On success, writes the file and returns its Path.
      * A ValueError from write validation (malformed range data) *propagates* —
        that indicates a genuine data bug and is not swallowed here.

    No UI imports — safe to call from METAL core or a DCC. The ShotGrid fetch
    (a single find_one by *sg_id*) pulls the full field set so handles are
    computed with the same convention as the interactive tool.
    """
    meta_path = meta_path_for_shot(Path(shot_path))
    if meta_path.exists() and not overwrite:
        return None
    if sg_id is None:
        return None

    from framerange_manager.core.usd_writer import write_shot_meta
    from framerange_manager.project.source import ShotGridSource

    # ShotGrid access (connect + fetch) is best-effort: any failure — disabled,
    # unreachable, bad credentials, transient error — means "nothing to stamp",
    # so return None rather than raising.
    try:
        source = ShotGridSource(env)
        fr = source.pull_frame_range(sg_id, project=project, sequence=sequence, shot=shot)
    except Exception:
        return None
    if fr is None:
        return None

    write_shot_meta(fr, meta_path)
    return meta_path
