"""
registry.py — Central catalog of all AnimQC checks.

Checks self-register by being listed in their module's ALL_CHECKS list.
The registry aggregates them at import time and provides profile-filtered lookups.
"""

from __future__ import annotations
from typing import Dict, List

from ..checks import cache, naming, animation, scene
from ..checks.base import BaseCheck, Category

# ---------------------------------------------------------------------------
# Build registry
# ---------------------------------------------------------------------------

_ALL_MODULES = [cache, naming, animation, scene]

REGISTRY: Dict[str, BaseCheck] = {}
for _mod in _ALL_MODULES:
    for _check in getattr(_mod, "ALL_CHECKS", []):
        REGISTRY[_check.id] = _check

# ---------------------------------------------------------------------------
# Profile definitions
# ---------------------------------------------------------------------------

PROFILES: Dict[str, dict] = {
    "shot": {
        "label":       "Full Shot",
        "description": "All checks — USD cache + Maya scene validation.",
        "checks":      list(REGISTRY.keys()),
    },
    "cache": {
        "label":       "Cache Only",
        "description": "USD cache checks only (post-export validation).",
        "checks": [cid for cid, c in REGISTRY.items()
                   if "cache" in c.profiles and c.category != Category.SCENE],
    },
    "pre_export": {
        "label":       "Pre-Export",
        "description": "Maya scene checks only (run before exporting the cache).",
        "checks": [cid for cid, c in REGISTRY.items()
                   if "pre_export" in c.profiles],
    },
}

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

CATEGORY_ORDER: List[str] = [cat.value for cat in Category]


def get_checks_by_category(check_ids: List[str]) -> Dict[str, List[BaseCheck]]:
    """Return an ordered dict of {category_label: [checks]} for the given IDs."""
    grouped: Dict[str, List[BaseCheck]] = {cat: [] for cat in CATEGORY_ORDER}
    for cid in check_ids:
        check = REGISTRY.get(cid)
        if check:
            grouped[check.category.value].append(check)
    return {k: v for k, v in grouped.items() if v}


def get_profile_checks(profile_id: str) -> List[BaseCheck]:
    """Return ordered check instances for a profile."""
    ids = PROFILES.get(profile_id, PROFILES["shot"])["checks"]
    return [REGISTRY[cid] for cid in ids if cid in REGISTRY]
