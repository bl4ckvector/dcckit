"""
SyncEngine UI — Rig version notifier for AnimX.

Shows a list of all rigged assets in the scene, their current version,
the latest published version, and lets the animator update them in one click.

Usage:
    from anim_pipeline.tools.SyncEngine.ui import sync_engine_ui
    sync_engine_ui.show_sync_engine_window()
"""

from __future__ import annotations

from PySide2 import QtCore, QtGui, QtWidgets  # type: ignore

from anim_pipeline.tools.SyncEngine import sync_engine_logic

# ---------------------------------------------------------------------------
# Stylesheet  (matches AnimX dark theme)
# ---------------------------------------------------------------------------

_STYLESHEET = """
QWidget {
    background-color: #2d2d2d;
    color: #e0e0e0;
    font-size: 12px;
}
QGroupBox {
    border: 1px solid #404040;
    border-radius: 5px;
    margin-top: 8px;
    padding-top: 6px;
}
QGroupBox::title {
    subcontrol-origin: margin;
    padding: 0 6px;
    color: #b0b0b0;
}
QPushButton {
    background: #3e3e3e;
    border: none;
    padding: 5px 10px;
    border-radius: 4px;
    color: #e0e0e0;
}
QPushButton:hover  { background: #525252; }
QPushButton:pressed { background: #272727; }
QPushButton:disabled { background: #2a2a2a; color: #606060; }
QTreeWidget {
    background-color: #2a2a2a;
    border: 1px solid #404040;
    border-radius: 4px;
    alternate-background-color: #303030;
}
QTreeWidget::item { padding: 4px; border-bottom: 1px solid #353535; }
QTreeWidget::item:selected { background-color: #2a4a6a; color: #ffffff; }
QHeaderView::section {
    background-color: #383838;
    padding: 5px;
    border: none;
    border-right: 1px solid #404040;
    color: #c0c0c0;
    font-weight: bold;
}
QScrollBar:vertical {
    background: #2a2a2a;
    width: 10px;
    margin: 0;
}
QScrollBar::handle:vertical {
    background: #555;
    min-height: 20px;
    border-radius: 4px;
}
QLabel#statusLabel  { color: #909090; font-size: 11px; }
QLabel#summaryLabel { color: #909090; font-size: 11px; padding: 4px; }
"""


# ---------------------------------------------------------------------------
# Banner widget  (same gradient design as other AnimX tools)
# ---------------------------------------------------------------------------

class _Banner(QtWidgets.QWidget):
    """Painted gradient banner with title + subtitle."""

    _HEIGHT = 54

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(self._HEIGHT)

    def paintEvent(self, _event):  # noqa: N802
        p = QtGui.QPainter(self)
        grad = QtGui.QLinearGradient(0, 0, self.width(), 0)
        grad.setColorAt(0.0, QtGui.QColor("#3a1a1a"))
        grad.setColorAt(0.5, QtGui.QColor("#5a2828"))
        grad.setColorAt(1.0, QtGui.QColor("#3a1818"))
        p.fillRect(self.rect(), grad)

        # Title
        title_font = QtGui.QFont("Arial", 15, QtGui.QFont.Bold)
        p.setFont(title_font)
        p.setPen(QtGui.QColor("#ffe8e8"))
        p.drawText(QtCore.QRect(14, 6, self.width() - 14, 26), QtCore.Qt.AlignLeft, "Sync Engine")

        # Subtitle
        sub_font = QtGui.QFont("Arial", 9)
        p.setFont(sub_font)
        p.setPen(QtGui.QColor("#bf8080"))
        p.drawText(
            QtCore.QRect(14, 30, self.width() - 14, 18),
            QtCore.Qt.AlignLeft,
            "Rig Notifier — compare scene versions with latest published",
        )


# ---------------------------------------------------------------------------
# Main window
# ---------------------------------------------------------------------------

