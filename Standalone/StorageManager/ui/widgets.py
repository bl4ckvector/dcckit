import os
import re
import subprocess
import datetime
import json
from PySide6 import QtWidgets, QtCore, QtGui

from core.constants import _CATEGORY_MAP, _CHIP_STYLE, _STORAGE_LOG_ROOT
from core.utils import _folder_bytes
from icons.draw import _make_lock_pixmap, _make_lock_pixmap_dim, _make_excl_pixmap, _make_excl_pixmap_dim


class MultiSelectComboBox(QtWidgets.QComboBox):
    selection_changed = QtCore.Signal()

    def __init__(self, placeholder: str = "—", parent=None):
        super().__init__(parent)
        self._placeholder = placeholder
        self._block_hide  = False

        self.setEditable(True)
        le = self.lineEdit()
        le.setReadOnly(True)
        le.setText(placeholder)
        le.setStyleSheet(
            "QLineEdit { background: transparent; border: none; color: #00D2FF; padding: 0; }"
        )
        le.setCursor(QtGui.QCursor(QtCore.Qt.CursorShape.ArrowCursor))
        le.installEventFilter(self)

        self._model = QtGui.QStandardItemModel(self)
        self.setModel(self._model)
        self.view().pressed.connect(self._on_item_pressed)

    def eventFilter(self, obj, event):
        if obj is self.lineEdit():
            t = event.type()
            if t == QtCore.QEvent.Type.MouseButtonPress:
                return True  # consume press; handle on release
            if t == QtCore.QEvent.Type.MouseButtonRelease:
                if not self.view().isVisible():
                    self.showPopup()
                return True  # consume release; never let it close the popup
        return super().eventFilter(obj, event)

    def _on_item_pressed(self, index: QtCore.QModelIndex):
        item = self._model.itemFromIndex(index)
        if item and item.isCheckable():
            new_state = (
                QtCore.Qt.CheckState.Unchecked
                if item.checkState() == QtCore.Qt.CheckState.Checked
                else QtCore.Qt.CheckState.Checked
            )
            item.setCheckState(new_state)
            self._update_text()
            self.selection_changed.emit()
        self._block_hide = True

    def hidePopup(self):
        if self._block_hide:
            self._block_hide = False
            return
        super().hidePopup()

    def _update_text(self):
        checked = self.checked_items()
        if not checked:
            text = self._placeholder
        elif len(checked) == 1:
            text = checked[0]
        else:
            text = f"{len(checked)} shots"
        self.lineEdit().setText(text)

    def add_shot(self, text: str):
        item = QtGui.QStandardItem(text)
        item.setFlags(
            QtCore.Qt.ItemFlag.ItemIsEnabled | QtCore.Qt.ItemFlag.ItemIsUserCheckable
        )
        item.setCheckState(QtCore.Qt.CheckState.Unchecked)
        self._model.appendRow(item)

    def checked_items(self) -> list[str]:
        return [
            self._model.item(i).text()
            for i in range(self._model.rowCount())
            if self._model.item(i).checkState() == QtCore.Qt.CheckState.Checked
        ]

    def clear_shots(self):
        self._model.clear()
        self._update_text()

    def select_all(self):
        for i in range(self._model.rowCount()):
            self._model.item(i).setCheckState(QtCore.Qt.CheckState.Checked)
        self._update_text()
        self.selection_changed.emit()

    def select_none(self):
        for i in range(self._model.rowCount()):
            self._model.item(i).setCheckState(QtCore.Qt.CheckState.Unchecked)
        self._update_text()
        self.selection_changed.emit()


class TwoToneBar(QtWidgets.QWidget):
    """Progress bar with two fill zones: cyan (unpublished) left, amber (published) right."""

    def __init__(self, total_gb: float, pub_gb: float, max_gb: float, parent=None):
        super().__init__(parent)
        self._total_gb = total_gb
        self._pub_gb   = max(0.0, min(pub_gb, total_gb))
        self._max_gb   = max_gb
        self.setFixedHeight(18)
        self.setMinimumWidth(60)

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        radius = 3.0

        # Background
        bg = QtGui.QPainterPath()
        bg.addRoundedRect(0.0, 0.0, float(w), float(h), radius, radius)
        painter.fillPath(bg, QtGui.QColor("#181818"))

        if self._max_gb > 0 and self._total_gb > 0:
            fill_w = max(1, int(w * self._total_gb / self._max_gb))
            pub_w  = int(fill_w * self._pub_gb / self._total_gb)
            unpub_w = fill_w - pub_w

            clip = QtGui.QPainterPath()
            clip.addRoundedRect(0.0, 0.0, float(fill_w), float(h), radius, radius)
            painter.setClipPath(clip)

            if unpub_w > 0:
                painter.fillRect(0, 0, unpub_w, h, QtGui.QColor("#005870"))
            if pub_w > 0:
                painter.fillRect(unpub_w, 0, pub_w, h, QtGui.QColor("#7A5C00"))

            painter.setClipping(False)

        # Border
        border = QtGui.QPainterPath()
        border.addRoundedRect(0.5, 0.5, w - 1.0, h - 1.0, radius, radius)
        painter.setPen(QtGui.QColor("#0D0D0D"))
        painter.drawPath(border)

        # Text
        unpub_gb = self._total_gb - self._pub_gb
        label = (
            f"{unpub_gb:.2f} GB  +{self._pub_gb:.2f} pub"
            if self._pub_gb > 0
            else f"{self._total_gb:.2f} GB"
        )
        painter.setPen(QtGui.QColor("#999999"))
        f = painter.font()
        f.setPointSize(8)
        painter.setFont(f)
        painter.drawText(
            0, 0, w - 4, h,
            int(QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter),
            label,
        )
        painter.end()


