import os
import datetime
from PySide6 import QtWidgets, QtCore

from icons.draw import _make_lock_pixmap, _make_excl_pixmap


class PublishDialog(QtWidgets.QDialog):
    def __init__(self, parent, layer_name: str, layer_path: str,
                 pub_versions: set, skip_versions: set,
                 keep_n_display: set, cutoff_date,
                 ver_gb_map: dict, pub_gb: float,
                 deleted_versions: set):
        super().__init__(parent)
        self._pub_versions = pub_versions
        self._checks: list[tuple[str, QtWidgets.QCheckBox]] = []

        currently_for_del = pub_versions - skip_versions

        cutoff_ts = cutoff_date.timestamp() if cutoff_date else None

        def _ver_is_new(ver: str) -> bool:
            if cutoff_ts is None:
                return False
            try:
                return os.stat(os.path.join(layer_path, ver)).st_mtime > cutoff_ts
            except OSError:
                return False

        self.setWindowTitle(f"Published Versions — {layer_name}")
        self.setMinimumWidth(320)
        self.setStyleSheet("""
            QDialog { background-color: #1E1E1E; color: #DCDCDC; }
            QLabel  { color: #AAAAAA; font-size: 11px; }
            QCheckBox { color: #DCDCDC; font-size: 11px; spacing: 6px; }
            QCheckBox::indicator { width: 14px; height: 14px;
                border: 1px solid #444; border-radius: 2px; background: #2A2A2A; }
            QCheckBox::indicator:checked { background: #4CAF50; border-color: #2E7D32; }
            QCheckBox:disabled { color: #444; }
            QCheckBox::indicator:disabled { background: #1A1A1A; border-color: #333; }
            QPushButton { background-color: #2D2D2D; color: #DCDCDC;
                          border: 1px solid #444; border-radius: 3px;
                          padding: 4px 14px; }
            QPushButton:hover { background-color: #3A3A3A; }
        """)

        vlay = QtWidgets.QVBoxLayout(self)
        vlay.setSpacing(8)

        note = QtWidgets.QLabel(
            "Checked versions will be <b style='color:#FF6666'>included in deletion</b>."
        )
        note.setTextFormat(QtCore.Qt.TextFormat.RichText)
        vlay.addWidget(note)

        if cutoff_ts is not None:
            excl_note = QtWidgets.QLabel(
                "<span style='color:#888'>&#x26A0; Greyed versions are within the exclude window"
                " — they cannot be selected for deletion.</span>"
            )
            excl_note.setTextFormat(QtCore.Qt.TextFormat.RichText)
            excl_note.setWordWrap(True)
            vlay.addWidget(excl_note)

        _del_cb_ss = (
            "QCheckBox { color: #7A1A1A; font-size: 11px; spacing: 6px; }"
            "QCheckBox::indicator { width: 14px; height: 14px;"
            " background: #2A0A0A; border: 1px solid #5A1A1A; border-radius: 2px; }"
        )

        for ver in sorted(pub_versions):
            if ver in deleted_versions:
                del_cb = QtWidgets.QCheckBox(ver)
                del_cb.setChecked(False)
                del_cb.setEnabled(False)
                del_cb.setStyleSheet(_del_cb_ss)
                vlay.addWidget(del_cb)
                continue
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
            is_new = _ver_is_new(ver)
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
            cb = QtWidgets.QCheckBox(ver)
            cb.setChecked(ver in currently_for_del)
            vlay.addWidget(cb)
            self._checks.append((ver, cb))

        btn_row = QtWidgets.QHBoxLayout()
        btn_row.addStretch()
        ok_btn     = QtWidgets.QPushButton("OK")
        cancel_btn = QtWidgets.QPushButton("Cancel")
        btn_row.addWidget(ok_btn)
        btn_row.addWidget(cancel_btn)
        vlay.addLayout(btn_row)

        ok_btn.clicked.connect(self.accept)
        cancel_btn.clicked.connect(self.reject)

    @property
    def new_skip(self) -> set:
        """The set of pub_versions NOT selected for deletion (i.e. to keep/skip)."""
        selected_for_del = {ver for ver, cb in self._checks if cb.isChecked()}
        return self._pub_versions - selected_for_del
