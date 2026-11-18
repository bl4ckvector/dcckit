"""
SEQR entry point.

    python app.py                                    # shot grid UI
    python app.py ui --show A6 --sequence PVZ        # UI opened on a sequence
    python app.py manifest A6 EP001                  # print the manifest it would write
    python app.py manifest A6 EP001 --write          # write _seq/lighting/publish/seqr/seqr_manifest.json
    python app.py plan A6 EP001 --shot EP001_0010 --hip X.hip   # print the farm jobs (no submit)
    python app.py submit A6 PVZ --shot SPG_4541 --frames key --dev [--dry-run]
    python app.py qc A6 bpa bpa_1500 --dept animation --item charMonster_rig --publish-version 15

Shots, frame ranges and the show resolution come from metal_api (read-only).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from seqr.core import jobgraph, manifest as mf, paths  # noqa: E402


def _api():
    api = paths.import_metal_api()
    if api is None:
        sys.exit("metal_api not found. Set METAL_API_PATH or DEV_METAL_API_PATH.")
    return api


def _build(args: argparse.Namespace) -> dict:
    api = _api()
    rows = api.get_shots(args.show, args.sequence)
    if not rows:
        sys.exit(f"No shots for {args.show}/{args.sequence} in the project DB (synced {api.synced_at()}).")
    target = paths.manifest_path(args.show, args.sequence)
    try:
        previous = mf.load_manifest(target)
    except mf.ManifestError:
        previous = None
    # show_resolution arrived in metal_api 0.3.0; the Q: deploy may still be 0.2.0.
    show_resolution = getattr(api, "show_resolution", lambda _show: None)
    return mf.build_manifest(
        args.show, args.sequence, rows,
        passes=args.passes.split(","),
        default_resolution=show_resolution(args.show),
        previous=previous,
    )


def cmd_manifest(args: argparse.Namespace) -> int:
    data = _build(args)
    if not args.write:
        print(json.dumps(data, indent=2))
        return 0
    target = mf.write_manifest(data, paths.manifest_path(args.show, args.sequence))
    print(f"Wrote {target} ({len(mf.enabled_shots(data))}/{len(data['shots'])} shots renderable)")
    return 0


def cmd_plan(args: argparse.Namespace) -> int:
    data = _build(args)
    shot_path = paths.shot_root(args.show, args.sequence, args.shot)
    version = paths.next_version(paths.shot_render_root(shot_path))
    houdini = jobgraph.houdini_install(_api().get_env("HOUDINI_PATH"))
    batch = f"{args.sequence} lighting {datetime.now():%Y%m%d-%H%M}"
    jobs = jobgraph.build_shot_jobs(
        data, args.shot, version, args.hip,
        paths.manifest_path(args.show, args.sequence), houdini, batch,
    )
    for job in jobs:
        print(json.dumps({"key": job.key, "depends_on": job.depends_on,
                          "job_info": job.job_info, "plugin_info": job.plugin_info}, indent=2))
    return 0


def _farm_settings(args: argparse.Namespace, api, entry: dict):
    """FarmSettings from CLI flags. --dev runs this checkout, whitelisted to this machine."""
    whitelist = tuple(w for w in (args.whitelist or "").split(",") if w)
    environment, tool_root = (), None
    if args.dev:
        tool_root = os.path.dirname(os.path.abspath(__file__))
        environment = (("ENVIRONMENT", "dev"),)
        dev_zhda = api.get_env("DEV_ZHDA_PATH")
        if dev_zhda:
            environment += (("DEV_ZHDA_PATH", str(dev_zhda).replace("\\", "/")),)
        if not whitelist:
            # Dev paths (D:/ZBU_DEV) exist only here: never let another worker pick it up.
            whitelist = (os.environ.get("COMPUTERNAME", ""),)
    frames = None
    if args.frames == "key":
        frames = jobgraph.key_frames(entry["frame_range"], 3)
    elif args.frames and args.frames != "all":
        frames = args.frames
    return jobgraph.FarmSettings(
        pool=args.pool, export_group=args.group, render_group=args.group, priority=args.priority,
        whitelist=whitelist, environment=environment, render_frames=frames, tool_root=tool_root)


def cmd_submit(args: argparse.Namespace) -> int:
    from seqr.core.session import MetalSource, SequenceSession, plan_text  # noqa: PLC0415

    api = _api()
    session = SequenceSession(MetalSource(api))
    view = session.load(args.show, args.sequence, args.passes.split(","))
    if not view.manifest_on_disk:
        session.write(view)
        print(f"Wrote manifest {view.manifest_path}")
    shots = args.shot.split(",")
    entry = view.manifest["shots"][shots[0]] if shots[0] in view.manifest["shots"] else {"frame_range": [0, 0]}
    farm = _farm_settings(args, api, entry)
    hip = args.hip and Path(args.hip)
    if args.dry_run:
        print(plan_text(session.plan(view, shots, hip, farm)))
        return 0
    for result in session.submit(view, shots, hip, farm):
        ids = ", ".join(f"{s.key}={s.job_id}" for s in result.jobs)
        print(f"{result.shot} v{result.version:03d}: {ids}")
    print(f"Manifest snapshot: {result.manifest_snapshot}")
    return 0


def cmd_qc(args: argparse.Namespace) -> int:
    """One publish QC. Prints the report as JSON; exit 0 done/rendered/skipped/superseded, 1 failed."""
    from seqr.qc import record as record_mod  # noqa: PLC0415
    from seqr.qc.run import run_qc  # noqa: PLC0415

    api = paths.import_metal_api()
    job = None
    if api is not None:
        try:
            job = api.job_for(args.show, args.dept, sequence=args.sequence, shot=args.shot).as_dict()
        except (ValueError, OSError) as exc:
            print(f"SEQR qc: no job context: {exc}", file=sys.stderr)

    def lookup():
        rows = api.get_shots(args.show, args.sequence) if api is not None else []
        row = next((r for r in rows if r.get("name") == args.shot), None)
        frame_range = mf._frame_range(row) if row else None
        return tuple(frame_range) if frame_range else None

    usd_root = (api.get_env("USD_PATH") if api is not None else None) or record_mod.DEFAULT_USD_ROOT
    frames = tuple(int(f) for f in args.frames.split("-")) if args.frames else None
    report = run_qc(args.show, args.sequence, args.shot, args.dept, args.publish_version,
                    item=args.item, frame_range=frames, width=args.width, height=args.height, make_daily=not args.no_daily,
                    usd_root=Path(usd_root), job=job, frame_range_lookup=lookup)
    print(json.dumps(report, indent=2))
    return 1 if report["status"] == "failed" else 0


def cmd_ui(args: argparse.Namespace) -> int:
    from PySide6.QtWidgets import QApplication  # noqa: PLC0415 - CLI modes must not need Qt

    from seqr.core.session import MetalSource, SequenceSession  # noqa: PLC0415
    from seqr.ui.main_window import SequenceRenderWindow  # noqa: PLC0415

    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName("SEQR")
    source = MetalSource.locate()
    window = SequenceRenderWindow(SequenceSession(source) if source else None,
                                  show=args.show, sequence=args.sequence)
    window.show()
    return app.exec()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="SEQR", description="Sequence Render for METAL + Solaris")
    sub = parser.add_subparsers(dest="command")
    ui = sub.add_parser("ui", help="Open the shot grid (the default)")
    ui.add_argument("--show")
    ui.add_argument("--sequence")
    ui.set_defaults(func=cmd_ui)
    qp = sub.add_parser("qc", help="Publish QC: grey Storm render + daily (run by METAL after a publish)")
    qp.add_argument("show")
    qp.add_argument("sequence")
    qp.add_argument("shot")
    qp.add_argument("--dept", required=True, help="Publishing department (animation, layout, cfx, efx, crowd)")
    qp.add_argument("--publish-version", type=int, required=True)
    qp.add_argument("--item", default="", help="What was published (anim: the asset, e.g. charMonster_rig)")
    qp.add_argument("--frames", help="first-last; default the shot's cut_in-cut_out")
    qp.add_argument("--width", type=int, default=1280)
    qp.add_argument("--height", type=int, help="Exact frame height (default: from the camera aspect)")
    qp.add_argument("--no-daily", action="store_true", help="Render frames only")
    qp.set_defaults(func=cmd_qc)
    sp = sub.add_parser("submit", help="Submit shots to Deadline")
    sp.add_argument("show")
    sp.add_argument("sequence")
    sp.add_argument("--shot", required=True, help="Comma-separated shots")
    sp.add_argument("--hip", help="Sequence hip (default: latest {seq}_lighting_v###.hip)")
    sp.add_argument("--passes", default=",".join(mf.DEFAULT_PASSES))
    sp.add_argument("--pool", default=jobgraph.FarmSettings.pool)
    sp.add_argument("--group", default="none")
    sp.add_argument("--priority", type=int, default=50)
    sp.add_argument("--whitelist", help="Comma-separated worker names")
    sp.add_argument("--frames", default="all", help="all | key (first/middle/last) | Deadline frame list")
    sp.add_argument("--dev", action="store_true", help="Run this checkout + repo HDAs, whitelisted to this machine")
    sp.add_argument("--dry-run", action="store_true")
    sp.set_defaults(func=cmd_submit)
    for name, func in (("manifest", cmd_manifest), ("plan", cmd_plan)):
        p = sub.add_parser(name)
        p.add_argument("show")
        p.add_argument("sequence")
        p.add_argument("--passes", default=",".join(mf.DEFAULT_PASSES))
        p.set_defaults(func=func)
        if name == "manifest":
            p.add_argument("--write", action="store_true")
        else:
            p.add_argument("--shot", required=True)
            p.add_argument("--hip", required=True)
    args = parser.parse_args(argv)
    if args.command is None:
        args = parser.parse_args(["ui"])
    try:
        return args.func(args)
    except (ValueError, OSError) as exc:
        print(f"SEQR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
