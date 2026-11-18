import os
import subprocess
from PySide6 import QtWidgets, QtCore

from icons.draw import _make_lock_pixmap, _make_excl_pixmap


class UnpublishedDialog(QtWidgets.QDialog):
    def __init__(self, parent, layer_name: str, layer_path: str,
                 pub_versions: set, keep_n_display: set,
                 cutoff_date, deleted_versions: set):
        super().__init__(parent)

        try:
            entries = [d for d in os.listdir(layer_path)
                       if os.path.isdir(os.path.join(layer_path, d))]
        except OSError:
            entries = []

        pub_lower = {p.lower() for p in (pub_versions or set())}
        unpub_vers = sorted(v for v in entries if v.lower() not in pub_lower)

        cutoff_ts_u = cutoff_date.timestamp() if cutoff_date else None

        def _unpub_ver_is_new(ver: str) -> bool:
            if cutoff_ts_u is None:
                return False
            try:
                return os.stat(os.path.join(layer_path, ver)).st_mtime > cutoff_ts_u
            except OSError:
                return False

        self.setWindowTitle(f"Unpublished Versions — {layer_name}")
        self.setMinimumWidth(280)
        self.setStyleSheet("""
            QDialog { background-color: #1E1E1E; color: #DCDCDC; }
            QLabel  { color: #AAAAAA; font-size: 11px; }
            QPushButton { background-color: #2D2D2D; color: #DCDCDC;
                          border: 1px solid #444; border-radius: 3px;
                          padding: 4px 14px; }
            QPushButton:hover { background-color: #3A3A3A; }
        """)

        vlay = QtWidgets.QVBoxLayout(self)
        vlay.setSpacing(8)

        note = QtWidgets.QLabel(
            "These versions are <b style='color:#00D2FF'>not published</b>"
            " and will be removed during cleanse."
        )
        note.setTextFormat(QtCore.Qt.TextFormat.RichText)
        vlay.addWidget(note)

        if cutoff_ts_u is not None:
            excl_note = QtWidgets.QLabel(
                "<span style='color:#888'>&#x26A0; Greyed versions are within the exclude window"
                " — they will be skipped during cleanse.</span>"
            )
            excl_note.setTextFormat(QtCore.Qt.TextFormat.RichText)
            excl_note.setWordWrap(True)
            vlay.addWidget(excl_note)

        if unpub_vers:
            for ver in unpub_vers:
                if ver in keep_n_display:
                    lock_row = QtWidgets.QWidget()
                    lock_row.setStyleSheet("background: transparent;")
                    lr = QtWidgets.QHBoxLayout(lock_row)
                    lr.setContentsMargins(0, 0, 0, 0)
                    lr.setSpacing(4)
                    lock_icon = QtWidgets.QLabel()
                    lock_icon.setPixmap(_make_lock_pixmap(14))
                    lock_name = QtWidgets.QLabel(ver)
                    lock_name.setStyleSheet("color: #2EC866; font-family: 'Consolas'; font-size: 11px;")
                    lock_prot = QtWidgets.QLabel("protected")
                    lock_prot.setStyleSheet("color: #1A6640; font-size: 10px; font-style: italic;")
                    lr.addWidget(lock_icon)
                    lr.addWidget(lock_name)
                    lr.addWidget(lock_prot)
                    lr.addStretch()
                    vlay.addWidget(lock_row)
                    continue
                is_new = _unpub_ver_is_new(ver)
                if is_new:
                    excl_row = QtWidgets.QWidget()
                    excl_row.setStyleSheet("background: transparent;")
                    er = QtWidgets.QHBoxLayout(excl_row)
                    er.setContentsMargins(0, 0, 0, 0)
                    er.setSpacing(4)
                    excl_icn = QtWidgets.QLabel()
                    excl_icn.setPixmap(_make_excl_pixmap(14))
                    excl_name = QtWidgets.QLabel(ver)
                    excl_name.setStyleSheet("color: #666; font-family: 'Consolas'; font-size: 11px;")
                    excl_lbl = QtWidgets.QLabel("too recent")
                    excl_lbl.setStyleSheet("color: #444; font-size: 10px; font-style: italic;")
                    er.addWidget(excl_icn)
                    er.addWidget(excl_name)
                    er.addWidget(excl_lbl)
                    er.addStretch()
                    vlay.addWidget(excl_row)
                    continue
                lbl = QtWidgets.QLabel(ver)
                lbl.setStyleSheet(
                    "color: #00D2FF; font-family: 'Consolas'; font-size: 11px; padding: 1px 0;"
                )
                vlay.addWidget(lbl)
        else:
            lbl = QtWidgets.QLabel("No unpublished version folders found.")
            lbl.setStyleSheet("color: #666; font-style: italic;")
            vlay.addWidget(lbl)

        # Show previously deleted unpublished versions sourced from JSON logs.
        deleted_unpub = sorted(v for v in deleted_versions if v.lower() not in pub_lower)
        if deleted_unpub:
            sep = QtWidgets.QLabel("Previously deleted:")
            sep.setStyleSheet("color: #555; font-size: 10px; margin-top: 6px;")
            vlay.addWidget(sep)
            _del_cb_ss_u = (
                "QCheckBox { color: #7A1A1A; font-size: 11px; spacing: 6px; }"
                "QCheckBox::indicator { width: 14px; height: 14px;"
                " background: #2A0A0A; border: 1px solid #5A1A1A; border-radius: 2px; }"
            )
            for ver in deleted_unpub:
                del_cb = QtWidgets.QCheckBox(ver)
                del_cb.setChecked(False)
                del_cb.setEnabled(False)
                del_cb.setStyleSheet(_del_cb_ss_u)
                vlay.addWidget(del_cb)

        btn_row = QtWidgets.QHBoxLayout()
        btn_row.addStretch()
        explore_btn = QtWidgets.QPushButton("Open in Explorer")
        close_btn   = QtWidgets.QPushButton("Close")
        btn_row.addWidget(explore_btn)
        btn_row.addWidget(close_btn)
        vlay.addLayout(btn_row)

        explore_btn.clicked.connect(
            lambda: subprocess.Popen(f'explorer "{layer_path}"')
        )
        close_btn.clicked.connect(self.reject)
