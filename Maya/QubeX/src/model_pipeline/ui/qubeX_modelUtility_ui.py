"""
qubeX_modelUtility_ui.py — QubeX Model Utility window.

Revamped to match ModelQC look and feel:
  - Painted blue-gradient banner with title and studio subtitle
  - Shared dark-theme stylesheet (mirrors ModelQC _STYLESHEET)
  - QWidget base class with standard window flags
  - Singleton entry points for both windows
  - Status labels use the same colour constants as ModelQC
"""

from __future__ import annotations
from typing import Optional
import os as _os

import maya.cmds as cmds
import maya.OpenMayaUI as omui
from shiboken2 import wrapInstance
from PySide2 import QtWidgets, QtCore

from common_utils.themes import PANEL_STYLESHEET
from common_utils.ui_banner import PaintedBanner

from ..utils.hierarchy_utils import create_model_hierarchy
from ..utils.name_utils import search_replace, suggest_model_variant
from ..utils import name_utils
from ..utils import cleanup_utils
from ..utils.cleanup_utils import strip_extra_attributes_from_meshes, create_set_from_selection_and_groups


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

# material_ids.txt lives at the PIPELINETOOLS repo root. A fixed '../' count
# breaks as soon as the package runs from anywhere else (install_maya.py copies
# it into ~/Documents/maya/<ver>/scripts), so search upward, then the studio copy.
_MATERIAL_IDS_NAME = 'material_ids.txt'
_STUDIO_MATERIAL_IDS_FILE = 'Q:/METAL/tools/PIPELINETOOLS/' + _MATERIAL_IDS_NAME


def _material_ids_candidates() -> list:
    candidates = []
    folder = _os.path.dirname(_os.path.abspath(__file__))
    while True:
        candidates.append(_os.path.join(folder, _MATERIAL_IDS_NAME))
        parent = _os.path.dirname(folder)
        if parent == folder:
            break
        folder = parent
    candidates.append(_STUDIO_MATERIAL_IDS_FILE)
    return candidates


def _load_material_ids() -> list:
    candidates = _material_ids_candidates()
    for path in candidates:
        if not _os.path.isfile(path):
            continue
        try:
            with open(path, encoding='utf-8-sig') as f:
                return [line.strip() for line in f if line.strip()]
        except (OSError, UnicodeDecodeError) as exc:
            print('QubeX: could not read material IDs from {}: {}'.format(path, exc))
    print('QubeX: {} not found - Material ID list is empty. Looked in:\n  {}'.format(
        _MATERIAL_IDS_NAME, '\n  '.join(candidates)))
    return []


def maya_main_window() -> QtWidgets.QWidget:
    ptr = omui.MQtUtil.mainWindow()
    return wrapInstance(int(ptr), QtWidgets.QWidget)


def _current_job():
    """Return the active METAL job, or None when there is no job context.

    Resolution goes through common_utils.jobs_utils, which asks metal_api
    first -- the same job METAL itself is on. Never raises: the window must
    still open in a Maya started outside METAL, just with empty fields.
    """
    try:
        from common_utils.jobs_utils import get_current_job
        return get_current_job()
    except Exception:
        return None


_SUCCESS_COLOR = "#48bb78"
_ERROR_COLOR   = "#e05252"
_INFO_COLOR    = "#6ab0e0"

_STYLESHEET = PANEL_STYLESHEET


# ---------------------------------------------------------------------------
# Banner widget  (mirrors ModelQC _Banner, parameterised for reuse)
# ---------------------------------------------------------------------------

class _Banner(PaintedBanner):
    def __init__(self, title: str = "QubeX Utility", subtitle: str = "ZebuFX | Modelling", parent=None):
        super().__init__(title, subtitle, parent=parent)


# ---------------------------------------------------------------------------
# Main window
# ---------------------------------------------------------------------------

