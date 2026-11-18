"""End-to-end check inside real Houdini 20.5. Not collected by pytest (needs hython + a licence).

    hython tests/hython_itest.py [--zhda D:/ZBU_DEV/ZHDA]

Build the two assets first (hython .../zebuSeqrShot*.otl/create_hda.py). Then this:

1. writes a throwaway production tree: two shots, each with a lighting master that
   defines a different prim, and a real seqr_manifest.json (via seqr.core);
2. builds a sequence hip: SeqrShotInput -> SeqrShotSwitch (rule 1 = SH_0020,
   whose branch adds /Extra) -> rendersettings /Render/beauty -> SEQR_OUT;
3. checks that changing the ``shot`` context option re-cooks the stage. This is
   the dependency the whole design rests on, and only Houdini can confirm it;
4. checks that the switch takes the right input, and that it errors for a
   rule whose input is unconnected;
5. runs the real farm export for SH_0010, then opens the written USD with pxr.

Exit code 0 = pass. Prints one PASS/FAIL line per check. ASCII only.
"""
from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
import traceback
from datetime import datetime
from pathlib import Path

TOOL_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOL_ROOT))

import hou  # noqa: E402

from seqr.core import manifest as mf  # noqa: E402
from seqr.core import paths  # noqa: E402
from seqr.houdini import export  # noqa: E402
from seqr.houdini import manifest_reader as mr  # noqa: E402

SHOW, SEQ = "ITEST", "SQ"
SHOTS = {"SH_0010": "GeoA", "SH_0020": "GeoB"}
RESULTS = []


def check(name, condition, detail=""):
    RESULTS.append(bool(condition))
    print(("PASS  " if condition else "FAIL  ") + name + (f"  ({detail})" if detail and not condition else ""))


def make_tree(root: Path) -> Path:
    rows = []
    for index, (shot, prim) in enumerate(SHOTS.items()):
        shot_path = paths.shot_root(SHOW, SEQ, shot, root)
        for target, text in ((paths.stage_layout_path(shot_path), "#usda 1.0\n"),
                             (paths.lighting_master_path(shot_path),
                              f'#usda 1.0\ndef Xform "{prim}" {{}}\n'
                              f'def Xform "Shot"\n{{\n    def Scope "Cameras"\n    {{\n'
                              f'        def Camera "{shot}_lyt_cam"\n        {{\n        }}\n    }}\n}}\n'),
                             (paths.lighting_contract_path(shot_path), "{}\n")):
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text)
        rows.append({"name": shot, "cut_in": 1001, "cut_out": 1003 + index, "resolution": "640x360"})
    data = mf.build_manifest(SHOW, SEQ, rows, root=root, passes=["beauty"], now=datetime(2026, 10, 1))
    return mf.write_manifest(data, paths.manifest_path(SHOW, SEQ, root))


def build_hip(root: Path) -> Path:
    stage = hou.node("/stage")
    shot_input = stage.createNode("zebu.SeqrShotInput::seqrShotInput::1", "shot_input")
    extra = stage.createNode("primitive", "extra")
    extra.setInput(0, shot_input)
    extra.parm("primpath").set("/Extra")
    switch = stage.createNode("zebu.SeqrShotSwitch::seqrShotSwitch::1", "per_shot")
    switch.setInput(0, shot_input)
    switch.setInput(1, extra)
    switch.parm("rules").set(1)
    switch.parm("pattern1").set("SH_0020")
    settings = stage.createNode("rendersettings", "beauty")
    settings.parm("primpath").set("/Render/beauty")
    settings.parm("camera").setExpression('chs("../shot_input/shot_camera")', hou.exprLanguage.Hscript)
    settings.setInput(0, switch)
    out = stage.createNode("null", "SEQR_OUT")
    out.setInput(0, settings)
    out.setDisplayFlag(True)
    hip = paths.seq_hip_dir(SHOW, SEQ, root) / f"{SEQ}_lighting_v001.hip"
    hip.parent.mkdir(parents=True, exist_ok=True)
    hou.hipFile.save(str(hip).replace("\\", "/"))
    return hip


def prims(node) -> set:
    return {str(p.GetPath()) for p in node.stage().GetPseudoRoot().GetChildren()}


