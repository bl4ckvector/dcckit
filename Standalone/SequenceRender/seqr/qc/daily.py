"""daily.py — turn the QC frames into a daily with METAL's makeDaily exe.

Uses mayadaily's ``--job`` mode: it is given a metal_api JobContext (as_dict JSON)
and builds the output path, version and registration itself, so SEQR copies none
of METAL's daily naming. The daily is filed under the PUBLISHING department's
job (animQC lives with animation's dailies) with task = the QC name.

mayadaily's contract (METAL MayaMetalTools/utils/makeDaily.py): exit 0 ok,
1 input, 2 encode, 3 not registered, 4 UHD sidecar failed; the last stdout line
is ``DAILY_RESULT {json}``.
"""
from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

DAILY_BIN = Path("Q:/METAL/softwares/Launchers/mayadaily.exe")
RESULT_PREFIX = "DAILY_RESULT "
EXIT_MEANING = {0: "ok", 1: "bad input", 2: "encode failed", 3: "encoded but not registered",
                4: "UHD sidecar failed"}


#: Where makeDaily files shot dailies: {root}/{show}/shots/{seq}/{shot}/{dept}
#: (METAL MayaMetalTools/utils/daily_context.daily_target).
DAILY_ROOT = Path("Q:/METAL/makeDaily")


def normalise(path: str | Path) -> str:
    return str(path).replace("\\", "/").lower()


def existing_dailies(show: str, sequence: str, shot: str, department: str,
                     root: Path = DAILY_ROOT) -> set[str]:
    """Movies already in the shot's daily folder, so an overwrite can be detected."""
    folder = Path(root) / show / "shots" / sequence / shot / department
    try:
        return {normalise(p) for p in folder.glob("*.mov")}
    except OSError:
        return set()


class DailyError(RuntimeError):
    """mayadaily did not produce a registered daily."""


@dataclass(frozen=True)
class DailyResult:
    returncode: int
    output: str | None
    payload: dict

    @property
    def registered(self) -> bool:
        return self.returncode in (0, 4)


def daily_command(job: dict, frames_glob: Path, frame_range: tuple[int, int], task: str,
                  description: str, burnin: dict, daily_bin: Path = DAILY_BIN,
                  slate: dict | None = None) -> list[str]:
    first, last = frame_range
    slate_args = ["--slate_data", json.dumps(slate)] if slate else []
    return [str(daily_bin),
            "-i", str(frames_glob).replace("\\", "/"),
            "--job", json.dumps(job),
            "--task", task,
            "--frames", f"{first}-{last}",
            *slate_args,
            "--burnin-fields", json.dumps(burnin),
            "-meta", json.dumps(["-metadata", f"comment={description}", "-metadata", f"genre={task}"]),
            "-uhd", "False"]


def parse_result(stdout: str) -> dict:
    for line in reversed(str(stdout or "").splitlines()):
        if line.startswith(RESULT_PREFIX):
            try:
                return json.loads(line[len(RESULT_PREFIX):])
            except ValueError:
                return {}
    return {}


def make_daily(job: dict, frames_glob: Path, frame_range: tuple[int, int], task: str,
               description: str, burnin: dict, run: Callable = subprocess.run,
               daily_bin: Path = DAILY_BIN, log=None, slate: dict | None = None) -> DailyResult:
    argv = daily_command(job, frames_glob, frame_range, task, description, burnin, daily_bin, slate)
    result = run(argv, capture_output=True, text=True)
    if log is not None:
        log.write(f"$ {' '.join(argv)}\n{result.stdout or ''}{result.stderr or ''}\n")
    payload = parse_result(result.stdout)
    daily = DailyResult(result.returncode, payload.get("output"), payload)
    if not daily.registered:
        meaning = EXIT_MEANING.get(result.returncode, "unknown failure")
        detail = payload.get("error") or (result.stderr or result.stdout or "").strip()[-500:]
        raise DailyError(f"makeDaily exit {result.returncode} ({meaning}): {detail}")
    return daily
