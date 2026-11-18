"""
nuke_timing_extractor.py
========================
Extracts the timing curve from a Kronos node in a Nuke script and writes it
to a JSON file for downstream camera retiming in Maya.

Usage (headless):
    nuke -t nuke_timing_extractor.py -- --nk /path/to/comp.nk --out /path/to/timing_curve.json

Usage (inside Nuke Script Editor):
    import nuke_timing_extractor
    nuke_timing_extractor.extract(nk_path=None, out_path="/path/to/timing_curve.json")

Output JSON format:
    {
        "meta": {
            "source_nk": "comp.nk",
            "kronos_node": "Kronos1",
            "frame_range": [1001, 1100],
            "extracted_at": "2026-03-18T10:00:00"
        },
        "timing_curve": {
            "1001": 1001.0,
            "1002": 1001.83,
            "1003": 1002.45,
            ...
        }
    }

    Key   = output (ramped) frame  (integer, as string for JSON compat)
    Value = source (unramped) frame (float, sub-frame precision)
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional


# ---------------------------------------------------------------------------
# Core extraction logic
# ---------------------------------------------------------------------------

def find_kronos_nodes() -> list:
    """Return all Kronos nodes in the current Nuke script."""
    try:
        import nuke
    except ImportError:
        raise RuntimeError("This function must be run inside Nuke or via 'nuke -t'.")

    kronos_nodes = [n for n in nuke.allNodes() if n.Class() == "Kronos"]
    return kronos_nodes


def extract_timing_curve(
    kronos_node,
    frame_start: int,
    frame_end: int,
) -> dict[int, float]:
    """
    Sample the Kronos node's timing knob across the given frame range.

    The 'timing' knob on a Kronos node maps:
        output frame  →  source frame (float, supports sub-frame)

    Returns:
        { output_frame (int): source_frame (float) }
    """
    import nuke

    # Kronos stores its retime as the 'timing' animated knob.
    # Nuke's Kronos node may use different knob names depending on version:
    #   - "timing"       : explicit source-frame-at-output-frame curve
    #   - "timing2"      : alternate knob on some Kronos versions
    #   - "speed"        : speed multiplier variant (less common for IM plates)
    timing_knob = None
    for knob_name in ("timing", "timing2"):
        if kronos_node.knob(knob_name) is not None:
            timing_knob = kronos_node.knob(knob_name)
            break

    if timing_knob is None:
        raise ValueError(
            f"Could not find a 'timing' or 'timing2' knob on node '{kronos_node.name()}'. "
            f"Available knobs: {[k for k in kronos_node.knobs()]}"
        )

    curve_data: dict[int, float] = {}

    for out_frame in range(frame_start, frame_end + 1):
        # valueAt() evaluates the animated curve at the given frame
        source_frame = timing_knob.valueAt(out_frame)
        curve_data[out_frame] = float(source_frame)

    return curve_data


def extract(
    nk_path: Optional[str] = None,
    out_path: str = "timing_curve.json",
    kronos_node_name: Optional[str] = None,
    frame_start: Optional[int] = None,
    frame_end: Optional[int] = None,
) -> dict:
    """
    Main entry point. Loads a .nk file (if provided), finds the Kronos node,
    extracts the timing curve, and writes a JSON file.

    Args:
        nk_path:           Path to the .nk file. If None, uses the currently
                           open script (when run from inside Nuke's UI).
        out_path:          Destination path for the output JSON file.
        kronos_node_name:  Specific Kronos node name to use. If None, auto-
                           detects (errors if multiple Kronos nodes exist).
        frame_start:       Start of output frame range. Defaults to script start.
        frame_end:         End of output frame range. Defaults to script end.

    Returns:
        The full data dict that was written to JSON.
    """
    import nuke

    # ---- Load script if path provided ----
    if nk_path is not None:
        nk_path = str(Path(nk_path).resolve())
        if not os.path.exists(nk_path):
            raise FileNotFoundError(f"Nuke script not found: {nk_path}")
        nuke.scriptOpen(nk_path)
        print(f"[TimingExtractor] Opened: {nk_path}")
    else:
        nk_path = nuke.root().name() or "<unsaved>"
        print(f"[TimingExtractor] Using current script: {nk_path}")

    # ---- Resolve frame range ----
    root = nuke.root()
    fs = frame_start if frame_start is not None else int(root.knob("first_frame").value())
    fe = frame_end if frame_end is not None else int(root.knob("last_frame").value())
    print(f"[TimingExtractor] Frame range: {fs} - {fe}")

    # ---- Find Kronos node ----
    kronos_nodes = find_kronos_nodes()

    if not kronos_nodes:
        raise RuntimeError("No Kronos nodes found in the script.")

    if kronos_node_name is not None:
        node = nuke.toNode(kronos_node_name)
        if node is None or node.Class() != "Kronos":
            raise ValueError(f"Node '{kronos_node_name}' not found or is not a Kronos node.")
    elif len(kronos_nodes) == 1:
        node = kronos_nodes[0]
    else:
        names = [n.name() for n in kronos_nodes]
        raise RuntimeError(
            f"Multiple Kronos nodes found: {names}. "
            f"Specify one via --kronos argument."
        )

    print(f"[TimingExtractor] Using Kronos node: '{node.name()}'")

    # ---- Extract curve ----
    curve_data = extract_timing_curve(node, fs, fe)

    # Serialise with string keys for JSON compatibility
    curve_serialisable = {str(k): v for k, v in curve_data.items()}

    # ---- Build output payload ----
    payload = {
        "meta": {
            "source_nk": os.path.basename(nk_path),
            "kronos_node": node.name(),
            "frame_range": [fs, fe],
            "extracted_at": datetime.now().isoformat(timespec="seconds"),
        },
        "timing_curve": curve_serialisable,
    }

    # ---- Write JSON ----
    out_path = str(Path(out_path).resolve())
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    with open(out_path, "w") as f:
        json.dump(payload, f, indent=2)

    print(f"[TimingExtractor] Written {len(curve_data)} frames → {out_path}")
    return payload


# ---------------------------------------------------------------------------
# CLI entry point (nuke -t nuke_timing_extractor.py -- --nk ... --out ...)
# ---------------------------------------------------------------------------

def _cli():
    # Nuke -t passes args after '--' to sys.argv; strip nuke's own args first.
    raw_args = sys.argv[1:]
    if "--" in raw_args:
        raw_args = raw_args[raw_args.index("--") + 1:]

    parser = argparse.ArgumentParser(
        description="Extract Kronos timing curve from a Nuke script to JSON."
    )
    parser.add_argument("--nk",      required=True,  help="Path to the .nk file")
    parser.add_argument("--out",     required=True,  help="Output JSON path")
    parser.add_argument("--kronos",  default=None,   help="Kronos node name (auto if only one)")
    parser.add_argument("--fstart",  type=int, default=None, help="Output frame start (default: script range)")
    parser.add_argument("--fend",    type=int, default=None, help="Output frame end (default: script range)")
    args = parser.parse_args(raw_args)

    extract(
        nk_path=args.nk,
        out_path=args.out,
        kronos_node_name=args.kronos,
        frame_start=args.fstart,
        frame_end=args.fend,
    )


if __name__ == "__main__":
    _cli()