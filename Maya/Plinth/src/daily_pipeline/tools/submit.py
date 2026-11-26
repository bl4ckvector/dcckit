"""Hand a playblast to the pipeline's Maya daily path.

Submission goes through the pipeline's own daily modules -- build_command and the
DailyProgressDialog, the same slate, burn-in, versioning and registration the
pipeline Playblast uses. Nothing here re-implements mayadaily.exe's contract.

Two pipelines provide those modules: TARS (``tars.dcc.maya.daily`` and
``tars.dccui.maya.daily_progress``) and METAL (``MayaMetalTools.utils``). TARS is
tried first. Every import is lazy, so Plinth still playblasts with neither.
"""

from __future__ import annotations

import json
import os
from types import SimpleNamespace
from typing import List, Optional

DAILY_CONFIG = r"Q:\METAL\data\daily_data.json"
RV_BIN = r"C:\METAL\TOOLS\RV\OpenRV\bin\rv.exe"
DEFAULT_TASK = "assetDaily"
# Offered first when daily_data.json is unreachable, so the combo is never empty
_FALLBACK_TASKS = ["assetDaily", "assetReview", "assetQc", "lookdev"]
_FALLBACK_FOR = ["internal", "client"]


def _tars_backend():
    from tars.dcc.maya import daily  # type: ignore
    from tars.dccui.maya import daily_progress  # type: ignore

    return SimpleNamespace(
        name="TARS", build_command=daily.build_command,
        describe_result=daily.describe_result, job_in=daily.job_in,
        context_label=daily.context_label, playblast_dir=daily.playblast_dir,
        submission_warnings=daily.submission_warnings,
        user_name=daily.get_user_name_from_machine,
        progress_dialog=daily_progress.DailyProgressDialog)


def _metal_backend():
    from MayaMetalTools.utils import (  # type: ignore
        daily_context, daily_progress, functions, makeDaily)

    return SimpleNamespace(
        name="METAL", build_command=makeDaily.build_command,
        describe_result=makeDaily.describe_result, job_in=daily_context.job_in,
        context_label=daily_context.context_label,
        playblast_dir=daily_context.playblast_dir,
        submission_warnings=daily_context.submission_warnings,
        user_name=functions.get_user_name_from_machine,
        progress_dialog=daily_progress.DailyProgressDialog)


def backend():
    """The daily backend of the pipeline that launched Maya (TARS, then METAL), or None."""
    for factory in (_tars_backend, _metal_backend):
        try:
            return factory()
        except ImportError:
            continue
    return None


def available() -> bool:
    """True when a pipeline's Maya daily modules can be imported."""
    return backend() is not None


def _config_path() -> str:
    """TARS_DAILY_CONFIG, else the TARS pipeline's daily_data.json
    ({pipeline root}/data, Q:/TARS/data on the server), else METAL's."""
    explicit = os.environ.get("TARS_DAILY_CONFIG")
    if explicit:
        return explicit
    try:
        from tars.dcc.maya import playblast  # type: ignore
    except ImportError:
        return DAILY_CONFIG
    return playblast.DAILY_CONFIG


def _config() -> dict:
    try:
        with open(_config_path(), "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError) as exc:
        print(f"[Plinth] daily config unavailable ({exc}); using defaults")
        return {}


def daily_tasks() -> List[str]:
    """Daily types from the daily config, asset types first."""
    tasks = _config().get("tasks") or _FALLBACK_TASKS
    return sorted(tasks, key=lambda t: (not t.lower().startswith("asset"), t != DEFAULT_TASK))


def daily_for() -> List[str]:
    return _config().get("for") or _FALLBACK_FOR


def job():
    """The job-in the pipeline launched this Maya with, or None."""
    api = backend()
    return api.job_in() if api is not None else None


def context_label(job_ctx) -> str:
    api = backend()
    if api is None:
        return "No pipeline context -- playblast only"
    return api.context_label(job_ctx)


def playblast_folder(job_ctx, task: str, scene_path: str) -> str:
    """The artist's dailies folder for the job, else beside the scene, else temp."""
    folder = None
    api = backend()
    if api is not None:
        try:
            folder = api.playblast_dir(job_ctx, api.user_name(), task)
        except (EnvironmentError, AttributeError):
            folder = None
    if folder:
        return folder
    if scene_path:
        return os.path.join(os.path.dirname(scene_path), "dailies").replace("\\", "/")
    return os.path.join(os.environ.get("TEMP", "C:/temp"), "Plinth").replace("\\", "/")


def submission_warnings(job_ctx, scene_path: str) -> List[str]:
    return backend().submission_warnings(job_ctx, scene_path)


def start(job_ctx, movie: str, frame_range: str, task: str, description: str,
          forr: str, parent=None, on_finished=None):
    """Submit ``movie`` as a daily on a worker thread. Returns the progress dialog.

    The burn-in's camera field is left empty: an asset daily carries no camera
    line under the frame (the default would burn in "-").

    ``on_finished(level, message)`` is called with the pipeline's own verdict.
    """
    api = backend()
    command = api.build_command(
        job=job_ctx, input_file=movie, framerange=frame_range, task=task,
        description=description or "-", slate=True, burnin=True, uhd=False,
        cam_info="", forr=forr)
    dialog = api.progress_dialog(command, parent=parent)

    def _done(returncode, output):
        level, message = api.describe_result(returncode, output)
        if on_finished is not None:
            on_finished(level, message)
        dialog.deleteLater()

    dialog.finished_daily.connect(_done)
    dialog.start()
    return dialog


def open_in_rv(movie: str) -> Optional[str]:
    """Open the playblast in RV for a look before submitting; returns an error or None."""
    import subprocess

    rv_bin = os.environ.get("TARS_RV_BIN") or RV_BIN
    if not os.path.isfile(rv_bin):
        return f"RV not found at {rv_bin}"
    subprocess.Popen([rv_bin, movie])
    return None
