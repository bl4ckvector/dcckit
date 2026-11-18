"""
assembly_window.py — EnvX main window (PySide2, runs inside Maya).

Left pane browses every published asset in the show; right pane mirrors what is
currently on the live USD stage. The artist adds props and places them with
Maya's normal manipulators in the viewport.

This tool builds and edits the assembly stage only — it does not publish.
Releasing is done from METAL > Release > Env so every department releases through
one path. The reusable release API still lives in tools/publisher.py for whatever
drives that menu item.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Dict, List, Optional

from PySide2 import QtCore, QtGui, QtWidgets  # type: ignore

from common_utils.themes import PANEL_ERROR, PANEL_STYLESHEET
from common_utils.ui_banner import PaintedBanner

from ..core import discovery, paths as _paths, variants
from ..core.assembly import read_assembly
from ..tools import publisher, stage_builder

WINDOW_OBJECT_NAME = "envXAssemblyWindow"
WINDOW_TITLE = "EnvX - Assembly Builder"
# Console/notification prefix. Plain ASCII: this reaches the Maya script editor,
# which is cp1252 and dies on anything else.
LOG_PREFIX = "[EnvX]"

_THUMBNAIL_SIZE = 48

# Shown in the variant combo when a multi-asset selection publishes no variant in
# common, so there is no single valid choice to offer.
_USE_ASSET_DEFAULT = "(per-asset default)"

# Secondary text: context line, hints, status. One definition so the window has
# a single "this is not the main content" voice rather than four near-misses.
# Same grey and size as QubeX's context line.
_MUTED_COLOR = "#8a8a8a"
_MUTED = f"color:{_MUTED_COLOR}; font-size:10px;"
# Pruned element rows: dimmer than muted, so they read as switched off.
_PRUNED_COLOR = "#6a6a6a"

_BANNER_SUBTITLE = "ZebuFX | Env Assembly"

# QubeX's sheet (common_utils PANEL_STYLESHEET) has no rules for these widgets;
# same palette, so they match it. The arrow rules mirror Plinth's.
_ENVX_STYLE = """
QTreeWidget                 { background:#2a2a2a; alternate-background-color:#313131;
                               border:1px solid #404040; border-radius:4px; }
QTreeWidget::item           { padding:2px 0; }
QTreeWidget::item:selected  { background:#3a5a7a; color:#fff; }
QHeaderView::section        { background:#353535; color:#b0b0b0; border:none;
                               border-right:1px solid #404040; border-bottom:1px solid #404040;
                               padding:4px 6px; }
QListWidget::item           { padding:2px; }
QListWidget::item:hover, QTreeWidget::item:hover { background:#363636; }
QComboBox::down-arrow       { image:url(:/arrowDown.png); width:10px; height:10px; }
QSpinBox::up-button, QSpinBox::down-button { width:14px; border:none; background:#454545; }
QSpinBox::up-arrow          { image:url(:/arrowUp.png); width:8px; height:8px; }
QSpinBox::down-arrow        { image:url(:/arrowDown.png); width:8px; height:8px; }
QSplitter::handle           { background:transparent; width:6px; }
QScrollBar:horizontal       { background:#2a2a2a; height:10px; margin:0; }
QScrollBar::handle:horizontal { background:#555; min-width:20px; border-radius:4px; }
QScrollBar::handle:horizontal:hover { background:#777; }
QScrollBar::add-line, QScrollBar::sub-line { width:0; height:0; }
QPushButton#primary         { background:#2a4a7a; color:#e8f4ff; font-weight:bold; }
QPushButton#primary:hover   { background:#3a5f94; }
QPushButton#primary:pressed { background:#1a3a6a; }
QPushButton#primary:disabled { background:#2a2a2a; color:#606060; }
"""

# Work-layer combo entry for the asset's main layer (no derived variant).
_MAIN_LAYER = "Main layer"

# Item data role holding whether an element row is active (not pruned).
_ACTIVE_ROLE = QtCore.Qt.UserRole + 1

_BROWSER_TITLE = "Published Assets"
# First entry of the type filter. Carries "" as its data, so an empty filter and
# a real type are told apart by data rather than by matching display text.
_ALL_TYPES = "All Types"


def _maya_main_window() -> Optional[QtWidgets.QWidget]:
    try:
        import maya.OpenMayaUI as omui  # type: ignore
        from shiboken2 import wrapInstance  # type: ignore

        pointer = omui.MQtUtil.mainWindow()
        if pointer is None:
            return None
        return wrapInstance(int(pointer), QtWidgets.QWidget)
    except Exception:
        return None


class AssemblyWindow(QtWidgets.QMainWindow):
    """Browse published assets, stage them in Maya, release an env assembly."""

    def __init__(self, parent=None):
        super().__init__(parent or _maya_main_window())
        self.setObjectName(WINDOW_OBJECT_NAME)
        self.setWindowTitle(WINDOW_TITLE)
        self.resize(1040, 680)
        self.setStyleSheet(PANEL_STYLESHEET + _ENVX_STYLE)

        self._job = None
        self._assets: List[discovery.PublishedAsset] = []
        self._assets_by_name: Dict[str, discovery.PublishedAsset] = {}
        self._shape: Optional[str] = None
        # Elements the work layer already held when this session's stage was
        # created — reported once, so an add is never read as a double-add.
        self._adopted: int = 0

        self._build_ui()
        self._resolve_job()
        self.refresh_assets()
        self.refresh_assembly()

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        central = QtWidgets.QWidget(self)
        self.setCentralWidget(central)
        # QubeX layout: the banner runs edge to edge, everything else sits in
        # an 8px gutter below it, and a separator sets off the footer.
        root_layout = QtWidgets.QVBoxLayout(central)
        root_layout.setContentsMargins(0, 0, 0, 8)
        root_layout.setSpacing(6)

        self.banner = PaintedBanner("EnvX Assembly Builder", _BANNER_SUBTITLE)
        root_layout.addWidget(self.banner)

        body = QtWidgets.QVBoxLayout()
        body.setContentsMargins(8, 0, 8, 0)
        body.setSpacing(6)
        root_layout.addLayout(body, stretch=1)

        self.context_label = QtWidgets.QLabel("Resolving job context…")
        self.context_label.setStyleSheet(_MUTED)
        body.addWidget(self.context_label)

        splitter = QtWidgets.QSplitter(QtCore.Qt.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.addWidget(self._build_browser_pane())
        splitter.addWidget(self._build_assembly_pane())
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 1)
        body.addWidget(splitter, stretch=1)

        self.status_label = QtWidgets.QLabel("")
        self.status_label.setWordWrap(True)
        # Reserve the two lines a long message needs, so posting one does not
        # shove the panes upward and shift every button under the cursor.
        self.status_label.setMinimumHeight(30)
        self.status_label.setAlignment(QtCore.Qt.AlignCenter)
        body.addWidget(self.status_label)

        separator = QtWidgets.QFrame()
        separator.setFrameShape(QtWidgets.QFrame.HLine)
        separator.setStyleSheet("color:#404040;")
        root_layout.addWidget(separator)

        footer = self._build_footer_row()
        footer.setContentsMargins(8, 0, 8, 0)
        root_layout.addLayout(footer)

    def _build_browser_pane(self) -> QtWidgets.QWidget:
        self.browser_pane = QtWidgets.QGroupBox(_BROWSER_TITLE)
        pane = self.browser_pane
        layout = QtWidgets.QVBoxLayout(pane)
        layout.setSpacing(6)

        filter_row = QtWidgets.QHBoxLayout()
        filter_row.setSpacing(6)

        # No "Type:" label: the combo's own first entry says what it filters, and
        # the label was squeezing the combo narrow enough to clip "prop" to "pro".
        self.type_combo = QtWidgets.QComboBox()
        self.type_combo.setMinimumWidth(110)
        self.type_combo.setSizeAdjustPolicy(QtWidgets.QComboBox.AdjustToContents)
        self.type_combo.setToolTip("Show only assets of this type")
        self.type_combo.currentIndexChanged.connect(self._apply_filters)
        filter_row.addWidget(self.type_combo)

        self.search_field = QtWidgets.QLineEdit()
        self.search_field.setPlaceholderText("Search assets…")
        self.search_field.setClearButtonEnabled(True)
        self.search_field.textChanged.connect(self._apply_filters)
        filter_row.addWidget(self.search_field, stretch=1)

        reload_button = QtWidgets.QPushButton("Reload")
        reload_button.setToolTip("Rescan the show for newly published assets")
        reload_button.clicked.connect(self.refresh_assets)
        filter_row.addWidget(reload_button)
        layout.addLayout(filter_row)

        self.asset_list = QtWidgets.QListWidget()
        self.asset_list.setIconSize(QtCore.QSize(_THUMBNAIL_SIZE, _THUMBNAIL_SIZE))
        self.asset_list.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
        # itemSelectionChanged (not currentItemChanged) so extending a multi-asset
        # selection re-derives which variants are valid for the whole selection.
        self.asset_list.itemSelectionChanged.connect(self._refresh_variant_combo)
        self.asset_list.itemDoubleClicked.connect(lambda *_: self.add_selected())
        layout.addWidget(self.asset_list, stretch=1)

        # Variant, count and the Add button share one row: they are three parts of
        # a single action, and stacking them cost a whole row of height.
        add_row = QtWidgets.QHBoxLayout()
        add_row.setSpacing(6)

        self.variant_combo = QtWidgets.QComboBox()
        self.variant_combo.setMinimumWidth(110)
        self.variant_combo.setSizeAdjustPolicy(QtWidgets.QComboBox.AdjustToContents)
        add_row.addWidget(self.variant_combo)

        self.count_spin = QtWidgets.QSpinBox()
        self.count_spin.setRange(1, 200)
        self.count_spin.setValue(1)
        self.count_spin.setPrefix("x ")
        self.count_spin.setFixedWidth(58)
        self.count_spin.setToolTip("Add this many instances of each selected asset")
        add_row.addWidget(self.count_spin)

        self.add_button = QtWidgets.QPushButton("Add to Stage  →")
        self.add_button.setObjectName("primary")
        self.add_button.setMinimumHeight(28)
        self.add_button.setToolTip(
            "Add the selected asset(s) to the live Maya stage at the chosen variant"
        )
        self.add_button.clicked.connect(self.add_selected)
        add_row.addWidget(self.add_button, stretch=1)
        layout.addLayout(add_row)

        return pane

    def _build_assembly_pane(self) -> QtWidgets.QWidget:
        pane = QtWidgets.QGroupBox("Assembly Contents")
        layout = QtWidgets.QVBoxLayout(pane)
        layout.setSpacing(6)

        layout.addLayout(self._build_work_variant_row())

        self.element_tree = QtWidgets.QTreeWidget()
        self.element_tree.setHeaderLabels(["Prim", "Asset", "Variant", "Translate"])
        self.element_tree.setRootIsDecorated(False)
        self.element_tree.setAlternatingRowColors(True)
        self.element_tree.setSelectionMode(
            QtWidgets.QAbstractItemView.ExtendedSelection
        )
        self.element_tree.itemSelectionChanged.connect(self._on_element_selected)
        self.element_tree.setColumnWidth(0, 150)
        self.element_tree.setColumnWidth(1, 130)
        self.element_tree.setColumnWidth(2, 70)
        layout.addWidget(self.element_tree, stretch=1)

        button_row = QtWidgets.QHBoxLayout()
        button_row.setSpacing(6)
        for label, tooltip, slot in (
            ("Refresh", "Re-read placements from the Maya stage", self.refresh_assembly),
            ("Remove", "Delete the selected element(s) from the stage", self.remove_selected),
            ("Set Variant", "Change the modelVariant on the selected element(s)", self.set_variant_on_selected),
            (
                "Prune / Restore",
                "Prune the selected element(s) from this variant, or restore them.\n"
                "A pruned element is released as inactive: it stays in the layer\n"
                "but nothing downstream composes it.",
                self.toggle_prune_selected,
            ),
            (
                "Save Layout",
                "Write the current placements to the assembly work layer.\n"
                "Adding and removing saves automatically; use this after moving\n"
                "prims with Maya's manipulators.",
                self.save_layout,
            ),
        ):
            button = QtWidgets.QPushButton(label)
            button.setToolTip(tooltip)
            button.clicked.connect(slot)
            button_row.addWidget(button)
        layout.addLayout(button_row)

        # One line, no wrap. The rest of what this used to say lives on the
        # buttons' own tooltips, and the release pointer is in the footer — it
        # was printed twice, three lines apart.
        hint = QtWidgets.QLabel(
            "Select a row to select the prim in Maya, then move/rotate/scale it."
        )
        hint.setStyleSheet(_MUTED)
        layout.addWidget(hint)

        return pane

    def _build_work_variant_row(self) -> QtWidgets.QHBoxLayout:
        """Which work layer the stage is on: the main one or a derived variant.

        A derived variant (BvA = AvA minus some props) has its own work layer and
        releases under its own name; see core.variants.
        """
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(6)

        self.work_variant_combo = QtWidgets.QComboBox()
        self.work_variant_combo.setMinimumWidth(120)
        self.work_variant_combo.setSizeAdjustPolicy(QtWidgets.QComboBox.AdjustToContents)
        self.work_variant_combo.setToolTip(
            "Work layer the stage is editing. A derived variant is a trimmed copy\n"
            "of another release and must be released under its own name."
        )
        self.work_variant_combo.activated.connect(self._on_work_variant_activated)
        row.addWidget(self.work_variant_combo)

        self.new_variant_button = QtWidgets.QPushButton("New Variant…")
        self.new_variant_button.setToolTip(
            "Start a trimmed variant from a released assembly, then prune props from it"
        )
        self.new_variant_button.clicked.connect(self.new_variant)
        row.addWidget(self.new_variant_button)

        self.rebase_button = QtWidgets.QPushButton("Rebase…")
        self.rebase_button.setToolTip(
            "Rebuild this variant on the latest release of its base, keeping its pruning"
        )
        self.rebase_button.clicked.connect(self.rebase_variant)
        row.addWidget(self.rebase_button)

        self.lineage_label = QtWidgets.QLabel("")
        self.lineage_label.setStyleSheet(_MUTED)
        row.addWidget(self.lineage_label, stretch=1)
        return row

    def _build_footer_row(self) -> QtWidgets.QHBoxLayout:
        """Footer: load an existing assembly, and point at where release lives.

        EnvX builds and edits the stage only — releasing is done from
        METAL > Release > Env so every department releases through one path.
        """
        row = QtWidgets.QHBoxLayout()

        self.load_button = QtWidgets.QPushButton("Load Existing…")
        self.load_button.setToolTip("Rebuild the stage from a previously released assembly")
        self.load_button.clicked.connect(self.load_existing)
        row.addWidget(self.load_button)

        row.addStretch(1)

        release_hint = QtWidgets.QLabel("Release from  METAL > Release > Env")
        release_hint.setToolTip(
            "EnvX builds the assembly stage. Publishing it is done from the "
            "METAL menu so all departments release through one path."
        )
        release_hint.setStyleSheet(_MUTED + " font-style:italic;")
        row.addWidget(release_hint)

        close_button = QtWidgets.QPushButton("Close")
        close_button.clicked.connect(self.close)
        row.addWidget(close_button)

        return row

    # ------------------------------------------------------------------
    # Job context
    # ------------------------------------------------------------------

    def _resolve_job(self) -> None:
        try:
            from common_utils.jobs_utils import get_current_job

            self._job = get_current_job()
        except Exception as exc:
            self._job = None
            self.context_label.setText(f"No Metal job context — {exc}")
            self._set_enabled(False)
            self._status(
                "EnvX needs a Metal job. Job in to an environment asset from "
                "METAL and relaunch.",
                error=True,
            )
            return

        job = self._job
        self.context_label.setText(
            f"{job.show or '?'}  ›  {job.asset or '—'}  ›  {job.department or '—'}"
        )
        self.context_label.setToolTip("Show  ›  Asset  ›  Department")
        if job.asset:
            self.banner.set_subtitle(f"{_BANNER_SUBTITLE} | {job.asset}")

        if not job.asset:
            self._set_enabled(False)
            self._status(
                "The current job is a shot, not an asset. EnvX builds asset-level "
                "env assemblies — job in to an environment asset (e.g. envColosseum).",
                error=True,
            )
            return

        if (job.department or "").lower() != _paths.ASSEMBLY_DEPARTMENT:
            # Not fatal: the assembly always publishes to the asset's env/release
            # folder regardless of which department the artist jobbed into.
            self._status(
                f"Jobbed into '{job.department}', not '{_paths.ASSEMBLY_DEPARTMENT}'. "
                f"The assembly stage is still built for {job.asset}.",
            )

    def _set_enabled(self, enabled: bool) -> None:
        for widget in (
            self.add_button,
            self.load_button,
            self.asset_list,
            self.element_tree,
            self.work_variant_combo,
            self.new_variant_button,
            self.rebase_button,
        ):
            widget.setEnabled(enabled)

    # ------------------------------------------------------------------
    # Asset browser
    # ------------------------------------------------------------------

    def refresh_assets(self) -> None:
        if self._job is None:
            return

        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try:
            self._assets = discovery.find_published_assets(self._job.assets_path)
        except Exception as exc:
            self._status(f"Could not scan published assets: {exc}", error=True)
            self._assets = []
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()

        self._assets_by_name = {asset.name: asset for asset in self._assets}

        previous_type = self.type_combo.currentData()
        self.type_combo.blockSignals(True)
        self.type_combo.clear()
        self.type_combo.addItem(_ALL_TYPES, "")
        for asset_type in discovery.available_asset_types(self._assets):
            self.type_combo.addItem(asset_type, asset_type)
        # Default to props — the common case for env assembly — unless the user
        # had already picked a type.
        target = previous_type if previous_type is not None else "prop"
        index = self.type_combo.findData(target)
        self.type_combo.setCurrentIndex(index if index >= 0 else 0)
        self.type_combo.blockSignals(False)

        self._apply_filters()

    def _apply_filters(self) -> None:
        wanted_type = self.type_combo.currentData() or ""
        needle = self.search_field.text().strip().lower()

        self.asset_list.clear()
        for asset in self._assets:
            if wanted_type and asset.asset_type != wanted_type:
                continue
            if needle and needle not in asset.name.lower():
                continue

            item = QtWidgets.QListWidgetItem(asset.name)
            item.setData(QtCore.Qt.UserRole, asset.name)
            variant_text = ", ".join(asset.model_variants) or "no variants"
            item.setToolTip(
                f"{asset.name}\nType: {asset.asset_type}\n"
                f"Model variants: {variant_text}\nMaster: {asset.master_usda}"
            )
            if asset.thumbnail and asset.thumbnail.is_file():
                item.setIcon(QtGui.QIcon(str(asset.thumbnail)))
            self.asset_list.addItem(item)

        # The count lives in the pane's own title rather than the status line: the
        # status used to report every published asset in the show while the list
        # below it showed only the filtered ones, which read as missing assets.
        shown, total = self.asset_list.count(), len(self._assets)
        counted = f"{total}" if shown == total else f"{shown} of {total}"
        self.browser_pane.setTitle(f"{_BROWSER_TITLE} ({counted})")

        if self.asset_list.count():
            self.asset_list.setCurrentRow(0)
        else:
            self.variant_combo.clear()

    def _current_asset(self) -> Optional[discovery.PublishedAsset]:
        item = self.asset_list.currentItem()
        if item is None:
            return None
        return self._assets_by_name.get(item.data(QtCore.Qt.UserRole))

    def _selected_assets(self) -> List[discovery.PublishedAsset]:
        """Return every selected asset, in list order.

        Falls back to the current item so a plain click with no explicit
        selection still adds something.
        """
        items = self.asset_list.selectedItems() or []
        if not items:
            current = self.asset_list.currentItem()
            items = [current] if current is not None else []

        assets = []
        for item in items:
            asset = self._assets_by_name.get(item.data(QtCore.Qt.UserRole))
            if asset is not None:
                assets.append(asset)
        return assets

    def _refresh_variant_combo(self) -> None:
        """Offer only variants that are valid for the whole selection.

        With several assets selected, listing just one asset's variants would let
        the artist pick a variant the others do not publish — authoring a
        selection that cannot compose. Offer the intersection instead, and fall
        back to a per-asset default when there is no overlap at all.
        """
        assets = self._selected_assets()
        previous = self.variant_combo.currentText()

        self.variant_combo.clear()
        if not assets:
            return

        if len(assets) == 1:
            variants = list(assets[0].model_variants) or [_paths.FIRST_VARIANT]
            self.variant_combo.setToolTip("modelVariant to select on the added prim")
        else:
            variants = discovery.common_model_variants(assets)
            if variants:
                self.variant_combo.setToolTip(
                    f"modelVariant published by all {len(assets)} selected assets"
                )
            else:
                variants = [_USE_ASSET_DEFAULT]
                self.variant_combo.setToolTip(
                    "The selected assets publish no variant in common — each will "
                    "use its own first model variant."
                )

        self.variant_combo.addItems(variants)
        index = self.variant_combo.findText(previous)
        if index >= 0:
            self.variant_combo.setCurrentIndex(index)

    def _variant_for(self, asset: discovery.PublishedAsset, requested: str):
        """Return (variant, substituted) for one asset in the selection."""
        if requested == _USE_ASSET_DEFAULT:
            requested = ""
        return discovery.resolve_model_variant(asset, requested)

    # ------------------------------------------------------------------
    # Stage operations
    # ------------------------------------------------------------------

    def _ensure_shape(self) -> Optional[str]:
        if self._job is None or not self._job.asset:
            return None

        # Read this before the stage exists: once a proxy shape is live the work
        # layer is no longer "pending", and the artist would never be told that
        # the stage they just got already came with props in it.
        pending = stage_builder.pending_layer_elements(self._job.asset)

        try:
            self._shape = stage_builder.find_or_create_stage(self._job.asset)
        except Exception as exc:
            self._status(f"Could not create the USD stage: {exc}", error=True)
            return None

        self._adopted = len(pending)
        if pending:
            self._status(
                f"Adopted the existing work layer — {self._adopted} element(s) "
                f"were already placed and are now on the stage."
            )
        return self._shape

    def add_selected(self) -> None:
        assets = self._selected_assets()
        if not assets:
            self._status("Select one or more assets to add.", error=True)
            return

        shape = self._ensure_shape()
        if shape is None:
            return

        try:
            stage = stage_builder.get_stage(shape)
        except Exception as exc:
            self._status(f"Could not open the USD stage: {exc}", error=True)
            return

        requested = self.variant_combo.currentText().strip()
        count = self.count_spin.value()

        added: List[str] = []
        substituted: List[str] = []
        failed: List[str] = []

        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try:
            for asset in assets:
                variant, was_substituted = self._variant_for(asset, requested)
                if was_substituted:
                    substituted.append(f"{asset.name}→{variant}")
                for _ in range(count):
                    try:
                        added.append(
                            stage_builder.add_element(
                                stage,
                                self._job.asset,
                                asset.name,
                                asset.master_usda,
                                variant,
                            )
                        )
                    except Exception as exc:
                        # One bad asset must not abandon the rest of the selection.
                        failed.append(f"{asset.name}: {exc}")
                        break
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()

        stage_builder.save_stage(stage)
        self.refresh_assembly()

        if not added:
            self._status(
                "Nothing was added. " + ("; ".join(failed) if failed else ""),
                error=True,
            )
            return

        message = f"Added {len(added)} prim(s) from {len(assets)} asset(s)."
        if self._adopted:
            # Say this on the same line as the add. Otherwise the artist reads
            # "Added 4" against a stage that is showing 8 and assumes the tool
            # double-added.
            message += (
                f" The existing work layer was adopted first, so the stage also "
                f"holds {self._adopted} element(s) placed earlier."
            )
            self._adopted = 0
        if substituted:
            message += (
                f" '{requested}' is not published by {', '.join(substituted)} — "
                f"used each asset's default."
            )
        if failed:
            message += f" Failed: {'; '.join(failed)}"
        self._status(message, error=bool(failed))

    def refresh_assembly(self) -> None:
        self.element_tree.clear()
        if self._job is None or not self._job.asset:
            return

        shape = stage_builder.find_stage_shape(self._job.asset)
        self._shape = shape
        self._refresh_work_variant_row()
        if shape is None:
            self._show_pending_elements()
            return

        try:
            elements = publisher.collect_elements(shape, self._job.asset)
        except Exception as exc:
            self._status(f"Could not read the stage: {exc}", error=True)
            return

        for element in elements:
            self._add_element_row(element)

    def _show_pending_elements(self) -> None:
        """List what the work layer already holds when no stage is live yet.

        The layer is file-backed, so it outlives the scene that wrote it. With no
        proxy shape in the scene an empty tree would claim the assembly is empty,
        and the artist re-adds props that are already placed — the stage then
        composes both sets and every prop appears twice.
        """
        pending = stage_builder.pending_layer_elements(self._job.asset)
        if not pending:
            return

        for element in pending:
            self._add_element_row(element, pending=True)

        self._status(
            f"{len(pending)} element(s) already placed in the work layer on disk "
            f"(greyed out — no stage live yet). Do not re-add them."
        )

    def _add_element_row(self, element, pending: bool = False) -> None:
        translate = "  ".join(f"{value:.3f}" for value in element.translate)
        item = QtWidgets.QTreeWidgetItem(
            [
                element.prim_name,
                element.asset_name,
                element.model_variant or "—",
                translate,
            ]
        )
        item.setData(0, QtCore.Qt.UserRole, element.prim_name)
        item.setData(0, _ACTIVE_ROLE, element.active)
        if not element.active:
            font = item.font(0)
            font.setStrikeOut(True)
            for column in range(self.element_tree.columnCount()):
                item.setFont(column, font)
                item.setForeground(column, QtGui.QBrush(QtGui.QColor(_PRUNED_COLOR)))
            item.setToolTip(
                0, "Pruned - released as inactive. Prune / Restore brings it back."
            )
        if not Path(element.master_usda).is_file():
            item.setForeground(1, QtGui.QBrush(QtGui.QColor(PANEL_ERROR)))
            item.setToolTip(1, f"Master USD not found: {element.master_usda}")
        if pending:
            font = item.font(0)
            font.setItalic(True)
            for column in range(self.element_tree.columnCount()):
                item.setFont(column, font)
                item.setForeground(column, QtGui.QBrush(QtGui.QColor(_MUTED_COLOR)))
            item.setToolTip(
                0,
                "Already in the work layer on disk. No stage is live in this "
                "scene yet, so it is not selectable in Maya — it will be there "
                "as soon as you add or load.",
            )
        self.element_tree.addTopLevelItem(item)

    def _selected_prim_names(self) -> List[str]:
        return [
            item.data(0, QtCore.Qt.UserRole)
            for item in self.element_tree.selectedItems()
        ]

    def _on_element_selected(self) -> None:
        # A pruned prim is not composed, so Maya has nothing to select.
        names = [
            item.data(0, QtCore.Qt.UserRole)
            for item in self.element_tree.selectedItems()
            if item.data(0, _ACTIVE_ROLE) is not False
        ]
        if not names or self._shape is None or self._job is None:
            return
        stage_builder.select_element(self._shape, self._job.asset, names[0])

    def toggle_prune_selected(self) -> None:
        """Prune the selection, or restore it when every selected row is pruned."""
        items = self.element_tree.selectedItems()
        if items and self._shape is None:
            self._status(
                "These elements are in the work layer on disk, with no live "
                "stage in this scene. Add or load first, then prune.",
                error=True,
            )
            return
        if not items:
            self._status("Select element(s) to prune or restore.", error=True)
            return

        restore = all(item.data(0, _ACTIVE_ROLE) is False for item in items)
        names = [item.data(0, QtCore.Qt.UserRole) for item in items]
        try:
            stage = stage_builder.get_stage(self._shape)
            for name in names:
                stage_builder.set_element_active(stage, self._job.asset, name, restore)
            stage_builder.save_stage(stage)
        except Exception as exc:
            self._status(f"Could not change element(s): {exc}", error=True)
            return
        self.refresh_assembly()

        message = f"{'Restored' if restore else 'Pruned'} {len(names)} element(s)."
        if not restore and self._work_variant() is None:
            message += (
                " Note: this is the main work layer. To keep the full layout and "
                "release a trimmed copy, use New Variant first."
            )
        self._status(message)

    def remove_selected(self) -> None:
        names = self._selected_prim_names()
        if names and self._shape is None:
            self._status(
                "These elements are in the work layer on disk, with no live "
                "stage in this scene. Add or load first, then remove.",
                error=True,
            )
            return
        if not names or self._shape is None:
            self._status("Select element(s) to remove.", error=True)
            return
        try:
            stage = stage_builder.get_stage(self._shape)
            for name in names:
                stage_builder.remove_element(stage, self._job.asset, name)
            stage_builder.save_stage(stage)
        except Exception as exc:
            self._status(f"Could not remove element(s): {exc}", error=True)
            return
        self.refresh_assembly()
        self._status(f"Removed {len(names)} element(s).")

    def set_variant_on_selected(self) -> None:
        names = self._selected_prim_names()
        if not names or self._shape is None:
            self._status("Select element(s) first.", error=True)
            return

        # Offer the variants the first selected element's asset actually publishes.
        first_asset = self.element_tree.selectedItems()[0].text(1)
        published = self._assets_by_name.get(first_asset)
        choices = list(published.model_variants) if published else []
        if not choices:
            choices = [_paths.FIRST_VARIANT]

        variant, accepted = QtWidgets.QInputDialog.getItem(
            self, "Set Model Variant", f"modelVariant for {first_asset}:", choices, 0, False
        )
        if not accepted or not variant:
            return

        try:
            stage = stage_builder.get_stage(self._shape)
            for name in names:
                stage_builder.set_element_variant(stage, self._job.asset, name, variant)
            stage_builder.save_stage(stage)
        except Exception as exc:
            self._status(f"Could not set variant: {exc}", error=True)
            return
        self.refresh_assembly()
        self._status(f"Set modelVariant='{variant}' on {len(names)} element(s).")

    def save_layout(self) -> None:
        """Write the current placements to the assembly work layer."""
        if self._shape is None:
            self._shape = stage_builder.find_stage_shape(self._job.asset) if self._job else None
        if self._shape is None:
            self._status("No assembly stage to save.", error=True)
            return

        try:
            stage = stage_builder.get_stage(self._shape)
            saved = stage_builder.save_stage(stage)
        except Exception as exc:
            self._status(f"Could not save the layout: {exc}", error=True)
            return

        if saved:
            root_layer = stage.GetRootLayer()
            self._status(f"Layout saved to {root_layer.realPath}")
        else:
            self._status(
                "Layout NOT saved — this stage has an anonymous root layer. "
                "See the Script Editor.",
                error=True,
            )

    # ------------------------------------------------------------------
    # Load / release
    # ------------------------------------------------------------------

    # ------------------------------------------------------------------
    # Derived variants
    # ------------------------------------------------------------------

    def _work_variant(self) -> Optional[str]:
        if self._job is None or not self._job.asset:
            return None
        return stage_builder.current_work_variant(self._job.asset)

    def _refresh_work_variant_row(self) -> None:
        asset = self._job.asset
        current = self._work_variant()

        self.work_variant_combo.blockSignals(True)
        self.work_variant_combo.clear()
        self.work_variant_combo.addItem(_MAIN_LAYER, None)
        for name in stage_builder.list_work_variants(asset):
            self.work_variant_combo.addItem(name, name)
        index = self.work_variant_combo.findData(current) if current else 0
        self.work_variant_combo.setCurrentIndex(max(index, 0))
        self.work_variant_combo.blockSignals(False)

        lineage = None
        if current and self._shape is not None:
            try:
                lineage = stage_builder.stage_lineage(stage_builder.get_stage(self._shape))
            except Exception:
                lineage = None
        self.rebase_button.setEnabled(lineage is not None)
        self.lineage_label.setText(
            f"from {lineage.base_variant} {lineage.base_version} - release as "
            f"{lineage.variant}"
            if lineage else ""
        )

    def _on_work_variant_activated(self, index: int) -> None:
        variant = self.work_variant_combo.itemData(index)
        if variant == self._work_variant() and self._shape is not None:
            return
        self._switch_to(variant)

    def _switch_to(self, variant: Optional[str]) -> bool:
        try:
            self._shape = stage_builder.switch_work_layer(self._job.asset, variant)
        except Exception as exc:
            self._status(f"Could not switch work layer: {exc}", error=True)
            self.refresh_assembly()
            return False
        self._adopted = 0
        self.refresh_assembly()
        self._status(f"Working on {variant or _MAIN_LAYER.lower()}.")
        return True

    def new_variant(self) -> None:
        """Start a derived variant from a released assembly."""
        if self._job is None or not self._job.asset:
            return
        asset = self._job.asset

        releases = publisher.list_releases(self._job.assets_path, asset)
        if not releases:
            self._status(
                f"Release {asset} at least once before deriving a variant from it.",
                error=True,
            )
            return

        labels = [f"{variant} / {version}" for variant, version, _ in releases]
        # Default to the newest release of the first variant - the usual base.
        default = len(labels) - 1
        for index, (variant, _, _) in enumerate(releases):
            if variant == _paths.FIRST_VARIANT:
                default = index
        choice, accepted = QtWidgets.QInputDialog.getItem(
            self, "New Variant", "Derive from release:", labels, default, False
        )
        if not accepted:
            return
        base_variant, base_version, base_usda = releases[labels.index(choice)]

        name, accepted = QtWidgets.QInputDialog.getText(
            self, "New Variant", f"New variant name (derived from {base_variant}):"
        )
        if not accepted:
            return
        name = name.strip()
        released = sorted({variant for variant, _, _ in releases})
        problem = variants.variant_name_problem(name, released)
        if problem is None and name in stage_builder.list_work_variants(asset):
            problem = f"'{name}' already has a work layer - pick it from the work-layer list."
        if problem:
            self._status(problem, error=True)
            return

        lineage = variants.VariantLineage(
            variant=name, base_variant=base_variant, base_version=base_version
        )
        try:
            stage_builder.create_variant_layer(asset, lineage, base_usda)
        except Exception as exc:
            self._status(f"Could not create variant {name}: {exc}", error=True)
            return
        if self._switch_to(name):
            self._status(
                f"Created {name} from {base_variant} {base_version}. Prune the props "
                f"it should not have, then release it as '{name}' from "
                f"METAL > Release > Env (Create new Variant)."
            )

    def rebase_variant(self) -> None:
        """Rebuild the current derived variant on the newest release of its base."""
        if self._shape is None or self._job is None:
            return
        try:
            stage = stage_builder.get_stage(self._shape)
        except Exception as exc:
            self._status(f"Could not open the USD stage: {exc}", error=True)
            return
        lineage = stage_builder.stage_lineage(stage)
        if lineage is None:
            self._status("The main work layer has no base to rebase on.", error=True)
            return

        latest = publisher.latest_release(
            self._job.assets_path, self._job.asset, lineage.base_variant
        )
        if latest is None:
            self._status(f"{lineage.base_variant} has no release to rebase on.", error=True)
            return
        _, latest_version = variants.release_identity(latest)

        confirm = QtWidgets.QMessageBox.question(
            self,
            "Rebase Variant",
            f"Rebuild {lineage.variant} on {lineage.base_variant} {latest_version} "
            f"(currently from {lineage.base_version})?\n\n"
            f"Placement and model variant of every element {lineage.base_variant} "
            f"has are taken from {lineage.base_variant}. Pruned elements stay "
            f"pruned; elements only {lineage.variant} has are kept.",
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
            QtWidgets.QMessageBox.No,
        )
        if confirm != QtWidgets.QMessageBox.Yes:
            return

        try:
            count, lost = stage_builder.rebase_stage(stage, self._job.asset, latest)
        except Exception as exc:
            self._status(f"Could not rebase: {exc}", error=True)
            return
        self.refresh_assembly()
        message = (
            f"Rebased {lineage.variant} on {lineage.base_variant} {latest_version} "
            f"({count} element(s))."
        )
        if lost:
            message += (
                f" No longer in {lineage.base_variant}, so nothing to prune: "
                f"{', '.join(lost)}."
            )
        self._status(message)

    def load_existing(self) -> None:
        if self._job is None or not self._job.asset:
            return

        releases = publisher.list_releases(self._job.assets_path, self._job.asset)
        if not releases:
            self._status(
                f"No released assemblies found for {self._job.asset}.", error=True
            )
            return

        labels = [f"{variant} / {version}" for variant, version, _ in releases]
        choice, accepted = QtWidgets.QInputDialog.getItem(
            self, "Load Existing Assembly", "Release to load:", labels,
            len(labels) - 1, False,
        )
        if not accepted:
            return

        variant, version, usda_path = releases[labels.index(choice)]
        asset = self._job.asset

        # A derived variant's release reopens into that variant's own work layer,
        # lineage and all - so a new scene can pick a trimmed variant back up.
        lineage = variants.lineage_from_release(usda_path)
        if lineage and lineage.variant not in stage_builder.list_work_variants(asset):
            try:
                stage_builder.create_variant_layer(asset, lineage, usda_path)
            except Exception as exc:
                self._status(f"Could not reopen {variant}: {exc}", error=True)
                return
            if self._switch_to(lineage.variant):
                self._status(
                    f"Reopened {variant}/{version} as the {lineage.variant} work layer "
                    f"(derived from {lineage.base_variant} {lineage.base_version})."
                )
            return

        target = lineage.variant if lineage else (self._work_variant() or _MAIN_LAYER.lower())
        confirm = QtWidgets.QMessageBox.question(
            self,
            "Replace Stage Contents",
            f"Loading {variant}/{version} replaces everything in the {target} work "
            f"layer under /{asset}/geo.\n\nContinue?",
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
            QtWidgets.QMessageBox.No,
        )
        if confirm != QtWidgets.QMessageBox.Yes:
            return

        if lineage:
            if not self._switch_to(lineage.variant):
                return
            shape = self._shape
        else:
            shape = self._ensure_shape()
        if shape is None:
            return

        try:
            _, elements = read_assembly(usda_path)
            stage = stage_builder.get_stage(shape)
            count = stage_builder.load_elements(stage, asset, elements)
            if lineage:
                stage_builder.set_stage_lineage(stage, lineage)
            stage_builder.save_stage(stage)
        except Exception as exc:
            self._status(f"Could not load {usda_path}: {exc}", error=True)
            return

        # load_elements() replaced everything under /geo, so whatever the work
        # layer used to hold is gone — an adoption note now would be a lie.
        self._adopted = 0

        self.refresh_assembly()
        self._status(f"Loaded {count} element(s) from {variant}/{version}.")

    # ------------------------------------------------------------------
    # Feedback
    # ------------------------------------------------------------------

    def _status(self, message: str, error: bool = False) -> None:
        # QubeX status voice: errors bold red, everything else the muted grey.
        if error:
            self.status_label.setStyleSheet(
                f"color:{PANEL_ERROR}; font-size:11px; font-weight:bold;"
            )
        else:
            self.status_label.setStyleSheet(f"color:{_MUTED_COLOR}; font-size:11px;")
        self.status_label.setText(message)
        # Long validation errors list every problem at once; the tooltip keeps
        # what the two visible lines cannot hold.
        self.status_label.setToolTip(message)
        print(f"{LOG_PREFIX} {message}")

    def _notify(self, message: str) -> None:
        try:
            from common_utils.notifications import show_notification

            show_notification(message, success=True, color=[0.85, 0.47, 0.02])
        except Exception:
            pass


_window: Optional[AssemblyWindow] = None


def show_assembly_window() -> AssemblyWindow:
    """Show the EnvX window, reusing the existing instance if open."""
    global _window

    if _window is not None:
        try:
            _window.close()
            _window.deleteLater()
        except Exception:
            pass
        _window = None

    # A stale window from a previous reload can survive as a raw Qt child.
    parent = _maya_main_window()
    if parent is not None:
        for child in parent.findChildren(QtWidgets.QWidget, WINDOW_OBJECT_NAME):
            try:
                child.close()
                child.deleteLater()
            except Exception:
                pass

    _window = AssemblyWindow()
    _window.show()
    return _window
