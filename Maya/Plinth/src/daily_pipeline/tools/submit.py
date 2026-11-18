"""Hand a playblast to METAL's daily pipeline.

Submission goes through METAL's own Maya daily path -- makeDaily.build_command
and daily_progress.DailyProgressDialog, the same slate, burn-in, versioning and
registration METAL Playblast uses. Nothing here re-implements mayadaily.exe's
contract. MayaMetalTools is only importable when METAL launched Maya, so every
import is lazy and Plinth still playblasts without it.
"""

from __future__ import annotations

import json
import os
from typing import List, Optional

DAILY_CONFIG = r"Q:\METAL\data\daily_data.json"
DEFAULT_TASK = "assetDaily"
# Offered first when daily_data.json is unreachable, so the combo is never empty
_FALLBACK_TASKS = ["assetDaily", "assetReview", "assetQc", "lookdev"]
_FALLBACK_FOR = ["internal", "client"]


def available() -> bool:
    """True when METAL's Maya daily modules can be imported."""
    try:
        from MayaMetalTools.utils import makeDaily, daily_progress  # noqa: F401
    except ImportError:
        return False
    return True


def _config() -> dict:
    try:
        with open(DAILY_CONFIG, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError) as exc:
        print(f"[Plinth] daily config unavailable ({exc}); using defaults")
        return {}


def daily_tasks() -> List[str]:
    """Daily types from METAL's daily config, asset types first."""
    tasks = _config().get("tasks") or _FALLBACK_TASKS
    return sorted(tasks, key=lambda t: (not t.lower().startswith("asset"), t != DEFAULT_TASK))


def daily_for() -> List[str]:
    return _config().get("for") or _FALLBACK_FOR


def job():
    """The job-in METAL launched this Maya with, or None."""
    try:
        from MayaMetalTools.utils import daily_context
    except ImportError:
        return None
    return daily_context.job_in()


def context_label(job_ctx) -> str:
    try:
        from MayaMetalTools.utils import daily_context
    except ImportError:
        return "No METAL context -- playblast only"
    return daily_context.context_label(job_ctx)


def playblast_folder(job_ctx, task: str, scene_path: str) -> str:
    """The artist's dailies folder for the job, else beside the scene, else temp."""
    folder = None
    try:
        from MayaMetalTools.utils import daily_context, functions

        folder = daily_context.playblast_dir(job_ctx, functions.get_user_name_from_machine(), task)
    except (ImportError, EnvironmentError, AttributeError):
        folder = None
    if folder:
        return folder
    if scene_path:
        return os.path.join(os.path.dirname(scene_path), "dailies").replace("\\", "/")
    return os.path.join(os.environ.get("TEMP", "C:/temp"), "Plinth").replace("\\", "/")


def submission_warnings(job_ctx, scene_path: str) -> List[str]:
    from MayaMetalTools.utils import daily_context

    return daily_context.submission_warnings(job_ctx, scene_path)


def start(job_ctx, movie: str, frame_range: str, task: str, description: str,
          forr: str, parent=None, on_finished=None):
    """Submit ``movie`` as a daily on a worker thread. Returns the progress dialog.

    The burn-in's camera field is left empty: an asset daily carries no camera
    line under the frame (makeDaily's own default would burn in "-").

    ``on_finished(level, message)`` is called with makeDaily's own verdict.
    """
    from MayaMetalTools.utils import daily_progress, makeDaily

    command = makeDaily.build_command(
        job=job_ctx, input_file=movie, framerange=frame_range, task=task,
        description=description or "-", slate=True, burnin=True, uhd=False,
        cam_info="", forr=forr)
    dialog = daily_progress.DailyProgressDialog(command, parent=parent)

    def _done(returncode, output):
        level, message = makeDaily.describe_result(returncode, output)
        if on_finished is not None:
            on_finished(level, message)
        dialog.deleteLater()

    dialog.finished_daily.connect(_done)
    dialog.start()
    return dialog


def open_in_rv(movie: str) -> Optional[str]:
    """Open the playblast in RV for a look before submitting; returns an error or None."""
    import subprocess

    rv_bin = r"C:\METAL\TOOLS\RV\OpenRV\bin\rv.exe"
    if not os.path.isfile(rv_bin):
        return f"RV not found at {rv_bin}"
    subprocess.Popen([rv_bin, movie])
    return None
