"""
progress.py
-----------
Byte-based transfer progress with an estimated time remaining.

Bytes, not files: one package mixes 1 KB layers, 130 MB texture tiles and
1.8 GB Maya scenes, so a file count says little about time left. The rate is
taken over a sliding window (default 30 s) rather than since the start, so the
estimate follows the network when it speeds up or slows down mid-copy.

Qt-free; ``add`` may be called from the copy threads.
"""

from __future__ import annotations

import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class Snapshot:
    done: int                 # bytes transferred
    total: int                # bytes to transfer
    rate: float | None        # bytes/s over the window; None while still estimating
    eta: float | None         # seconds remaining; None while still estimating

    @property
    def fraction(self) -> float:
        return 1.0 if self.total <= 0 else min(self.done / self.total, 1.0)


class TransferProgress:
    """Accumulates finished bytes and reports a throttled :class:`Snapshot`.

    ``emit`` is called at most every ``interval`` seconds, and always for the
    final byte. No estimate is given until ``min_sample`` seconds have passed,
    so the first tile copied does not produce a wild ETA.
    """

    def __init__(
        self,
        total: int,
        emit: Callable[[Snapshot], None],
        clock: Callable[[], float] = time.monotonic,
        interval: float = 0.5,
        window: float = 30.0,
        min_sample: float = 2.0,
    ) -> None:
        self._total = total
        self._emit = emit
        self._clock = clock
        self._interval = interval
        self._window = window
        self._min_sample = min_sample
        self._lock = threading.Lock()
        self._done = 0
        start = clock()
        self._start = start
        self._last_emit = start - interval  # the first add() reports at once
        self._samples: deque[tuple[float, int]] = deque([(start, 0)])

    def add(self, nbytes: int) -> None:
        with self._lock:
            self._done += nbytes
            now = self._clock()
            self._samples.append((now, self._done))
            while len(self._samples) > 2 and now - self._samples[1][0] >= self._window:
                self._samples.popleft()
            finished = self._done >= self._total
            if not finished and now - self._last_emit < self._interval:
                return
            self._last_emit = now
            snap = self._snapshot(now)
        self._emit(snap)

    def _snapshot(self, now: float) -> Snapshot:
        t0, d0 = self._samples[0]
        if self._done >= self._total:
            return Snapshot(self._done, self._total, None, 0.0)
        if now - self._start < self._min_sample or now <= t0 or self._done <= d0:
            return Snapshot(self._done, self._total, None, None)
        rate = (self._done - d0) / (now - t0)
        return Snapshot(self._done, self._total, rate, (self._total - self._done) / rate)


def format_bytes(n: float) -> str:
    for unit, size in (("GB", 1e9), ("MB", 1e6), ("KB", 1e3)):
        if n >= size:
            return f"{n / size:.1f} {unit}"
    return f"{int(n)} B"


def format_eta(seconds: float | None) -> str:
    if seconds is None:
        return "estimating ..."
    s = int(round(seconds))
    if s >= 3600:
        return f"{s // 3600}h {s % 3600 // 60:02d}m"
    if s >= 60:
        return f"{s // 60}m {s % 60:02d}s"
    return f"{s}s"


def describe(snap: Snapshot) -> str:
    """One line for a log or a progress bar: ``42% 148.2 / 353.6 GB  85.0 MB/s  ETA 40m 12s``."""
    rate = f"  {format_bytes(snap.rate)}/s" if snap.rate else ""
    return (f"{snap.fraction:4.0%} {format_bytes(snap.done)} / {format_bytes(snap.total)}"
            f"{rate}  ETA {format_eta(snap.eta)}")
