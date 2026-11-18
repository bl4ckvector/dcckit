"""
Write and update shot_meta.usda files.

Writes valid USDA text directly — no pxr dependency.
Output is identical in structure to what pxr.Sdf would produce and is
fully readable by usdcat, usdview, and all pipeline tools.

All writes are atomic: write to a .tmp file, validate, then os.replace().
"""
from __future__ import annotations

import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from framerange_manager.core.schema import ShotFrameRange

_TOOL_VERSION = "2.0.0"


def _esc(v: str) -> str:
    """Escape backslashes and double-quotes for USDA string values."""
    return str(v).replace("\\", "\\\\").replace('"', '\\"')


def _render_usda(data: "ShotFrameRange") -> str:
    """Render a ShotFrameRange as a valid USDA layer string."""
    lines = [
        "#usda 1.0",
        "(",
        '    doc = """Shot frame range metadata. Managed by framerange-manager. Do not edit by hand."""',
        f"    startTimeCode = {data.start_frame}",
        f"    endTimeCode = {data.end_frame}",
        f"    framesPerSecond = {data.fps}",
        "    customLayerData = {",
        f"        int cutIn = {data.cut_in}",
        f"        int cutOut = {data.cut_out}",
        f"        int handleIn = {data.handle_in}",
        f"        int handleOut = {data.handle_out}",
        f'        string notes = "{_esc(data.notes or "")}"',
        f'        string project = "{_esc(data.project)}"',
        f'        string sequence = "{_esc(data.sequence)}"',
        f'        string shot = "{_esc(data.shot)}"',
        f'        string timecode = "{_esc(data.timecode or "00:00:00:00")}"',
        f'        string toolVersion = "{_TOOL_VERSION}"',
        f'        string updatedAt = "{_esc(data.updated_at or "")}"',
        f'        string updatedBy = "{_esc(data.updated_by or "")}"',
    ]
    if data.cut_frame_range:
        lines.append(f'        string cutFrameRange = "{_esc(data.cut_frame_range)}"')
    if data.full_frame_range:
        lines.append(f'        string fullFrameRange = "{_esc(data.full_frame_range)}"')
    lines += ["    }", ")"]
    return "\n".join(lines) + "\n"


def _write_layer(data: "ShotFrameRange", dest: Path) -> None:
    from framerange_manager.core.validator import validate

    errors = validate(data)
    if errors:
        raise ValueError(
            "Cannot write shot_meta.usda — validation errors:\n"
            + "\n".join(f"  {e}" for e in errors)
        )

    dest.parent.mkdir(parents=True, exist_ok=True)

    fd, tmp_path = tempfile.mkstemp(suffix=".tmp.usda", dir=dest.parent)
    try:
        os.close(fd)
        Path(tmp_path).write_text(_render_usda(data), encoding="utf-8")
        os.replace(tmp_path, str(dest))
    except Exception:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        raise


def _stamp_updated(data: "ShotFrameRange") -> "ShotFrameRange":
    if not data.updated_at:
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        return data.replace(updated_at=now)
    return data


def write_shot_meta(data: "ShotFrameRange", path: Path) -> None:
    """Write (or overwrite) shot_meta.usda at *path*."""
    _write_layer(_stamp_updated(data), Path(path))


def update_shot_meta(data: "ShotFrameRange", path: Path) -> None:
    """Update an existing shot_meta.usda, or create it if absent."""
    _write_layer(_stamp_updated(data), Path(path))


def get_usd_diff(data: "ShotFrameRange", path: Path) -> str:
    """Return a human-readable diff of what would change vs the file on disk."""
    path = Path(path)
    if not path.exists():
        return f"NEW — {path.name} does not exist yet. Will create with:\n" + _describe(data)

    try:
        from framerange_manager.core.usd_reader import read_shot_meta
        existing = read_shot_meta(path)
    except Exception as exc:
        return f"Could not read existing file ({exc}). Will overwrite with:\n" + _describe(data)

    lines = [f"Changes to {data.shot}:", ""]
    fields = [
        ("startTimeCode",      existing.start_frame, data.start_frame),
        ("endTimeCode",        existing.end_frame,   data.end_frame),
        ("framesPerSecond",    existing.fps,         data.fps),
        ("handleIn",           existing.handle_in,   data.handle_in),
        ("handleOut",          existing.handle_out,  data.handle_out),
        ("cutIn [computed]",   existing.cut_in,      data.cut_in),
        ("cutOut [computed]",  existing.cut_out,     data.cut_out),
        ("timecode",           existing.timecode,    data.timecode),
        ("notes",              existing.notes,       data.notes),
    ]
    has_changes = False
    for label, old, new in fields:
        if old != new:
            lines.append(f"  {label:<22} {old!r}  ->  {new!r}")
            has_changes = True
        else:
            lines.append(f"  {label:<22} {old!r}  (unchanged)")

    if not has_changes:
        lines.append("  No changes.")

    lines += [
        "",
        f"  Updated by:  {data.updated_by or '(unknown)'}",
        f"  Updated at:  {data.updated_at or '(will be set on save)'}",
    ]
    return "\n".join(lines)


def _describe(data: "ShotFrameRange") -> str:
    return (
        f"  startTimeCode = {data.start_frame}\n"
        f"  endTimeCode   = {data.end_frame}\n"
        f"  fps           = {data.fps}\n"
        f"  handleIn      = {data.handle_in}\n"
        f"  handleOut     = {data.handle_out}\n"
        f"  cutIn         = {data.cut_in}\n"
        f"  cutOut        = {data.cut_out}\n"
    )
