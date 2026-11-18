"""rigx_ui_banner.py — RigX-themed banner (green gradient).

All callers continue to use: from rigging_pipeline.io.rigx_ui_banner import Banner
"""

import os
from common_utils.ui_banner import Banner as _BaseBanner, _default_icon_paths

_GRADIENT = ("#1b4332", "#2d6a4f", "#40916c")


class Banner(_BaseBanner):
    """RigX green gradient banner."""

    def __init__(self, title, icon_filename=None, parent=None):
        paths = _default_icon_paths(icon_filename, __file__) if icon_filename else []
        super().__init__(
            title,
            icon_filename=icon_filename,
            gradient_colors=_GRADIENT,
            icon_search_paths=paths,
            parent=parent,
        )
