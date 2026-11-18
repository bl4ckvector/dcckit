"""animx_ui_banner.py — AnimX-themed banner (blue gradient).

All callers continue to use: from anim_pipeline.io.animx_ui_banner import Banner
"""

import os
from common_utils.ui_banner import Banner as _BaseBanner, _default_icon_paths

_GRADIENT = ("#1e3a8a", "#3b82f6", "#60a5fa")


class Banner(_BaseBanner):
    """AnimX blue gradient banner."""

    def __init__(self, title, icon_filename=None, parent=None):
        paths = _default_icon_paths(icon_filename, __file__) if icon_filename else []
        super().__init__(
            title,
            icon_filename=icon_filename,
            gradient_colors=_GRADIENT,
            icon_search_paths=paths,
            parent=parent,
        )
