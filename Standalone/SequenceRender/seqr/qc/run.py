"""run.py — one publish QC, start to finish. What ``app.py qc`` and METAL's hook run.

    rule        publishing dept -> {dept}QC + downstream master   (rules.py)
    stage       grey QC layer over that master                     (stage.py)
    record      Storm frames, full shot range                      (record.py)
    daily       mayadaily --job, filed under the publishing dept   (daily.py)

Everything lands in ``{shot}/{publish dept}/qc/{shot}_{qcName}_{item}_v###/``, where item and
v### are what was published (anim publishes are per asset: charMonster_rig v015,
charRAHand_rig v003). It holds qc.log, report.json, started.txt, the QC layers and frames/.

It runs detached from METAL's publish, so nothing goes to a console. Every outcome,
failures included, is written to report.json and qc.log, and ``run_qc`` never
raises past its caller. A newer publish's QC already on disk supersedes this one:
the daily is skipped so reviewers see only the latest cache. "Newer" means STARTED
LATER, not a higher version number: versions are per asset and do not compare
across assets, and every QC renders the whole downstream master anyway.
"""
from __future__ import annotations

import getpass
import json
import time
import traceback
from datetime import datetime
from pathlib import Path
from typing import Callable

from seqr.core import paths
from seqr.qc import checks
from seqr.qc import daily as daily_mod
from seqr.qc import record as record_mod
from seqr.qc import slate as slate_mod
from seqr.qc import stage as stage_mod
from seqr.qc.rules import QCRule, rule_for

FRAMES_DIR = "frames"


def qc_root(shot_path: Path, department: str) -> Path:
    return Path(shot_path) / department / "qc"


def qc_dir(shot_path: Path, department: str, rule: QCRule, item: str, publish_version: int) -> Path:
    shot = Path(shot_path).name
    tag = f"{paths.folder_name(item, 'item')}_" if item else ""
    return qc_root(shot_path, department) / f"{shot}_{rule.name}_{tag}{paths.format_version(publish_version)}"


STARTED_FILE = "started.txt"


def camera_label(camera: str, source: str) -> str:
    """Burn-in camera field: ``bpa_1589_cam_retimed [anim v001]``.

    The source names the camera's publish variant, which is usually the camera's
    own name; repeating it ran the centre field into the left one (bpa_1589 v001).
    """
    leaf = camera.rsplit("/", 1)[-1]
    if source.startswith(f"anim {leaf} "):
        source = "anim " + source[len(f"anim {leaf} "):]
    return f"{leaf} [{source}]"


def superseded_by(own: Path, prefix: str, started_ns: int) -> Path | None:
    """A sibling QC folder named ``{prefix}*`` that started after ``started_ns``, or None.

    ``prefix`` is ``{shot}_{qcName}_``, so animQC folders only compete with animQC
    folders of the same shot, whatever asset or version they were for.
    """
    try:
        siblings = [p for p in own.parent.iterdir() if p.is_dir() and p != own and p.name.startswith(prefix)]
    except OSError:
        return None
    for sibling in siblings:
        try:
            if int((sibling / STARTED_FILE).read_text().strip()) > started_ns:
                return sibling
        except (OSError, ValueError):
            continue
    return None


