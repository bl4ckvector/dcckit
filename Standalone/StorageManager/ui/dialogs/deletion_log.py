import os
import datetime
import json
from PySide6 import QtWidgets, QtCore

from core.constants import _STORAGE_LOG_ROOT


class DeletionLogDialog(QtWidgets.QDialog):
    """Popup showing deletion history from the master log."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Deletion Logs")
        self.setMinimumWidth(500)
        self.setMinimumHeight(560)
        self.setWindowFlag(QtCore.Qt.WindowType.WindowContextHelpButtonHint, False)
        self.setStyleSheet("""
            QDialog { background-color: #1A1A1A; color: #CCCCCC; }
            QLabel  { color: #CCCCCC; }
            QGroupBox {
                color: #888888; font-size: 10px; font-weight: bold;
                border: 1px solid #2A2A2A; border-radius: 4px;
                margin-top: 6px; padding-top: 4px;
            }
            QGroupBox::title { subcontrol-origin: margin; left: 8px; }
            QSpinBox {
                background-color: #1E2D3D; color: #00D2FF;
                border: 2px solid #005A70; border-radius: 5px;
                padding: 4px; font-size: 16px; font-weight: bold;
            }
            QSpinBox::up-button, QSpinBox::down-button { width: 18px; }
            QComboBox {
                background-color: #2A2A2A; color: #CCCCCC;
                border: 1px solid #444; border-radius: 3px; padding: 4px 8px;
            }
            QComboBox QAbstractItemView { background-color: #2A2A2A; color: #CCCCCC; }
            QPushButton {
                background-color: #2A2A2A; color: #888;
                border: 1px solid #444; border-radius: 4px;
                padding: 5px 14px; font-weight: bold;
            }
            QPushButton:hover { background-color: #3A3A3A; color: #AAAAAA; border-color: #666; }
            QScrollArea { border: 1px solid #222; border-radius: 3px; }
        """)
        self._results: list = []
        self._build_ui()

    # ── UI construction ───────────────────────────────────────────────────────

    def _build_ui(self):
        main = QtWidgets.QVBoxLayout(self)
        main.setContentsMargins(16, 14, 16, 14)
        main.setSpacing(10)

        # Title
        title = QtWidgets.QLabel("Deletion Logs")
        title.setStyleSheet("font-size: 15px; font-weight: bold; color: #00D2FF;")
        main.addWidget(title)

        # Time picker
        time_box = QtWidgets.QGroupBox("Time Window")
        time_h = QtWidgets.QHBoxLayout(time_box)
        time_h.setSpacing(8)

        self.days_spin = QtWidgets.QSpinBox()
        self.days_spin.setRange(0, 30)
        self.days_spin.setValue(1)
        self.days_spin.setFixedWidth(66)
        self.days_spin.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)

        self.hours_spin = QtWidgets.QSpinBox()
        self.hours_spin.setRange(0, 23)
        self.hours_spin.setValue(0)
        self.hours_spin.setFixedWidth(66)
        self.hours_spin.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)

        def _lbl(text):
            l = QtWidgets.QLabel(text)
            l.setStyleSheet("color: #888; font-size: 11px;")
            return l

        time_h.addWidget(_lbl("Show last:"))
        time_h.addWidget(self.days_spin)
        time_h.addWidget(_lbl("Days"))
        time_h.addSpacing(8)
        time_h.addWidget(self.hours_spin)
        time_h.addWidget(_lbl("Hours"))
        time_h.addStretch()
        main.addWidget(time_box)

        # Filters
        filter_box = QtWidgets.QGroupBox("Filters")
        filter_form = QtWidgets.QFormLayout(filter_box)
        filter_form.setSpacing(6)
        filter_form.setLabelAlignment(QtCore.Qt.AlignmentFlag.AlignRight)

        self.f_proj_combo = QtWidgets.QComboBox()
        self.f_seq_combo  = QtWidgets.QComboBox()
        self.f_shot_combo = QtWidgets.QComboBox()
        for cb in (self.f_proj_combo, self.f_seq_combo, self.f_shot_combo):
            cb.setFixedHeight(26)

        filter_form.addRow("Project:",  self.f_proj_combo)
        filter_form.addRow("Sequence:", self.f_seq_combo)
        filter_form.addRow("Shot:",     self.f_shot_combo)
        main.addWidget(filter_box)

        # Calculate button
        self.calc_btn = QtWidgets.QPushButton("Calculate")
        self.calc_btn.setFixedHeight(30)
        self.calc_btn.setStyleSheet(
            "QPushButton { background-color: #004A5A; color: #00D2FF;"
            " border: 1px solid #005A70; border-radius: 4px; font-weight: bold; }"
            "QPushButton:hover { background-color: #005A6A; }"
        )
        main.addWidget(self.calc_btn)

        # Summary banner
        self.summary_lbl = QtWidgets.QLabel("")
        self.summary_lbl.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.summary_lbl.setStyleSheet(
            "background-color: #0D1F2D; color: #00D2FF; font-size: 18px;"
            " font-weight: bold; padding: 10px; border-radius: 4px;"
            " border: 1px solid #1A4A60;"
        )
        self.summary_lbl.hide()
        main.addWidget(self.summary_lbl)

        # Scrollable results list
        self.scroll_area = QtWidgets.QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setMinimumHeight(160)
        self.scroll_area.setStyleSheet("QScrollArea { background-color: #111; }")
        self._results_widget = QtWidgets.QWidget()
        self._results_widget.setStyleSheet("background-color: #111;")
        self._results_layout = QtWidgets.QVBoxLayout(self._results_widget)
        self._results_layout.setSpacing(2)
        self._results_layout.setContentsMargins(6, 6, 6, 6)
        self._results_layout.addStretch()
        self.scroll_area.setWidget(self._results_widget)
        main.addWidget(self.scroll_area)

        # Warning label
        self.warn_lbl = QtWidgets.QLabel("")
        self.warn_lbl.setStyleSheet("color: #FF8C00; font-size: 10px;")
        self.warn_lbl.hide()
        main.addWidget(self.warn_lbl)

        # Export button
        self.export_btn = QtWidgets.QPushButton("Export JSON")
        self.export_btn.setFixedHeight(28)
        self.export_btn.setEnabled(False)
        self.export_btn.setStyleSheet(
            "QPushButton          { background-color: #2A2A2A; color: #555;"
            " border: 1px solid #383838; border-radius: 4px; font-size: 11px; }"
            "QPushButton:enabled  { background-color: #003845; color: #00D2FF;"
            " border-color: #005A70; }"
            "QPushButton:enabled:hover { background-color: #004A5A; }"
        )
        main.addWidget(self.export_btn)

        # Connections
        self.calc_btn.clicked.connect(self._calculate)
        self.export_btn.clicked.connect(self._export_json)
        self.f_proj_combo.currentTextChanged.connect(self._on_project_changed)
        self.f_seq_combo.currentTextChanged.connect(self._on_seq_changed)

        self._populate_projects()

    # ── Data helpers ──────────────────────────────────────────────────────────

    def _list_dirs(self, *path_parts) -> list:
        base = os.path.join(_STORAGE_LOG_ROOT, *path_parts)
        try:
            return sorted(d for d in os.listdir(base) if os.path.isdir(os.path.join(base, d)))
        except Exception:
            return []

    def _scan_logs(
        self,
        cutoff: datetime.datetime,
        proj_filter: str,
        seq_filter: str,
        shot_filter: str,
    ) -> list:
        results = []
        cutoff_ts = cutoff.timestamp()
        root_parts = os.path.normpath(_STORAGE_LOG_ROOT).split(os.sep)

        for dirpath, _, filenames in os.walk(_STORAGE_LOG_ROOT):
            for fname in filenames:
                if not (fname.startswith("SM_LOG_") and fname.endswith(".json")):
                    continue
                fpath = os.path.join(dirpath, fname)
                try:
                    if os.path.getmtime(fpath) < cutoff_ts:
                        continue
                    rel = os.path.normpath(fpath).split(os.sep)[len(root_parts):]
                    if len(rel) < 5:
                        continue
                    file_proj, file_seq, file_shot = rel[0], rel[1], rel[2]
                except Exception:
                    continue
                if proj_filter != "All Projects" and file_proj != proj_filter:
                    continue
                if seq_filter  != "All Sequences" and file_seq  != seq_filter:
                    continue
                if shot_filter != "All Shots"     and file_shot != shot_filter:
                    continue
                try:
                    with open(fpath, "r", encoding="utf-8") as f:
                        record = json.load(f)
                    ts = datetime.datetime.fromisoformat(record.get("timestamp", ""))
                    if ts >= cutoff:
                        results.append(record)
                except Exception:
                    continue
        return results

    def _populate_projects(self):
        projects = self._list_dirs()
        self.f_proj_combo.blockSignals(True)
        self.f_proj_combo.clear()
        self.f_proj_combo.addItem("All Projects")
        for p in projects:
            self.f_proj_combo.addItem(p)
        self.f_proj_combo.blockSignals(False)
        self._on_project_changed()

    def _on_project_changed(self):
        proj = self.f_proj_combo.currentText()
        seqs = self._list_dirs(proj) if proj != "All Projects" else []
        self.f_seq_combo.blockSignals(True)
        self.f_seq_combo.clear()
        self.f_seq_combo.addItem("All Sequences")
        for s in seqs:
            self.f_seq_combo.addItem(s)
        self.f_seq_combo.blockSignals(False)
        self._on_seq_changed()

    def _on_seq_changed(self):
        proj = self.f_proj_combo.currentText()
        seq  = self.f_seq_combo.currentText()
        shots = (
            self._list_dirs(proj, seq)
            if proj != "All Projects" and seq != "All Sequences"
            else []
        )
        self.f_shot_combo.blockSignals(True)
        self.f_shot_combo.clear()
        self.f_shot_combo.addItem("All Shots")
        for s in shots:
            self.f_shot_combo.addItem(s)
        self.f_shot_combo.blockSignals(False)

    # ── Calculate ─────────────────────────────────────────────────────────────

    def _calculate(self):
        days  = self.days_spin.value()
        hours = self.hours_spin.value()
        if days == 0 and hours == 0:
            QtWidgets.QMessageBox.warning(self, "Invalid Range", "Set at least 1 hour or 1 day.")
            return

        cutoff = datetime.datetime.now() - datetime.timedelta(days=days, hours=hours)
        proj   = self.f_proj_combo.currentText()
        seq    = self.f_seq_combo.currentText()
        shot   = self.f_shot_combo.currentText()

        in_window = self._scan_logs(cutoff, proj, seq, shot)

        success = [r for r in in_window if r.get("successful_reclaimed") != "deleting"]
        failed  = [r for r in in_window if r.get("successful_reclaimed") == "deleting"]

        total_gb    = sum(r.get("total_gb_reclaimed", 0) for r in success)
        self._results = success

        # Summary banner
        self.summary_lbl.setText(f"Space Reclaimed:  {total_gb:.2f} GB")
        self.summary_lbl.show()

        # Warning
        if failed:
            self.warn_lbl.setText(f"⚠  {len(failed)} deletion(s) may have failed (stuck in 'deleting' state)")
            self.warn_lbl.show()
        else:
            self.warn_lbl.hide()

        # Clear old rows (preserve trailing stretch)
        while self._results_layout.count() > 1:
            item = self._results_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        now = datetime.datetime.now()
        for r in sorted(success, key=lambda x: x.get("timestamp", ""), reverse=True):
            row = self._make_row(r, now)
            self._results_layout.insertWidget(self._results_layout.count() - 1, row)

        self.export_btn.setEnabled(bool(success))

    def _make_row(self, r: dict, now: datetime.datetime) -> QtWidgets.QWidget:
        w = QtWidgets.QWidget()
        w.setStyleSheet("background-color: #1E1E1E; border-radius: 3px;")
        h = QtWidgets.QHBoxLayout(w)
        h.setContentsMargins(8, 5, 8, 5)
        h.setSpacing(8)

        try:
            ts    = datetime.datetime.fromisoformat(r.get("timestamp", ""))
            delta = int((now - ts).total_seconds())
            if delta < 3600:
                age = f"{delta // 60}m ago"
            elif delta < 86400:
                age = f"{delta // 3600}h ago"
            else:
                age = f"{delta // 86400}d ago"
        except Exception:
            age = "?"

        def cell(text, width, style):
            lbl = QtWidgets.QLabel(text)
            lbl.setStyleSheet(f"{style} background: transparent;")
            if width:
                lbl.setFixedWidth(width)
            return lbl

        h.addWidget(cell(r.get("shot", "?"),      90,  "color: #FFFFFF; font-weight: bold; font-size: 11px;"))
        h.addWidget(cell(f"{r.get('total_gb_reclaimed', 0):.2f} GB",
                         70, "color: #00D2FF; font-size: 11px;"))
        h.addWidget(cell(r.get("performed_by", "?"), 75, "color: #AAAAAA; font-size: 10px;"))

        comment = r.get("comment", "")
        comment_short = (comment[:28] + "…") if len(comment) > 28 else comment
        c_lbl = QtWidgets.QLabel(comment_short)
        c_lbl.setStyleSheet("color: #777; font-size: 10px; font-style: italic; background: transparent;")
        c_lbl.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Preferred)
        h.addWidget(c_lbl)

        h.addWidget(cell(age, 52, "color: #555; font-size: 10px;"))
        return w

    # ── Export ────────────────────────────────────────────────────────────────

    def _export_json(self):
        if not self._results:
            return

        proj = self.f_proj_combo.currentText()
        proj_part = proj if proj != "All Projects" else "all"
        default_name = (
            f"deletion_log_{proj_part}_{datetime.datetime.now().strftime('%Y%m%d_%H%M')}.json"
        )
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "Export Deletion Log", default_name, "JSON Files (*.json)"
        )
        if not path:
            return

        projects: dict = {}
        for r in self._results:
            proj = r.get("project", "Unknown")
            if proj not in projects:
                projects[proj] = {"gb_reclaimed": 0.0, "deletions": []}
            projects[proj]["gb_reclaimed"] = round(
                projects[proj]["gb_reclaimed"] + r.get("total_gb_reclaimed", 0), 4
            )
            projects[proj]["deletions"].append({
                "sequence":      r.get("sequence", ""),
                "shot":          r.get("shot", ""),
                "department":    r.get("department", ""),
                "deleted_by":    r.get("performed_by", ""),
                "deleted_at":    r.get("timestamp", ""),
                "gb_reclaimed":  r.get("total_gb_reclaimed", 0),
                "comment":       r.get("comment", ""),
                "status":        "success" if r.get("successful_reclaimed") is True else "legacy",
                "deleted_paths": r.get("deleted_paths", []),
            })

        export = {
            "exported_at": datetime.datetime.now().isoformat(),
            "window":   {"days": self.days_spin.value(), "hours": self.hours_spin.value()},
            "filters":  {
                "project":  self.f_proj_combo.currentText(),
                "sequence": self.f_seq_combo.currentText(),
                "shot":     self.f_shot_combo.currentText(),
            },
            "summary": {
                "total_gb_reclaimed": round(
                    sum(r.get("total_gb_reclaimed", 0) for r in self._results), 4
                ),
                "total_deletions": len(self._results),
            },
            "projects": projects,
        }

        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(export, f, indent=2)
            QtWidgets.QMessageBox.information(self, "Exported", f"Saved to:\n{path}")
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, "Export Failed", str(exc))
