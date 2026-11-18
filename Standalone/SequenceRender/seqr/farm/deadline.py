"""deadline.py — submit a ``jobgraph`` to Deadline through ``deadlinecommand``.

Jobs are submitted in dependency order. Each job's ``depends_on`` keys are
translated to the JobIDs Deadline returned for them, so the graph is wired on the
farm rather than polled by SEQR.

The runner is injectable (``Runner`` = ``(argv) -> (returncode, stdout, stderr)``),
so tests never spawn a process. ``deadlinecommand`` is found through
``DEADLINE_COMMAND`` or the default Deadline 10 install; it is never hard-coded
at a call site.
"""
from __future__ import annotations

import os
import re
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable

from seqr.core.jobgraph import Job

DEFAULT_DEADLINE_COMMAND = Path("C:/Program Files/Thinkbox/Deadline10/bin/deadlinecommand.exe")
SUBMIT_TIMEOUT_S = 120

Runner = Callable[[list[str]], "tuple[int, str, str]"]

_JOB_ID_RE = re.compile(r"^JobID=(\S+)", re.MULTILINE)


class SubmitError(RuntimeError):
    """Deadline refused a job, or its reply had no JobID."""


@dataclass(frozen=True)
class Submitted:
    key: str
    job_id: str


def deadline_command() -> Path:
    override = os.environ.get("DEADLINE_COMMAND")
    return Path(override) if override else DEFAULT_DEADLINE_COMMAND


def subprocess_runner(argv: list[str]) -> tuple[int, str, str]:
    result = subprocess.run(argv, capture_output=True, text=True, timeout=SUBMIT_TIMEOUT_S)
    return result.returncode, result.stdout, result.stderr


def order_jobs(jobs: Iterable[Job]) -> list[Job]:
    """Topological order. Raises SubmitError on an unknown dependency or a cycle."""
    by_key = {job.key: job for job in jobs}
    ordered: list[Job] = []
    state: dict[str, str] = {}

    def visit(key: str, chain: tuple[str, ...]) -> None:
        if key not in by_key:
            raise SubmitError(f"job {chain[-1]!r} depends on unknown job {key!r}")
        if state.get(key) == "done":
            return
        if state.get(key) == "active":
            raise SubmitError(f"dependency cycle: {' -> '.join(chain + (key,))}")
        state[key] = "active"
        for dep in by_key[key].depends_on:
            visit(dep, chain + (key,))
        state[key] = "done"
        ordered.append(by_key[key])

    for key in by_key:
        visit(key, (key,))
    return ordered


def _write_info(values: dict, folder: Path, name: str) -> Path:
    path = folder / name
    path.write_text("".join(f"{k}={v}\n" for k, v in values.items()), encoding="utf-8")
    return path


def parse_job_id(stdout: str) -> str | None:
    match = _JOB_ID_RE.search(stdout)
    return match.group(1) if match else None


def submit_graph(
    jobs: Iterable[Job],
    runner: Runner = subprocess_runner,
    command: Path | None = None,
) -> list[Submitted]:
    """Submit every job, wiring dependencies. Stops at the first refusal.

    Jobs already submitted before a failure stay on the farm. The error names
    them so the artist can delete or resume them from Monitor.
    """
    exe = str(command or deadline_command())
    ids: dict[str, str] = {}
    submitted: list[Submitted] = []
    with tempfile.TemporaryDirectory(prefix="seqr_submit_") as tmp:
        folder = Path(tmp)
        for index, job in enumerate(order_jobs(jobs)):
            job_info = dict(job.job_info)
            if job.depends_on:
                job_info["JobDependencies"] = ",".join(ids[d] for d in job.depends_on)
                job_info["IsFrameDependent"] = "true" if job.frame_dependent else "false"
            for n, out in enumerate(job.outputs):
                job_info[f"OutputFilename{n}"] = out
            job_file = _write_info(job_info, folder, f"{index:02d}_job.job")
            plugin_file = _write_info(job.plugin_info, folder, f"{index:02d}_plugin.job")

            code, out, err = runner([exe, str(job_file), str(plugin_file)])
            job_id = parse_job_id(out) if code == 0 else None
            if job_id is None:
                done = ", ".join(f"{s.key}={s.job_id}" for s in submitted) or "none"
                raise SubmitError(
                    f"Deadline refused {job.key!r} (exit {code}): {(err or out).strip()[:500]}. "
                    f"Already submitted: {done}"
                )
            ids[job.key] = job_id
            submitted.append(Submitted(job.key, job_id))
    return submitted