class ModelToolkitWindow(QtWidgets.QWidget):
    """QubeX Model Utility — hierarchy, rename, and cleanup tools."""

    WINDOW_NAME  = "QubeXModelToolkitWindow"
    WINDOW_TITLE = "QubeX Model Utility"

    def __init__(self, parent=None):
        super().__init__(parent or maya_main_window())
        self.setObjectName(self.WINDOW_NAME)
        self.setWindowTitle(self.WINDOW_TITLE)
        self.setWindowFlags(
            QtCore.Qt.Window |
            QtCore.Qt.WindowMinimizeButtonHint |
            QtCore.Qt.WindowMaximizeButtonHint |
            QtCore.Qt.WindowCloseButtonHint
        )
        self.setMinimumSize(420, 480)
        self.resize(440, 580)
        self.setStyleSheet(_STYLESHEET)
        self._build_ui()

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------

    def _build_ui(self):
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 8)
        root.setSpacing(6)

        root.addWidget(_Banner())

        # Scrollable content
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        content = QtWidgets.QWidget()
        content_layout = QtWidgets.QVBoxLayout(content)
        content_layout.setContentsMargins(8, 8, 8, 8)
        content_layout.setSpacing(8)
        scroll.setWidget(content)
        root.addWidget(scroll, 1)

        # ── Create Hierarchy ──────────────────────────────────────────
        hier_grp = QtWidgets.QGroupBox("Create Hierarchy")
        hier_layout = QtWidgets.QVBoxLayout(hier_grp)
        hier_layout.setSpacing(6)

        self.h_context = QtWidgets.QLabel("")
        self.h_context.setStyleSheet("color:#8a8a8a; font-size:10px;")
        hier_layout.addWidget(self.h_context)

        form = QtWidgets.QFormLayout()
        form.setSpacing(6)
        self.h_asset   = QtWidgets.QLineEdit()
        self.h_asset.setPlaceholderText("no job context — e.g. charZebuHuman")
        self.h_variant = QtWidgets.QLineEdit()
        self.h_variant.setPlaceholderText("e.g. zebuHumanA")
        form.addRow("Asset Name:", self.h_asset)
        form.addRow("Variant:",    self.h_variant)
        hier_layout.addLayout(form)

        hier_btns = QtWidgets.QHBoxLayout()
        btn_hierarchy = QtWidgets.QPushButton("Create Hierarchy")
        btn_hierarchy.clicked.connect(self._on_hierarchy)
        hier_btns.addWidget(btn_hierarchy)
        btn_refresh = QtWidgets.QPushButton("Refresh from Job")
        btn_refresh.setToolTip("Re-read the asset from the current METAL job")
        btn_refresh.clicked.connect(self._refresh_job_context)
        hier_btns.addWidget(btn_refresh)
        hier_layout.addLayout(hier_btns)

        self.h_status = QtWidgets.QLabel("")
        self.h_status.setAlignment(QtCore.Qt.AlignCenter)
        self.h_status.setStyleSheet("font-size:11px;")
        hier_layout.addWidget(self.h_status)
        content_layout.addWidget(hier_grp)

        # ── Rename Objects ────────────────────────────────────────────
        rename_grp = QtWidgets.QGroupBox("Rename Objects")
        rename_layout = QtWidgets.QVBoxLayout(rename_grp)
        rename_layout.setSpacing(6)

        form2 = QtWidgets.QFormLayout()
        form2.setSpacing(6)
        self.r_search = QtWidgets.QLineEdit()
        self.r_search.setPlaceholderText("e.g.  _old")
        self.r_replace = QtWidgets.QLineEdit()
        self.r_replace.setPlaceholderText("e.g.  _new")
        form2.addRow("Search Pattern:", self.r_search)
        form2.addRow("Replace With:",   self.r_replace)
        rename_layout.addLayout(form2)

        btn_row = QtWidgets.QHBoxLayout()
        btn_rename = QtWidgets.QPushButton("Rename Selected")
        btn_rename.clicked.connect(self._on_rename)
        btn_row.addWidget(btn_rename)
        btn_rename_tool = QtWidgets.QPushButton("Open Rename Tool")
        btn_rename_tool.clicked.connect(launch_renameTool)
        btn_row.addWidget(btn_rename_tool)
        rename_layout.addLayout(btn_row)

        self.r_status = QtWidgets.QLabel("")
        self.r_status.setAlignment(QtCore.Qt.AlignCenter)
        self.r_status.setStyleSheet("font-size:11px;")
        rename_layout.addWidget(self.r_status)
        content_layout.addWidget(rename_grp)

        # ── Cleanup Utilities ─────────────────────────────────────────
        cleanup_grp = QtWidgets.QGroupBox("Cleanup Utilities")
        cleanup_layout = QtWidgets.QVBoxLayout(cleanup_grp)
        cleanup_layout.setSpacing(6)

        strip_row = QtWidgets.QHBoxLayout()
        btn_strip_sel = QtWidgets.QPushButton("Strip Attributes (Selected)")
        btn_strip_sel.clicked.connect(lambda: self._on_strip_attributes(selection_only=True))
        strip_row.addWidget(btn_strip_sel)
        btn_strip_all = QtWidgets.QPushButton("Strip Attributes (All)")
        btn_strip_all.clicked.connect(lambda: self._on_strip_attributes(selection_only=False))
        strip_row.addWidget(btn_strip_all)
        cleanup_layout.addLayout(strip_row)

        self.strip_status = QtWidgets.QLabel("")
        self.strip_status.setAlignment(QtCore.Qt.AlignCenter)
        self.strip_status.setStyleSheet("font-size:11px;")
        cleanup_layout.addWidget(self.strip_status)

        inner_sep = QtWidgets.QFrame()
        inner_sep.setFrameShape(QtWidgets.QFrame.HLine)
        inner_sep.setStyleSheet("color:#404040;")
        cleanup_layout.addWidget(inner_sep)

        btn_create_set = QtWidgets.QPushButton("Create Set from Selection")
        btn_create_set.clicked.connect(self._on_create_set)
        cleanup_layout.addWidget(btn_create_set)

        self.set_status = QtWidgets.QLabel("")
        self.set_status.setAlignment(QtCore.Qt.AlignCenter)
        self.set_status.setStyleSheet("font-size:11px;")
        cleanup_layout.addWidget(self.set_status)
        content_layout.addWidget(cleanup_grp)

        content_layout.addStretch()

        # Bottom separator + close button
        sep = QtWidgets.QFrame()
        sep.setFrameShape(QtWidgets.QFrame.HLine)
        sep.setStyleSheet("color:#404040;")
        root.addWidget(sep)

        bbtns = QtWidgets.QHBoxLayout()
        bbtns.setContentsMargins(8, 0, 8, 0)
        btn_close = QtWidgets.QPushButton("Close")
        btn_close.clicked.connect(self.close)
        bbtns.addWidget(btn_close)
        root.addLayout(bbtns)

        self._refresh_job_context()

    # ------------------------------------------------------------------
    # Job context
    # ------------------------------------------------------------------

    def _refresh_job_context(self):
        """Fill Asset Name / Variant from the current METAL job.

        Asset Name is authoritative -- METAL's model release refuses a top
        group that is not named exactly the job's asset. Variant is only
        seeded: the group under `geo` is artist-named, so an edited value is
        never overwritten.
        """
        job = _current_job()
        if job is None or not job.asset:
            self.h_context.setText(
                "No asset job context — job in to an asset in METAL, "
                "or type the names manually."
            )
            return

        self.h_context.setText(
            f"{job.show or '?'}  ·  {job.asset}  ·  {job.department or '?'}"
        )

        previous_asset = self.h_asset.text().strip()
        self.h_asset.setText(job.asset)

        # Only seed the variant while it is empty or still the suggestion for
        # the asset we had before — an artist-typed name survives a refresh.
        current_variant = self.h_variant.text().strip()
        if not current_variant or current_variant == suggest_model_variant(previous_asset):
            self.h_variant.setText(suggest_model_variant(job.asset))

    # ------------------------------------------------------------------
    # Status helpers
    # ------------------------------------------------------------------

    def _set_status_message(self, label: QtWidgets.QLabel, message: str, status_type: str = "success"):
        color = {
            "success": _SUCCESS_COLOR,
            "error":   _ERROR_COLOR,
            "info":    _INFO_COLOR,
        }.get(status_type, "#e0e0e0")
        label.setText(message)
        label.setStyleSheet(f"color:{color}; font-size:11px; font-weight:bold;")

    # ------------------------------------------------------------------
    # Action handlers
    # ------------------------------------------------------------------

    def _on_hierarchy(self):
        asset   = self.h_asset.text().strip()
        variant = self.h_variant.text().strip()
        if not asset:
            QtWidgets.QMessageBox.warning(
                self, "Missing Asset",
                "No asset name. Job in to an asset in METAL and press "
                "'Refresh from Job', or type the asset name."
            )
            return
        if not variant:
            QtWidgets.QMessageBox.warning(self, "Missing Variant", "Please enter a variant name.")
            return
        try:
            # create_model_hierarchy's first argument names the group under
            # `geo`; `root` is the top group, which must be the asset name.
            create_model_hierarchy(variant, root=asset, verbose=True)
            self._set_status_message(
                self.h_status, f"✔ Hierarchy created: {asset} | geo | {variant}", "success"
            )
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Error", str(e))
            self._set_status_message(self.h_status, f"✖ {e}", "error")

    def _on_rename(self):
        pat = self.r_search.text()
        rep = self.r_replace.text()
        if not pat:
            QtWidgets.QMessageBox.warning(self, "Missing Pattern", "Please enter a search pattern.")
            return
        try:
            selected_objects = cmds.ls(selection=True, long=True) or []
            if not selected_objects:
                QtWidgets.QMessageBox.warning(self, "No Selection", "Please select objects to rename.")
                return
            search_replace(selected_objects, pat, rep)
            self._set_status_message(self.r_status, f"✔ Renamed '{pat}' → '{rep}'", "success")
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Error", str(e))
            self._set_status_message(self.r_status, f"✖ {e}", "error")

    def _on_strip_attributes(self, selection_only=False):
        try:
            result = strip_extra_attributes_from_meshes(selection_only=selection_only)
            scope  = "selected" if selection_only else "all"
            if result:
                total = sum(result.values())
                count = len(result)
                self._set_status_message(
                    self.strip_status,
                    f"✔ Stripped {total} attribute(s) on {count} mesh(es) ({scope})", "success")
            else:
                self._set_status_message(
                    self.strip_status,
                    f"ℹ No extra attributes found ({scope})", "info")
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Error", str(e))
            self._set_status_message(self.strip_status, f"✖ {e}", "error")

    def _on_create_set(self):
        try:
            selected_objects = cmds.ls(selection=True, long=True) or []
            if not selected_objects:
                QtWidgets.QMessageBox.warning(self, "No Selection", "Please select objects to create a set from.")
                return
            set_name = create_set_from_selection_and_groups()
            if set_name:
                self._set_status_message(self.set_status, f"✔ Created/updated set '{set_name}'", "success")
            else:
                self._set_status_message(self.set_status, "ℹ No set created — check selection", "info")
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Error", str(e))
            self._set_status_message(self.set_status, f"✖ {e}", "error")


