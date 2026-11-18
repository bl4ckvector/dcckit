from common_utils.ui_banner import Banner as _Banner, _default_icon_paths

_QUBEX_GRADIENT = ("#2b2d42", "#3d405b", "#4a4e69")


class Banner(_Banner):
    """QubeX-branded banner widget (blue-grey gradient)."""

    def __init__(self, title, icon_name=None, parent=None):
        paths = _default_icon_paths(icon_name, __file__) if icon_name else None
        super().__init__(
            title,
            icon_filename=icon_name,
            gradient_colors=_QUBEX_GRADIENT,
            icon_search_paths=paths,
            parent=parent,
        )
