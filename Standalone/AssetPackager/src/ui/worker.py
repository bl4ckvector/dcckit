"""
worker.py
---------
Off-thread runner for the packager.

Packaging opens USD stages and copies (potentially thousands of) texture tiles
across the network — far longer than the 50 ms Qt event-loop budget — so it runs
in a ``QThread`` via :class:`PackagerWorker`. The core ``packager`` module logs
through ``print``; we redirect stdout/stderr for the duration of the run into a
line-buffered emitter so every line surfaces in the UI log, then restore them.
"""

from __future__ import annotations

import sys
import traceback

from .qt import QtCore


class _StreamEmitter:
    """File-like sink that forwards complete lines to a callback."""

    def __init__(self, emit):
        self._emit = emit
        self._buf = ""

    def write(self, text: str) -> int:
        if not text:
            return 0
        self._buf += text
        while "\n" in self._buf:
            line, self._buf = self._buf.split("\n", 1)
            self._emit(line)
        return len(text)

    def flush(self) -> None:
        if self._buf:
            self._emit(self._buf)
            self._buf = ""


class PackagerWorker(QtCore.QObject):
    """Runs resolve + package off the UI thread.

    Signals
    -------
    log(str)        one line of progress output
    finished(dict)  the package summary on success
    failed(str)     a human-readable error message on failure
    """

    log = QtCore.Signal(str)
    finished = QtCore.Signal(dict)
    failed = QtCore.Signal(str)

    def __init__(self, params: dict):
        super().__init__()
        self._p = params

    @QtCore.Slot()
    def run(self) -> None:
        p = self._p
        old_out, old_err = sys.stdout, sys.stderr
        stream = _StreamEmitter(self.log.emit)
        sys.stdout = sys.stderr = stream
        try:
            # Imported here, not at module load: packager calls sys.exit() when
            # 'pxr' is missing, which would kill the app before the window shows.
            from .. import packager

            master = packager.resolve_master(
                projects_root=p["projects_root"],
                project=p["project"],
                asset=p["asset"],
                variant=p["variant"],
                explicit_master=p["master"] or None,
            )
            summary = packager.package_asset(
                master=master,
                out_root=p["out"],
                asset=p["asset"],
                variant=p["variant"],
                relative=p["relative"],
                copy_mode=p["copy_mode"],
                make_zip=p["make_zip"],
                verbose=True,
            )
            stream.flush()
            self.finished.emit(summary)
        except Exception as exc:  # noqa: BLE001 - surface any failure to the UI
            stream.flush()
            self.log.emit(traceback.format_exc())
            self.failed.emit(str(exc))
        finally:
            sys.stdout, sys.stderr = old_out, old_err


class RelocateWorker(QtCore.QObject):
    """Runs ``relocate.package_assets`` off the UI thread. Same signals as
    :class:`PackagerWorker`, but logs through a callback instead of swapping
    ``sys.stdout`` — both tabs can run at once, and two workers swapping the
    process-wide streams would restore them in the wrong order.

    progress(str, object) carries (phase, progress.Snapshot or None); it is
    emitted from the copy threads too, so receivers get it queued.
    """

    log = QtCore.Signal(str)
    progress = QtCore.Signal(str, object)
    finished = QtCore.Signal(dict)
    failed = QtCore.Signal(str)

    def __init__(self, params: dict):
        super().__init__()
        self._p = params

    @QtCore.Slot()
    def run(self) -> None:
        try:
            from .. import relocate  # lazy for the same reason as packager

            summary = relocate.package_assets(
                verbose=True, log=self.log.emit, progress=self.progress.emit, **self._p
            )
            self.finished.emit(summary)
        except Exception as exc:  # noqa: BLE001 - surface any failure to the UI
            self.log.emit(traceback.format_exc())
            self.failed.emit(str(exc))
