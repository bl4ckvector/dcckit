from __future__ import annotations

"""
usd_utils.py — shared USD helpers for Maya pipeline tools.

Currently provides:
    - get_usd_stage(): return the first available USD stage from a
      mayaUsd proxy shape, or None if not available.
"""

from typing import Any, Optional

from maya import cmds  # type: ignore

try:
    from pxr import Usd, UsdGeom  # type: ignore
    import mayaUsd.ufe as mayaUsd_ufe  # type: ignore
except Exception:  # pragma: no cover - mayaUsd may not be available everywhere
    Usd = None          # type: ignore[assignment]
    UsdGeom = None      # type: ignore[assignment]
    mayaUsd_ufe = None  # type: ignore[assignment]


def get_usd_stage() -> Optional[Any]:
    """
    Return the first available USD stage from a mayaUsd proxy, or None.

    This is a thin wrapper around mayaUsd.ufe.getStage and is safe to call
    even when mayaUsd or pxr.Usd are not available.
    """
    if Usd is None or mayaUsd_ufe is None:
        return None
    try:
        proxy_shapes = cmds.ls(type="mayaUsdProxyShapeBase", long=True) or []
    except Exception:
        proxy_shapes = []
    if not proxy_shapes:
        return None
    shape_path = proxy_shapes[0]
    try:
        return mayaUsd_ufe.getStage(shape_path)
    except Exception:
        return None


__all__ = ["Usd", "UsdGeom", "mayaUsd_ufe", "get_usd_stage"]

