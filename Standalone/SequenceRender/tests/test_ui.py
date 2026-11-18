"""UI tests - drive the real window offscreen with a fake project DB.

No pytest-qt: a session QApplication on the offscreen platform, and a helper that
waits for worker tasks and flushes their queued signals. Modals are patched so
an unexpected prompt fails instead of hanging the suite.
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox  # noqa: E402

from fakes import FakeSource, make_hip, make_master  # noqa: E402
from seqr.core.session import SequenceSession  # noqa: E402
from seqr.ui import main_window as mw  # noqa: E402
from seqr.ui.shot_model import COL_ENABLED, COL_MASTER, COL_NOTES, COL_RENDER  # noqa: E402


@pytest.fixture(scope="session")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def prompts(monkeypatch):
    asked = []

    def question(*args, **kwargs):
        asked.append(args[2])
        return QMessageBox.Discard
    monkeypatch.setattr(QMessageBox, "question", question)
    return asked


def settle(qapp, window):
    for _ in range(20):
        window.tasks.wait()
        qapp.processEvents()
        if not window.tasks.busy:
            qapp.processEvents()
            if not window.tasks.busy:
                return


@pytest.fixture
def window(qapp, tmp_path, prompts):
    make_master(tmp_path, "A6", "EP001", "EP001_0010")
    make_master(tmp_path, "A6", "EP001", "EP001_0020")
    win = mw.SequenceRenderWindow(SequenceSession(FakeSource(), root=tmp_path), show="A6", sequence="EP001")
    settle(qapp, win)
    yield win
    win.dirty = False
    win.close()


def _cell(win, row, col, role=Qt.DisplayRole):
    return win.model.data(win.model.index(row, col), role)


def test_opens_on_requested_sequence(window):
    assert window.show_combo.currentText() == "A6"
    assert window.seq_combo.currentText() == "EP001"
    assert window.model.rowCount() == 3
    assert _cell(window, 0, COL_MASTER) == "current"
    assert _cell(window, 2, COL_MASTER) == "missing"
    assert "no frame range" in _cell(window, 2, COL_NOTES)
    assert "no resolution" in _cell(window, 1, COL_NOTES)
    assert _cell(window, 0, COL_RENDER) == "none"
    assert window.manifest_label.property("state") == "missing"
    assert window.hip_label.property("state") == "missing"


def test_preview_and_submit_stay_disabled_until_phase_1(window):
    window._select_renderable()
    assert not window.preview_btn.isEnabled() and not window.submit_btn.isEnabled()
    assert "phase 1" in window.submit_btn.toolTip()
    assert window.plan_btn.isEnabled()


def test_problem_rows_are_not_checkable(window):
    flags = window.model.flags(window.model.index(2, COL_ENABLED))
    assert not flags & Qt.ItemIsUserCheckable
    assert window.model.flags(window.model.index(0, COL_ENABLED)) & Qt.ItemIsUserCheckable


def test_toggle_marks_dirty_then_write_saves(qapp, window):
    index = window.model.index(0, COL_ENABLED)
    window.model.setData(index, Qt.Unchecked.value, Qt.CheckStateRole)
    assert window.dirty and window.manifest_label.property("state") == "dirty"
    assert _cell(window, 0, COL_ENABLED, Qt.CheckStateRole) == Qt.Unchecked
    window._write_manifest()
    settle(qapp, window)
    assert not window.dirty and window.view.manifest_path.exists()
    assert window.manifest_label.property("state") == "ready"


def test_refresh_with_unsaved_toggles_asks_first(qapp, window, prompts):
    window.model.setData(window.model.index(0, COL_ENABLED), Qt.Unchecked.value, Qt.CheckStateRole)
    window._load_sequence()
    settle(qapp, window)
    assert prompts and "Discard" in prompts[0]
    assert _cell(window, 0, COL_ENABLED, Qt.CheckStateRole) == Qt.Checked


def test_switching_sequence_reloads_grid(qapp, window):
    window.seq_combo.setCurrentText("EP002")
    settle(qapp, window)
    assert window.model.rowCount() == 1 and window.model.shot_at(0) == "EP002_0010"


def test_select_renderable_selects_enabled_shots(window):
    window._select_renderable()
    assert window.selected_shots() == ["EP001_0010", "EP001_0020"]
    assert "2 shots selected" in window.details.toPlainText()


def test_details_panel_describes_one_shot(window):
    window.table.selectRow(2)
    text = window.details.toPlainText()
    assert text.startswith("EP001_0030") and "problems:" in text and "no lighting master" in text


def test_plan_without_hip_shows_banner(qapp, window):
    window._select_renderable()
    window._plan()
    settle(qapp, window)
    assert "No sequence hip" in window.banner.text()


def test_plan_opens_dry_run_dialog(qapp, tmp_path, prompts, monkeypatch):
    make_master(tmp_path, "A6", "EP001", "EP001_0010")
    make_hip(tmp_path, "A6", "EP001", 3)
    win = mw.SequenceRenderWindow(SequenceSession(FakeSource(), root=tmp_path), show="A6", sequence="EP001")
    settle(qapp, win)
    assert win.hip_label.property("state") == "ready"
    shown = []
    monkeypatch.setattr(mw.PlanDialog, "exec", lambda self: shown.append(self.text.toPlainText()) or 0)
    win.table.selectRow(0)
    win._plan()
    settle(qapp, win)
    assert shown and "# EP001_0010  ->  v001  (2 jobs)" in shown[0]
    assert "BRAY_HdKarma" in shown[0]
    win.close()


def test_plan_refuses_with_unsaved_toggles(qapp, window):
    window.model.setData(window.model.index(0, COL_ENABLED), Qt.Unchecked.value, Qt.CheckStateRole)
    window.table.selectRow(1)
    window._plan()
    assert "Write the manifest first" in window.banner.text()


def test_without_metal_api_the_window_explains(qapp):
    win = mw.SequenceRenderWindow(None)
    assert "metal_api not found" in win.banner.text()
    assert not win.refresh_btn.isEnabled() and not win.write_btn.isEnabled()
    win.close()
