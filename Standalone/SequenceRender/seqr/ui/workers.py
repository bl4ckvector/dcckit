"""workers.py — run blocking calls (project DB, SMB share) off the Qt main thread."""
from __future__ import annotations

import traceback
from typing import Any, Callable

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal


class _Signals(QObject):
    done = Signal(object)
    failed = Signal(str)


class _Task(QRunnable):
    def __init__(self, fn: Callable[[], Any]) -> None:
        super().__init__()
        self.fn = fn
        self.signals = _Signals()

    def run(self) -> None:  # noqa: D401 - Qt override
        try:
            result = self.fn()
        except Exception as exc:  # noqa: BLE001 - every failure goes back to the UI
            traceback.print_exc()
            self.signals.failed.emit(f"{type(exc).__name__}: {exc}")
        else:
            self.signals.done.emit(result)


class TaskRunner(QObject):
    """Keeps a reference to each running task so its signals outlive ``start``."""

    busy_changed = Signal(bool)

    def __init__(self, parent: QObject | None = None, pool: QThreadPool | None = None) -> None:
        super().__init__(parent)
        self._pool = pool or QThreadPool.globalInstance()
        self._running: set[_Task] = set()

    @property
    def busy(self) -> bool:
        return bool(self._running)

    def start(self, fn: Callable[[], Any], on_done: Callable[[Any], None],
              on_fail: Callable[[str], None]) -> None:
        task = _Task(fn)
        task.setAutoDelete(False)
        self._running.add(task)
        self.busy_changed.emit(True)

        def finish(handler: Callable, value: Any) -> None:
            self._running.discard(task)
            if not self._running:
                self.busy_changed.emit(False)
            handler(value)

        task.signals.done.connect(lambda result: finish(on_done, result))
        task.signals.failed.connect(lambda message: finish(on_fail, message))
        self._pool.start(task)

    def wait(self, msecs: int = 30000) -> bool:
        """Block until idle (tests and shutdown only)."""
        return self._pool.waitForDone(msecs)
