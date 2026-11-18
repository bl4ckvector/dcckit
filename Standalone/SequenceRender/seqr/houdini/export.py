"""export.py — hython entry point: cook the sequence hip for one shot, write its render USD.

    hython seqr/houdini/export.py --manifest M --shot S --hip H --out OUT.usd --passes beauty,util

Steps, each of which fails the farm task with a one-line reason:

1. Read the shot from the manifest. It must exist and be enabled.
2. Set the METAL job variables for the shot's lighting job, so studio HDAs that
   read JOB_PATH / SHOT resolve as they would in a METAL-launched session.
3. Install the lighting HDAs (``hda_install``), because no 456.py runs here.
4. Load the hip and set the ``shot`` context option (the Katana GSV).
5. Cook the output node (``SEQR_OUT`` if present, else /stage's display node) at
   the first frame. Every declared pass must exist as a RenderSettings prim at
   ``/Render/{pass}``, because that is what husk's ``--settings`` will ask for.
6. Write the stage over the shot's frame range with a USD ROP, then write
   ``{out}.seqr.json`` beside it recording what was exported and why.

Console output is ASCII only: farm logs are read through cp1252.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path

if __package__ in (None, ""):
    # Run as a script by hython: make ``seqr`` importable from the tool root.
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from seqr.houdini import hda_install  # noqa: E402
from seqr.houdini import manifest_reader as mr  # noqa: E402

TOOL_ROOT = Path(__file__).resolve().parents[2]
OUTPUT_NODE_NAME = "SEQR_OUT"
RENDER_SETTINGS_TYPE = "RenderSettings"
SWITCH_TYPE_TOKEN = "SeqrShotSwitch"


class ExportError(RuntimeError):
    """The shot cannot be exported. The message is the farm task's failure reason."""


# ---- pure helpers (tested without Houdini) ----------------------------------

def job_environment(entry: dict, shot: str, manifest_file: str) -> dict:
    """The job variables METAL's launcher would give a Houdini on this shot's lighting job."""
    shot_path = Path(entry["shot_path"])
    job = shot_path / "lighting"
    production = shot_path.parent.parent.parent
    return {
        "JOB_PATH": str(job).replace("\\", "/"),
        "JOB": str(job).replace("\\", "/"),
        "PRODUCTION_PATH": str(production),
        "SHOW": production.parent.name,
        "SEQUENCE": shot_path.parent.name,
        "SHOT": shot,
        "DEPARTMENT": "lighting",
        "SEQR_SHOT": shot,
        "SEQR_MANIFEST": str(manifest_file).replace("\\", "/"),
    }


def missing_passes(stage, passes: list[str]) -> list[str]:
    """Passes with no RenderSettings prim at /Render/{pass}."""
    missing = []
    for render_pass in passes:
        prim = stage.GetPrimAtPath(f"/Render/{render_pass}")
        if not prim or not prim.IsValid() or prim.GetTypeName() != RENDER_SETTINGS_TYPE:
            missing.append(render_pass)
    return missing


def bad_cameras(stage, passes: list[str]) -> dict[str, str]:
    """Passes whose RenderSettings camera is missing or not a Camera prim -> what it points at.

    husk renders from a default view when the camera is unset, so this has to fail
    the export: a sequence of renders from nowhere looks like a lighting problem.
    """
    bad = {}
    for render_pass in passes:
        prim = stage.GetPrimAtPath(f"/Render/{render_pass}")
        rel = prim.GetRelationship("camera") if prim else None
        targets = list(rel.GetTargets()) if rel else []
        target = stage.GetPrimAtPath(str(targets[0])) if targets else None
        if not targets or not target or not target.IsValid() or target.GetTypeName() != "Camera":
            bad[render_pass] = str(targets[0]) if targets else "(no camera)"
    return bad


def render_settings_paths(stage) -> list[str]:
    """Every RenderSettings prim on the stage, for the error message."""
    return sorted(str(p.GetPath()) for p in stage.Traverse() if p.GetTypeName() == RENDER_SETTINGS_TYPE)


def check_entry(data: dict, shot: str) -> dict:
    try:
        entry = mr.shot_entry(data, shot)
    except mr.ManifestUnavailable as exc:
        raise ExportError(str(exc)) from None
    if not entry.get("enabled"):
        raise ExportError(f"{shot} is disabled in the manifest: {', '.join(entry.get('problems') or ['by the artist'])}")
    if not entry.get("frame_range"):
        raise ExportError(f"{shot} has no frame range in the manifest")
    return entry


# ---- Houdini steps ------------------------------------------------------------