def run(zhda: Path) -> None:
    import os
    hou.hipFile.clear(suppress_save_prompt=True)
    for name in ("zebuSeqrShotInput.otl/ZebuFX.SeqrShotInput.1.hda",
                 "zebuSeqrShotSwitch.otl/ZebuFX.SeqrShotSwitch.1.hda"):
        hou.hda.installFile(str(zhda / "hda" / "lighting" / name).replace("\\", "/"),
                            oplibraries_file="Scanned Asset Library Directories")
    # The export installs general + lighting itself; point it at this repo, not the Q: release.
    os.environ["ENVIRONMENT"] = "dev"
    os.environ["DEV_ZHDA_PATH"] = str(zhda / "hda").replace("\\", "/")

    root = Path(tempfile.mkdtemp(prefix="seqr_itest_"))
    try:
        manifest = make_tree(root)
        hip = build_hip(root)
        out = hou.node("/stage/SEQR_OUT")
        switch = hou.node("/stage/per_shot")
        shot_input = hou.node("/stage/shot_input")

        check("hip-relative manifest resolves", mr.manifest_path(hou.hipFile.path(), "") == manifest.resolve())

        hou.setContextOption("shot", "SH_0010")
        first = prims(out)
        check("SH_0010 composes its master", "/GeoA" in first and "/GeoB" not in first, sorted(first))
        check("SH_0010 takes the default branch", switch.evalParm("active_index") == 0 and "/Extra" not in first)

        hou.setContextOption("shot", "SH_0020")
        second = prims(out)
        check("context option change re-cooks the stage", "/GeoB" in second and "/GeoA" not in second, sorted(second))
        check("SH_0020 takes rule 1", switch.evalParm("active_index") == 1 and "/Extra" in second)
        check("menu lists both shots", shot_input.hdaModule().shot_menu(shot_input)[0::2] == list(SHOTS))
        check("shot camera follows the shot", shot_input.evalParm("shot_camera") == "/Shot/Cameras/SH_0020_lyt_cam",
              shot_input.evalParm("shot_camera"))

        switch.parm("rules").set(2)
        switch.parm("pattern2").set("SH_0010")
        hou.setContextOption("shot", "SH_0010")
        try:
            out.cook(force=True)
            errored = bool(out.errors()) or bool(switch.errors())
        except hou.OperationFailed:
            errored = True
        check("rule with unconnected input errors", errored)
        switch.parm("rules").set(1)

        hou.setContextOption("shot", "NOPE")
        try:
            shot_input.cook(force=True)
            errored = bool(shot_input.errors())
        except hou.OperationFailed:
            errored = True
        check("unknown shot errors the input node", errored)
        hou.hipFile.save()

        usd_out = paths.render_usd_path(paths.shot_root(SHOW, SEQ, "SH_0010", root), 1)
        args = export.parse_args(["--manifest", str(manifest), "--shot", "SH_0010", "--hip", str(hip),
                                  "--out", str(usd_out), "--passes", "beauty"])
        import os
        report = export.run(hou, args, os.environ)
        check("export wrote the render USD", usd_out.is_file())
        check("export report written", Path(f"{usd_out}.seqr.json").is_file() and report["shot"] == "SH_0010")
        check("export installed the SEQR HDAs from the repo",
              not [f for f in report["hda_failures"] if "Seqr" in f], report["hda_failures"])

        from pxr import Usd
        written = Usd.Stage.Open(str(usd_out))
        check("exported stage has the shot's geo", written.GetPrimAtPath("/GeoA").IsValid())
        check("exported stage has /Render/beauty", written.GetPrimAtPath("/Render/beauty").GetTypeName() == "RenderSettings")
        check("exported frame range", (written.GetStartTimeCode(), written.GetEndTimeCode()) == (1001, 1003),
              (written.GetStartTimeCode(), written.GetEndTimeCode()))

        bad = export.parse_args(["--manifest", str(manifest), "--shot", "SH_0010", "--hip", str(hip),
                                 "--out", str(usd_out) + ".bad.usd", "--passes", "beauty,util"])
        try:
            export.run(hou, bad, os.environ)
            check("missing pass fails the export", False)
        except export.ExportError as exc:
            check("missing pass fails the export", "util" in str(exc))
    finally:
        shutil.rmtree(root, ignore_errors=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--zhda", default="D:/ZBU_DEV/ZHDA")
    args = parser.parse_args()
    print(f"SEQR hython itest on Houdini {hou.applicationVersionString()}")
    try:
        run(Path(args.zhda))
    except Exception:  # noqa: BLE001 - report and fail
        traceback.print_exc()
        RESULTS.append(False)
    passed = sum(RESULTS)
    print(f"{passed}/{len(RESULTS)} checks passed")
    return 0 if RESULTS and all(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
