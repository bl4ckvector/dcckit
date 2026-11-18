"""Ocean (Clustr studio) palette -- the first theme candidate.

Pure data: the 4 primitive role colors + optional overrides. No imports.
ROLE_BG=Charcoal, ROLE_TEXT=Soft White, ROLE_SELECTED=Aqua, ROLE_UNSELECTED=Ocean Blue.
"""

THEME_NAME = "ocean_clustr"

ROLE_BG = "#1F1E19"          # Charcoal   -- global background
ROLE_TEXT = "#FAFAFA"        # Soft White -- text / foreground
ROLE_SELECTED = "#68CFEB"    # Aqua       -- selected tab / row / toggle
ROLE_UNSELECTED = "#1F4B5D"  # Ocean Blue -- non-selected surfaces

# Fill any role here to override the auto-derivation, e.g. {"ROLE_SELECTED": "#68CFEB"}.
ROLE_OVERRIDES = {}