def find_output_node(hou):
    lop = hou.lopNodeTypeCategory()
    named = [n for n in hou.node("/").allSubChildren()
             if n.name() == OUTPUT_NODE_NAME and n.type().category() == lop]
    if len(named) > 1:
        raise ExportError(f"More than one {OUTPUT_NODE_NAME} node: {', '.join(n.path() for n in named)}")
    if named:
        return named[0]
    stage_net = hou.node("/stage")
    node = stage_net.displayNode() if stage_net is not None else None
    if node is None:
        raise ExportError(f"No {OUTPUT_NODE_NAME} node and no display node in /stage")
    return node


def _set_parm(node, name: str, value) -> None:
    parm = node.parm(name) or node.parmTuple(name)
    if parm is None:
        raise ExportError(f"USD ROP has no parm {name!r} in Houdini {node.type().name()}; update export.py")
    parm.set(value)


def write_usd(hou, lop_node, out: Path, frame_range: list[int]) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    rop = hou.node("/out").createNode("usd", "seqr_export")
    try:
        _set_parm(rop, "loppath", lop_node.path())
        _set_parm(rop, "lopoutput", str(out).replace("\\", "/"))
        _set_parm(rop, "trange", 1)
        _set_parm(rop, "f", (frame_range[0], frame_range[1], 1))
        rop.render(frame_range=(frame_range[0], frame_range[1]), verbose=False)
        errors = rop.errors()
        if errors:
            raise ExportError("USD ROP failed: " + "; ".join(errors))
    finally:
        rop.destroy()
    if not out.is_file():
        raise ExportError(f"USD ROP finished but wrote no file at {out}")


def switch_decisions(hou) -> list[dict]:
    decisions = []
    for node in hou.node("/").allSubChildren():
        if SWITCH_TYPE_TOKEN in node.type().name():
            try:
                index = node.evalParm("active_index")
            except Exception:  # noqa: BLE001 - recorded, the cook already passed
                index = None
            decisions.append({"node": node.path(), "input": index})
    return decisions


def run(hou, args: argparse.Namespace, environ: dict) -> dict:
    data = mr.load(args.manifest)
    entry = check_entry(data, args.shot)
    passes = [p for p in args.passes.split(",") if p]

    environ.update(job_environment(entry, args.shot, args.manifest))
    # The HDAs' bootstrap must load the same SEQR this export is running from.
    environ["SEQR_PATH"] = str(TOOL_ROOT).replace("\\", "/")
    installed, failures = hda_install.install_lighting_hdas(hou, environ)
    print(f"SEQR export: installed {len(installed)} HDA libraries ({len(failures)} failed)")
    for failure in failures:
        print(f"SEQR export:   HDA failed: {failure}")

    hou.hipFile.load(args.hip, suppress_save_prompt=True, ignore_load_warnings=True)
    hou.setContextOption(mr.CONTEXT_OPTION, args.shot)
    node = find_output_node(hou)

    first, last = entry["frame_range"]
    hou.setFrame(first)
    stage = node.stage()
    if stage is None:
        raise ExportError(f"{node.path()} did not cook: {'; '.join(node.errors()) or 'no stage'}")
    missing = missing_passes(stage, passes)
    if missing:
        raise ExportError(
            f"No RenderSettings prim for pass(es) {missing} (expected /Render/<pass>). "
            f"Stage has: {render_settings_paths(stage) or 'none'}")

    cameras = bad_cameras(stage, passes)
    if cameras:
        raise ExportError(f"Render camera missing or not a Camera for pass(es): {cameras}")

    out = Path(args.out)
    write_usd(hou, node, out, [first, last])
    # husk does not create folders: one per pass, beside the render USD
    # (paths.pass_output_pattern: {version}/{pass}/{shot}_{pass}_{version}.$F4.exr).
    for render_pass in passes:
        (out.parent / render_pass).mkdir(parents=True, exist_ok=True)
    report = {
        "shot": args.shot,
        "sequence": data.get("sequence"),
        "hip": args.hip,
        "manifest": args.manifest,
        "output_node": node.path(),
        "passes": passes,
        "frame_range": [first, last],
        "lighting_master": entry.get("lighting_master"),
        "switches": switch_decisions(hou),
        "hda_failures": failures,
        "houdini": hou.applicationVersionString(),
        "exported_at": datetime.now().isoformat(timespec="seconds"),
    }
    Path(f"{out}.seqr.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="seqr-export")
    for name in ("--manifest", "--shot", "--hip", "--out", "--passes"):
        parser.add_argument(name, required=True)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    import hou  # noqa: PLC0415 - only exists inside hython
    try:
        report = run(hou, args, os.environ)
    except (ExportError, mr.ManifestUnavailable) as exc:
        sys.stderr.write(f"SEQR export FAILED for {args.shot}: {exc}\n")
        return 1
    print(f"SEQR export: wrote {args.out} ({report['frame_range'][0]}-{report['frame_range'][1]})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