class StorageBar(QtWidgets.QWidget):
    checkbox_changed = QtCore.Signal()

    def __init__(self, name: str, size_gb: float, max_size_gb: float,
                 path: str, selectable: bool = True,
                 layers: list | None = None,
                 categories: dict | None = None,
                 version: str | None = None,
                 direct_purge: bool = False,
                 houdini_gb: float = 0.0,
                 unreal_gb: float = 0.0,
                 unreal_path: str | None = None,
                 cutoff_date: datetime.datetime | None = None,
                 parent=None):
        super().__init__(parent)
        self.setAutoFillBackground(True)
        _pal = self.palette()
        _pal.setColor(QtGui.QPalette.ColorRole.Window, QtGui.QColor("#1A1A1A"))
        self.setPalette(_pal)
        self.path          = path
        self.size_gb       = size_gb
        self._cutoff_date  = cutoff_date
        self._direct_purge = direct_purge
        self._houdini_gb   = houdini_gb
        self._unreal_gb    = unreal_gb
        self._unreal_path  = unreal_path
        # (QCheckBox, layer_folder_path, layer_gb)
        self._layer_items:         list[tuple[QtWidgets.QCheckBox, str, float]] = []
        self._layer_pub_gb:        list[float]                              = []
        self._layer_pub_version_gb: list[dict]                             = []
        self._layer_pub_versions:  list[set | None]                        = []
        self._layer_skip_versions: list[set]                               = []
        self._layer_keep_n_locked: list[set]                               = []
        self._layer_keep_n_display: list[set]                              = []
        self._layer_excl_date_locked: list[set]                            = []
        self._layer_pub_btns:      list[QtWidgets.QPushButton | None]      = []
        self._layer_unpub_btns:    list[QtWidgets.QPushButton | None]      = []
        self._layer_row_widgets:  list[QtWidgets.QWidget]                 = []
        self._layer_name_labels:  list[QtWidgets.QLabel]                  = []
        self._chip_default_styles: dict[QtWidgets.QLabel, str]              = {}

        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(5, 4, 5, 4)
        outer.setSpacing(3)

        # ── Main row ──────────────────────────────────────────────────────────
        main_row = QtWidgets.QHBoxLayout()
        main_row.setSpacing(10)

        self.checkbox = QtWidgets.QCheckBox()
        self.checkbox.setFixedWidth(25)
        self.checkbox.setVisible(selectable)
        self.checkbox.stateChanged.connect(self._on_main_checkbox_changed)
        main_row.addWidget(self.checkbox)

        name_lbl = QtWidgets.QLabel(name)
        name_lbl.setFixedWidth(160)
        name_lbl.setStyleSheet("font-weight: 600; color: #E0E0E0; font-size: 14px;")
        name_lbl.setContextMenuPolicy(QtCore.Qt.ContextMenuPolicy.CustomContextMenu)
        name_lbl.customContextMenuRequested.connect(
            lambda pos, w=name_lbl: self._open_layer_menu(pos, w, self.path)
        )
        if selectable:
            name_lbl.setCursor(QtGui.QCursor(QtCore.Qt.CursorShape.PointingHandCursor))
            name_lbl.mousePressEvent = lambda e, cb=self.checkbox: (
                cb.toggle() if e.button() == QtCore.Qt.MouseButton.LeftButton else None
            )
        main_row.addWidget(name_lbl)

        pbar = QtWidgets.QProgressBar()
        pbar.setMaximum(100)
        pbar.setValue(int((size_gb / max_size_gb * 100) if max_size_gb > 0 else 0))
        pbar.setTextVisible(True)
        pbar.setFormat(f"{size_gb:.2f} GB")
        pbar.setFixedHeight(28)
        pbar.setStyleSheet("""
            QProgressBar {
                border: 1px solid #111; border-radius: 5px;
                background-color: #222; text-align: right; margin-right: 6px;
                color: #FFF; font-weight: bold;
            }
            QProgressBar::chunk {
                background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 #005a70, stop:1 #00d2ff);
                border-radius: 4px;
            }
        """)
        pbar.setContextMenuPolicy(QtCore.Qt.ContextMenuPolicy.CustomContextMenu)
        pbar.customContextMenuRequested.connect(
            lambda pos, w=pbar: self._open_layer_menu(pos, w, self.path)
        )
        main_row.addWidget(pbar, 1)

        # Houdini / Unreal breakdown chips (combined shot bars only)
        if unreal_path is not None:
            if houdini_gb > 0:
                h_chip = QtWidgets.QLabel(f"Houdini: {houdini_gb:.2f} GB")
                h_chip.setStyleSheet(
                    "background-color: #003D4D; color: #00D2FF;"
                    " border-radius: 3px; padding: 2px 7px; font-size: 11px; font-weight: bold;"
                )
                h_chip.setFixedHeight(22)
                main_row.addWidget(h_chip)
            if unreal_gb > 0:
                u_chip = QtWidgets.QLabel(f"Unreal: {unreal_gb:.2f} GB")
                u_chip.setStyleSheet(
                    "background-color: #3D2D00; color: #FFAA00;"
                    " border-radius: 3px; padding: 2px 7px; font-size: 11px; font-weight: bold;"
                )
                u_chip.setFixedHeight(22)
                main_row.addWidget(u_chip)

        # Category chips
        if categories:
            cat_total = sum(categories.values()) or 1.0
            for cat_name in ("Renders", "Caches", "Scene"):
                gb = categories.get(cat_name, 0.0)
                if gb > 0:
                    pct = int(gb / cat_total * 100)
                    pct_str = f"{pct}%" if pct > 0 else "<1%"
                    bg_hex, text_hex = _CHIP_STYLE.get(
                        cat_name, ("#333333", "#AAAAAA")
                    )
                    chip = QtWidgets.QLabel(f"{cat_name}: {pct_str}")
                    obj = f"catChip_{cat_name}"
                    chip.setObjectName(obj)
                    default_ss = (
                        f"QLabel#{obj} {{ background-color: {bg_hex};"
                        f" color: {text_hex}; border-radius: 3px;"
                        " padding: 2px 7px; font-size: 11px; font-weight: bold; }"
                    )
                    hover_ss = (
                        f"QLabel#{obj} {{ background-color: transparent;"
                        f" color: {text_hex}; border-radius: 0px;"
                        " padding: 2px 7px; font-size: 11px; font-weight: bold; }"
                    )
                    chip.setStyleSheet(default_ss)
                    chip.setFixedHeight(22)
                    gb_tip = f"{gb:.2f} GB" if gb >= 1.0 else f"{gb * 1024:.0f} MB"
                    chip.setToolTip(f"{cat_name}: {gb_tip}")
                    self._chip_default_styles[chip] = default_ss
                    chip.setProperty("hoverSS", hover_ss)
                    chip.installEventFilter(self)
                    main_row.addWidget(chip)

        if version:
            ver_badge = QtWidgets.QLabel(version)
            ver_badge.setStyleSheet(
                "background-color: #2A2000; color: #FFAA00;"
                " border-radius: 3px; padding: 1px 8px;"
                " font-size: 11px; font-family: 'Consolas'; font-weight: bold;"
            )
            ver_badge.setFixedHeight(24)
            ver_badge.setToolTip(f"Highest version: {version}")
            main_row.addWidget(ver_badge)

        outer.addLayout(main_row)

        # ── Render-layer sub-bars (artist level only) ─────────────────────────
        if layers:
            max_layer_gb = layers[0][1] if layers else 1.0
            for i, layer_tuple in enumerate(layers):
                layer_name, layer_gb = layer_tuple[0], layer_tuple[1]
                file_count   = layer_tuple[2] if len(layer_tuple) > 2 else 0
                max_ver      = layer_tuple[3] if len(layer_tuple) > 3 else None
                pub_gb         = layer_tuple[4] if len(layer_tuple) > 4 else 0.0
                pub_versions   = layer_tuple[5] if len(layer_tuple) > 5 else None
                pub_version_gb = layer_tuple[6] if len(layer_tuple) > 6 else {}
                is_last        = (i == len(layers) - 1)
                has_pub        = bool(pub_gb and pub_gb > 0 and pub_versions)

                layer_path = os.path.join(path, "renders", "preview", layer_name)
                tooltip    = f"{file_count:,} file{'s' if file_count != 1 else ''}"

                layer_row_widget = QtWidgets.QWidget()
                layer_row_widget.setStyleSheet("background: transparent;")
                layer_row = QtWidgets.QHBoxLayout(layer_row_widget)
                layer_row.setSpacing(4)
                layer_row.setContentsMargins(20, 0, 0, 0)

                # Sublayer checkbox (only when parent bar is selectable)
                layer_cb = QtWidgets.QCheckBox()
                layer_cb.setFixedWidth(20)
                layer_cb.setVisible(selectable)
                layer_cb.stateChanged.connect(self._on_layer_checkbox_changed)
                layer_row.addWidget(layer_cb)

                self._layer_items.append((layer_cb, layer_path, layer_gb))
                self._layer_pub_gb.append(pub_gb or 0.0)
                self._layer_pub_version_gb.append(pub_version_gb if has_pub else {})
                self._layer_pub_versions.append(pub_versions if has_pub else None)
                self._layer_skip_versions.append(set(pub_versions) if has_pub and pub_versions else set())
                self._layer_keep_n_locked.append(set())
                self._layer_keep_n_display.append(set())
                self._layer_excl_date_locked.append(set())
                self._layer_pub_btns.append(None)    # filled in below if has_pub
                self._layer_unpub_btns.append(None)  # filled in below

                layer_idx = len(self._layer_items) - 1

                conn = QtWidgets.QLabel("└─" if is_last else "├─")
                conn.setFixedWidth(18)
                conn.setStyleSheet("color: #3A3A3A; font-size: 11px;")
                layer_row.addWidget(conn)

                lname = QtWidgets.QLabel(layer_name)
                lname.setFixedWidth(220)
                lname.setStyleSheet(
                    "color: #888; font-size: 12px;"
                    " font-family: 'Consolas', monospace;"
                )
                lname.setToolTip(tooltip)
                self._layer_name_labels.append(lname)
                lname.setContextMenuPolicy(QtCore.Qt.ContextMenuPolicy.CustomContextMenu)
                lname.customContextMenuRequested.connect(
                    lambda pos, w=lname, p=layer_path: self._open_layer_menu(pos, w, p)
                )
                if selectable:
                    lname.setCursor(QtGui.QCursor(QtCore.Qt.CursorShape.PointingHandCursor))
                    lname.mousePressEvent = lambda e, cb=layer_cb: (
                        cb.toggle() if e.button() == QtCore.Qt.MouseButton.LeftButton else None
                    )
                layer_row.addWidget(lname)

                # ── Capsule buttons centered in the row ───────────────────────
                unpub_gb = layer_gb - (pub_gb if has_pub else 0.0)

                btn_container = QtWidgets.QWidget()
                btn_container.setStyleSheet("background: transparent;")
                btn_ctnr_lay = QtWidgets.QHBoxLayout(btn_container)
                btn_ctnr_lay.setContentsMargins(0, 0, 0, 0)
                btn_ctnr_lay.setSpacing(6)

                unpub_btn = QtWidgets.QPushButton(f"Unpublished  {unpub_gb:.2f} GB")
                unpub_btn.setFixedHeight(18)
                unpub_btn.setStyleSheet(
                    "QPushButton { background-color: #002A3A; color: #00D2FF;"
                    " border: 1px solid #005070; border-radius: 9px;"
                    " padding: 0 7px; font-size: 9px; font-weight: bold; }"
                    "QPushButton:hover { background-color: #003A4A; }"
                    "QPushButton:disabled { background-color: #001520; color: #1A5A6A;"
                    " border: 1px solid #002030; }"
                )
                tip = tooltip + (f" — latest: {max_ver}" if max_ver else "")
                unpub_btn.setToolTip(tip)
                unpub_btn.clicked.connect(
                    lambda _=False, idx=layer_idx, name=layer_name, p=layer_path:
                        self._open_unpublished_dialog(idx, name, p)
                )
                layer_cb.stateChanged.connect(
                    lambda state, b=unpub_btn: b.setEnabled(state != 0)
                )
                unpub_btn.setEnabled(layer_cb.isChecked())
                btn_ctnr_lay.addWidget(unpub_btn)
                self._layer_unpub_btns[layer_idx] = unpub_btn

                # Published capsule — always visible for column consistency
                if has_pub and selectable:
                    pub_btn = QtWidgets.QPushButton(f"Published  {pub_gb:.2f} GB")
                    pub_btn.setFixedHeight(18)
                    pub_btn.setStyleSheet(
                        "QPushButton { background-color: #1A3A1A; color: #66CC66;"
                        " border: 1px solid #2A6A2A; border-radius: 9px;"
                        " padding: 0 7px; font-size: 9px; font-weight: bold; }"
                        "QPushButton:hover { background-color: #224422; }"
                        "QPushButton:disabled { background-color: #0F1F0F; color: #2A5A2A;"
                        " border: 1px solid #1A3A1A; }"
                    )
                    pub_btn.clicked.connect(
                        lambda _=False, idx=layer_idx, name=layer_name, b=pub_btn:
                            self._open_publish_dialog(idx, name, b)
                    )
                    layer_cb.stateChanged.connect(
                        lambda state, b=pub_btn: b.setEnabled(state != 0)
                    )
                    pub_btn.setEnabled(layer_cb.isChecked())
                    self._layer_pub_btns[layer_idx] = pub_btn
                else:
                    pub_btn = QtWidgets.QPushButton("Published  0.00 GB")
                    pub_btn.setFixedHeight(18)
                    pub_btn.setStyleSheet(
                        "QPushButton { background-color: #141A14; color: #3A5A3A;"
                        " border: 1px solid #1E2E1E; border-radius: 9px;"
                        " padding: 0 7px; font-size: 9px; font-weight: bold; }"
                    )
                    pub_btn.setEnabled(False)
                btn_ctnr_lay.addWidget(pub_btn)

                layer_row.addSpacing(8)
                layer_row.addWidget(btn_container)
                layer_row.addStretch(1)

                outer.addWidget(layer_row_widget)
                self._layer_row_widgets.append(layer_row_widget)

    # ── Search / filter helpers (called by MetalStorageManager) ──────────────

    _DIM_STYLE   = "color: #888; font-size: 12px; font-family: 'Consolas', monospace;"
    _MATCH_STYLE = ("color: #00D2FF; font-weight: bold; font-size: 12px;"
                    " font-family: 'Consolas', monospace;")

    def filter_layers(self, text: str):
        q = text.strip().lower()
        for row_w, lbl in zip(self._layer_row_widgets, self._layer_name_labels):
            if not q:
                row_w.setVisible(True)
                lbl.setStyleSheet(self._DIM_STYLE)
            else:
                match = q in lbl.text().lower()
                row_w.setVisible(match)
                lbl.setStyleSheet(self._MATCH_STYLE if match else self._DIM_STYLE)

    def select_matching_layers(self, text: str):
        q = text.strip().lower()
        for lbl, (cb, _, _) in zip(self._layer_name_labels, self._layer_items):
            if not q or q in lbl.text().lower():
                cb.setChecked(True)

    def deselect_matching_layers(self, text: str):
        q = text.strip().lower()
        for lbl, (cb, _, _) in zip(self._layer_name_labels, self._layer_items):
            if not q or q in lbl.text().lower():
                cb.setChecked(False)

    def select_unmatched_layers(self, text: str):
        q = text.strip().lower()
        for lbl, (cb, _, _) in zip(self._layer_name_labels, self._layer_items):
            if q and q not in lbl.text().lower():
                cb.setChecked(True)

    def set_publish_include_all(self, include: bool):
        for i, (cb, _, _) in enumerate(self._layer_items):
            if not cb.isChecked():
                continue
            pub_versions = self._layer_pub_versions[i]
            if pub_versions is None:
                continue
            keep_n = self._layer_keep_n_locked[i] if i < len(self._layer_keep_n_locked) else set()
            base = self._cutoff_new_pub_versions(i) if include else set(pub_versions)
            self._layer_skip_versions[i] = base | keep_n
            self._update_pub_btn(i)
        self.checkbox_changed.emit()

    # ── Checkbox logic ────────────────────────────────────────────────────────

    def _on_main_checkbox_changed(self, state):
        checked = (state == QtCore.Qt.CheckState.Checked.value)
        for i, (cb, _, _) in enumerate(self._layer_items):
            cb.blockSignals(True)
            cb.setChecked(checked)
            cb.blockSignals(False)
            unpub_btn = self._layer_unpub_btns[i] if i < len(self._layer_unpub_btns) else None
            if unpub_btn is not None:
                unpub_btn.setEnabled(checked)
            pub_btn = self._layer_pub_btns[i] if i < len(self._layer_pub_btns) else None
            if pub_btn is not None:
                pub_btn.setEnabled(checked)
                if checked:
                    pub_versions = self._layer_pub_versions[i]
                    if pub_versions is not None:
                        keep_n = self._layer_keep_n_locked[i] if i < len(self._layer_keep_n_locked) else set()
                        self._layer_skip_versions[i] = set(pub_versions) | keep_n
                        self._update_pub_btn(i)
        self.checkbox_changed.emit()

    def eventFilter(self, watched: QtCore.QObject, event: QtCore.QEvent) -> bool:
        if watched in self._chip_default_styles:
            if event.type() == QtCore.QEvent.Type.Enter:
                watched.setStyleSheet(watched.property("hoverSS"))
            elif event.type() == QtCore.QEvent.Type.Leave:
                watched.setStyleSheet(self._chip_default_styles[watched])
        return super().eventFilter(watched, event)

    def _on_layer_checkbox_changed(self):
        if self._layer_items:
            all_on = all(cb.isChecked() for cb, _, _ in self._layer_items)
            self.checkbox.blockSignals(True)
            self.checkbox.setChecked(all_on)
            self.checkbox.blockSignals(False)
        self.checkbox_changed.emit()

    def _cutoff_new_pub_versions(self, layer_idx: int) -> set:
        """Return the subset of pub_versions for this layer that are newer than the cutoff."""
        if self._cutoff_date is None:
            return set()
        pub_versions = self._layer_pub_versions[layer_idx] if layer_idx < len(self._layer_pub_versions) else None
        if not pub_versions:
            return set()
        layer_path = self._layer_items[layer_idx][1] if layer_idx < len(self._layer_items) else ""
        cutoff_ts = self._cutoff_date.timestamp()
        new_vers: set = set()
        for v in pub_versions:
            try:
                if os.stat(os.path.join(layer_path, v)).st_mtime > cutoff_ts:
                    new_vers.add(v)
            except OSError:
                pass
        return new_vers

    def _get_top_n_version_names(self, layer_idx: int, n: int) -> set:
        if layer_idx >= len(self._layer_items):
            return set()
        layer_path = self._layer_items[layer_idx][1]
        ver_dirs = []
        try:
            with os.scandir(layer_path) as it:
                for entry in it:
                    if entry.is_dir(follow_symlinks=False) and re.match(r'^v\d+$', entry.name, re.IGNORECASE):
                        ver_dirs.append(entry.name)
        except OSError:
            return set()
        if not ver_dirs:
            return set()
        ver_dirs.sort(key=lambda v: int(re.match(r'^v(\d+)$', v, re.IGNORECASE).group(1)), reverse=True)
        return set(ver_dirs[:n])

    def _get_all_layer_version_names(self, layer_idx: int) -> set:
        """Return all v\\d+ subdirectory names under this layer."""
        if layer_idx >= len(self._layer_items):
            return set()
        layer_path = self._layer_items[layer_idx][1]
        result = set()
        try:
            with os.scandir(layer_path) as it:
                for e in it:
                    if e.is_dir(follow_symlinks=False) and re.match(r'^v\d+$', e.name, re.IGNORECASE):
                        result.add(e.name)
        except OSError:
            pass
        return result

    @staticmethod
    def _top_n_from_sorted_versions(versions: set, n: int) -> set:
        """Return the top N version names (by numeric value) from the given set."""
        if not versions or n <= 0:
            return set()
        matched = [v for v in versions if re.match(r'^v\d+$', v, re.IGNORECASE)]
        matched.sort(key=lambda v: int(re.match(r'^v(\d+)$', v, re.IGNORECASE).group(1)), reverse=True)
        return set(matched[:n])

    def _get_newer_than_version_names(self, layer_idx: int, cutoff_ts: float) -> set:
        if layer_idx >= len(self._layer_items):
            return set()
        layer_path = self._layer_items[layer_idx][1]
        result = set()
        try:
            with os.scandir(layer_path) as it:
                for e in it:
                    if e.is_dir(follow_symlinks=False):
                        try:
                            if e.stat(follow_symlinks=False).st_mtime > cutoff_ts:
                                result.add(e.name)
                        except OSError:
                            pass
        except OSError:
            pass
        return result

    def _ensure_ver_gb_for_versions(self, layer_idx: int, versions: set):
        if layer_idx >= len(self._layer_items) or layer_idx >= len(self._layer_pub_version_gb):
            return
        layer_path = self._layer_items[layer_idx][1]
        ver_gb_map = self._layer_pub_version_gb[layer_idx]
        for ver in versions:
            if ver not in ver_gb_map:
                try:
                    ver_gb_map[ver] = _folder_bytes(os.path.join(layer_path, ver)) / (1024 ** 3)
                except OSError:
                    ver_gb_map[ver] = 0.0

    def apply_keep_n(self, enabled: bool, n: int):
        for i in range(len(self._layer_items)):
            old_locked = self._layer_keep_n_locked[i] if i < len(self._layer_keep_n_locked) else set()
            if old_locked:
                excl_locked = self._layer_excl_date_locked[i] if i < len(self._layer_excl_date_locked) else set()
                to_remove = old_locked - excl_locked  # don't remove what date filter still protects
                self._layer_skip_versions[i] -= to_remove
                # Published versions default to protected — re-add any that were only kept by keep_n
                pub_vers = self._layer_pub_versions[i] or set()
                self._layer_skip_versions[i] |= (to_remove & pub_vers)
                for ver in to_remove:
                    cb_ver = self._get_version_checkbox(i, ver)
                    if cb_ver is not None:
                        cb_ver.setChecked(True)
            if i < len(self._layer_keep_n_locked):
                self._layer_keep_n_locked[i] = set()
            if i < len(self._layer_keep_n_display):
                self._layer_keep_n_display[i] = set()
            if enabled:
                pub_vers = self._layer_pub_versions[i] or set()
                top_n_pub = StorageBar._top_n_from_sorted_versions(pub_vers, n)
                all_vers = self._get_all_layer_version_names(i)
                pub_lower = {v.lower() for v in pub_vers}
                unpub_vers = {v for v in all_vers if v.lower() not in pub_lower}
                top_n_unpub = StorageBar._top_n_from_sorted_versions(unpub_vers, n)
                top_n = top_n_pub | top_n_unpub
                if i < len(self._layer_keep_n_display):
                    self._layer_keep_n_display[i] = top_n
                self._layer_keep_n_locked[i] = top_n
                self._ensure_ver_gb_for_versions(i, top_n)
                self._layer_skip_versions[i] |= top_n
            self._update_pub_btn(i)
            self._update_unpub_btn(i)
        self.checkbox_changed.emit()

    def apply_excl_date(self, enabled: bool, cutoff_ts: float | None):
        self._cutoff_date = (
            datetime.datetime.fromtimestamp(cutoff_ts) if (enabled and cutoff_ts is not None) else None
        )
        for i in range(len(self._layer_items)):
            old_locked = self._layer_excl_date_locked[i] if i < len(self._layer_excl_date_locked) else set()
            if old_locked:
                keep_n_locked = self._layer_keep_n_locked[i] if i < len(self._layer_keep_n_locked) else set()
                to_remove = old_locked - keep_n_locked  # don't remove what keep_n still protects
                self._layer_skip_versions[i] -= to_remove
                # Published versions default to protected — re-add any that were only kept by date filter
                pub_vers = self._layer_pub_versions[i] or set()
                self._layer_skip_versions[i] |= (to_remove & pub_vers)
                for ver in to_remove:
                    cb_ver = self._get_version_checkbox(i, ver)
                    if cb_ver is not None:
                        cb_ver.setChecked(True)
            if i < len(self._layer_excl_date_locked):
                self._layer_excl_date_locked[i] = set()
            if enabled and cutoff_ts is not None:
                newer = self._get_newer_than_version_names(i, cutoff_ts)
                self._layer_excl_date_locked[i] = newer  # store full set, not delta
                self._ensure_ver_gb_for_versions(i, newer)
                self._layer_skip_versions[i] |= newer
            self._update_pub_btn(i)
            self._update_unpub_btn(i)
        self.checkbox_changed.emit()

    def _get_version_checkbox(self, layer_idx: int, ver_name: str):
        """Return the QCheckBox widget for a specific version in a layer's unpub dialog, or None."""
        return None

    def _update_pub_btn(self, layer_idx: int):
        pub_btn = self._layer_pub_btns[layer_idx] if layer_idx < len(self._layer_pub_btns) else None
        if pub_btn is None:
            return
        pub_versions = self._layer_pub_versions[layer_idx]
        if not pub_versions:
            return
        skip = self._layer_skip_versions[layer_idx]
        selected = pub_versions - skip
        n = len(pub_versions)
        ver_gb_map = self._layer_pub_version_gb[layer_idx] if layer_idx < len(self._layer_pub_version_gb) else {}
        total_pub_gb = self._layer_pub_gb[layer_idx] if layer_idx < len(self._layer_pub_gb) else 0.0
        keep_n = self._layer_keep_n_locked[layer_idx] if layer_idx < len(self._layer_keep_n_locked) else set()
        excl_d = self._layer_excl_date_locked[layer_idx] if layer_idx < len(self._layer_excl_date_locked) else set()
        locked_pub = (keep_n | excl_d) & pub_versions
        locked_pub_gb = sum(ver_gb_map.get(v, 0.0) for v in locked_pub) if locked_pub else 0.0
        deletable_pub_gb = max(0.0, total_pub_gb - locked_pub_gb)
        if selected:
            sel_gb = sum(ver_gb_map.get(v, 0.0) for v in selected) if ver_gb_map else deletable_pub_gb
            pub_btn.setText(f"Published  {sel_gb:.2f} GB  ({len(selected)}/{n} del)")
            pub_btn.setStyleSheet(
                "QPushButton { background-color: #2A5A2A; color: #88EE88;"
                " border: 1px solid #44AA44; border-radius: 9px;"
                " padding: 0 7px; font-size: 9px; font-weight: bold; }"
                "QPushButton:hover { background-color: #3A6A3A; }"
                "QPushButton:disabled { background-color: #0F1F0F; color: #2A5A2A;"
                " border: 1px solid #1A3A1A; }"
            )
        else:
            pub_btn.setText(f"Published  {deletable_pub_gb:.2f} GB")
            pub_btn.setStyleSheet(
                "QPushButton { background-color: #1A3A1A; color: #66CC66;"
                " border: 1px solid #2A6A2A; border-radius: 9px;"
                " padding: 0 7px; font-size: 9px; font-weight: bold; }"
                "QPushButton:hover { background-color: #224422; }"
                "QPushButton:disabled { background-color: #0F1F0F; color: #2A5A2A;"
                " border: 1px solid #1A3A1A; }"
            )

    def _update_unpub_btn(self, layer_idx: int):
        unpub_btn = self._layer_unpub_btns[layer_idx] if layer_idx < len(self._layer_unpub_btns) else None
        if unpub_btn is None:
            return
        layer_gb = self._layer_items[layer_idx][2]
        pub_gb   = self._layer_pub_gb[layer_idx] if layer_idx < len(self._layer_pub_gb) else 0.0
        base_unpub_gb = max(0.0, layer_gb - pub_gb)
        keep_n_locked = self._layer_keep_n_locked[layer_idx] if layer_idx < len(self._layer_keep_n_locked) else set()
        excl_locked   = self._layer_excl_date_locked[layer_idx] if layer_idx < len(self._layer_excl_date_locked) else set()
        locked        = keep_n_locked | excl_locked
        pub_vers      = self._layer_pub_versions[layer_idx] or set()
        ver_gb_map    = self._layer_pub_version_gb[layer_idx] if layer_idx < len(self._layer_pub_version_gb) else {}
        locked_unpub  = locked - pub_vers
        locked_gb = sum(ver_gb_map.get(v, 0.0) for v in locked_unpub) if locked_unpub else 0.0
        display_gb = max(0.0, base_unpub_gb - locked_gb)
        unpub_btn.setText(f"Unpublished  {display_gb:.2f} GB")

    def _get_deleted_versions_for_layer(self, layer_path: str) -> set[str]:
        """Return vNNN names logged as deleted for this layer path."""
        deleted: set[str] = set()
        try:
            parts = self.path.replace("\\", "/").split("/")
            proj_idx  = next(i for i, p in enumerate(parts) if p.lower() == "projects")
            shots_idx = next(i for i, p in enumerate(parts) if p.lower() == "shots")
            project   = parts[proj_idx + 1]
            seq       = parts[shots_idx + 1]
            shot      = parts[shots_idx + 2]
            dept      = parts[shots_idx + 3] if shots_idx + 3 < len(parts) else "lighting"
        except (StopIteration, IndexError):
            return deleted
        log_dir = os.path.join(_STORAGE_LOG_ROOT, project, seq, shot, dept)
        if not os.path.isdir(log_dir):
            return deleted
        norm_layer = layer_path.replace("\\", "/")
        for fname in os.listdir(log_dir):
            if not fname.endswith(".json"):
                continue
            try:
                with open(os.path.join(log_dir, fname)) as f:
                    data = json.load(f)
                for dp in data.get("deleted_paths", []):
                    dp_norm = dp.replace("\\", "/")
                    if "/" in dp_norm:
                        parent, ver = dp_norm.rsplit("/", 1)
                        if parent == norm_layer and re.match(r"^v\d+$", ver, re.IGNORECASE):
                            deleted.add(ver)
            except (OSError, json.JSONDecodeError):
                continue
        return deleted

    def _open_publish_dialog(self, layer_idx: int, layer_name: str,
                              btn: QtWidgets.QPushButton):
        from ui.dialogs.publish import PublishDialog
        pub_versions = self._layer_pub_versions[layer_idx]
        if not pub_versions:
            return
        layer_path = self._layer_items[layer_idx][1] if layer_idx < len(self._layer_items) else ""
        dlg = PublishDialog(
            parent=self,
            layer_name=layer_name,
            layer_path=layer_path,
            pub_versions=pub_versions,
            skip_versions=self._layer_skip_versions[layer_idx],
            keep_n_display=self._layer_keep_n_display[layer_idx] if layer_idx < len(self._layer_keep_n_display) else set(),
            cutoff_date=self._cutoff_date,
            ver_gb_map=self._layer_pub_version_gb[layer_idx] if layer_idx < len(self._layer_pub_version_gb) else {},
            pub_gb=self._layer_pub_gb[layer_idx] if layer_idx < len(self._layer_pub_gb) else 0.0,
            deleted_versions=self._get_deleted_versions_for_layer(layer_path),
        )
        if dlg.exec() != QtWidgets.QDialog.DialogCode.Accepted:
            return
        keep_n = self._layer_keep_n_locked[layer_idx] if layer_idx < len(self._layer_keep_n_locked) else set()
        self._layer_skip_versions[layer_idx] = dlg.new_skip | keep_n
        self._update_pub_btn(layer_idx)
        self.checkbox_changed.emit()

    def _open_unpublished_dialog(self, layer_idx: int, layer_name: str, layer_path: str):
        from ui.dialogs.unpublished import UnpublishedDialog
        pub_versions = self._layer_pub_versions[layer_idx] if layer_idx < len(self._layer_pub_versions) else set()
        dlg = UnpublishedDialog(
            parent=self,
            layer_name=layer_name,
            layer_path=layer_path,
            pub_versions=pub_versions,
            keep_n_display=self._layer_keep_n_display[layer_idx] if layer_idx < len(self._layer_keep_n_display) else set(),
            cutoff_date=self._cutoff_date,
            deleted_versions=self._get_deleted_versions_for_layer(layer_path),
        )
        dlg.exec()

    # ── Public helpers used by MetalStorageManager ────────────────────────────

    def is_checked(self) -> bool:
        if self.checkbox.isChecked():
            return True
        return any(cb.isChecked() for cb, _, _ in self._layer_items)

    def effective_gb(self) -> float:
        """GB that will actually be freed by the current selection."""
        if self._layer_items:
            total = 0.0
            for i, (cb, _, gb) in enumerate(self._layer_items):
                if cb.isChecked():
                    skip       = self._layer_skip_versions[i] if i < len(self._layer_skip_versions) else set()
                    ver_gb_map = self._layer_pub_version_gb[i] if i < len(self._layer_pub_version_gb) else {}
                    skip_gb    = sum(ver_gb_map.get(v, 0.0) for v in skip) if ver_gb_map else 0.0
                    if skip and skip_gb > 0:
                        total += max(0.0, gb - skip_gb)
                    else:
                        total += gb
            return total
        if self.checkbox.isChecked():
            return self.size_gb
        return 0.0

    def purge_paths(self) -> list[tuple[str, float, set | None, dict]]:
        """Return (path, gb, skip_versions, ver_gb_map) tuples to purge based on current checkbox state."""
        if self._layer_items:
            result = []
            for i, (cb, p, gb) in enumerate(self._layer_items):
                if not cb.isChecked():
                    continue
                skip       = self._layer_skip_versions[i] if i < len(self._layer_skip_versions) else set()
                ver_gb_map = self._layer_pub_version_gb[i] if i < len(self._layer_pub_version_gb) else {}
                skip_gb    = sum(ver_gb_map.get(v, 0.0) for v in skip) if ver_gb_map else 0.0
                if skip:
                    result.append((p, max(0.0, gb - skip_gb), skip, ver_gb_map))
                else:
                    result.append((p, gb, None, {}))
            return result
        if not self.checkbox.isChecked():
            return []
        if self._unreal_path is not None:
            # Combined shot bar — enumerate each artist's preview folder + unreal renders
            paths = []
            if self._houdini_gb > 0:
                houdini_dir = os.path.join(self.path, "lighting", "Houdini")
                previews = []
                try:
                    with os.scandir(houdini_dir) as it:
                        for entry in it:
                            if entry.is_dir():
                                preview = os.path.join(entry.path, "renders", "preview")
                                if os.path.isdir(preview):
                                    previews.append(preview)
                except OSError:
                    pass
                if previews:
                    per_gb = self._houdini_gb / len(previews)
                    paths.extend((p, per_gb, None, {}) for p in previews)
            if self._unreal_gb > 0 and os.path.isdir(self._unreal_path):
                paths.append((self._unreal_path, self._unreal_gb, None, {}))
            return paths
        if self._direct_purge:
            return [(self.path, self.size_gb, None, {})]
        return [(os.path.join(self.path, "renders", "preview"), self.size_gb, None, {})]

    def _open_layer_menu(self, pos, widget: QtWidgets.QWidget, layer_path: str):
        menu = QtWidgets.QMenu(self)
        menu.setStyleSheet("""
            QMenu { background-color: #2D2D2D; color: #DCDCDC;
                    border: 1px solid #444; padding: 4px; }
            QMenu::item:selected { background-color: #005A70; color: white; }
        """)
        open_action = menu.addAction("Open Path in Explorer")
        if menu.exec(widget.mapToGlobal(pos)) == open_action:
            try:
                os.startfile(layer_path)
            except OSError:
                QtWidgets.QMessageBox.warning(
                    self, "Path Not Found", f"Cannot open:\n{layer_path}"
                )
