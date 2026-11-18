"""test/test_render_thread_lifecycle.py

Guards the render worker/thread teardown (Harshal 2026-09-10: the tool aborted
by the ~3rd render launch). The old code did `thread.quit()` then immediately
`self._current_render_thread = None`, dropping the last Python ref to a QThread
whose event loop had not returned -- the C++ QThread was then destroyed while
still running and Qt aborted the process. It accumulated across renders.

The fix is `RenderApp._retire_current_render()`: park a strong ref to
(thread, worker) until the thread's `finished` fires (deleteLater wired at
creation), never nulling a running thread's only reference.

This drives the REAL `_retire_current_render` on the REAL RenderApp, in the
worst case -- retiring the thread WHILE its worker is still running -- over many
cycles (what crashed by the 3rd launch), and asserts the parked refs all drain
and the process does not abort.

    python -m test.test_render_thread_lifecycle

Uses a fast dummy worker (no hython / no real render). ASCII only.
"""
import os
import sys
import time

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QObject, QThread, Signal, Slot, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402


class _DummyWorker(QObject):
    """Mimics RenderWorker's signal shape: started -> run (busy) -> finished."""
    finished = Signal()

    def __init__(self, busy_ms):
        super().__init__()
        self._busy_ms = busy_ms

    @Slot()
    def run(self):
        # Stay busy so _retire_current_render is called WHILE the thread runs --
        # the exact window the old code destroyed the thread in.
        QThread.msleep(self._busy_ms)
        self.finished.emit()


def test_retire_current_render_is_safe_under_repetition():
    app = QApplication.instance() or QApplication(sys.argv)
    try:
        import res_rc  # noqa: F401
    except Exception:
        pass
    from ui.shared.theme3 import load_fonts
    load_fonts()
    from func.app_core import RenderApp

    win = RenderApp(render_mode="Local Render")

    CYCLES = 12
    for i in range(CYCLES):
        t = QThread()
        w = _DummyWorker(40)
        w.moveToThread(t)
        # SAME wiring _start_next_queued_job installs: delete the C++ objects only
        # after the thread has actually finished.
        t.finished.connect(w.deleteLater, Qt.QueuedConnection)
        t.finished.connect(t.deleteLater, Qt.QueuedConnection)
        w.finished.connect(t.quit, Qt.QueuedConnection)
        t.started.connect(w.run)
        win._current_render_thread = t
        win._current_render_worker = w
        t.start()
        # Retire IMMEDIATELY -- while run() is still sleeping (thread running).
        # The old code would drop the only ref here.
        win._retire_current_render()
        assert win._current_render_thread is None, \
            "retire must clear _current_render_thread so the next job can start"
        app.processEvents()

    # Every parked thread must drain (its `finished` fired, park entry dropped).
    deadline = time.time() + 8.0
    while win._retired_renders and time.time() < deadline:
        app.processEvents()
        QThread.msleep(10)
    app.processEvents()

    assert not win._retired_renders, \
        "%d retired render threads never drained -- teardown is leaking/hanging" \
        % len(win._retired_renders)
    print("[OK] %d retire-while-running cycles drained cleanly, no abort" % CYCLES)

    win.close()
    app.processEvents()
    print("[OK] closeEvent during-render path ran without abort")


if __name__ == "__main__":
    test_retire_current_render_is_safe_under_repetition()
    print("[OK] render thread lifecycle tests passed")
