"""Byte-based transfer progress and ETA (src/progress.py)."""

from __future__ import annotations

import threading

import pytest

from src import progress
from src.progress import Snapshot, TransferProgress


class Clock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


def _tracker(total: int, clock: Clock, **kw) -> tuple[TransferProgress, list[Snapshot]]:
    snaps: list[Snapshot] = []
    return TransferProgress(total, snaps.append, clock=clock, **kw), snaps


def test_no_estimate_until_enough_time_has_passed():
    clock = Clock()
    tracker, snaps = _tracker(1000, clock, min_sample=2.0, interval=0)
    clock.t += 0.5
    tracker.add(100)
    assert snaps[-1].eta is None and snaps[-1].rate is None
    assert snaps[-1].fraction == pytest.approx(0.1)


def test_steady_rate_gives_the_expected_eta():
    clock = Clock()
    tracker, snaps = _tracker(10_000, clock, interval=0)
    for _ in range(10):
        clock.t += 1
        tracker.add(100)  # 100 B/s
    assert snaps[-1].rate == pytest.approx(100)
    assert snaps[-1].eta == pytest.approx(90)  # 9000 B left


def test_eta_follows_the_recent_rate_not_the_average():
    clock = Clock()
    tracker, snaps = _tracker(1_000_000, clock, interval=0, window=10)
    for _ in range(60):  # a minute at 1000 B/s ...
        clock.t += 1
        tracker.add(1000)
    for _ in range(20):  # ... then the network drops to 100 B/s
        clock.t += 1
        tracker.add(100)
    assert snaps[-1].rate == pytest.approx(100, rel=0.05)


def test_reports_are_throttled_but_the_last_byte_always_reports():
    clock = Clock()
    tracker, snaps = _tracker(1000, clock, interval=0.5)
    for _ in range(10):
        clock.t += 0.01
        tracker.add(10)
    assert len(snaps) == 1  # only the first add reported
    tracker.add(900)
    assert snaps[-1].done == 1000 and snaps[-1].eta == 0.0 and snaps[-1].fraction == 1.0


def test_concurrent_adds_are_all_counted():
    tracker, snaps = _tracker(8 * 1000 * 7, Clock(), interval=0)
    threads = [threading.Thread(target=lambda: [tracker.add(7) for _ in range(1000)])
               for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert snaps[-1].done == snaps[-1].total


@pytest.mark.parametrize("seconds, text", [
    (None, "estimating ..."), (12.4, "12s"), (252, "4m 12s"), (4140, "1h 09m"),
])
def test_format_eta(seconds, text):
    assert progress.format_eta(seconds) == text


def test_describe_reads_like_a_progress_line():
    snap = Snapshot(done=148_200_000_000, total=353_600_000_000, rate=85_000_000, eta=2412)
    # Fixed-width percentage keeps the CLI's 5% log lines in a column.
    assert progress.describe(snap) == " 42% 148.2 GB / 353.6 GB  85.0 MB/s  ETA 40m 12s"


def test_an_empty_transfer_is_complete():
    assert Snapshot(0, 0, None, 0.0).fraction == 1.0