# ---------------------------------------------------------------------------
# Entry point — Model Toolkit
# ---------------------------------------------------------------------------

_instance: Optional[ModelToolkitWindow] = None


def show_model_toolkit_window():
    """Show the Model Toolkit window (singleton)."""
    global _instance
    for w in QtWidgets.QApplication.topLevelWidgets():
        if w.objectName() == ModelToolkitWindow.WINDOW_NAME:
            w.show()
            w.raise_()
            w.activateWindow()
            return w
    _instance = ModelToolkitWindow()
    _instance.show()
    return _instance


# ---------------------------------------------------------------------------
# Rename Tool UI
# ---------------------------------------------------------------------------

class RenameToolUI(QtWidgets.QWidget):
    """QubeX Rename Tool — integrated rename utility."""

    WINDOW_NAME = "QubeXRenameToolWindow"

    def __init__(self, parent=None):
        super().__init__(parent or maya_main_window())
        self.setObjectName(self.WINDOW_NAME)
        self.setWindowTitle("QubeX Rename Tool")
        self.setWindowFlags(
            QtCore.Qt.Window |
            QtCore.Qt.WindowMinimizeButtonHint |
            QtCore.Qt.WindowMaximizeButtonHint |
            QtCore.Qt.WindowCloseButtonHint
        )
        self.resize(420, 680)
        self.setStyleSheet(_STYLESHEET)
        # Long DAG paths captured by the '<<<' button; the Object Name field
        # only ever shows short names, so paths can never leak into new names.
        self._matid_targets: list = []
        self.build_ui()

    def build_ui(self):
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 8)
        root.setSpacing(6)

        root.addWidget(_Banner("QubeX Rename Tool"))

        # Scrollable content
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        content = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(content)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)
        scroll.setWidget(content)
        root.addWidget(scroll, 1)

        # ── Selection Mode ────────────────────────────────────────────
        sel_grp = QtWidgets.QGroupBox("Selection Mode")
        sel_layout = QtWidgets.QHBoxLayout(sel_grp)
        self.radio_selected  = QtWidgets.QRadioButton("Selected")
        self.radio_hierarchy = QtWidgets.QRadioButton("Hierarchy")
        self.radio_all       = QtWidgets.QRadioButton("All")
        self.radio_selected.setChecked(True)
        sel_layout.addWidget(self.radio_selected)
        sel_layout.addWidget(self.radio_hierarchy)
        sel_layout.addWidget(self.radio_all)
        layout.addWidget(sel_grp)

        # ── Object Type ───────────────────────────────────────────────
        type_grp = QtWidgets.QGroupBox("Object Type")
        type_layout = QtWidgets.QHBoxLayout(type_grp)
        self.type_combo = QtWidgets.QComboBox()
        self.type_combo.addItems(["All", "joint", "ikHandle", "transform", "locator", "mesh", "nurbsCurve"])
        type_layout.addWidget(self.type_combo)
        layout.addWidget(type_grp)

        # ── Material IDs ──────────────────────────────────────────────
        matid_grp = QtWidgets.QGroupBox("Material IDs")
        matid_layout = QtWidgets.QVBoxLayout(matid_grp)
        matid_layout.setSpacing(6)

        matid_form = QtWidgets.QFormLayout()
        matid_form.setSpacing(6)

        # Object Name field with Get Selected button
        obj_row = QtWidgets.QHBoxLayout()
        self.matid_obj = QtWidgets.QLineEdit()
        self.matid_obj.setPlaceholderText("e.g.  body")
        self.matid_obj.textChanged.connect(self._update_matid_preview)
        obj_row.addWidget(self.matid_obj)
        btn_get_selected = QtWidgets.QPushButton("<<<")
        btn_get_selected.setMaximumWidth(100)
        btn_get_selected.clicked.connect(self._on_get_selected_objects)
        obj_row.addWidget(btn_get_selected)
        matid_form.addRow("Object Name:", obj_row)

        self.matid_id_combo = QtWidgets.QComboBox()
        self.matid_id_combo.addItems(_load_material_ids())
        self.matid_id_combo.currentTextChanged.connect(self._update_matid_preview)
        matid_form.addRow("Material ID:", self.matid_id_combo)

        self.matid_purpose_combo = QtWidgets.QComboBox()
        self.matid_purpose_combo.addItems(["render", "proxy"])
        self.matid_purpose_combo.currentTextChanged.connect(self._update_matid_preview)
        matid_form.addRow("Purpose:", self.matid_purpose_combo)

        self.matid_suffix_combo = QtWidgets.QComboBox()
        self.matid_suffix_combo.addItems(["GEO", "JNT", "GRP", "CRV"])
        self.matid_suffix_combo.currentTextChanged.connect(self._update_matid_preview)
        matid_form.addRow("Suffix:", self.matid_suffix_combo)

        matid_layout.addLayout(matid_form)

        self.matid_preview = QtWidgets.QLabel("")
        self.matid_preview.setAlignment(QtCore.Qt.AlignCenter)
        self.matid_preview.setStyleSheet(f"color:{_INFO_COLOR}; font-size:11px; font-style:italic;")
        matid_layout.addWidget(self.matid_preview)

        btn_matid = QtWidgets.QPushButton("Rename Selected")
        btn_matid.clicked.connect(self._on_rename_material_ids)
        matid_layout.addWidget(btn_matid)

        self.matid_status = QtWidgets.QLabel("")
        self.matid_status.setAlignment(QtCore.Qt.AlignCenter)
        self.matid_status.setStyleSheet("font-size:11px;")
        matid_layout.addWidget(self.matid_status)
        layout.addWidget(matid_grp)

        # ── Rename ────────────────────────────────────────────────────
        rename_grp = QtWidgets.QGroupBox("Rename")
        rename_grp_layout = QtWidgets.QVBoxLayout(rename_grp)
        rename_grp_layout.setSpacing(6)
        form = QtWidgets.QFormLayout()
        form.setSpacing(6)
        self.name_edit   = QtWidgets.QLineEdit()
        self.name_edit.setPlaceholderText("e.g.  joint")
        self.start_spin  = QtWidgets.QSpinBox()
        self.start_spin.setMinimum(0)
        self.pad_spin    = QtWidgets.QSpinBox()
        self.pad_spin.setMinimum(0)
        form.addRow("Base Name:", self.name_edit)
        form.addRow("Start #:",   self.start_spin)
        form.addRow("Padding:",   self.pad_spin)
        rename_grp_layout.addLayout(form)
        btn_rename = QtWidgets.QPushButton("Rename")
        btn_rename.clicked.connect(self.rename_objects)
        rename_grp_layout.addWidget(btn_rename)
        layout.addWidget(rename_grp)

        # ── Prefix / Suffix ───────────────────────────────────────────
        affix_grp = QtWidgets.QGroupBox("Prefix / Suffix")
        affix_layout = QtWidgets.QVBoxLayout(affix_grp)
        affix_layout.setSpacing(6)
        ps_row = QtWidgets.QHBoxLayout()
        self.prefix_edit = QtWidgets.QLineEdit()
        self.prefix_edit.setPlaceholderText("Prefix")
        self.suffix_edit = QtWidgets.QLineEdit()
        self.suffix_edit.setPlaceholderText("Suffix")
        ps_row.addWidget(self.prefix_edit)
        ps_row.addWidget(self.suffix_edit)
        affix_layout.addLayout(ps_row)
        affix_btn_row = QtWidgets.QHBoxLayout()
        btn_pref = QtWidgets.QPushButton("Add Prefix")
        btn_pref.clicked.connect(lambda: self.run_apply_affix(mode='prefix'))
        btn_suf = QtWidgets.QPushButton("Add Suffix")
        btn_suf.clicked.connect(lambda: self.run_apply_affix(mode='suffix'))
        affix_btn_row.addWidget(btn_pref)
        affix_btn_row.addWidget(btn_suf)
        affix_layout.addLayout(affix_btn_row)
        layout.addWidget(affix_grp)

        # ── Search & Replace ──────────────────────────────────────────
        sr_grp = QtWidgets.QGroupBox("Search & Replace")
        sr_layout = QtWidgets.QVBoxLayout(sr_grp)
        sr_layout.setSpacing(6)
        sr_row = QtWidgets.QHBoxLayout()
        self.search_edit  = QtWidgets.QLineEdit()
        self.search_edit.setPlaceholderText("Search")
        self.replace_edit = QtWidgets.QLineEdit()
        self.replace_edit.setPlaceholderText("Replace")
        sr_row.addWidget(self.search_edit)
        sr_row.addWidget(self.replace_edit)
        sr_layout.addLayout(sr_row)
        btn_sr = QtWidgets.QPushButton("Search & Replace")
        btn_sr.clicked.connect(self.run_search_replace)
        sr_layout.addWidget(btn_sr)
        layout.addWidget(sr_grp)

        # ── Case Conversion ───────────────────────────────────────────
        case_grp = QtWidgets.QGroupBox("Case Conversion")
        case_layout = QtWidgets.QHBoxLayout(case_grp)
        btn_lower = QtWidgets.QPushButton("toLower")
        btn_lower.clicked.connect(lambda: self.run_change_case('lower'))
        btn_upper = QtWidgets.QPushButton("toUpper")
        btn_upper.clicked.connect(lambda: self.run_change_case('upper'))
        btn_cap = QtWidgets.QPushButton("Capitalize")
        btn_cap.clicked.connect(lambda: self.run_change_case('capitalize'))
        case_layout.addWidget(btn_lower)
        case_layout.addWidget(btn_upper)
        case_layout.addWidget(btn_cap)
        layout.addWidget(case_grp)

        # ── Utilities ─────────────────────────────────────────────────
        util_grp = QtWidgets.QGroupBox("Utilities")
        util_layout = QtWidgets.QHBoxLayout(util_grp)
        btn_ns    = QtWidgets.QPushButton("Clear Namespaces")
        btn_ns.clicked.connect(cleanup_utils.cleanup_namespaces)
        btn_dup   = QtWidgets.QPushButton("Fix Duplicates")
        btn_dup.clicked.connect(self.run_fix_duplicates)
        btn_shape = QtWidgets.QPushButton("Fix Shape Names")
        btn_shape.clicked.connect(self.run_fix_shape_names)
        util_layout.addWidget(btn_ns)
        util_layout.addWidget(btn_dup)
        util_layout.addWidget(btn_shape)
        layout.addWidget(util_grp)

        layout.addStretch()

        # Bottom separator + close button
        sep = QtWidgets.QFrame()
        sep.setFrameShape(QtWidgets.QFrame.HLine)
        sep.setStyleSheet("color:#404040;")
        root.addWidget(sep)

        bbtns = QtWidgets.QHBoxLayout()
        bbtns.setContentsMargins(8, 0, 8, 0)
        btn_close = QtWidgets.QPushButton("Close")
        btn_close.clicked.connect(self.close)
        bbtns.addWidget(btn_close)
        root.addLayout(bbtns)

    # ------------------------------------------------------------------
    # Logic  (unchanged from original)
    # ------------------------------------------------------------------

    def get_selected_objects(self):
        mode    = ('selected'  if self.radio_selected.isChecked() else
                   'hierarchy' if self.radio_hierarchy.isChecked() else 'all')
        objtype = self.type_combo.currentText()
        if mode == 'selected':
            objs = cmds.ls(selection=True, long=True) or []
        elif mode == 'hierarchy':
            sel  = cmds.ls(selection=True, long=True) or []
            objs = []
            for o in sel:
                descendants = cmds.listRelatives(o, allDescendents=True, fullPath=True) or []
                objs += [d for d in descendants if cmds.nodeType(d) == 'transform']
        else:
            objs = cmds.ls(type='transform', long=True) or []
        return [o for o in objs
                if objtype == 'All' or cmds.nodeType(o).lower() == objtype.lower()]

    def rename_objects(self):
        items = self.get_selected_objects()
        base  = self.name_edit.text().strip()
        start = self.start_spin.value()
        pad   = self.pad_spin.value()
        if not base:
            cmds.warning("Enter a base name.")
            return
        for idx, o in enumerate(items):
            new = f"{base}{str(start + idx).zfill(pad)}"
            try:
                cmds.rename(o, new)
            except Exception:
                cmds.warning(f"Failed to rename {o}")

    def run_apply_affix(self, mode):
        items = self.get_selected_objects()
        affix = self.prefix_edit.text() if mode == 'prefix' else self.suffix_edit.text()
        name_utils.apply_affix(items, affix, mode)

    def run_search_replace(self):
        items = self.get_selected_objects()
        name_utils.search_replace(items, self.search_edit.text(), self.replace_edit.text())

    def run_change_case(self, method):
        items = self.get_selected_objects()
        name_utils.change_case(items, method)

    def run_fix_duplicates(self):
        name_utils.fix_duplicates()

    def run_fix_shape_names(self):
        name_utils.fix_shape_names()

    # ------------------------------------------------------------------
    # Material ID naming
    # ------------------------------------------------------------------

    def _set_status_message(self, label: QtWidgets.QLabel, message: str, status_type: str = "success"):
        color = {
            "success": _SUCCESS_COLOR,
            "error":   _ERROR_COLOR,
            "info":    _INFO_COLOR,
        }.get(status_type, "#e0e0e0")
        label.setText(message)
        label.setStyleSheet(f"color:{color}; font-size:11px; font-weight:bold;")

    def _update_matid_preview(self):
        obj     = self.matid_obj.text().strip()
        mid     = self.matid_id_combo.currentText()
        purpose = self.matid_purpose_combo.currentText()
        sfx     = self.matid_suffix_combo.currentText()
        if obj:
            # Split by comma to handle multiple objects
            obj_names = [name.strip() for name in obj.split(",") if name.strip()]
            previews = [name_utils.build_material_id_name(obj_name, mid, purpose, sfx)
                        for obj_name in obj_names]
            self.matid_preview.setText(", ".join(previews))
        else:
            self.matid_preview.setText("")

    def _on_get_selected_objects(self):
        """Capture the viewport selection and populate the Object Name field.

        Long paths are stored internally as rename targets; the field shows
        short names only (a partial path never becomes part of the new name).
        """
        selected_objects = cmds.ls(selection=True, long=True) or []
        if not selected_objects:
            QtWidgets.QMessageBox.warning(self, "No Selection", "Please select objects in the viewport.")
            return
        self._matid_targets = selected_objects
        short_names = [path.split('|')[-1] for path in selected_objects]
        self.matid_obj.setText(", ".join(short_names))
        self._set_status_message(self.matid_status, f"✔ Loaded {len(selected_objects)} object(s)", "info")

    def _resolve_matid_targets(self) -> list:
        """Nodes the Material ID rename applies to, as long paths.

        Priority: live viewport selection, then targets captured by '<<<'.
        Empty result means the field text is treated as existing object names.
        """
        selection = cmds.ls(selection=True, long=True) or []
        if selection:
            return selection
        return [t for t in self._matid_targets if cmds.objExists(t)]

    def _on_rename_material_ids(self):
        obj = self.matid_obj.text().strip()
        if not obj:
            QtWidgets.QMessageBox.warning(self, "Missing Object Name", "Please enter an object name.")
            return
        mid     = self.matid_id_combo.currentText()
        purpose = self.matid_purpose_combo.currentText()
        sfx     = self.matid_suffix_combo.currentText()
        base_names = [name.strip() for name in obj.split(",") if name.strip()]
        try:
            targets = self._resolve_matid_targets()
            successfully_renamed = []

            if targets:
                # Field text is the NEW base name(s) for the selected objects —
                # one name applied to all, or one name per object.
                if len(base_names) not in (1, len(targets)):
                    QtWidgets.QMessageBox.warning(
                        self, "Name Count Mismatch",
                        f"{len(targets)} object(s) selected but {len(base_names)} name(s) entered.\n"
                        "Enter a single name for all objects, or one name per object.")
                    return
                # Deepest-first so renaming a parent never invalidates a child path
                order = sorted(range(len(targets)),
                               key=lambda i: targets[i].count('|'), reverse=True)
                add_instance_numbers = len(targets) > 1 and len(base_names) == 1
                instance_padding = 2
                for instance_index, i in enumerate(order, start=1):
                    base = base_names[0] if len(base_names) == 1 else base_names[i]
                    new_name = name_utils.rename_node_with_material_id(
                        targets[i], base, mid, purpose, sfx,
                        instance_number=instance_index if add_instance_numbers else None,
                        instance_padding=instance_padding)
                    if new_name:
                        successfully_renamed.append(new_name)
            else:
                # No selection — treat each entered name as an existing object
                for obj_name in base_names:
                    try:
                        renamed = name_utils.rename_with_material_id(obj_name, mid, purpose, sfx)
                        successfully_renamed.extend(renamed)
                    except Exception as item_error:
                        cmds.warning(f"Failed to rename '{obj_name}': {str(item_error)}")
                        continue

            if successfully_renamed:
                # Clear field and targets — a stale full name left in the field
                # would compound the suffix on a second click.
                self._matid_targets = []
                self.matid_obj.clear()
                new_names = ", ".join(n.split('|')[-1] for n in successfully_renamed)
                mode = "selected" if targets else "by name"
                self._set_status_message(
                    self.matid_status,
                    f"✔ Renamed {len(successfully_renamed)} object(s) {mode}: {new_names}",
                    "success")
            else:
                self._set_status_message(
                    self.matid_status, "ℹ No objects renamed", "info")
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Error", str(e))
            self._set_status_message(self.matid_status, f"✖ {e}", "error")


# ---------------------------------------------------------------------------
# Entry point — Rename Tool
# ---------------------------------------------------------------------------

_rename_tool_instance: Optional[RenameToolUI] = None


def launch_renameTool():
    """Launch the Rename Tool window (singleton)."""
    global _rename_tool_instance
    for w in QtWidgets.QApplication.topLevelWidgets():
        if w.objectName() == RenameToolUI.WINDOW_NAME:
            w.show()
            w.raise_()
            w.activateWindow()
            return w
    _rename_tool_instance = RenameToolUI()
    _rename_tool_instance.show()
    return _rename_tool_instance
