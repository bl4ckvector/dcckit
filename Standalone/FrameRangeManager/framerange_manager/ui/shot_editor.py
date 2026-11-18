from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox, QFormLayout, QFrame, QHBoxLayout, QLabel,
    QLineEdit, QPlainTextEdit, QPushButton, QSizePolicy,
    QSpinBox, QVBoxLayout, QWidget,
)

if TYPE_CHECKING:
    from framerange_manager.core.schema import ShotFrameRange

_VALID_FPS = [23.976, 24.0, 25.0, 29.97, 30.0, 48.0, 60.0]
_FPS_LABELS = ["23.976", "24", "25", "29.97", "30", "48", "60"]


class ShotEditor(QWidget):
    """Right panel: frame range form for the selected shot.

    Emits:
        save_requested(ShotFrameRange)
        diff_requested(ShotFrameRange)
        pull_requested()
    """

    save_requested = Signal(object)
    diff_requested = Signal(object)
    pull_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

        self._root_layout = QVBoxLayout(self)
        self._root_layout.setContentsMargins(16, 12, 16, 12)
        self._root_layout.setSpacing(0)

        self._no_shot = QLabel("Select a shot to edit")
        self._no_shot.setObjectName("no_shot_label")
        self._no_shot.setAlignment(Qt.AlignCenter)
        self._root_layout.addWidget(self._no_shot)

        self._form_widget = QWidget()
        self._build_form()
        self._form_widget.setVisible(False)
        self._root_layout.addWidget(self._form_widget)

        self._current: ShotFrameRange | None = None
        self._project = ""
        self._sequence = ""
        self._shot_id = ""

    # ── Public API ───────────────────────────────────────────

    def load(
        self, fr: "ShotFrameRange | None", project: str, sequence: str, shot_id: str,
        can_pull: bool = False,
    ):
        """Populate the form. Pass fr=None for a shot with no existing data.

        can_pull enables the "Pull from ShotGrid" button — true when the shot
        has a resolved ShotGrid id and ShotGrid is enabled.
        """
        from framerange_manager.core.schema import ShotFrameRange

        self._project  = project
        self._sequence = sequence
        self._shot_id  = shot_id

        self._shot_title.setText(shot_id)
        self._no_shot.setVisible(False)
        self._form_widget.setVisible(True)

        if fr is None:
            # Blank defaults — coordinator must fill in
            fr = ShotFrameRange(
                project=project, sequence=sequence, shot=shot_id,
                start_frame=1001, end_frame=1100,
                handle_in=8, handle_out=8, fps=24.0,
            )

        self._current = fr
        self._loading = True
        self._spin_start.setValue(fr.start_frame)
        self._spin_end.setValue(fr.end_frame)
        self._spin_handle_in.setValue(fr.handle_in)
        self._spin_handle_out.setValue(fr.handle_out)
        self._spin_cut_in.setValue(fr.cut_in)
        self._spin_cut_out.setValue(fr.cut_out)

        fps_idx = _nearest_fps_index(fr.fps)
        self._fps_combo.setCurrentIndex(fps_idx)

        self._line_timecode.setText(fr.timecode or "00:00:00:00")
        self._notes.setPlainText(fr.notes or "")
        self._loading = False

        self._refresh_durations()
        self._update_last_saved(fr)
        self._btn_save.setEnabled(True)
        self._btn_diff.setEnabled(True)
        self._btn_pull.setEnabled(can_pull)

    def get_frame_range(self) -> "ShotFrameRange":
        """Read all form fields and return a ShotFrameRange."""
        from framerange_manager.core.schema import ShotFrameRange
        fps_idx = self._fps_combo.currentIndex()
        fps = _VALID_FPS[fps_idx] if 0 <= fps_idx < len(_VALID_FPS) else 24.0
        return ShotFrameRange(
            project     = self._project,
            sequence    = self._sequence,
            shot        = self._shot_id,
            start_frame = self._spin_start.value(),
            end_frame   = self._spin_end.value(),
            handle_in   = self._spin_handle_in.value(),
            handle_out  = self._spin_handle_out.value(),
            fps         = fps,
            timecode    = self._line_timecode.text().strip() or "00:00:00:00",
            notes       = self._notes.toPlainText().strip(),
            updated_by  = self._current.updated_by if self._current else "",
            updated_at  = self._current.updated_at if self._current else "",
        )

    def mark_saved(self, fr: "ShotFrameRange"):
        """Called by the main window after a successful save."""
        self._current = fr
        self._update_last_saved(fr)

    # ── Form construction ─────────────────────────────────────

    def _build_form(self):
        layout = QVBoxLayout(self._form_widget)
        layout.setSpacing(10)
        layout.setContentsMargins(0, 0, 0, 0)

        # Shot title
        self._shot_title = QLabel("")
        self._shot_title.setObjectName("shot_title")
        layout.addWidget(self._shot_title)

        form = QFormLayout()
        form.setSpacing(8)
        form.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)
        form.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)

        # Editable inputs
        self._spin_start = _make_spinbox(0, 999999)
        self._spin_end   = _make_spinbox(0, 999999)
        self._spin_handle_in  = _make_spinbox(0, 9999)
        self._spin_handle_out = _make_spinbox(0, 9999)

        for spin in (self._spin_start, self._spin_end, self._spin_handle_in, self._spin_handle_out):
            spin.valueChanged.connect(self._on_range_changed)

        form.addRow(_lbl("Start Frame"), self._spin_start)
        form.addRow(_lbl("End Frame"),   self._spin_end)
        form.addRow(_lbl("Handle In"),   self._spin_handle_in)
        form.addRow(_lbl("Handle Out"),  self._spin_handle_out)

        form.addRow(_make_section_sep("Cut Points"))

        # Cut In / Cut Out — editable; editing back-calculates start/end
        self._spin_cut_in  = _make_spinbox(0, 999999)
        self._spin_cut_out = _make_spinbox(0, 999999)
        self._spin_cut_in.valueChanged.connect(self._on_cut_changed)
        self._spin_cut_out.valueChanged.connect(self._on_cut_changed)

        self._lbl_cut_dur   = _computed_value()
        self._lbl_total_dur = _computed_value()

        form.addRow(_lbl("Cut In"),          self._spin_cut_in)
        form.addRow(_lbl("Cut Out"),         self._spin_cut_out)
        form.addRow(_computed_lbl("Cut Duration"),   self._lbl_cut_dur)
        form.addRow(_computed_lbl("Total Duration"), self._lbl_total_dur)

        form.addRow(_make_section_sep("Metadata"))

        # FPS
        self._fps_combo = QComboBox()
        self._fps_combo.addItems(_FPS_LABELS)
        form.addRow(_lbl("FPS"), self._fps_combo)

        # Timecode
        self._line_timecode = QLineEdit()
        self._line_timecode.setPlaceholderText("00:00:00:00")
        form.addRow(_lbl("Timecode"), self._line_timecode)

        # Notes
        self._notes = QPlainTextEdit()
        self._notes.setPlaceholderText("Optional notes…")
        self._notes.setMaximumHeight(60)
        form.addRow(_lbl("Notes"), self._notes)

        layout.addLayout(form)

        # Last saved info
        self._last_saved_lbl = QLabel("")
        self._last_saved_lbl.setObjectName("last_saved_label")
        layout.addWidget(self._last_saved_lbl)

        layout.addStretch()

        # Buttons
        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)

        self._btn_pull = QPushButton("Pull from ShotGrid")
        self._btn_pull.setToolTip("Fetch the current cut in/out from ShotGrid into this form (not yet saved)")
        self._btn_pull.setEnabled(False)
        self._btn_pull.clicked.connect(self._on_pull)

        self._btn_diff = QPushButton("Show Diff")
        self._btn_diff.setEnabled(False)
        self._btn_diff.clicked.connect(self._on_diff)

        self._btn_save = QPushButton("Save")
        self._btn_save.setObjectName("btn_save")
        self._btn_save.setEnabled(False)
        self._btn_save.clicked.connect(self._on_save)

        btn_row.addWidget(self._btn_pull)
        btn_row.addStretch()
        btn_row.addWidget(self._btn_diff)
        btn_row.addWidget(self._btn_save)
        layout.addLayout(btn_row)

        self._loading = False

    def _on_range_changed(self):
        """Start/End/Handle edited → push derived cut values into cut spinboxes."""
        if self._loading:
            return
        self._loading = True
        start = self._spin_start.value()
        end   = self._spin_end.value()
        hi    = self._spin_handle_in.value()
        ho    = self._spin_handle_out.value()
        self._spin_cut_in.setValue(start + hi)
        self._spin_cut_out.setValue(end - ho)
        self._loading = False
        self._refresh_durations()

    def _on_cut_changed(self):
        """Cut In/Out edited → back-calculate Start/End frame."""
        if self._loading:
            return
        self._loading = True
        cut_in  = self._spin_cut_in.value()
        cut_out = self._spin_cut_out.value()
        hi = self._spin_handle_in.value()
        ho = self._spin_handle_out.value()
        self._spin_start.setValue(cut_in - hi)
        self._spin_end.setValue(cut_out + ho)
        self._loading = False
        self._refresh_durations()

    def _refresh_durations(self):
        start   = self._spin_start.value()
        end     = self._spin_end.value()
        cut_in  = self._spin_cut_in.value()
        cut_out = self._spin_cut_out.value()
        if cut_in < cut_out and start < end:
            self._lbl_cut_dur.setText(f"{cut_out - cut_in + 1} frames")
            self._lbl_total_dur.setText(f"{end - start + 1} frames")
        else:
            self._lbl_cut_dur.setText("—")
            self._lbl_total_dur.setText("—")

    def _update_last_saved(self, fr: "ShotFrameRange"):
        if fr.updated_by or fr.updated_at:
            date = fr.updated_at[:10] if fr.updated_at else ""
            self._last_saved_lbl.setText(
                f"Last saved: {fr.updated_by or '—'}  {date}"
            )
        else:
            self._last_saved_lbl.setText("Not yet saved")

    def _on_diff(self):
        self.diff_requested.emit(self.get_frame_range())

    def _on_save(self):
        self.save_requested.emit(self.get_frame_range())

    def _on_pull(self):
        self.pull_requested.emit()


