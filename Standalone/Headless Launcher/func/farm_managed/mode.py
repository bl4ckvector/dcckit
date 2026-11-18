"""The farm-mode switch and the Deadline limit-group names. Pure stdlib, no Qt.

The switch FAILS CLOSED to legacy: only the exact string "managed" (any case,
surrounding spaces ignored) turns managed mode on. A missing key, a non-dict
config, or a typo all mean "legacy", so a bad config can never move a lighter
off the shipping submit path by accident.

Limit-group NAMES live here; their COUNTS live in Deadline (and are edited from
ARC), so changing how many licenses the farm may use never needs a launcher
change.
"""

FARM_MODE_LEGACY = "legacy"
FARM_MODE_MANAGED = "managed"

# Inside managed mode: how a pass renders on the farm.
#   hython -- Phase 1: the legacy hython render, plus LimitGroups (the default)
#   husk   -- Phase 3: export USD with hython, render frames with husk, denoise
BACKEND_HYTHON = "hython"
BACKEND_HUSK = "husk"

# Deadline Limit names. Keys are the job kinds the managed path submits:
#   hython -- any task that runs hython (Phase 1: every render task)
#   karma  -- husk render tasks on Karma (Phase 3)
#   rman   -- husk render tasks on RenderMan (Phase 3)
DEFAULT_LIMIT_GROUPS = {
    "hython": "houdini_hython",
    "karma": "karma_husk",
    "rman": "rman_husk",
}


def farm_mode(deadline_config):
    """Return FARM_MODE_MANAGED or FARM_MODE_LEGACY for a `deadline` config dict."""
    if not isinstance(deadline_config, dict):
        return FARM_MODE_LEGACY
    value = deadline_config.get("farm_mode")
    if isinstance(value, str) and value.strip().lower() == FARM_MODE_MANAGED:
        return FARM_MODE_MANAGED
    return FARM_MODE_LEGACY


def managed_backend(deadline_config):
    """Return BACKEND_HUSK or BACKEND_HYTHON for a `deadline` config dict.

    Fails closed the same way as farm_mode(): only the exact word "husk" picks
    the husk backend; anything else keeps the Phase 1 hython backend.
    """
    if not isinstance(deadline_config, dict):
        return BACKEND_HYTHON
    value = deadline_config.get("managed_backend")
    if isinstance(value, str) and value.strip().lower() == BACKEND_HUSK:
        return BACKEND_HUSK
    return BACKEND_HYTHON


def limit_groups(deadline_config):
    """Return a NEW dict of limit names: the defaults, overridden per key by
    `deadline.limit_groups` where that holds a non-empty string."""
    names = dict(DEFAULT_LIMIT_GROUPS)
    overrides = deadline_config.get("limit_groups") if isinstance(deadline_config, dict) else None
    if isinstance(overrides, dict):
        for kind, name in overrides.items():
            if isinstance(name, str) and name.strip():
                names[kind] = name.strip()
    return names
