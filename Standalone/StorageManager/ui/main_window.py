import os
import re
import datetime
import tempfile
import getpass
from PySide6 import QtWidgets, QtCore, QtGui

from core.constants import ALL_SEQUENCES, ALL_SHOTS, _load_supes
from core.utils import _asset_path
from core.workers import ScanWorker, PurgeWorker
from icons.draw import _make_lock_pixmap, _make_lock_pixmap_dim, _make_excl_pixmap, _make_excl_pixmap_dim
from ui.widgets import StorageBar, MultiSelectComboBox
from ui.dialogs.deletion_log import DeletionLogDialog


class MetalStorageManager(QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Metal: Storage Manager v1.0 - ZebuFX")
        self.setMinimumSize(1100, 800)

        self.root_path      = r"Q:\METAL\projects"
        self._bars: list[StorageBar] = []
        self._worker: ScanWorker | None = None
        self._purge_worker: PurgeWorker | None = None
        self._scan_level    = "artist"
        self._custom_cutoff: datetime.datetime | None = None
        self._houdini_total_gb = 0.0
        self._unreal_total_gb  = 0.0
        self._shot_sections: dict[str, tuple] = {}
        self._shot_gb: dict[str, float] = {}
        self._scanning = False
        self._scan_total: int = 0
        self._scan_done: int = 0

        self._current_user = getpass.getuser().lower()
        self._is_supe = self._current_user in _load_supes()

        self.setStyleSheet("""
            QMainWindow, QWidget { background-color: #1A1A1A; color: #DCDCDC;
                                   font-family: 'Segoe UI'; }
            QGroupBox { font-weight: bold; border: 1px solid #333; margin-top: 15px;
                        padding-top: 15px; color: #888; }
            QComboBox { background-color: #2D2D2D; border: 1px solid #444; padding: 5px;
                        border-radius: 3px; color: #FFFFFF; min-width: 150px; }
            QComboBox:hover  { border: 1px solid #00D2FF; }
            QComboBox:disabled { color: #444; border-color: #333; }
            QPushButton { background-color: #3D3D3D; border: 1px solid #555;
                          padding: 8px 15px; border-radius: 4px; font-weight: bold; }
            QPushButton:hover { background-color: #4D4D4D; border: 1px solid #777; }
            QScrollArea { border: 1px solid #252525; background-color: #141414;
                          border-radius: 5px; }
            QCheckBox { spacing: 8px; }
            QToolTip { background-color: #2D2D2D; color: #DCDCDC;
                       border: 1px solid #555; padding: 4px; font-size: 12px; }
        """)

        central = QtWidgets.QWidget()
        self.setCentralWidget(central)
        main_layout = QtWidgets.QVBoxLayout(central)
        main_layout.setContentsMargins(20, 20, 20, 20)

        header_row = QtWidgets.QHBoxLayout()
        if self._is_supe:
            superuser_lbl = QtWidgets.QLabel("superuser")
            superuser_lbl.setStyleSheet(
                "color: #FFD700; font-size: 11px; font-weight: bold;"
            )
            header_row.addWidget(superuser_lbl)
        header_row.addStretch()
        self.clear_btn = QtWidgets.QPushButton("Clear Session")
        self.clear_btn.setStyleSheet(
            "QPushButton { background-color: #2A2A2A; color: #888;"
            " border: 1px solid #444; padding: 4px 12px; font-weight: bold; }"
            "QPushButton:hover { background-color: #3A3A3A; color: #AAAAAA;"
            " border-color: #666; }"
        )
        header_row.addWidget(self.clear_btn)

        _del_log_icon_path = _asset_path(os.path.join("icons", "deletion_logs_03.png"))
        self.del_log_btn = QtWidgets.QPushButton()
        self.del_log_btn.setIcon(QtGui.QIcon(_del_log_icon_path))
        self.del_log_btn.setIconSize(QtCore.QSize(24, 24))
        self.del_log_btn.setFixedSize(34, 34)
        self.del_log_btn.setToolTip("Deletion Logs")
        self.del_log_btn.setStyleSheet(
            "QPushButton { background-color: transparent; border: 1px solid #666;"
            " border-radius: 6px; }"
            "QPushButton:hover { background-color: #2A2A2A; border-color: #999; }"
        )
        header_row.addWidget(self.del_log_btn)

        main_layout.addLayout(header_row)

        # ── Pipeline context ──────────────────────────────────────────────────
        top_group = QtWidgets.QGroupBox("METAL PIPELINE CONTEXT")
        top_vbox  = QtWidgets.QVBoxLayout(top_group)
        top_vbox.setSpacing(4)
        top_vbox.setContentsMargins(10, 18, 10, 8)

        top_layout = QtWidgets.QHBoxLayout()
        top_layout.setSpacing(8)

        top_layout.addWidget(QtWidgets.QLabel("Project:"))
        self.proj_combo = QtWidgets.QComboBox()
        top_layout.addWidget(self.proj_combo)
        top_layout.addSpacing(20)

        top_layout.addWidget(QtWidgets.QLabel("Sequence:"))
        self.seq_combo = QtWidgets.QComboBox()
        top_layout.addWidget(self.seq_combo)
        top_layout.addSpacing(20)

        top_layout.addWidget(QtWidgets.QLabel("Shot:"))
        self.shot_combo = MultiSelectComboBox(placeholder="—")
        self.shot_combo.selection_changed.connect(self._refresh_pills)
        top_layout.addWidget(self.shot_combo)
        top_layout.addSpacing(20)

        top_layout.addWidget(QtWidgets.QLabel("Department:"))
        self.dept_combo = QtWidgets.QComboBox()
        self.dept_combo.addItems(["Lighting", "Animation", "Comp", "EFX", "Layout"])
        top_layout.addWidget(self.dept_combo)
        top_layout.addSpacing(20)

        # Artist filter checkbox + dropdown (always visible)
        self.artist_cb = QtWidgets.QCheckBox("Artists")
        self.artist_cb.setChecked(False)
        self.artist_cb.setEnabled(False)
        self.artist_cb.setStyleSheet(
            "QCheckBox { color: #888888; font-size: 12px; spacing: 4px; }"
            "QCheckBox:enabled { color: #CCCCCC; }"
            "QCheckBox::indicator { width: 13px; height: 13px; }"
        )
        self.artist_cb.toggled.connect(self._on_artist_cb_toggled)
        top_layout.addWidget(self.artist_cb)

        self.artist_btn = QtWidgets.QPushButton("——  ▼")
        self.artist_btn.setFixedHeight(24)
        self.artist_btn.setEnabled(False)
        self.artist_btn.setStyleSheet("""
            QPushButton {
                background: #222222; color: #555555;
                border: 1px solid #3A3A3A; border-radius: 3px;
                padding: 0 8px; font-size: 12px; min-width: 80px;
            }
            QPushButton:enabled {
                background: #1E2A30; color: #00D2FF; border-color: #00D2FF;
            }
            QPushButton:enabled:hover { background: #003040; }
        """)
        self.artist_btn.clicked.connect(self._show_artist_menu)
        top_layout.addWidget(self.artist_btn)

        self.artist_menu = QtWidgets.QMenu(self)
        self.artist_menu.setStyleSheet("""
            QMenu { background: #1E1E1E; color: #CCCCCC; border: 1px solid #444; }
            QMenu::item:selected { background: #003040; }
        """)

        top_layout.addStretch()

        top_vbox.addLayout(top_layout)

        # Pills row — selected shots shown as removable tags
        self._pills_widget = QtWidgets.QWidget()
        self._pills_layout = QtWidgets.QHBoxLayout(self._pills_widget)
        self._pills_layout.setContentsMargins(2, 0, 2, 2)
        self._pills_layout.setSpacing(4)
        self._pills_layout.addStretch()
        self._pills_widget.setVisible(False)
        top_vbox.addWidget(self._pills_widget)

        # Artist pills row
        self._artist_pills_widget = QtWidgets.QWidget()
        self._artist_pills_layout = QtWidgets.QHBoxLayout(self._artist_pills_widget)
        self._artist_pills_layout.setContentsMargins(2, 0, 2, 2)
        self._artist_pills_layout.setSpacing(4)
        self._artist_pills_layout.addStretch()
        self._artist_pills_widget.setVisible(False)
        top_vbox.addWidget(self._artist_pills_widget)

        main_layout.addWidget(top_group)

        # ── Filter & scan bar ─────────────────────────────────────────────────
        mid_layout = QtWidgets.QHBoxLayout()

        self.date_toggle = QtWidgets.QPushButton()
        self.date_toggle.setCheckable(True)
        self.date_toggle.setChecked(False)
        self.date_toggle.setFlat(True)
        _excl_icon = QtGui.QIcon()
        _excl_icon.addPixmap(_make_excl_pixmap(22), QtGui.QIcon.Mode.Normal, QtGui.QIcon.State.On)
        _excl_icon.addPixmap(_make_excl_pixmap_dim(22), QtGui.QIcon.Mode.Normal, QtGui.QIcon.State.Off)
        self.date_toggle.setIcon(_excl_icon)
        self.date_toggle.setIconSize(QtCore.QSize(22, 22))
        self.date_toggle.setFixedSize(QtCore.QSize(26, 26))
        self.date_toggle.setStyleSheet(
            "QPushButton { background: transparent; border: none; padding: 0; }"
            "QPushButton:checked { background: transparent; }"
        )
        self._excl_lbl = QtWidgets.QLabel("Exclude last")
        self._excl_lbl.setStyleSheet("QLabel { color: #666; font-size: 11px; }")
        self.date_combo  = QtWidgets.QComboBox()
        self.date_combo.addItems(["2 Weeks", "1 Month", "Custom Date"])
        self.date_combo.setSizeAdjustPolicy(
            QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToContents
        )
        self.date_combo.setStyleSheet(
            "QComboBox { min-width: 0; padding: 2px 6px; }"
        )
        self.date_combo.setEnabled(False)

        self.custom_date_lbl = QtWidgets.QPushButton("")
        self.custom_date_lbl.setFlat(True)
        self.custom_date_lbl.setStyleSheet(
            "QPushButton {"
            "  color: #00D2FF; font-size: 11px; font-style: italic;"
            "  border: 1px solid #005A70; border-radius: 3px; padding: 2px 10px;"
            "  background: transparent;"
            "}"
            "QPushButton:hover { background-color: #0D2A35; border-color: #00D2FF; }"
            "QPushButton:pressed { background-color: #005A70; }"
        )
        self.custom_date_lbl.setCursor(
            QtGui.QCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        )
        self.custom_date_lbl.setVisible(False)
        self.custom_date_lbl.clicked.connect(self._prompt_custom_date)

        self.scan_btn = QtWidgets.QPushButton("Calculate Storage Size")
        self._set_scan_btn_state(scanning=False)

        _lock_icon = QtGui.QIcon()
        _lock_icon.addPixmap(_make_lock_pixmap(16),     QtGui.QIcon.Mode.Normal, QtGui.QIcon.State.On)
        _lock_icon.addPixmap(_make_lock_pixmap_dim(16), QtGui.QIcon.Mode.Normal, QtGui.QIcon.State.Off)
        self.keep_n_toggle = QtWidgets.QPushButton()
        self.keep_n_toggle.setCheckable(True)
        self.keep_n_toggle.setChecked(False)
        self.keep_n_toggle.setFlat(True)
        self.keep_n_toggle.setIcon(_lock_icon)
        self.keep_n_toggle.setIconSize(QtCore.QSize(16, 16))
        self.keep_n_toggle.setFixedSize(22, 22)
        self.keep_n_toggle.setToolTip("Toggle: Keep last N versions protected from deletion")
        self.keep_n_toggle.setCursor(QtGui.QCursor(QtCore.Qt.CursorShape.PointingHandCursor))
        self.keep_n_toggle.setStyleSheet(
            "QPushButton { background: transparent; border: none; padding: 2px; }"
            "QPushButton:hover { background: #2A2A2A; border-radius: 3px; }"
        )
        self.keep_n_spin = QtWidgets.QSpinBox()
        self.keep_n_spin.setRange(1, 10)
        self.keep_n_spin.setValue(2)
        self.keep_n_spin.setFixedWidth(48)
        self.keep_n_spin.setEnabled(False)
        self.keep_n_spin.setStyleSheet(
            "QSpinBox { background: #2A2A2A; color: #DCDCDC; border: 1px solid #444;"
            " border-radius: 3px; padding: 1px 3px; font-size: 11px; }"
            "QSpinBox:disabled { color: #555; border-color: #333; }"
        )

        # 2-row filter bar: keep_n top, date-exclusion bottom, scan btn to the right
        filter_block = QtWidgets.QWidget()
        filter_block.setStyleSheet("background: transparent;")
        filter_block_lay = QtWidgets.QHBoxLayout(filter_block)
        filter_block_lay.setContentsMargins(0, 0, 0, 0)
        filter_block_lay.setSpacing(8)

        # Left column: two filter rows stacked
        rows_widget = QtWidgets.QWidget()
        rows_widget.setStyleSheet("background: transparent;")
        rows_lay = QtWidgets.QVBoxLayout(rows_widget)
        rows_lay.setContentsMargins(0, 0, 0, 0)
        rows_lay.setSpacing(4)

        # Row 0: Keep last N versions
        keep_n_row = QtWidgets.QWidget()
        keep_n_row.setStyleSheet("background: transparent;")
        keep_n_lay = QtWidgets.QHBoxLayout(keep_n_row)
        keep_n_lay.setContentsMargins(0, 0, 0, 0)
        keep_n_lay.setSpacing(4)
        _keep_n_lbl = QtWidgets.QLabel("Keep last")
        _keep_n_lbl.setStyleSheet("color: #AAAAAA; font-size: 11px;")
        keep_n_lay.addWidget(self.keep_n_toggle)
        keep_n_lay.addWidget(_keep_n_lbl)
        keep_n_lay.addWidget(self.keep_n_spin)
        _keep_n_suf = QtWidgets.QLabel("versions")
        _keep_n_suf.setStyleSheet("color: #888; font-size: 11px;")
        keep_n_lay.addWidget(_keep_n_suf)
        keep_n_lay.addStretch()

        # Row 1: Exclude date filter
        excl_row = QtWidgets.QWidget()
        excl_row.setStyleSheet("background: transparent;")
        excl_lay = QtWidgets.QHBoxLayout(excl_row)
        excl_lay.setContentsMargins(0, 0, 0, 0)
        excl_lay.setSpacing(4)
        excl_lay.addWidget(self.date_toggle)
        excl_lay.addWidget(self._excl_lbl)
        excl_lay.addWidget(self.date_combo)
        excl_lay.addWidget(self.custom_date_lbl)
        excl_lay.addStretch()

        rows_lay.addWidget(keep_n_row)
        rows_lay.addWidget(excl_row)

        filter_block_lay.addWidget(rows_widget)
        filter_block_lay.addWidget(self.scan_btn)
        self.scan_btn.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Fixed,
            QtWidgets.QSizePolicy.Policy.Preferred,
        )

        mid_layout.addStretch(1)
        mid_layout.addWidget(filter_block)

        main_layout.addLayout(mid_layout)

        # ── Level indicator ───────────────────────────────────────────────────
        self.level_lbl = QtWidgets.QLabel("")
        self.level_lbl.setStyleSheet(
            "color: #00D2FF; font-size: 11px; font-style: italic; margin-bottom: 4px;"
        )
        main_layout.addWidget(self.level_lbl)

        # ── Size summary row ──────────────────────────────────────────────────
        self.summary_row = QtWidgets.QWidget()
        self.summary_row.setStyleSheet(
            "background-color: #1E1E1E; border: 1px solid #2A2A2A; border-radius: 4px;"
        )
        summary_layout = QtWidgets.QHBoxLayout(self.summary_row)
        summary_layout.setContentsMargins(16, 6, 16, 6)

        # Houdini group (logo + label kept together)
        houdini_group = QtWidgets.QWidget()
        houdini_group.setStyleSheet("background: transparent;")
        houdini_g_layout = QtWidgets.QHBoxLayout(houdini_group)
        houdini_g_layout.setContentsMargins(0, 0, 0, 0)
        houdini_g_layout.setSpacing(5)
        houdini_logo_lbl = QtWidgets.QLabel()
        houdini_pix = QtGui.QPixmap(_asset_path(os.path.join("icons", "Houdini3D_icon.png")))
        if not houdini_pix.isNull():
            houdini_pix = houdini_pix.scaledToHeight(
                18, QtCore.Qt.TransformationMode.SmoothTransformation
            )
            houdini_logo_lbl.setPixmap(houdini_pix)
        houdini_logo_lbl.setStyleSheet("background: transparent;")
        self.houdini_size_lbl = QtWidgets.QLabel("Renders:  —")
        self.houdini_size_lbl.setStyleSheet(
            "color: #FFFFFF; font-weight: bold; font-size: 12px;"
        )
        houdini_g_layout.addWidget(houdini_logo_lbl)
        houdini_g_layout.addWidget(self.houdini_size_lbl)

        sep1 = QtWidgets.QLabel("│")
        sep1.setStyleSheet("color: #333; font-size: 16px; padding: 0 4px;")

        # Unreal group (logo + label kept together)
        unreal_group = QtWidgets.QWidget()
        unreal_group.setStyleSheet("background: transparent;")
        unreal_g_layout = QtWidgets.QHBoxLayout(unreal_group)
        unreal_g_layout.setContentsMargins(0, 0, 0, 0)
        unreal_g_layout.setSpacing(5)
        unreal_logo_lbl = QtWidgets.QLabel()
        unreal_pix = QtGui.QPixmap(_asset_path(os.path.join("icons", "unreal_logo.jpeg")))
        if not unreal_pix.isNull():
            unreal_pix = unreal_pix.scaledToHeight(
                18, QtCore.Qt.TransformationMode.SmoothTransformation
            )
            unreal_logo_lbl.setPixmap(unreal_pix)
        unreal_logo_lbl.setStyleSheet("background: transparent;")
        self.unreal_size_lbl = QtWidgets.QLabel("Renders:  —")
        self.unreal_size_lbl.setStyleSheet(
            "color: #FFFFFF; font-weight: bold; font-size: 12px;"
        )
        unreal_g_layout.addWidget(unreal_logo_lbl)
        unreal_g_layout.addWidget(self.unreal_size_lbl)

        sep2 = QtWidgets.QLabel("│")
        sep2.setStyleSheet("color: #333; font-size: 16px; padding: 0 4px;")
        self.total_lighting_lbl = QtWidgets.QLabel("Lighting Renders  —")
        self.total_lighting_lbl.setStyleSheet(
            "color: #E0E0E0; font-weight: bold; font-size: 12px;"
        )

        summary_layout.addStretch()
        summary_layout.addWidget(houdini_group)
        summary_layout.addWidget(sep1)
        summary_layout.addWidget(unreal_group)
        summary_layout.addWidget(sep2)
        summary_layout.addWidget(self.total_lighting_lbl)
        summary_layout.addStretch()

        self.summary_row.setVisible(False)
        main_layout.addWidget(self.summary_row)

        # ── Search & filter strip (hidden until after scan) ───────────────────
        self.search_strip = QtWidgets.QWidget()
        self.search_strip.setStyleSheet(
            "background-color: #1A1A1A; border: 1px solid #2A2A2A; border-radius: 4px;"
        )
        search_layout = QtWidgets.QHBoxLayout(self.search_strip)
        search_layout.setContentsMargins(10, 6, 10, 6)
        search_layout.setSpacing(8)

        self.search_edit = QtWidgets.QLineEdit()
        self.search_edit.setPlaceholderText("Filter layers…")
        self.search_edit.setFixedHeight(26)
        self.search_edit.setStyleSheet(
            "QLineEdit { background-color: #252525; color: #DCDCDC;"
            " border: 1px solid #3A3A3A; border-radius: 3px;"
            " padding: 2px 8px; font-size: 12px; }"
            "QLineEdit:focus { border-color: #00D2FF; }"
        )

        _sel_btn_ss = (
            "QPushButton { background-color: #003845; color: #00D2FF;"
            " border: 1px solid #005A70; border-radius: 3px; padding: 0 12px;"
            " font-size: 11px; font-weight: bold; }"
            "QPushButton:hover { background-color: #004A5A; }"
            "QPushButton:disabled { background-color: #1E1E1E; color: #444;"
            " border-color: #2A2A2A; }"
        )

        self.select_all_btn = QtWidgets.QPushButton("Select All")
        self.select_all_btn.setFixedHeight(26)
        self.select_all_btn.setStyleSheet(_sel_btn_ss)
        self.select_all_btn.setVisible(True)

        self.select_matched_btn = QtWidgets.QPushButton("Select Matched")
        self.select_matched_btn.setFixedHeight(26)
        self.select_matched_btn.setStyleSheet(_sel_btn_ss)
        self.select_matched_btn.setVisible(False)

        self.select_unmatched_btn = QtWidgets.QPushButton("Select Unmatched")
        self.select_unmatched_btn.setFixedHeight(26)
        self.select_unmatched_btn.setStyleSheet(_sel_btn_ss)
        self.select_unmatched_btn.setVisible(False)

        search_sep = QtWidgets.QLabel("│")
        search_sep.setStyleSheet("color: #333; font-size: 16px;")

        self.pub_toggle_btn = QtWidgets.QPushButton("Include Published")
        self.pub_toggle_btn.setCheckable(True)
        self.pub_toggle_btn.setFixedHeight(26)
        self.pub_toggle_btn.setStyleSheet(
            "QPushButton { background-color: #1A3A1A; color: #558855;"
            " border: 1px solid #2A5A2A; border-radius: 3px; padding: 0 12px;"
            " font-size: 11px; font-weight: bold; }"
            "QPushButton:hover { background-color: #224422; }"
            "QPushButton:checked { background-color: #2A5A2A; color: #88EE88;"
            " border-color: #44AA44; }"
        )

        search_layout.addWidget(self.search_edit, 1)
        search_layout.addWidget(self.select_all_btn)
        search_layout.addWidget(self.select_matched_btn)
        search_layout.addWidget(self.select_unmatched_btn)
        search_layout.addWidget(search_sep)
        search_layout.addWidget(self.pub_toggle_btn)

        self.search_strip.setVisible(False)
        main_layout.addWidget(self.search_strip)

        # ── Data visualization ────────────────────────────────────────────────
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        self.scroll_content = QtWidgets.QWidget()
        self.scroll_content.setStyleSheet("background-color: #141414;")
        self.scroll_layout  = QtWidgets.QVBoxLayout(self.scroll_content)
        self.scroll_layout.setAlignment(QtCore.Qt.AlignmentFlag.AlignTop)
        scroll.setWidget(self.scroll_content)
        main_layout.addWidget(scroll)

        # ── Scan progress banner ───────────────────────────────────────────────
        self._scan_banner = QtWidgets.QLabel("")
        self._scan_banner.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self._scan_banner.setStyleSheet(
            "background-color: #0D1F2D; color: #00D2FF; font-size: 12px;"
            " font-style: italic; padding: 7px;"
            " border-top: 1px solid #1A4A60; border-bottom: 1px solid #1A4A60;"
        )
        self._scan_banner.setVisible(False)
        main_layout.addWidget(self._scan_banner)

        # ── Footer ────────────────────────────────────────────────────────────
        footer = QtWidgets.QHBoxLayout()

        self.status_lbl = QtWidgets.QLabel(
            "Select a project and click Calculate Storage Size."
        )
        self.status_lbl.setStyleSheet("color: #666; font-style: italic;")
        footer.addWidget(self.status_lbl)
        footer.addStretch()

        self.total_lbl = QtWidgets.QLabel("Selected: 0.00 GB")
        self.total_lbl.setStyleSheet(
            "font-weight: bold; color: #00D2FF; margin-right: 20px;"
        )
        footer.addWidget(self.total_lbl)

        self.purge_btn = QtWidgets.QPushButton("CLEANSE SELECTED")
        self.purge_btn.setEnabled(False)
        self.purge_btn.setFixedWidth(220)
        self._set_purge_style(False)
        if not self._is_supe:
            self.purge_btn.setToolTip("View only — only supervisors can purge data")
        dev_lbl = QtWidgets.QLabel(
            '<span style="font-size:9px; color:#3A3A3A; font-style:italic;">developed by </span>'
            '<span style="font-size:12px; color:#555555; font-style:italic;">vinay.b</span>'
        )
        dev_lbl.setTextFormat(QtCore.Qt.TextFormat.RichText)
        dev_lbl.setAlignment(QtCore.Qt.AlignmentFlag.AlignRight)

        purge_col = QtWidgets.QVBoxLayout()
        purge_col.setSpacing(2)
        purge_col.addWidget(self.purge_btn)
        purge_col.addWidget(dev_lbl)
        footer.addLayout(purge_col)

        main_layout.addLayout(footer)

        # ── Connections ───────────────────────────────────────────────────────
        self.proj_combo.currentTextChanged.connect(self.update_sequences)
        self.seq_combo.currentTextChanged.connect(self.update_shots)
        self.scan_btn.clicked.connect(self._on_scan_btn_clicked)
        self.clear_btn.clicked.connect(self._clear_session)
        self.del_log_btn.clicked.connect(self._open_deletion_log)
        self.purge_btn.clicked.connect(self.purge_selected)
        self.date_toggle.toggled.connect(self._on_filter_toggled)
        self.date_combo.currentTextChanged.connect(self._on_date_combo_changed)
        self.keep_n_toggle.toggled.connect(self._on_keep_n_changed)
        self.keep_n_spin.valueChanged.connect(self._on_keep_n_changed)
        self.search_edit.textChanged.connect(self._on_search_changed)
        self.select_all_btn.clicked.connect(self._on_select_all)
        self.select_matched_btn.clicked.connect(self._on_select_matched)
        self.select_unmatched_btn.clicked.connect(self._on_select_unmatched)
        self.pub_toggle_btn.toggled.connect(self._on_pub_toggle)

        self.keep_n_toggle.setChecked(True)   # default on → enables spin, fires _on_keep_n_changed
        self.date_toggle.setChecked(True)     # default on → enables combo, fires _on_filter_toggled
        self.init_projects()

    # ── Button & style helpers ────────────────────────────────────────────────

    def _set_scan_btn_state(self, scanning: bool):
        if scanning:
            self.scan_btn.setText("Cancel Scan")
            self.scan_btn.setStyleSheet(
                "background-color: #550000; color: #FF8888;"
                " border: 1px solid #772222; font-weight: bold; padding: 8px 15px;"
            )
        else:
            self.scan_btn.setText("Calculate Storage Size")
            self.scan_btn.setStyleSheet(
                "background-color: #005A70; color: white; border: none; padding: 8px 15px;"
            )

    def _set_purge_style(self, enabled: bool):
        if enabled:
            self.purge_btn.setStyleSheet("""
                QPushButton { background-color: #661111; color: #FF6666;
                              border: 1px solid #882222; padding: 12px; font-size: 13px; }
                QPushButton:hover { background-color: #882222; }
            """)
        else:
            self.purge_btn.setStyleSheet("""
                QPushButton { background-color: #221111; color: #443333;
                              border: 1px solid #332222; padding: 12px; }
                QPushButton:disabled { background-color: #221111; color: #443333; }
            """)

    def _on_scan_finished(self):
        self._set_scan_btn_state(scanning=False)
        if self.keep_n_toggle.isChecked():
            self._apply_keep_n_to_bars()
        if self.date_toggle.isChecked():
            self._apply_excl_date_to_bars()

    def _on_keep_n_changed(self):
        enabled = self.keep_n_toggle.isChecked()
        self.keep_n_spin.setEnabled(enabled)
        if self._bars:
            self._apply_keep_n_to_bars()

    def _apply_keep_n_to_bars(self):
        enabled = self.keep_n_toggle.isChecked()
        n = self.keep_n_spin.value()
        for bar in self._bars:
            bar.apply_keep_n(enabled, n)
        self.update_selected_total()

    def _apply_excl_date_to_bars(self):
        enabled = self.date_toggle.isChecked()
        cutoff_ts: float | None = None
        if enabled:
            cutoff_ts = self._get_cutoff_timestamp()
        for bar in self._bars:
            bar.apply_excl_date(enabled, cutoff_ts)
        self.update_selected_total()

    def _on_filter_toggled(self):
        self._update_filter_style()
        if not self.date_toggle.isChecked():
            self.custom_date_lbl.setVisible(False)
            self._apply_excl_date_to_bars()
            return
        if self.date_combo.currentText() == "Custom Date":
            if not self._custom_cutoff:
                self._prompt_custom_date()
            else:
                self.custom_date_lbl.setVisible(True)
        self._apply_excl_date_to_bars()

    def _update_filter_style(self):
        active = self.date_toggle.isChecked()
        self.date_combo.setEnabled(active)
        if active:
            self._excl_lbl.setStyleSheet("QLabel { color: #00D2FF; font-weight: bold; font-size: 11px; }")
        else:
            self._excl_lbl.setStyleSheet("QLabel { color: #666; font-size: 11px; }")

    def _on_date_combo_changed(self, text: str):
        if text != "Custom Date":
            self._custom_cutoff = None
            self.custom_date_lbl.setVisible(False)
            if self.date_toggle.isChecked():
                self._apply_excl_date_to_bars()
            return
        if not self.date_toggle.isChecked():
            return
        self._prompt_custom_date()

    # ── Search / filter strip handlers ────────────────────────────────────────

    def _on_search_changed(self, text: str):
        has_text = bool(text.strip())
        self.select_all_btn.setVisible(not has_text)
        self.select_matched_btn.setVisible(has_text)
        self.select_unmatched_btn.setVisible(has_text)
        if not has_text:
            self.select_all_btn.setText("Select All")
        for bar in self._bars:
            bar.filter_layers(text)

    def _on_select_all(self):
        if self.select_all_btn.text() == "Select All":
            for bar in self._bars:
                bar.select_matching_layers("")
            self.select_all_btn.setText("Deselect All")
        else:
            for bar in self._bars:
                bar.deselect_matching_layers("")
            self.select_all_btn.setText("Select All")
        self.update_selected_total()

    def _on_select_matched(self):
        text = self.search_edit.text()
        for bar in self._bars:
            bar.select_matching_layers(text)
        self.update_selected_total()

    def _on_select_unmatched(self):
        text = self.search_edit.text()
        for bar in self._bars:
            bar.select_unmatched_layers(text)
        self.update_selected_total()

    def _on_pub_toggle(self, checked: bool):
        self.pub_toggle_btn.setText(
            "Published Included ✓" if checked else "Include Published"
        )
        for bar in self._bars:
            bar.set_publish_include_all(checked)
        self.update_selected_total()

    def _prompt_custom_date(self):
        dt = self._pick_custom_datetime()
        if dt:
            self._custom_cutoff = dt
            self.custom_date_lbl.setText(dt.strftime("%d %b %Y  %H:%M"))
            self.custom_date_lbl.setVisible(True)
            self._apply_excl_date_to_bars()
        else:
            self.date_combo.blockSignals(True)
            self.date_combo.setCurrentIndex(0)
            self.date_combo.blockSignals(False)
            self._custom_cutoff = None
            self.custom_date_lbl.setVisible(False)
            self._apply_excl_date_to_bars()

    # ── Dropdown population ───────────────────────────────────────────────────

    def init_projects(self):
        self.proj_combo.clear()
        if not os.path.exists(self.root_path):
            self.status_lbl.setText(f"Error: {self.root_path} not found.")
            return
        projects = sorted(
            d for d in os.listdir(self.root_path)
            if os.path.isdir(os.path.join(self.root_path, d))
        )
        self.proj_combo.addItems(projects)

    def update_sequences(self, project: str):
        self.seq_combo.clear()
        self.shot_combo.clear_shots()
        self._refresh_pills()
        if not project:
            return
        seq_path = os.path.join(self.root_path, project, "Production", "Shots")
        if os.path.exists(seq_path):
            seqs = sorted(
                d for d in os.listdir(seq_path)
                if os.path.isdir(os.path.join(seq_path, d))
            )
            self.seq_combo.addItem(ALL_SEQUENCES)
            self.seq_combo.addItems(seqs)

    def update_shots(self, sequence: str):
        self.shot_combo.clear_shots()
        self._refresh_pills()
        if not sequence or sequence == ALL_SEQUENCES:
            return
        shot_path = os.path.join(
            self.root_path, self.proj_combo.currentText(),
            "Production", "Shots", sequence
        )
        if not os.path.isdir(shot_path):
            return
        shots = sorted(
            d for d in os.listdir(shot_path)
            if os.path.isdir(os.path.join(shot_path, d))
        )
        for shot_name in shots:
            self.shot_combo.add_shot(shot_name)

    # ── Scan ──────────────────────────────────────────────────────────────────

    def _on_scan_btn_clicked(self):
        if self._worker and self._worker.isRunning():
            self._worker.cancel()
            self.status_lbl.setText("Cancelling…")
        else:
            self.start_scan()

    def _get_checked_shots(self) -> list[str]:
        return self.shot_combo.checked_items()

    def _select_all_shots(self):
        self.shot_combo.select_all()

    def _select_no_shots(self):
        self.shot_combo.select_none()

    def _refresh_pills(self):
        while self._pills_layout.count() > 1:
            item = self._pills_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        checked = self._get_checked_shots()
        for shot_name in checked:
            pill = QtWidgets.QPushButton(f"{shot_name}  ×")
            pill.setFixedHeight(20)
            pill.setStyleSheet(
                "QPushButton { background-color: #003D4D; border: 1px solid #00D2FF;"
                " border-radius: 9px; color: #00D2FF; font-size: 11px;"
                " padding: 0 8px; font-weight: normal; }"
                "QPushButton:hover { background-color: #005A70; }"
            )
            pill.clicked.connect(lambda _=False, s=shot_name: self._remove_shot(s))
            self._pills_layout.insertWidget(self._pills_layout.count() - 1, pill)
        self._pills_widget.setVisible(bool(checked))

        # Repopulate artist list whenever shot selection changes
        has_shots = bool(checked)
        self._populate_artist_menu()   # always refresh from current shots
        self.artist_cb.setEnabled(has_shots)
        if not has_shots:
            self.artist_cb.blockSignals(True)
            self.artist_cb.setChecked(False)
            self.artist_cb.blockSignals(False)
            self.artist_btn.setEnabled(False)
        else:
            # dropdown only active when checkbox is ticked
            self.artist_btn.setEnabled(self.artist_cb.isChecked())

    def _remove_shot(self, shot_name: str):
        model = self.shot_combo._model
        for i in range(model.rowCount()):
            if model.item(i).text() == shot_name:
                model.item(i).setCheckState(QtCore.Qt.CheckState.Unchecked)
                break
        self.shot_combo._update_text()
        self._refresh_pills()

    # ── Artist filter ──────────────────────────────────────────────────────────

    def _on_artist_cb_toggled(self, checked: bool):
        self.artist_btn.setEnabled(checked and bool(self._get_checked_shots()))
        self._artist_pills_widget.setVisible(checked and bool(self._get_checked_artists()))

    def _populate_artist_menu(self):
        """Scan lighting/Houdini/ folders for all checked shots and populate menu."""
        previously_checked = set(self._get_checked_artists())
        self.artist_menu.clear()
        project = self.proj_combo.currentText()
        sequence = self.seq_combo.currentText()
        if not project or not sequence:
            return

        artist_names: set[str] = set()
        for shot_name in self._get_checked_shots():
            houdini_path = os.path.join(
                self.root_path, project, "Production", "Shots",
                sequence, shot_name, "lighting", "Houdini"
            )
            if os.path.isdir(houdini_path):
                try:
                    with os.scandir(houdini_path) as it:
                        for entry in it:
                            if entry.is_dir():
                                artist_names.add(entry.name)
                except PermissionError:
                    pass

        # All / None actions
        all_action = QtGui.QAction("All", self)
        all_action.triggered.connect(self._select_all_artists)
        self.artist_menu.addAction(all_action)

        none_action = QtGui.QAction("None", self)
        none_action.triggered.connect(self._select_no_artists)
        self.artist_menu.addAction(none_action)

        if artist_names:
            self.artist_menu.addSeparator()
            for name in sorted(artist_names):
                wa = QtWidgets.QWidgetAction(self.artist_menu)
                cb = QtWidgets.QCheckBox(name)
                cb.setChecked(name in previously_checked)
                cb.setStyleSheet("QCheckBox { color: #CCCCCC; padding: 3px 8px; }")
                cb.toggled.connect(lambda _=False, n=name: self._on_artist_cb_changed(n))
                wa.setDefaultWidget(cb)
                self.artist_menu.addAction(wa)

        self._update_artist_btn_text()
        self._refresh_artist_pills()

    def _show_artist_menu(self):
        pos = self.artist_btn.mapToGlobal(
            QtCore.QPoint(0, self.artist_btn.height())
        )
        self.artist_menu.exec(pos)

    def _get_checked_artists(self) -> list[str]:
        result = []
        for action in self.artist_menu.actions():
            if isinstance(action, QtWidgets.QWidgetAction):
                cb = action.defaultWidget()
                if isinstance(cb, QtWidgets.QCheckBox) and cb.isChecked():
                    result.append(cb.text())
        return result

    def _select_all_artists(self):
        for action in self.artist_menu.actions():
            if isinstance(action, QtWidgets.QWidgetAction):
                cb = action.defaultWidget()
                if isinstance(cb, QtWidgets.QCheckBox):
                    cb.blockSignals(True)
                    cb.setChecked(True)
                    cb.blockSignals(False)
        self._update_artist_btn_text()
        self._refresh_artist_pills()

    def _select_no_artists(self):
        for action in self.artist_menu.actions():
            if isinstance(action, QtWidgets.QWidgetAction):
                cb = action.defaultWidget()
                if isinstance(cb, QtWidgets.QCheckBox):
                    cb.blockSignals(True)
                    cb.setChecked(False)
                    cb.blockSignals(False)
        self._update_artist_btn_text()
        self._refresh_artist_pills()

    def _on_artist_cb_changed(self, _name: str):
        self._update_artist_btn_text()
        self._refresh_artist_pills()

    def _update_artist_btn_text(self):
        checked = self._get_checked_artists()
        if not checked:
            self.artist_btn.setText("——  ▼")
        elif len(checked) == 1:
            self.artist_btn.setText(f"{checked[0]}  ▼")
        else:
            self.artist_btn.setText(f"{len(checked)} artists  ▼")

    def _refresh_artist_pills(self):
        while self._artist_pills_layout.count() > 1:
            item = self._artist_pills_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        checked = self._get_checked_artists()
        for name in checked:
            pill = QtWidgets.QPushButton(f"{name}  ×")
            pill.setFixedHeight(20)
            pill.setStyleSheet(
                "QPushButton { background-color: #1A3020; border: 1px solid #00AA66;"
                " border-radius: 9px; color: #00DD88; font-size: 11px;"
                " padding: 0 8px; }"
                "QPushButton:hover { background-color: #254030; }"
            )
            pill.clicked.connect(lambda _=False, n=name: self._remove_artist(n))
            self._artist_pills_layout.insertWidget(
                self._artist_pills_layout.count() - 1, pill
            )
        visible = bool(checked) and self.artist_cb.isChecked()
        self._artist_pills_widget.setVisible(visible)

    def _remove_artist(self, name: str):
        for action in self.artist_menu.actions():
            if isinstance(action, QtWidgets.QWidgetAction):
                cb = action.defaultWidget()
                if isinstance(cb, QtWidgets.QCheckBox) and cb.text() == name:
                    cb.blockSignals(True)
                    cb.setChecked(False)
                    cb.blockSignals(False)
                    break
        self._update_artist_btn_text()
        self._refresh_artist_pills()

    def _clear_artist_selection(self, rebuild_menu: bool = True):
        """Uncheck all artists and optionally clear the menu entirely."""
        if rebuild_menu:
            self.artist_menu.clear()
            self.artist_btn.setText("——  ▼")
        else:
            self._select_no_artists()
        while self._artist_pills_layout.count() > 1:
            item = self._artist_pills_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self._artist_pills_widget.setVisible(False)

    def _resolve_scan(self) -> tuple[str, str, str] | None:
        project = self.proj_combo.currentText()
        if not project:
            return None

        shots_root = os.path.join(self.root_path, project, "Production", "Shots")
        sequence   = self.seq_combo.currentText()
        checked    = self._get_checked_shots()

        if not sequence or sequence == ALL_SEQUENCES:
            return ("sequence", shots_root, f"Project: {project}  —  Sequence Overview")

        if not checked:
            return ("shot", os.path.join(shots_root, sequence),
                    f"Sequence: {sequence}  —  Shot Overview")

        if len(checked) == 1:
            shot = checked[0]
            return ("artist",
                    os.path.join(shots_root, sequence, shot, "lighting", "Houdini"),
                    f"Shot: {shot}  —  Artist Breakdown")

        return ("multi",
                shots_root,
                f"Sequence: {sequence}  —  {len(checked)} Shots Selected")

    def start_scan(self):
        resolved = self._resolve_scan()
        if resolved is None:
            self.status_lbl.setText("Select at least a Project first.")
            return

        scan_level, base_path, label = resolved
        self.clear_bars()
        self._scan_level = scan_level
        self.level_lbl.setText(label)
        self.status_lbl.setText("Scanning…")
        self._set_scan_btn_state(scanning=True)

        shot_paths = None
        if scan_level == "multi":
            sequence   = self.seq_combo.currentText()
            shots_root = os.path.join(
                self.root_path, self.proj_combo.currentText(), "Production", "Shots"
            )
            shot_paths = [
                (s, os.path.join(shots_root, sequence, s, "lighting", "Houdini"))
                for s in self._get_checked_shots()
            ]
            self._scanning = True
            self._scan_total = len(shot_paths)
            self._scan_done = 0
            self._scan_banner.setText(f"Scanning…  (0 / {self._scan_total})")
            self._scan_banner.setVisible(True)

        artist_filter: set[str] | None = None
        if self.artist_cb.isChecked():
            checked_artists = self._get_checked_artists()
            if checked_artists:
                artist_filter = set(checked_artists)

        self._worker = ScanWorker(scan_level, base_path, None,
                                  shot_paths=shot_paths,
                                  artist_filter=artist_filter)
        self._worker.finished.connect(self._on_scan_finished)
        self._worker.result_ready.connect(self.on_scan_complete)
        self._worker.unreal_ready.connect(self.on_unreal_complete)
        self._worker.combined_ready.connect(self.on_combined_complete)
        self._worker.shot_houdini_ready.connect(self.on_shot_houdini_complete)
        self._worker.shot_unreal_ready.connect(self.on_shot_unreal_complete)
        self._worker.progress.connect(self.status_lbl.setText)
        self._worker.error.connect(lambda msg: self.status_lbl.setText(f"Error: {msg}"))
        self._worker.cancelled.connect(lambda: self.status_lbl.setText("Scan cancelled."))
        self._worker.publish_log_missing.connect(self._on_publish_log_missing)
        self._worker.start()

    def on_scan_complete(self, results: list):
        if self._scan_level == "multi":
            total = self._houdini_total_gb + self._unreal_total_gb
            self.status_lbl.setText(
                f"Scan complete — {len(self._shot_sections)} shot(s), "
                f"{total:.2f} GB total."
            )
            self._scanning = False
            self._scan_banner.setVisible(False)
            for gb_lbl, content, content_layout, toggle_btn in self._shot_sections.values():
                toggle_btn.setEnabled(True)
            return

        selectable = (self._scan_level == "artist")

        if selectable:
            self._add_section_header("HOUDINI")

        if not results:
            empty_lbl = QtWidgets.QLabel("  No Houdini preview renders found.")
            empty_lbl.setStyleSheet(
                "color: #444; font-style: italic; font-size: 12px; padding: 8px;"
            )
            self.scroll_layout.addWidget(empty_lbl)
            if not selectable:
                self.status_lbl.setText(
                    "No render data found (or all excluded by date filter)."
                )
            self._houdini_total_gb = 0.0
            self._update_size_summary()
            return

        max_gb = results[0][1]

        for name, size_gb, path, layers, categories in results:
            bar = StorageBar(
                name, size_gb, max_gb, path,
                selectable=selectable,
                layers=layers,
                categories=categories,
                cutoff_date=None,
            )
            if selectable:
                bar.checkbox_changed.connect(self.update_selected_total)
            self.scroll_layout.addWidget(bar)
            self._bars.append(bar)

        self._houdini_total_gb = sum(r[1] for r in results)
        noun = {"sequence": "sequence(s)", "shot": "shot(s)",
                "artist":   "artist(s)"}[self._scan_level]
        self.status_lbl.setText(
            f"Scan complete — {len(results)} {noun}, "
            f"{self._houdini_total_gb:.2f} GB total."
        )
        self._update_size_summary()
        if selectable:
            self.search_strip.setVisible(True)

    def on_unreal_complete(self, results: list):
        self._add_section_header("UNREAL")
        self._unreal_total_gb = sum(r[1] for r in results)
        self._update_size_summary()

        if not results:
            empty_lbl = QtWidgets.QLabel("  No Unreal render data found for this shot.")
            empty_lbl.setStyleSheet(
                "color: #444; font-style: italic; font-size: 12px; padding: 8px;"
            )
            self.scroll_layout.addWidget(empty_lbl)
        else:
            max_gb = results[0][1]
            for name, size_gb, path, max_ver in results:
                bar = StorageBar(
                    name, size_gb, max_gb, path,
                    selectable=True,
                    version=max_ver,
                    direct_purge=True,
                )
                bar.checkbox_changed.connect(self.update_selected_total)
                self.scroll_layout.addWidget(bar)
                self._bars.append(bar)

        total = self._houdini_total_gb + self._unreal_total_gb
        self.status_lbl.setText(f"Scan complete — {total:.2f} GB total.")

    def on_combined_complete(self, results: list):
        self._houdini_total_gb = sum(r[2] for r in results)
        self._unreal_total_gb  = sum(r[3] for r in results)
        self._update_size_summary()

        if not results:
            empty_lbl = QtWidgets.QLabel("  No render data found.")
            empty_lbl.setStyleSheet(
                "color: #444; font-style: italic; font-size: 12px; padding: 8px;"
            )
            self.scroll_layout.addWidget(empty_lbl)
            self.status_lbl.setText("No render data found.")
            return

        max_gb = results[0][1]
        for name, total_gb, houdini_gb, unreal_gb, shot_path, unreal_path in results:
            bar = StorageBar(
                name, total_gb, max_gb, shot_path,
                selectable=True,
                houdini_gb=houdini_gb,
                unreal_gb=unreal_gb,
                unreal_path=unreal_path,
            )
            bar.checkbox_changed.connect(self.update_selected_total)
            self.scroll_layout.addWidget(bar)
            self._bars.append(bar)

        total = self._houdini_total_gb + self._unreal_total_gb
        self.status_lbl.setText(
            f"Scan complete — {len(results)} shot(s), {total:.2f} GB total."
        )

    def _add_shot_section(self, shot_name: str):
        """Add a collapsible shot header + content container. Stores refs in _shot_sections."""
        self.scroll_layout.addSpacing(6)
        header = QtWidgets.QWidget()
        header.setObjectName("shotHeader")
        header.setStyleSheet(
            "QWidget#shotHeader { background-color: #1E2530; border-radius: 4px; }"
        )
        h_layout = QtWidgets.QHBoxLayout(header)
        h_layout.setContentsMargins(8, 4, 8, 4)
        h_layout.setSpacing(6)

        toggle_btn = QtWidgets.QPushButton("+")
        toggle_btn.setFixedSize(22, 20)
        toggle_btn.setStyleSheet(
            "QPushButton { color: #FFFFFF; font-size: 13px; font-weight: bold;"
            " background-color: #2A3A4A; border: 1px solid #4A6080; border-radius: 3px;"
            " padding: 0; }"
            "QPushButton:hover { background-color: #3A5A70; border-color: #00D2FF; }"
            "QPushButton:pressed { background-color: #1A2A35; }"
        )

        name_lbl = QtWidgets.QLabel(shot_name)
        name_lbl.setStyleSheet(
            "color: #FFFFFF; font-weight: bold; font-size: 13px;"
            " background: transparent;"
        )

        gb_lbl = QtWidgets.QLabel("scanning…")
        gb_lbl.setStyleSheet(
            "color: #AAAAAA; font-size: 11px; font-style: italic; background: transparent;"
        )

        h_layout.addWidget(toggle_btn)
        h_layout.addSpacing(4)
        h_layout.addWidget(name_lbl)
        h_layout.addStretch()
        h_layout.addWidget(gb_lbl)

        content = QtWidgets.QWidget()
        content.setStyleSheet("background-color: #141414;")
        content_layout = QtWidgets.QVBoxLayout(content)
        content_layout.setContentsMargins(12, 0, 0, 8)
        content_layout.setSpacing(2)
        content.setVisible(False)
        toggle_btn.setEnabled(not self._scanning)

        def _toggle():
            visible = not content.isVisible()
            content.setVisible(visible)
            toggle_btn.setText("-" if visible else "+")
        toggle_btn.clicked.connect(_toggle)

        self.scroll_layout.addWidget(header)
        self.scroll_layout.addWidget(content)
        self._shot_sections[shot_name] = (gb_lbl, content, content_layout, toggle_btn)
        self._shot_gb[shot_name] = 0.0

    def on_shot_houdini_complete(self, shot_name: str, results: list):
        if shot_name not in self._shot_sections:
            self._add_shot_section(shot_name)
            self._scan_done += 1
            self._scan_banner.setText(
                f"Scanning {shot_name}…  ({self._scan_done} / {self._scan_total})"
            )
        gb_lbl, content, content_layout, _tb = self._shot_sections[shot_name]

        self._add_section_header("HOUDINI", content_layout)

        if not results:
            af = self._worker.artist_filter if self._worker else None
            if af:
                names = ", ".join(sorted(af))
                msg = f"  No data for artist: {names}"
                style = "color: #667766; font-style: italic; font-size: 12px; padding: 6px;"
            else:
                msg = "  No Houdini preview renders found."
                style = "color: #444; font-style: italic; font-size: 12px; padding: 6px;"
            empty = QtWidgets.QLabel(msg)
            empty.setStyleSheet(style)
            content_layout.addWidget(empty)
        else:
            max_gb = results[0][1]
            for name, size_gb, path, layers, categories in results:
                bar = StorageBar(name, size_gb, max_gb, path,
                                 selectable=True, layers=layers, categories=categories)
                bar.checkbox_changed.connect(self.update_selected_total)
                content_layout.addWidget(bar)
                self._bars.append(bar)

        self._houdini_total_gb += sum(r[1] for r in results)
        self._shot_gb[shot_name] += sum(r[1] for r in results)
        gb_lbl.setText(f"{self._shot_gb[shot_name]:.2f} GB")
        self._update_size_summary()
        if not self.search_strip.isVisible():
            self.search_strip.setVisible(True)

    def on_shot_unreal_complete(self, shot_name: str, results: list):
        if shot_name not in self._shot_sections:
            self._add_shot_section(shot_name)
        gb_lbl, content, content_layout, _tb = self._shot_sections[shot_name]

        self._add_section_header("UNREAL", content_layout)

        if not results:
            empty = QtWidgets.QLabel("  No Unreal render data found.")
            empty.setStyleSheet(
                "color: #444; font-style: italic; font-size: 12px; padding: 6px;"
            )
            content_layout.addWidget(empty)
        else:
            max_gb = results[0][1]
            for name, size_gb, path, max_ver in results:
                bar = StorageBar(name, size_gb, max_gb, path,
                                 selectable=True, version=max_ver, direct_purge=True)
                bar.checkbox_changed.connect(self.update_selected_total)
                content_layout.addWidget(bar)
                self._bars.append(bar)

        self._unreal_total_gb += sum(r[1] for r in results)
        self._shot_gb[shot_name] += sum(r[1] for r in results)
        gb_lbl.setText(f"{self._shot_gb[shot_name]:.2f} GB")
        self._update_size_summary()

    def _add_section_header(self, text: str,
                             target_layout: QtWidgets.QVBoxLayout | None = None):
        target = target_layout or self.scroll_layout
        container = QtWidgets.QWidget()
        container.setStyleSheet("background-color: #1A1A1A;")
        layout = QtWidgets.QHBoxLayout(container)
        layout.setContentsMargins(5, 10, 5, 4)

        line_l = QtWidgets.QFrame()
        line_l.setFrameShape(QtWidgets.QFrame.Shape.HLine)
        line_l.setStyleSheet("color: #2A2A2A;")

        lbl = QtWidgets.QLabel(text)
        lbl.setStyleSheet(
            "color: #555; font-size: 10px; font-weight: bold;"
            " letter-spacing: 3px; padding: 0 10px;"
        )
        lbl.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)

        line_r = QtWidgets.QFrame()
        line_r.setFrameShape(QtWidgets.QFrame.Shape.HLine)
        line_r.setStyleSheet("color: #2A2A2A;")

        layout.addWidget(line_l, 1)
        layout.addWidget(lbl)
        layout.addWidget(line_r, 1)
        target.addWidget(container)

    def _update_size_summary(self):
        self.houdini_size_lbl.setText(
            f"Renders:  {self._houdini_total_gb:.2f} GB"
        )
        self.unreal_size_lbl.setText(
            f"Renders:  {self._unreal_total_gb:.2f} GB"
        )
        total = self._houdini_total_gb + self._unreal_total_gb
        self.total_lighting_lbl.setText(f"Lighting Renders  {total:.2f} GB")
        self.summary_row.setVisible(True)

    # ── Selection & totals ────────────────────────────────────────────────────

    def update_selected_total(self):
        selected_gb = sum(b.effective_gb() for b in self._bars)
        self.total_lbl.setText(f"Selected: {selected_gb:.2f} GB")
        enabled = (
            self._is_supe
            and selected_gb > 0
            and self._scan_level in ("artist", "multi")
        )
        self.purge_btn.setEnabled(enabled)
        self._set_purge_style(enabled)

    def clear_bars(self):
        self._bars.clear()
        self._shot_sections.clear()
        self._shot_gb.clear()
        for i in reversed(range(self.scroll_layout.count())):
            widget = self.scroll_layout.itemAt(i).widget()
            if widget:
                widget.setParent(None)
        self.total_lbl.setText("Selected: 0.00 GB")
        self.purge_btn.setEnabled(False)
        self._set_purge_style(False)
        self._houdini_total_gb = 0.0
        self._unreal_total_gb  = 0.0
        self.summary_row.setVisible(False)
        self.search_strip.setVisible(False)
        self.search_edit.blockSignals(True)
        self.search_edit.clear()
        self.search_edit.blockSignals(False)
        self.pub_toggle_btn.blockSignals(True)
        self.pub_toggle_btn.setChecked(False)
        self.pub_toggle_btn.setText("Include Published")
        self.pub_toggle_btn.blockSignals(False)
        self.select_matched_btn.setEnabled(False)
        self.select_matched_btn.setText("Select Matched")

    def _clear_session(self):
        if self._worker and self._worker.isRunning():
            self._worker.cancel()
            self._worker = None
        self.clear_bars()
        self._scan_level    = "artist"
        self._custom_cutoff = None
        self.level_lbl.setText("")
        self.artist_cb.blockSignals(True)
        self.artist_cb.setChecked(False)
        self.artist_cb.setEnabled(False)
        self.artist_cb.blockSignals(False)
        self.artist_btn.setEnabled(False)
        self._clear_artist_selection(rebuild_menu=True)
        self.date_toggle.blockSignals(True)
        self.date_toggle.setChecked(False)
        self.date_toggle.blockSignals(False)
        self.date_combo.setCurrentIndex(0)
        self.date_combo.setEnabled(False)
        self.custom_date_lbl.setVisible(False)
        self._update_filter_style()
        self._set_scan_btn_state(scanning=False)
        self.status_lbl.setText("Select a project and click Calculate Storage Size.")
        self.init_projects()

    def _open_deletion_log(self):
        dlg = DeletionLogDialog(self)
        dlg.exec()

    # ── Date filter ───────────────────────────────────────────────────────────

    def _get_cutoff_date(self) -> datetime.datetime | None:
        if not self.date_toggle.isChecked():
            return None
        option = self.date_combo.currentText()
        now = datetime.datetime.now()
        if option == "2 Weeks":
            return now - datetime.timedelta(weeks=2)
        if option == "1 Month":
            return now - datetime.timedelta(days=30)
        if self._custom_cutoff:
            return self._custom_cutoff
        result = self._pick_custom_datetime()
        if result:
            self._custom_cutoff = result
        return result

    def _get_cutoff_timestamp(self) -> float | None:
        option = self.date_combo.currentText()
        now = datetime.datetime.now()
        if option == "2 Weeks":
            return (now - datetime.timedelta(weeks=2)).timestamp()
        if option == "1 Month":
            return (now - datetime.timedelta(days=30)).timestamp()
        if self._custom_cutoff:
            return self._custom_cutoff.timestamp()
        return None

    def _pick_custom_datetime(self) -> datetime.datetime | None:
        dlg = QtWidgets.QDialog(self)
        dlg.setWindowTitle("Select Cutoff Date & Time")
        dlg.setMinimumWidth(340)
        dlg.setStyleSheet("""
            QDialog { background-color: #1A1A1A; color: #DCDCDC; }
            QCalendarWidget { background-color: #2D2D2D; color: #DCDCDC; }
            QCalendarWidget QWidget { background-color: #2D2D2D; color: #DCDCDC; }
            QCalendarWidget QAbstractItemView {
                background-color: #2D2D2D; color: #DCDCDC;
                selection-background-color: #005A70; selection-color: white;
            }
            QCalendarWidget QToolButton { color: #00D2FF; background-color: #2D2D2D; }
            QCalendarWidget QMenu       { background-color: #2D2D2D; color: #DCDCDC; }
            QCalendarWidget QSpinBox    { background-color: #2D2D2D; color: #DCDCDC; }
            QTimeEdit {
                background-color: #2D2D2D; color: #00D2FF;
                border: 1px solid #444; padding: 5px 26px 5px 5px;
                border-radius: 3px; font-size: 14px;
            }
            QTimeEdit::up-button {
                subcontrol-origin: border; subcontrol-position: top right;
                width: 22px; height: 14px;
                background-color: #3A3A3A;
                border-left: 1px solid #555; border-bottom: 1px solid #444;
                border-top-right-radius: 3px;
            }
            QTimeEdit::up-button:hover   { background-color: #005A70; }
            QTimeEdit::up-button:pressed { background-color: #007A90; }
            QTimeEdit::down-button {
                subcontrol-origin: border; subcontrol-position: bottom right;
                width: 22px; height: 14px;
                background-color: #3A3A3A;
                border-left: 1px solid #555;
                border-bottom-right-radius: 3px;
            }
            QTimeEdit::down-button:hover   { background-color: #005A70; }
            QTimeEdit::down-button:pressed { background-color: #007A90; }
            QLabel { color: #888; font-size: 11px; margin-top: 4px; }
            QDialogButtonBox QPushButton { padding: 6px 18px; }
        """)

        layout = QtWidgets.QVBoxLayout(dlg)
        layout.setSpacing(8)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.addWidget(QtWidgets.QLabel("Exclude renders modified after:"))

        ref = self._custom_cutoff if self._custom_cutoff else datetime.datetime.now()

        cal = QtWidgets.QCalendarWidget()
        cal.setSelectedDate(QtCore.QDate(ref.year, ref.month, ref.day))
        cal.setGridVisible(True)
        cal.setMinimumHeight(220)
        layout.addWidget(cal)

        time_row = QtWidgets.QHBoxLayout()
        time_lbl = QtWidgets.QLabel("Time:")
        time_lbl.setStyleSheet("color: #888; font-size: 12px;")
        time_row.addWidget(time_lbl)

        time_edit = QtWidgets.QTimeEdit()
        time_edit.setTime(QtCore.QTime(ref.hour, ref.minute, ref.second))
        time_edit.setDisplayFormat("HH:mm:ss")
        time_edit.setButtonSymbols(
            QtWidgets.QAbstractSpinBox.ButtonSymbols.UpDownArrows
        )
        time_edit.setFixedWidth(130)
        time_row.addWidget(time_edit)
        time_row.addStretch()
        layout.addLayout(time_row)

        btns = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.StandardButton.Ok |
            QtWidgets.QDialogButtonBox.StandardButton.Cancel
        )
        btns.accepted.connect(dlg.accept)
        btns.rejected.connect(dlg.reject)
        layout.addWidget(btns)

        if dlg.exec() == QtWidgets.QDialog.DialogCode.Accepted:
            qd = cal.selectedDate()
            qt = time_edit.time()
            return datetime.datetime(
                qd.year(), qd.month(), qd.day(),
                qt.hour(), qt.minute(), qt.second()
            )
        return None

    # ── Purge ─────────────────────────────────────────────────────────────────

    def purge_selected(self):
        targets: list[tuple[str, float, set | None, dict]] = []
        for b in self._bars:
            targets.extend(b.purge_paths())

        if not targets:
            return

        total_gb = sum(t[1] for t in targets)

        # For each version-selective target, scan the layer folder to find all dirs to delete
        # (includes unpublished versions not tracked in ver_gb_map)
        del_versions_per_target: list[list[str] | None] = []
        for layer_path, _, skip, _ in targets:
            if skip is not None:
                try:
                    dirs = sorted(
                        e.name for e in os.scandir(layer_path)
                        if e.is_dir() and re.match(r'^v\d+$', e.name, re.IGNORECASE)
                    )
                except OSError:
                    dirs = []
                skip_lower = {s.lower() for s in skip}
                del_versions_per_target.append([v for v in dirs if v.lower() not in skip_lower])
            else:
                del_versions_per_target.append(None)

        # Build grouped display: layer path once, then all version folders to delete + GB
        path_lines: list[str] = []
        folder_count = 0
        for (layer_path, layer_gb, skip, _), del_vers in zip(targets, del_versions_per_target):
            clean = layer_path.replace("\\", "/")
            if path_lines:
                path_lines.append("")
            if del_vers:
                folder_count += len(del_vers)
                path_lines.append(clean)
                path_lines.append(f"    {', '.join(del_vers)}    ({layer_gb:.2f} GB)")
            else:
                folder_count += 1
                path_lines.append(f"{clean}    ({layer_gb:.2f} GB)")

        # ── Custom confirm dialog ─────────────────────────────────────────────
        dlg = QtWidgets.QDialog(self)
        dlg.setWindowTitle("Confirm Cleanse")
        dlg.setMinimumWidth(560)
        dlg.setMinimumHeight(420)
        dlg.resize(1000, 520)
        dlg.setStyleSheet("""
            QDialog { background-color: #1E1E1E; color: #DCDCDC; }
            QLabel  { color: #DCDCDC; font-size: 12px; }
            QTextEdit, QPlainTextEdit {
                background-color: #141414; color: #CCCCCC;
                border: 1px solid #3A3A3A; border-radius: 3px;
                font-family: 'Consolas', monospace; font-size: 11px;
            }
            QPushButton {
                background-color: #2D2D2D; color: #DCDCDC;
                border: 1px solid #444; border-radius: 3px; padding: 5px 16px;
            }
            QPushButton:hover { background-color: #3A3A3A; }
            QPushButton#confirm_btn {
                background-color: #5A1A1A; color: #FF8888;
                border: 1px solid #883333;
            }
            QPushButton#confirm_btn:hover { background-color: #6A2A2A; }
        """)

        vlay = QtWidgets.QVBoxLayout(dlg)
        vlay.setSpacing(10)
        vlay.setContentsMargins(16, 14, 16, 14)

        # Warning header
        warn_lbl = QtWidgets.QLabel(
            f"<b style='color:#FF6666'>&#x26A0;  You are about to permanently delete "
            f"{folder_count} folder(s) totalling {total_gb:.2f} GB.</b>"
            f"<br><span style='color:#888'>This cannot be undone.</span>"
        )
        warn_lbl.setTextFormat(QtCore.Qt.TextFormat.RichText)
        warn_lbl.setWordWrap(True)
        vlay.addWidget(warn_lbl)

        # Comment section
        comment_lbl = QtWidgets.QLabel("Comment  <span style='color:#666'>(optional)</span>")
        comment_lbl.setTextFormat(QtCore.Qt.TextFormat.RichText)
        vlay.addWidget(comment_lbl)
        comment_edit = QtWidgets.QTextEdit()
        comment_edit.setFixedHeight(64)
        comment_edit.setPlaceholderText("Why is this being deleted? (leave blank if not needed)")
        vlay.addWidget(comment_edit)

        # Paths list
        paths_lbl = QtWidgets.QLabel("Paths to be deleted:")
        vlay.addWidget(paths_lbl)
        paths_view = QtWidgets.QPlainTextEdit()
        paths_view.setReadOnly(True)
        paths_view.setMinimumHeight(160)
        paths_view.setPlainText("\n".join(path_lines))
        vlay.addWidget(paths_view)

        # Buttons
        btn_row = QtWidgets.QHBoxLayout()
        btn_row.addStretch()
        cancel_btn  = QtWidgets.QPushButton("Cancel")
        confirm_btn = QtWidgets.QPushButton("Confirm Delete")
        confirm_btn.setObjectName("confirm_btn")
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(confirm_btn)
        vlay.addLayout(btn_row)

        cancel_btn.clicked.connect(dlg.reject)
        confirm_btn.clicked.connect(dlg.accept)

        if dlg.exec() != QtWidgets.QDialog.DialogCode.Accepted:
            return

        comment = comment_edit.toPlainText().strip()
        self._write_log(targets, total_gb, comment, del_versions_per_target)

        empty_dir = tempfile.mkdtemp(prefix="SM_empty_")

        self._purge_dlg = QtWidgets.QProgressDialog(
            "Preparing…", None, 0, len(targets), self
        )
        self._purge_dlg.setWindowTitle("Cleansing Data")
        self._purge_dlg.setWindowModality(QtCore.Qt.WindowModality.WindowModal)
        self._purge_dlg.setMinimumDuration(0)
        self._purge_dlg.setAutoClose(False)
        self._purge_dlg.setAutoReset(False)
        self._purge_dlg.setMinimumWidth(460)
        self._purge_dlg.setStyleSheet("""
            QProgressDialog { background-color: #1A1A1A; color: #DCDCDC; }
            QLabel { color: #DCDCDC; font-size: 13px; padding: 6px; }
            QProgressBar {
                border: 1px solid #111; border-radius: 5px;
                background-color: #222; text-align: center; color: #FFF; font-weight: bold;
            }
            QProgressBar::chunk {
                background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 #661111, stop:1 #AA3333);
                border-radius: 4px;
            }
        """)
        self._purge_dlg.show()

        self._purge_worker = PurgeWorker(targets, empty_dir)
        self._purge_worker.progress.connect(self._on_purge_progress)
        self._purge_worker.purge_done.connect(self._on_purge_done)
        self._purge_worker.purge_error.connect(self._on_purge_error)
        self._purge_worker.start()

    def _on_publish_log_missing(self):
        QtWidgets.QMessageBox.warning(
            self,
            "Publish Log Not Found",
            "publishLog.JSON was not found for this shot.\n\n"
            "Published version data is unavailable — all versions will be shown "
            "without publish-awareness.",
        )

    def _on_purge_progress(self, label: str, current: int, total: int):
        self._purge_dlg.setLabelText(
            f"Deleting: {label}\n({current} of {total} folder{'s' if total != 1 else ''})"
        )
        self._purge_dlg.setValue(current)

    def _on_purge_done(self, file_count: int, total_gb: float, elapsed: float):
        self._purge_dlg.close()
        self.clear_bars()

        mins     = int(elapsed // 60)
        secs     = elapsed % 60
        time_str = f"{mins}m {secs:.0f}s" if mins > 0 else f"{secs:.1f}s"

        msg = QtWidgets.QMessageBox(self)
        msg.setWindowTitle("Cleanse Complete")
        msg.setIcon(QtWidgets.QMessageBox.Icon.Information)
        msg.setTextFormat(QtCore.Qt.TextFormat.RichText)
        msg.setText(
            f"<b>Deletion complete!</b><br><br>"
            f"&nbsp;&nbsp;Freed:&nbsp;&nbsp;&nbsp; <b>{total_gb:.2f} GB</b><br>"
            f"&nbsp;&nbsp;Files:&nbsp;&nbsp;&nbsp;&nbsp; <b>{file_count:,} deleted</b><br>"
            f"&nbsp;&nbsp;Time:&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; <b>{time_str}</b>"
        )
        msg.setStandardButtons(QtWidgets.QMessageBox.StandardButton.Ok)
        msg.exec()

        self.status_lbl.setText("Cleanse complete — rescanning…")
        self.start_scan()

    def _on_purge_error(self, errors: str):
        self._purge_dlg.close()
        self.clear_bars()
        QtWidgets.QMessageBox.warning(
            self, "Cleanse Errors", f"Some deletions failed:\n{errors}"
        )
        self.status_lbl.setText("Cleanse completed with errors — check log.")
        self.start_scan()

    def _parse_seq_shot(self, path: str) -> tuple[str, str]:
        """Extract (sequence, shot) from a render path by finding the Shots/ segment."""
        parts = path.replace("\\", "/").split("/")
        try:
            idx = next(i for i, p in enumerate(parts) if p.lower() == "shots")
            return parts[idx + 1], parts[idx + 2]
        except (StopIteration, IndexError):
            checked = self._get_checked_shots()
            return self.seq_combo.currentText(), (checked[0] if checked else "unknown")

    def _write_log(self, targets: list, total_gb: float, comment: str = "",
                   del_versions_per_target: list | None = None):
        import json
        from core.constants import _STORAGE_LOG_ROOT
        import datetime as _dt
        project    = self.proj_combo.currentText()
        department = self.dept_combo.currentText().lower()
        username   = getpass.getuser().replace(".", "_")
        now        = _dt.datetime.now()

        # Build layer_path → expanded version paths for precise logging
        del_map: dict[str, list[str]] = {}
        if del_versions_per_target:
            for (t_path, _, _, _), del_vers in zip(targets, del_versions_per_target):
                clean = t_path.replace("\\", "/")
                if del_vers:
                    del_map[clean] = [f"{clean}/{v}" for v in del_vers]
                else:
                    del_map[clean] = [clean]

        # Group targets by shot so multi-shot runs produce one file per shot
        shots_map: dict[str, list] = {}
        for t in targets:
            seq, shot = self._parse_seq_shot(t[0])
            shots_map.setdefault(f"{seq}|||{shot}", []).append(t)

        written = 0
        for key, shot_targets in shots_map.items():
            seq, shot = key.split("|||", 1)
            shot_gb   = sum(t[1] for t in shot_targets)

            log_dir = os.path.join(_STORAGE_LOG_ROOT, project, seq, shot, department)
            os.makedirs(log_dir, exist_ok=True)

            filename = (
                f"SM_LOG_{shot}_{now.strftime('%Y%m%d')}_{now.strftime('%H%M')}_{username}.json"
            )
            deleted_paths = [
                path
                for t in shot_targets
                for path in del_map.get(t[0].replace("\\", "/"), [t[0].replace("\\", "/")])
            ]
            operations = []
            for t in shot_targets:
                clean = t[0].replace("\\", "/")
                paths = del_map.get(clean, [clean])
                if paths == [clean]:
                    operations.append({
                        "path":    clean,
                        "type":    "whole-layer",
                        "command": "robocopy /MIR + os.rmdir",
                    })
                else:
                    skip_v = t[2]
                    operations.append({
                        "path":             clean,
                        "type":             "per-version",
                        "versions_deleted": [p.rsplit("/", 1)[-1] for p in paths],
                        "versions_kept":    sorted(skip_v) if skip_v else [],
                        "command":          "shutil.rmtree per-version",
                    })
            payload = {
                "timestamp":           now.isoformat(),
                "performed_by":        username,
                "project":             project,
                "sequence":            seq,
                "shot":                shot,
                "department":          department,
                "total_gb_reclaimed":  round(shot_gb, 4),
                "comment":             comment,
                "successful_reclaimed": True,
                "deleted_paths":       deleted_paths,
                "operations":          operations,
            }
            with open(os.path.join(log_dir, filename), "w") as f:
                json.dump(payload, f, indent=2)
            written += 1

        self.status_lbl.setText(f"Log written for {written} shot(s).")