# ── Widget factories ──────────────────────────────────────────

def _make_spinbox(minimum: int, maximum: int) -> QSpinBox:
    sb = QSpinBox()
    sb.setRange(minimum, maximum)
    sb.setFixedWidth(100)
    return sb


def _lbl(text: str) -> QLabel:
    l = QLabel(text)
    l.setStyleSheet("color: #888888;")
    return l


def _computed_lbl(text: str) -> QLabel:
    l = QLabel(text)
    l.setObjectName("computed_label")
    return l


def _computed_value() -> QLabel:
    l = QLabel("—")
    l.setObjectName("computed_value")
    return l


def _make_section_sep(title: str) -> QWidget:
    """Horizontal separator with an inline section label: 'LABEL ─────────'."""
    w = QWidget()
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 10, 0, 2)
    h.setSpacing(8)
    lbl = QLabel(title)
    lbl.setObjectName("section_sep_label")
    line = QFrame()
    line.setFrameShape(QFrame.HLine)
    line.setObjectName("divider")
    h.addWidget(lbl)
    h.addWidget(line, 1)
    return w


def _nearest_fps_index(fps: float) -> int:
    best = 0
    best_delta = float("inf")
    for i, v in enumerate(_VALID_FPS):
        delta = abs(v - fps)
        if delta < best_delta:
            best_delta = delta
            best = i
    return best
