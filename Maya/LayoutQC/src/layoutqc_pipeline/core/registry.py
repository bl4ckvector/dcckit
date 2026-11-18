"""
registry.py — Central catalog of all LayoutQC checks.

Checks self-register by being listed in their module's ALL_CHECKS list.
The registry aggregates them at import time and provides profile-filtered lookups.
"""

from __future__ import annotations
from typing import Dict, List

from ..checks import camera, naming, scene, hierarchy, assets
from ..checks.base import BaseCheck, Category, Severity

# ---------------------------------------------------------------------------
# Build registry
# ---------------------------------------------------------------------------

_ALL_MODULES = [camera, naming, scene, hierarchy, assets]

REGISTRY: Dict[str, BaseCheck] = {}
for _mod in _ALL_MODULES:
    for _check in getattr(_mod, "ALL_CHECKS", []):
        REGISTRY[_check.id] = _check

# ---------------------------------------------------------------------------
# Profile definitions
# ---------------------------------------------------------------------------

PROFILES: Dict[str, dict] = {
    "all": {
        "label":       "All Checks",
        "description": "Run every available check.",
        "checks":      list(REGISTRY.keys()),
    },
    "shot": {
        "label":       "Shot",
        "description": "Standard layout shot validation (camera + scene + hierarchy + assets).",
        "checks": [cid for cid, c in REGISTRY.items()
                   if "shot" in c.profiles],
    },
    "delivery": {
        "label":       "Delivery",
        "description": "Error-level checks only — minimum bar before shot hand-off.",
        "checks": [cid for cid, c in REGISTRY.items()
                   if c.severity == Severity.ERROR and "delivery" in c.profiles],
    },
    "previs": {
        "label":       "Previs",
        "description": "Lightweight checks for early previs passes.",
        "checks": [cid for cid, c in REGISTRY.items()
                   if "previs" in c.profiles],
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
    ids = PROFILES.get(profile_id, PROFILES["all"])["checks"]
    return [REGISTRY[cid] for cid in ids if cid in REGISTRY]
