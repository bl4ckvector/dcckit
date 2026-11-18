"""Read ``version_manifest.json`` -- DCCKIT's machine-readable tool registry.

The manifest is the single source of truth for which tools exist, their versions,
and (for Maya) how the loader boots each one. The loader (``PipelineTools``) is
data-driven off this file, so adding a tool is a manifest entry + a tool folder, no
loader code change.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Dict


def manifest_path() -> Path:
    """The repo's ``version_manifest.json`` (``.../Maya/common_utils`` -> repo root)."""
    return Path(__file__).resolve().parents[2] / "version_manifest.json"


@lru_cache(maxsize=1)
def load_manifest() -> Dict:
    """Parse the manifest once. Returns ``{}`` if it is missing or unreadable -- a
    broken manifest must not crash a DCC's startup, only load no tools."""
    try:
        return json.loads(manifest_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def tools_for_dcc(dcc: str) -> Dict[str, Dict]:
    """The manifest's tool entries whose ``dcc`` matches (case-insensitive), keyed by
    tool name, in manifest order."""
    tools = load_manifest().get("tools", {})
    return {name: spec for name, spec in tools.items()
            if str(spec.get("dcc", "")).lower() == dcc.lower()}