def run_qc(show: str, sequence: str, shot: str, department: str, publish_version: int, *,
           item: str = "", frame_range: tuple[int, int] | None = None, root: Path | str | None = None,
           width: int = record_mod.DEFAULT_WIDTH, height: int | None = None, make_daily: bool = True,
           usd_root: Path = record_mod.DEFAULT_USD_ROOT, job: dict | None = None,
           frame_range_lookup: Callable[[], tuple[int, int] | None] | None = None,
           record: Callable = record_mod.record, daily: Callable = daily_mod.make_daily) -> dict:
    """Run one QC. Returns the report (also written to report.json when a QC folder exists).

    ``height`` pins the frame height; without it usdrecord derives it from the camera.
    """
    rule = rule_for(department)
    report = {"show": show, "sequence": sequence, "shot": shot, "department": department,
              "item": item, "publish_version": publish_version, "status": "skipped",
              "started": datetime.now().isoformat(timespec="seconds")}
    if rule is None:
        report["reason"] = f"no QC for department {department!r}"
        return report

    shot_path = paths.shot_root(show, sequence, shot, root)
    out = qc_dir(shot_path, department, rule, item, publish_version)
    out.mkdir(parents=True, exist_ok=True)
    started_ns = time.time_ns()
    (out / STARTED_FILE).write_text(str(started_ns))
    report.update(qc=rule.name, master_dept=rule.master, folder=paths.usd_path_str(out))
    t0 = time.monotonic()
    with open(out / "qc.log", "a", encoding="utf-8") as log:
        log.write(f"=== {rule.name} {shot} publish v{publish_version:03d} {report['started']}\n")
        try:
            frames_range = frame_range or (frame_range_lookup() if frame_range_lookup else None)
            if not frames_range:
                raise stage_mod.QCStageError(f"No frame range for {shot} (cut_in/cut_out)")
            master = paths.dept_master_path(shot_path, rule.master)
            resolution = (width, height) if height else None
            qc_stage = stage_mod.build_qc_stage(master, out, f"{shot}_{rule.name}", shot, tuple(frames_range),
                                                resolution=resolution)
            report.update(resolution=list(resolution) if resolution else None, master=qc_stage.master, camera=qc_stage.camera, frame_range=list(frames_range),
                          camera_source=qc_stage.camera_source, camera_samples=list(qc_stage.camera_samples))

            pattern = out / FRAMES_DIR / f"{shot}_{rule.name}.####.png"
            frames = record(qc_stage.path, qc_stage.camera, tuple(frames_range), pattern,
                            usd_root=usd_root, width=width, log=log)
            report.update(frames=len(frames), record_seconds=round(time.monotonic() - t0, 1))

            # Never fails the QC: a black daily must say why (SPG_8260 layoutQC, v001).
            numbers = list(range(frames_range[0], frames_range[0] + len(frames)))
            empty = checks.empty_frames(frames, numbers)
            warnings = checks.warnings_for(empty, len(frames), list(qc_stage.camera_samples))
            report.update(empty_frames=len(empty), empty_ranges=checks.frame_ranges(empty), warnings=warnings)
            if warnings:
                log.write(f"[QC] warnings: {', '.join(warnings)}\n")

            if not make_daily:
                report["status"] = "rendered"
            elif job is None:
                raise daily_mod.DailyError("No job context for the daily (metal_api unavailable?)")
            elif (newer := superseded_by(out, f"{shot}_{rule.name}_", started_ns)) is not None:
                report.update(status="superseded", reason=f"{newer.name} started later; daily skipped")
            else:
                existing = daily_mod.existing_dailies(show, sequence, shot, department)
                # The details live on the slate; the burn-in stays minimal (item + camera).
                slate = slate_mod.build_slate(
                    rule.name, department, item, publish_version, rule.master, qc_stage.camera,
                    qc_stage.camera_source, list(qc_stage.camera_samples), tuple(frames_range),
                    warnings, report.get("empty_ranges", ""))
                report["slate"] = slate
                result = daily(
                    job, out / FRAMES_DIR / "*.png", tuple(frames_range), rule.name,
                    f"{rule.name} - {department} publish {item} v{publish_version:03d} on the {rule.master} master",
                    {"show": show, "artist": getpass.getuser(), "date": datetime.now().strftime("%Y-%m-%d"),
                     "entity": f"{sequence}/{shot}", "dept": department, "task": rule.name,
                     "des": f"{item} v{publish_version:03d}".strip(),
                     "cam": qc_stage.camera.rsplit("/", 1)[-1],
                     "frames": f"{frames_range[0]}-{frames_range[1]}"},
                    log=log, slate=slate)
                report.update(status="done", daily=result.output, daily_exit=result.returncode)
                if result.output and daily_mod.normalise(result.output) in existing:
                    # makeDaily is meant to version up; it reused a version and replaced
                    # an existing daily (SPG_8260, 2026-10-01). Not ours to fix, so say so.
                    report["daily_overwrote_existing"] = True
                    log.write(f"[QC] WARNING: makeDaily overwrote an existing daily: {result.output}\n")
        except Exception as exc:  # noqa: BLE001 - detached: every failure must land in the report
            report.update(status="failed", error=f"{type(exc).__name__}: {exc}")
            log.write(traceback.format_exc())
        report.update(seconds=round(time.monotonic() - t0, 1),
                      finished=datetime.now().isoformat(timespec="seconds"))
        log.write(f"=== {report['status']} in {report['seconds']}s\n")
    (out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report
