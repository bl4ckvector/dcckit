"""
Read ShotFrameRange data from disk.

Priority:
  1. shot_meta.usda  — written by this tool; parsed as plain text (no pxr dependency)
  2. shot_data.json  — existing pipeline format; fallback for unmigrated shots
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from framerange_manager.core.schema import ShotFrameRange

_META_FILENAME = "shot_meta.usda"


def _parse_usda(text: str) -> dict:
    """Extract key/value pairs from a shot_meta.usda without pxr."""
    result = {}
    # Layer-level numeric fields (startTimeCode, endTimeCode, framesPerSecond)
    for key in ("startTimeCode", "endTimeCode", "framesPerSecond"):
        m = re.search(rf'\b{key}\s*=\s*([\d.]+)', text)
        if m:
            result[key] = float(m.group(1))
    # customLayerData string fields:  string key = "value"
    for m in re.finditer(r'string\s+(\w+)\s*=\s*"([^"]*)"', text):
        result[m.group(1)] = m.group(2)
    # customLayerData int fields:  int key = value
    for m in re.finditer(r'int\s+(\w+)\s*=\s*(-?\d+)', text):
        result[m.group(1)] = int(m.group(2))
    return result


def read_shot_meta(path: Path) -> ShotFrameRange:
    """Read a shot_meta.usda and return a ShotFrameRange.

    Raises FileNotFoundError if the file does not exist.
    Raises ValueError if required fields are missing.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"shot_meta.usda not found: {path}")

    d = _parse_usda(path.read_text(encoding="utf-8"))

    start = d.get("startTimeCode")
    end   = d.get("endTimeCode")
    if start is None or end is None:
        raise ValueError(f"startTimeCode / endTimeCode missing in {path}")

    return ShotFrameRange(
        project          = d.get("project",  ""),
        sequence         = d.get("sequence", ""),
        shot             = d.get("shot",     path.parent.parent.parent.name),
        start_frame      = int(start),
        end_frame        = int(end),
        handle_in        = int(d.get("handleIn",  0)),
        handle_out       = int(d.get("handleOut", 0)),
        fps              = float(d.get("framesPerSecond", 24.0)),
        timecode         = d.get("timecode",  "00:00:00:00"),
        notes            = d.get("notes",     ""),
        updated_by       = d.get("updatedBy", ""),
        updated_at       = d.get("updatedAt", ""),
        cut_frame_range  = d.get("cutFrameRange",  ""),
        full_frame_range = d.get("fullFrameRange", ""),
    )


def read_from_master(shot_path: Path) -> ShotFrameRange | None:
    """Read frame range for a shot from the best available source.

    Tries shot_meta.usda first; falls back to shot_data.json metadata.
    Returns None if neither source has timing data.
    """
    shot_path = Path(shot_path)
    meta_path = shot_path / "data" / _META_FILENAME

    if meta_path.exists():
        try:
            return read_shot_meta(meta_path)
        except Exception as exc:
            print(f"[framerange] Warning: could not read {meta_path}: {exc}. Falling back to shot_data.json.")

    return _read_from_shot_data_json(shot_path)


def _read_from_shot_data_json(shot_path: Path) -> ShotFrameRange | None:
    """Fallback: extract timing from the existing shot_data.json metadata block."""
    json_path = shot_path / "publish" / "master" / "shot_data.json"
    if not json_path.exists():
        return None

    try:
        with open(json_path, "r") as fh:
            data = json.load(fh)
    except Exception:
        return None

    meta  = data.get("metadata", {})
    start = meta.get("startTimeCode")
    end   = meta.get("endTimeCode")
    fps   = meta.get("framesPerSecond")

    if start is None or end is None:
        return None

    return ShotFrameRange(
        project     = "",
        sequence    = "",
        shot        = data.get("shot_name", shot_path.name),
        start_frame = int(float(start)),
        end_frame   = int(float(end)),
        handle_in   = 0,
        handle_out  = 0,
        fps         = float(fps) if fps else 24.0,
    )


def meta_path_for_shot(shot_path: Path) -> Path:
    """Canonical path where shot_meta.usda should live for the given shot."""
    return Path(shot_path) / "data" / _META_FILENAME