class SyncEngineWindow(QtWidgets.QWidget):
    """Sync Engine / Rig Notifier window."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Sync Engine")
        self.setMinimumSize(700, 480)
        self.setWindowFlags(
            QtCore.Qt.Window
            | QtCore.Qt.Tool
            | QtCore.Qt.FramelessWindowHint
        )

        self._asset_data: list[dict] = []
        self._drag_pos = None

        self._build_ui()
        self.setStyleSheet(_STYLESHEET)

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------

    def _build_ui(self):
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Banner
        root.addWidget(_Banner())

        # Inner content with margin
        inner_widget = QtWidgets.QWidget()
        inner = QtWidgets.QVBoxLayout(inner_widget)
        inner.setContentsMargins(10, 10, 10, 10)
        inner.setSpacing(8)
        root.addWidget(inner_widget)

        # --- Button row ---
        btn_row = QtWidgets.QHBoxLayout()
        btn_row.setSpacing(6)

        self._refresh_btn = QtWidgets.QPushButton("  Refresh")
        self._refresh_btn.setFixedHeight(30)
        self._refresh_btn.setStyleSheet(
            "QPushButton { background:#3a5a8a; border-radius:4px; font-weight:bold; }"
            "QPushButton:hover { background:#4a6a9a; }"
        )
        self._refresh_btn.clicked.connect(self.refresh_assets)

        self._update_btn = QtWidgets.QPushButton("  Update All")
        self._update_btn.setFixedHeight(30)
        self._update_btn.setStyleSheet(
            "QPushButton { background:#2a6a3a; border-radius:4px; font-weight:bold; }"
            "QPushButton:hover { background:#3a7a4a; }"
        )
        self._update_btn.clicked.connect(self.update_all_assets)

        self._close_btn = QtWidgets.QPushButton("Close")
        self._close_btn.setFixedHeight(30)
        self._close_btn.setFixedWidth(70)
        self._close_btn.clicked.connect(self.close)

        btn_row.addWidget(self._refresh_btn)
        btn_row.addWidget(self._update_btn)
        btn_row.addStretch()
        btn_row.addWidget(self._close_btn)
        inner.addLayout(btn_row)

        # --- Status label ---
        self._status_label = QtWidgets.QLabel("Ready.")
        self._status_label.setObjectName("statusLabel")
        inner.addWidget(self._status_label)

        # --- Asset tree ---
        self._tree = QtWidgets.QTreeWidget()
        self._tree.setHeaderLabels(["Asset", "Scope", "Current", "Latest", "Status"])
        self._tree.setColumnWidth(0, 200)
        self._tree.setColumnWidth(1, 100)
        self._tree.setColumnWidth(2, 80)
        self._tree.setColumnWidth(3, 80)
        self._tree.setColumnWidth(4, 160)
        self._tree.setAlternatingRowColors(True)
        self._tree.setRootIsDecorated(False)
        inner.addWidget(self._tree, 1)

        # --- Summary label ---
        self._summary_label = QtWidgets.QLabel("")
        self._summary_label.setObjectName("summaryLabel")
        inner.addWidget(self._summary_label)

    # ------------------------------------------------------------------
    # Data / actions
    # ------------------------------------------------------------------

    def refresh_assets(self):
        """Re-scan the scene and repopulate the tree."""
        self._status_label.setText("Checking assets…")
        self._tree.clear()
        self._asset_data = []
        QtWidgets.QApplication.processEvents()

        try:
            self._asset_data = sync_engine_logic.check_asset_versions()
        except Exception as e:
            self._status_label.setText(f"Error: {e}")
            self._summary_label.setText("")
            print(f"[SyncEngine] refresh error: {e}")
            return

        if not self._asset_data:
            self._status_label.setText("No assets found in scene.")
            self._summary_label.setText("")
            return

        outdated_count = 0
        up_to_date_count = 0

        for asset in self._asset_data:
            asset_name = asset.get("asset_name", "Unknown")
            scope = asset.get("scope", "—")
            current = asset.get("current_version") or "—"
            latest = asset.get("latest_version") or "Not Found"
            update_available = asset.get("update_available", False)

            if update_available:
                status_text = "Update Available"
                outdated_count += 1
            else:
                status_text = "Up to date"
                up_to_date_count += 1

            item = QtWidgets.QTreeWidgetItem(self._tree)
            item.setText(0, asset_name)
            item.setText(1, scope)
            item.setText(2, current)
            item.setText(3, latest)
            item.setText(4, status_text)
            item.setData(0, QtCore.Qt.UserRole, asset)

            if update_available:
                item.setForeground(4, QtGui.QBrush(QtGui.QColor("#e8c840")))
            else:
                item.setForeground(4, QtGui.QBrush(QtGui.QColor("#50c878")))

        total = len(self._asset_data)
        self._status_label.setText(f"Found {total} asset(s) in scene.")
        self._summary_label.setText(
            f"Up to date: {up_to_date_count}    |    Update available: {outdated_count}"
        )

    def update_all_assets(self):
        """Update every outdated asset reference to its latest version."""
        if not self._asset_data:
            QtWidgets.QMessageBox.warning(self, "No Assets", "No assets found. Please Refresh first.")
            return

        outdated = [a for a in self._asset_data if a.get("update_available")]
        if not outdated:
            QtWidgets.QMessageBox.information(self, "Up to Date", "All assets are already up to date.")
            return

        reply = QtWidgets.QMessageBox.question(
            self,
            "Update Assets",
            f"Update {len(outdated)} outdated asset(s) to their latest versions?\nThis cannot be undone.",
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
            QtWidgets.QMessageBox.No,
        )
        if reply != QtWidgets.QMessageBox.Yes:
            return

        try:
            results = sync_engine_logic.update_outdated_assets(self._asset_data)
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Error", f"Failed to update assets:\n{e}")
            print(f"[SyncEngine] update error: {e}")
            return

        updated_count = len(results["updated"])
        failed_count = len(results["failed"])

        msg = f"Update complete.\n\nUpdated: {updated_count}\nFailed:  {failed_count}\nSkipped: {len(results['skipped'])}"
        if results["failed"]:
            msg += "\n\nFailed assets:"
            for item in results["failed"]:
                msg += f"\n  • {item['asset_name']}: {item['error']}"

        QtWidgets.QMessageBox.information(self, "Update Results", msg)
        self.refresh_assets()

    # ------------------------------------------------------------------
    # Frameless window drag
    # ------------------------------------------------------------------

    def mousePressEvent(self, event):  # noqa: N802
        if event.button() == QtCore.Qt.LeftButton:
            self._drag_pos = event.globalPos() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):  # noqa: N802
        if self._drag_pos and event.buttons() == QtCore.Qt.LeftButton:
            self.move(event.globalPos() - self._drag_pos)
            event.accept()

    def mouseReleaseEvent(self, event):  # noqa: N802
        if event.button() == QtCore.Qt.LeftButton:
            self._drag_pos = None
            event.accept()

    def closeEvent(self, event):  # noqa: N802
        global _instance
        _instance = None
        super().closeEvent(event)

    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        self.refresh_assets()


# ---------------------------------------------------------------------------
# Entry point  (singleton pattern used across AnimX tools)
# ---------------------------------------------------------------------------

_instance: SyncEngineWindow | None = None


def show_sync_engine_window(parent=None):
    """Show (or raise) the Sync Engine window. Creates it if necessary."""
    global _instance
    if _instance is not None and not _instance.isHidden():
        _instance.raise_()
        _instance.activateWindow()
        return

    try:
        import maya.OpenMayaUI as omui  # type: ignore
        from shiboken2 import wrapInstance  # type: ignore

        if parent is None:
            ptr = omui.MQtUtil.mainWindow()
            parent = wrapInstance(int(ptr), QtWidgets.QWidget)
    except Exception:
        pass

    _instance = SyncEngineWindow(parent=parent)
    _instance.show()
