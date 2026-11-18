"""Read ``version_manifest.json`` -- DCCKIT's machine-readable tool registry.

The manifest is the single source of truth for which tools exist, their versions,
and (for Maya) how the loader boots each one. The loader (``PipelineTools``) is
data-driven off this file, so adding a tool is a manifest entry + a tool folder, no
loader code change.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Dict, Optional


def manifest_path() -> Optional[Path]:
    """Locate ``version_manifest.json``, robust to how DCCKIT was deployed.

    Order: the ``DCCKIT_MANIFEST`` env var (an explicit override) -> the first
    ``version_manifest.json`` found walking up from this module. The upward walk
    makes it work both in a checkout / zip (manifest at the repo root, two levels
    up) and in a rez ``dcckit_common_utils`` package (manifest staged one level up,
    beside ``common_utils/``). Returns ``None`` if none is found.
    """
    env = os.environ.get("DCCKIT_MANIFEST", "").strip()
    if env:
        return Path(env)
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "version_manifest.json"
        if candidate.is_file():
            return candidate
    return None


def load_manifest() -> Dict:
    """Parse the manifest. Returns ``{}`` if it is missing or unreadable -- a broken
    manifest must not crash a DCC's startup, only load no tools."""
    path = manifest_path()
    if not path:
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def tools_for_dcc(dcc: str) -> Dict[str, Dict]:
    """The manifest's tool entries whose ``dcc`` matches (case-insensitive), keyed by
    tool name, in manifest order."""
    tools = load_manifest().get("tools", {})
    return {name: spec for name, spec in tools.items()
            if str(spec.get("dcc", "")).lower() == dcc.lower()}
