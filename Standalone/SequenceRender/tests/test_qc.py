import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from fakes import touch
from seqr.core import paths
from seqr.qc import daily, record, run, stage
from seqr.qc.rules import QC_RULES, rule_for

pxr = pytest.importorskip("pxr")


# ---- rules ------------------------------------------------------------------

@pytest.mark.parametrize("dept,qc,master", [
    ("animation", "animQC", "cfx"), ("Animation", "animQC", "cfx"), ("layout", "layoutQC", "lighting"),
    ("cfx", "cfxQC", "lighting"), ("CFX", "cfxQC", "lighting"), ("efx", "fxQC", "lighting"),
    ("fx", "fxQC", "lighting"), ("crowd", "crowdQC", "lighting"),
])
def test_rules(dept, qc, master):
    rule = rule_for(dept)
    assert (rule.name, rule.master) == (qc, master)


@pytest.mark.parametrize("dept", ["lighting", "comp", "model", "", None])
def test_departments_without_qc(dept):
    assert rule_for(dept) is None


# ---- stage --------------------------------------------------------------------

MASTER = """#usda 1.0
def Xform "Shot"
{
    def Scope "Cameras"
    {
        def Camera "bpa_1500_lyt_cam"
        {
            double3 xformOp:translate = (-5.1, 7.9, -15.7)
            uniform token[] xformOpOrder = ["xformOp:translate"]
        }
    }
    def Scope "Characters"
    {
        def Mesh "hero"
        {
            rel material:binding = </Shot/Looks/pxr>
        }
    }
    def Scope "Looks"
    {
        def Material "pxr"
        {
        }
    }
}
"""


def _master(tmp_path, text=MASTER):
    master = touch(tmp_path / "shot" / "publish" / "master" / "cfx" / "bpa_1500_cfx.usda")
    master.write_text(text)
    return master


def test_qc_stage_greys_everything_and_finds_the_camera(tmp_path):
    from pxr import Usd, UsdShade
    qc = stage.build_qc_stage(_master(tmp_path), tmp_path / "qc", "bpa_1500_animQC", "bpa_1500")
    assert qc.camera == "/Shot/Cameras/bpa_1500_lyt_cam"
    composed = Usd.Stage.Open(str(qc.path))
    hero = composed.GetPrimAtPath("/Shot/Characters/hero")
    bound, _ = UsdShade.MaterialBindingAPI(hero).ComputeBoundMaterial()
    assert str(bound.GetPath()) == "/SEQR_QC/Grey"          # beats the asset's own binding
    assert composed.GetPrimAtPath("/SEQR_QC/lights/key").GetTypeName() == "DistantLight"
    layers = composed.GetRootLayer().subLayerPaths
    assert layers[0] == "bpa_1500_animQC_overrides.usda" and layers[1].endswith("bpa_1500_cfx.usda")


def test_qc_stage_is_rewritten_cleanly(tmp_path):
    master = _master(tmp_path)
    stage.build_qc_stage(master, tmp_path / "qc", "x", "bpa_1500")
    stage.build_qc_stage(master, tmp_path / "qc", "x", "bpa_1500")   # no "layer already exists"


def test_qc_stage_errors(tmp_path):
    with pytest.raises(stage.QCStageError, match="does not exist"):
        stage.build_qc_stage(tmp_path / "none.usda", tmp_path / "qc", "x", "s")
    no_cam = MASTER.replace('def Camera "bpa_1500_lyt_cam"', 'def Xform "notacam"')
    with pytest.raises(stage.QCStageError, match="No camera"):
        stage.build_qc_stage(_master(tmp_path, no_cam), tmp_path / "qc", "x", "bpa_1500")


@pytest.mark.parametrize("cameras,match", [
    (["/Shot/Cameras/a", "/Shot/Cameras/b"], "none uniquely names"),
])
def test_pick_camera_refuses_to_guess(cameras, match):
    with pytest.raises(stage.QCStageError, match=match):
        stage.pick_camera(cameras, "bpa_1500")


def test_pick_camera_matches_bridge_rule():
    from seqr.houdini import bridge
    cams = ["/Shot/Cameras/witness", "/Shot/Cameras/bpa_1500_lyt_cam"]
    assert stage.pick_camera(cams, "bpa_1500") == bridge.pick_camera(cams, "bpa_1500")


# ---- record -------------------------------------------------------------------

def test_usd_env_drops_usd_core_dll_hints():
    import os
    base = {"PATH": os.pathsep.join([r"C:\py\Lib\site-packages\pxr", r"C:\Windows"]),
            "PXR_USD_WINDOWS_DLL_PATH": r"C:\py\Lib\site-packages\pxr", "PXR_PLUGINPATH_NAME": "x"}
    env = record.usd_env(Path("C:/METAL/TOOLS/USD"), base)
    assert "site-packages" not in env["PATH"] and r"C:\Windows" in env["PATH"]
    assert env["PXR_USD_WINDOWS_DLL_PATH"].replace("\\", "/").startswith("C:/METAL/TOOLS/USD/bin")
    assert env["PXR_PLUGINPATH_NAME"].replace("\\", "/") == "C:/METAL/TOOLS/USD/plugin/usd"


def test_usd_env_is_clean():
    env = record.usd_env(Path("C:/METAL/TOOLS/USD"), {"PATH": "C:/x", "PYTHONPATH": "C:/site/pxr",
                                                      "pythonhome": "C:/py", "USERNAME": "a"})
    assert env["PYTHONPATH"].replace("\\", "/") == "C:/METAL/TOOLS/USD/lib/python"
    assert env["PXR_PLUGINPATH_NAME"].replace("\\", "/") == "C:/METAL/TOOLS/USD/plugin/usd"
    assert env["PATH"].replace("\\", "/").startswith("C:/METAL/TOOLS/USD/bin")
    assert "pythonhome" not in env and env["USERNAME"] == "a"


def test_usdrecord_command():
    argv = record.usdrecord_command(Path("C:/USD"), Path("q.usda"), "/Shot/Cameras/c", (1001, 1010),
                                    Path("f/x.####.png"), 960)
    assert argv[:3] == ["cmd", "/c", str(Path("C:/USD/bin/usdrecord.cmd"))]
    assert argv[3:9] == ["--frames", "1001:1010", "--camera", "/Shot/Cameras/c", "--imageWidth", "960"]


def _fake_usdrecord(write=True, code=0):
    def runner(argv, env, capture_output, text):
        first, last = (int(x) for x in argv[argv.index("--frames") + 1].split(":"))
        if write:
            for f in range(first, last + 1):
                touch(Path(argv[-1].replace("####", f"{f:04d}")))
        return SimpleNamespace(returncode=code, stdout="Recording\n", stderr="boom" if code else "")
    return runner


def test_record_checks_every_frame(tmp_path):
    frames = record.record(Path("q.usda"), "/c", (1001, 1003), tmp_path / "f" / "x.####.png",
                           run=_fake_usdrecord(), base_env={})
    assert [f.name for f in frames] == ["x.1001.png", "x.1002.png", "x.1003.png"]
    with pytest.raises(record.RecordError, match="0/3 frames"):
        record.record(Path("q.usda"), "/c", (1001, 1003), tmp_path / "g" / "x.####.png",
                      run=_fake_usdrecord(write=False), base_env={})
    with pytest.raises(record.RecordError, match="exited 1: boom"):
        record.record(Path("q.usda"), "/c", (1001, 1003), tmp_path / "h" / "x.####.png",
                      run=_fake_usdrecord(code=1), base_env={})


# ---- daily --------------------------------------------------------------------

JOB = {"job_path": "Q:/METAL/projects/A6/Production/Shots/bpa/bpa_1500/animation", "flow": "shot"}


def test_daily_command_uses_job_mode():
    argv = daily.daily_command(JOB, Path("f/*.png"), (1001, 1154), "animQC", "d", {"cam": "c"})
    assert argv[argv.index("--job") + 1] == json.dumps(JOB)
    assert argv[argv.index("--task") + 1] == "animQC" and argv[argv.index("--frames") + 1] == "1001-1154"
    assert json.loads(argv[argv.index("--burnin-fields") + 1]) == {"cam": "c"}
    assert "-o" not in argv            # --job mode: the exe names and versions the daily


@pytest.mark.parametrize("code,ok", [(0, True), (4, True), (1, False), (2, False), (3, False)])
def test_daily_exit_contract(code, ok):
    out = 'Encoding\nDAILY_RESULT {"output": "Q:/d/v003.mov", "error": "x"}\n'
    runner = lambda argv, capture_output, text: SimpleNamespace(returncode=code, stdout=out, stderr="")  # noqa: E731
    if ok:
        assert daily.make_daily(JOB, Path("*.png"), (1, 2), "animQC", "d", {}, run=runner).output == "Q:/d/v003.mov"
    else:
        with pytest.raises(daily.DailyError, match=f"exit {code}"):
            daily.make_daily(JOB, Path("*.png"), (1, 2), "animQC", "d", {}, run=runner)


def test_parse_result_tolerates_old_exe():
    assert daily.parse_result("no result line") == {}
    assert daily.parse_result("DAILY_RESULT {bad") == {}


# ---- run ----------------------------------------------------------------------

def _shot_master(tmp_path, dept="cfx"):
    shot = paths.shot_root("A6", "bpa", "bpa_1500", tmp_path)
    master = paths.dept_master_path(shot, dept)
    touch(master)
    master.write_text(MASTER)
    return shot


def _fake_record(stage_path, camera, frame_range, pattern, **kw):
    """Writes real PNGs with something drawn, like a healthy Storm render."""
    from PIL import Image
    frames = []
    for f in range(frame_range[0], frame_range[1] + 1):
        path = Path(str(pattern).replace("####", f"{f:04d}"))
        path.parent.mkdir(parents=True, exist_ok=True)
        image = Image.new("RGBA", (8, 8), (0, 0, 0, 0))
        image.putpixel((4, 4), (128, 128, 128, 255))
        image.save(path)
        frames.append(path)
    return frames


def _fake_daily(calls):
    def make(job, frames_glob, frame_range, task, description, burnin, log=None, slate=None):
        calls.append((job, str(frames_glob), frame_range, task, burnin, slate))
        return daily.DailyResult(0, "Q:/METAL/makeDaily/A6/shots/bpa/bpa_1500/animation/v001.mov", {})
    return make


def test_anim_publish_renders_the_cfx_master_and_makes_a_daily(tmp_path):
    shot = _shot_master(tmp_path, "cfx")
    calls = []
    rep = run.run_qc("A6", "bpa", "bpa_1500", "animation", 12, item="charMonster_rig", frame_range=(1001, 1004),
                     root=tmp_path, job=JOB, record=_fake_record, daily=_fake_daily(calls))
    assert rep["status"] == "done" and rep["qc"] == "animQC" and rep["master_dept"] == "cfx"
    assert rep["camera"] == "/Shot/Cameras/bpa_1500_lyt_cam" and rep["frames"] == 4
    folder = shot / "animation" / "qc" / "bpa_1500_animQC_charMonster_rig_v012"
    assert json.loads((folder / "report.json").read_text())["status"] == "done"
    assert "=== done" in (folder / "qc.log").read_text()
    job, glob_, frame_range, task, burnin, slate = calls[0]
    assert task == "animQC" and frame_range == (1001, 1004) and glob_.endswith("*.png")
    assert burnin["cam"] == "bpa_1500_lyt_cam" and burnin["entity"] == "bpa/bpa_1500"
    assert slate["des"] == "animQC: animation publish charMonster_rig v012, grey Storm render of the cfx master"
    assert slate["scope"].startswith("Camera bpa_1500_lyt_cam (") and slate["note"].startswith("No issues found")
    assert rep["camera_samples"][0]["frame"] == 1001 and len(rep["camera_samples"]) == 3


def test_cfx_publish_renders_the_lighting_master(tmp_path):
    _shot_master(tmp_path, "lighting")
    rep = run.run_qc("A6", "bpa", "bpa_1500", "cfx", 3, frame_range=(1001, 1001), root=tmp_path,
                     job=JOB, record=_fake_record, daily=_fake_daily([]))
    assert rep["status"] == "done" and rep["master"].endswith("bpa_1500_lighting.usda")


def test_a_qc_started_later_supersedes_the_daily(tmp_path, monkeypatch):
    shot = _shot_master(tmp_path)
    later = shot / "animation" / "qc" / "bpa_1500_animQC_charRAHand_rig_v003"
    later.mkdir(parents=True)
    calls = []

    def record_then_newer_publish(*args, **kw):
        frames = _fake_record(*args, **kw)
        (later / run.STARTED_FILE).write_text(str(__import__("time").time_ns() + 10**9))
        return frames
    rep = run.run_qc("A6", "bpa", "bpa_1500", "animation", 15, item="charMonster_rig", frame_range=(1001, 1002),
                     root=tmp_path, job=JOB, record=record_then_newer_publish, daily=_fake_daily(calls))
    assert rep["status"] == "superseded" and calls == [] and "charRAHand_rig_v003" in rep["reason"]


def test_higher_version_of_another_asset_does_not_supersede(tmp_path):
    shot = _shot_master(tmp_path)
    older = shot / "animation" / "qc" / "bpa_1500_animQC_charMonster_rig_v015"
    older.mkdir(parents=True)
    (older / run.STARTED_FILE).write_text("1")            # started long ago
    other_qc = shot / "animation" / "qc" / "bpa_1500_layoutQC_bpa_1500_v009"
    other_qc.mkdir(parents=True)
    (other_qc / run.STARTED_FILE).write_text(str(10**20))  # different QC name: never competes
    calls = []
    rep = run.run_qc("A6", "bpa", "bpa_1500", "animation", 4, item="charRAHand_rig", frame_range=(1001, 1001),
                     root=tmp_path, job=JOB, record=_fake_record, daily=_fake_daily(calls))
    assert rep["status"] == "done" and len(calls) == 1
    assert rep["folder"].endswith("bpa_1500_animQC_charRAHand_rig_v004")


def test_failures_land_in_the_report_and_never_raise(tmp_path):
    shot = paths.shot_root("A6", "bpa", "bpa_1500", tmp_path)
    rep = run.run_qc("A6", "bpa", "bpa_1500", "animation", 1, frame_range=(1, 2), root=tmp_path,
                     job=JOB, record=_fake_record, daily=_fake_daily([]))
    assert rep["status"] == "failed" and "Master does not exist" in rep["error"]
    log = (shot / "animation" / "qc" / "bpa_1500_animQC_v001" / "qc.log").read_text()
    assert "Traceback" in log
    _shot_master(tmp_path)
    no_range = run.run_qc("A6", "bpa", "bpa_1500", "animation", 2, root=tmp_path, job=JOB,
                          frame_range_lookup=lambda: None, record=_fake_record, daily=_fake_daily([]))
    assert no_range["status"] == "failed" and "No frame range" in no_range["error"]
    no_job = run.run_qc("A6", "bpa", "bpa_1500", "animation", 3, frame_range=(1, 1), root=tmp_path,
                        job=None, record=_fake_record, daily=_fake_daily([]))
    assert no_job["status"] == "failed" and "No job context" in no_job["error"]


def test_unknown_department_is_skipped_without_writing(tmp_path):
    rep = run.run_qc("A6", "bpa", "bpa_1500", "lighting", 1, root=tmp_path)
    assert rep["status"] == "skipped" and not (tmp_path / "projects").exists()


def test_every_rule_points_at_a_known_master():
    assert {r.master for r in QC_RULES.values()} <= {"lighting", "cfx", "fx", "crowd"}


# ---- retimed cameras + camera source -------------------------------------------------

@pytest.mark.parametrize("module", ["qc", "bridge"])
def test_retimed_camera_always_wins(module):
    from seqr.houdini import bridge
    pick = stage.pick_camera if module == "qc" else bridge.pick_camera
    both = ["/Shot/Cameras/bpa_1500_lyt_cam", "/Shot/Cameras/bpa_1500_lyt_cam_retimed"]
    assert pick(both, "bpa_1500") == "/Shot/Cameras/bpa_1500_lyt_cam_retimed"
    assert pick(["/Shot/Cameras/x_cam_retimed", "/Shot/Cameras/witness"], "bpa_1500") == "/Shot/Cameras/x_cam_retimed"


@pytest.mark.parametrize("layers,expected", [
    (["Q:/P/Shots/bpa/bpa_1500/publish/master/cfx/bpa_1500_cfx.usda",
      "Q:/P/Shots/bpa/bpa_1500/animation/release/bpa_1500_lyt_cam_retimed/v002/x.usd"], "anim bpa_1500_lyt_cam_retimed v002"),
    ([r"Q:\P\Shots\bpa\bpa_1500\publish\animation\bpa_1500_lyt_cam\v003\c.usda"], "anim bpa_1500_lyt_cam v003"),
    (["Q:/P/Shots/bpa/bpa_1500/publish/layout/AvA/v001/bpa_1500_layout_data.usd"], "layout"),
    (["C:/tmp/odd.usda"], "odd.usda"), ([], "unknown"),
])
def test_camera_source(layers, expected):
    assert stage.camera_source(layers) == expected


def test_qc_stage_samples_the_camera(tmp_path):
    qc = stage.build_qc_stage(_master(tmp_path), tmp_path / "qc", "x", "bpa_1500", (1001, 1003))
    assert [s["frame"] for s in qc.camera_samples] == [1001, 1002, 1003]
    assert qc.camera_source == "bpa_1500_cfx.usda"


def test_burnin_fields_stay_short_enough_not_to_collide(tmp_path):
    _shot_master(tmp_path, "cfx")
    calls = []
    run.run_qc("A6", "bpa", "bpa_1500", "animation", 15, item="charMonster_rig", frame_range=(1001, 1001),
               root=tmp_path, job=JOB, record=_fake_record, daily=_fake_daily(calls))
    burnin = calls[0][4]
    assert burnin["des"] == "charMonster_rig v015"
    assert burnin["cam"] == "bpa_1500_lyt_cam" and " master" not in burnin["des"]


@pytest.mark.parametrize("camera,source,expected", [
    ("/Shot/Cameras/bpa_1589_cam_retimed", "anim bpa_1589_cam_retimed v001", "bpa_1589_cam_retimed [anim v001]"),
    ("/Shot/Cameras/bpa_1500_lyt_cam", "anim bpa_1500_lyt_cam_retimed v002", "bpa_1500_lyt_cam [anim bpa_1500_lyt_cam_retimed v002]"),
    ("/Shot/Cameras/bpa_1500_lyt_cam", "layout", "bpa_1500_lyt_cam [layout]"),
])
def test_camera_label_does_not_repeat_the_name(camera, source, expected):
    assert run.camera_label(camera, source) == expected


# ---- checks: a black daily must say why ---------------------------------------------

from seqr.qc import checks  # noqa: E402


def _png(path, drawn, alpha=True):
    from PIL import Image
    path.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGBA" if alpha else "RGB", (8, 8), (0, 0, 0, 0) if alpha else (0, 0, 0))
    if drawn:
        image.putpixel((3, 3), (128, 128, 128, 255) if alpha else (128, 128, 128))
    image.save(path)
    return path


@pytest.mark.parametrize("drawn,alpha,empty", [(False, True, True), (True, True, False),
                                               (False, False, True), (True, False, False)])
def test_empty_frame_detection(tmp_path, drawn, alpha, empty):
    assert checks.is_empty_frame(_png(tmp_path / "f.png", drawn, alpha)) is empty


@pytest.mark.parametrize("numbers,expected", [([], ""), ([1001], "1001"),
                                              ([1003, 1001, 1002, 1010, 1011], "1001-1003,1010-1011")])
def test_frame_ranges(numbers, expected):
    assert checks.frame_ranges(numbers) == expected


def test_warnings():
    origin = [{"frame": 1001, "translate": [0, 0, 0]}, {"frame": 1102, "translate": [0.0, 0.0, 0.0]}]
    placed = [{"frame": 1001, "translate": [-5.1, 7.9, -15.7]}]
    assert checks.warnings_for(list(range(1001, 1103)), 102, origin) == ["EMPTY 102/102", "CAM AT ORIGIN"]
    assert checks.warnings_for([], 154, placed) == []
    assert checks.warnings_for([1010], 154, placed) == ["EMPTY 1/154"]


def test_black_daily_carries_its_warning(tmp_path):
    _shot_master(tmp_path, "lighting")

    def record_black(stage_path, camera, frame_range, pattern, **kw):
        return [_png(Path(str(pattern).replace("####", f"{f:04d}")), drawn=False)
                for f in range(frame_range[0], frame_range[1] + 1)]
    calls = []
    rep = run.run_qc("A6", "bpa", "bpa_1500", "layout", 1, frame_range=(1001, 1003), root=tmp_path,
                     job=JOB, record=record_black, daily=_fake_daily(calls))
    assert rep["status"] == "done", "QC is daily-only: an empty render still makes the daily"
    assert rep["empty_frames"] == 3 and rep["empty_ranges"] == "1001-1003"
    burnin, slate = calls[0][4], calls[0][5]
    assert burnin["des"] == "v001" and "EMPTY" not in burnin["cam"]
    assert slate["note"] == "EMPTY 3/3 (empty: 1001-1003) | frames 1001-1003 (3)"


def test_unreadable_frame_counts_as_empty_and_never_raises(tmp_path):
    bad = touch(tmp_path / "not_a_png.png")
    assert checks.is_empty_frame(bad) is True


def test_daily_overwrite_is_reported(tmp_path, monkeypatch):
    _shot_master(tmp_path, "cfx")
    existing = "Q:/METAL/makeDaily/A6/shots/bpa/bpa_1500/animation/v001.mov"
    monkeypatch.setattr(run.daily_mod, "existing_dailies", lambda *a: {run.daily_mod.normalise(existing)})

    def daily_same_name(job, frames_glob, frame_range, task, description, burnin, log=None, slate=None):
        return daily.DailyResult(0, existing.replace("/", "\\"), {})
    rep = run.run_qc("A6", "bpa", "bpa_1500", "animation", 1, item="x", frame_range=(1001, 1001), root=tmp_path,
                     job=JOB, record=_fake_record, daily=daily_same_name)
    assert rep["status"] == "done" and rep["daily_overwrote_existing"] is True


def test_existing_dailies_lists_movies(tmp_path):
    folder = tmp_path / "A6" / "shots" / "bpa" / "bpa_1500" / "animation"
    touch(folder / "v001.A6.animQC.x.mov"); touch(folder / "notes.txt")
    found = daily.existing_dailies("A6", "bpa", "bpa_1500", "animation", root=tmp_path)
    assert len(found) == 1 and next(iter(found)).endswith("v001.a6.animqc.x.mov")


# ---- slate ---------------------------------------------------------------------------

from seqr.qc import slate as slate_mod  # noqa: E402

SAMPLES_MOVING = [{"frame": 1001, "focal": 16.15, "translate": [-5.1, 7.9, -15.7]},
                  {"frame": 1077, "focal": 16.37, "translate": [-4.4, 13.0, -15.1]},
                  {"frame": 1154, "focal": 16.25, "translate": [-2.8, 15.1, -13.6]}]


def test_slate_carries_the_details():
    slate = slate_mod.build_slate("animQC", "animation", "charMonster_rig", 15, "cfx",
                                  "/Shot/Cameras/bpa_1500_lyt_cam", "layout", SAMPLES_MOVING, (1001, 1154), [])
    assert slate["des"] == "animQC: animation publish charMonster_rig v015, grey Storm render of the cfx master"
    assert slate["scope"] == "Camera bpa_1500_lyt_cam (layout) | 16.15-16.37 mm | moving"
    assert slate["note"] == "No issues found | frames 1001-1154 (154)"
    assert slate["submitting_for"] == "internal" and "Storm" in slate["color"]


def test_slate_for_a_parked_camera_and_black_frames():
    parked = [{"frame": f, "focal": 50.0, "translate": [0, 0, 0]} for f in (1001, 1051, 1102)]
    slate = slate_mod.build_slate("layoutQC", "layout", "", 1, "lighting", "/Shot/Cameras/SPG_8260_cam",
                                  "layout", parked, (1001, 1102), ["EMPTY 102/102", "CAM AT ORIGIN"], "1001-1102")
    assert slate["des"] == "layoutQC: layout publish v001, grey Storm render of the lighting master"
    assert slate["scope"] == "Camera SPG_8260_cam (layout) | 50 mm | static"
    assert slate["note"] == "EMPTY 102/102 | CAM AT ORIGIN (empty: 1001-1102) | frames 1001-1102 (102)"


def test_slate_values_fit_two_slate_lines():
    long_item = "propVeryLongAssetNameThatGoesOnAndOn_rig" * 3
    slate = slate_mod.build_slate("animQC", "animation", long_item, 1, "cfx", "/Shot/Cameras/c", "layout", [],
                                  (1001, 1002), [])
    assert all(len(slate[k]) <= slate_mod.ROW_CHARS for k in ("des", "scope", "note"))
    assert slate["des"].endswith("...")


def test_daily_command_sends_the_slate():
    argv = daily.daily_command(JOB, Path("f/*.png"), (1, 2), "animQC", "d", {}, slate={"des": "x"})
    assert json.loads(argv[argv.index("--slate_data") + 1]) == {"des": "x"}
    assert "--slate_data" not in daily.daily_command(JOB, Path("f/*.png"), (1, 2), "animQC", "d", {})


def test_slate_camera_does_not_repeat_its_name():
    samples = [{"frame": 1001, "focal": 49.322, "translate": [1, 2, 3]}, {"frame": 1345, "focal": 49.322, "translate": [4, 5, 6]}]
    assert slate_mod.camera_summary("/Shot/Cameras/bpa_1589_cam_retimed", "anim bpa_1589_cam_retimed v001", samples) \
        == "bpa_1589_cam_retimed (anim v001) | 49.322 mm | moving"


# ---- resolution: usdrecord takes a width only, the height comes from the camera ---

BPA_1580_CAMERA = 'float horizontalAperture = 33.1978\n            float verticalAperture = 18.669\n            '


def test_storm_height_truncates_like_usdrecord():
    # bpa_1580's camera gave 1079 at 1920 wide (2026-10-05): the cast truncates.
    assert stage.storm_height(1920, 33.1978, 18.669) == 1079
    assert stage.storm_height(1280, 33.1978, 18.669) == 719


@pytest.mark.parametrize("width,height", [(1920, 1080), (1280, 720), (2048, 858), (4096, 2160), (1998, 1080)])
def test_conformed_aperture_gives_the_exact_height(width, height):
    v = stage.conform_vertical_aperture(33.1978, width, height)
    assert stage.storm_height(width, 33.1978, v) == height
    assert abs(v - 33.1978 * height / width) < 1e-4          # framing moves by a hair, no more


def test_qc_stage_conforms_the_camera_to_the_resolution(tmp_path):
    from pxr import Usd, UsdGeom
    master = _master(tmp_path, MASTER.replace("double3 xformOp:translate", BPA_1580_CAMERA + "double3 xformOp:translate"))
    qc = stage.build_qc_stage(master, tmp_path / "qc", "x", "bpa_1500", (1001, 1003), resolution=(1920, 1080))
    composed = Usd.Stage.Open(str(qc.path))
    cam = UsdGeom.Camera(composed.GetPrimAtPath(qc.camera))
    for frame in (1001, 1003):
        h, v = cam.GetHorizontalApertureAttr().Get(frame), cam.GetVerticalApertureAttr().Get(frame)
        assert stage.storm_height(1920, h, v) == 1080
    assert 'float verticalAperture = 18.669' in master.read_text()                  # master untouched
    assert qc.camera_source == "bpa_1500_cfx.usda"           # the QC's own conform is not the source


def test_qc_stage_follows_an_animated_horizontal_aperture(tmp_path):
    from pxr import Usd, UsdGeom
    animated = MASTER.replace("double3 xformOp:translate",
                              "float horizontalAperture.timeSamples = {1001: 36, 1003: 24}\n            double3 xformOp:translate")
    qc = stage.build_qc_stage(_master(tmp_path, animated), tmp_path / "qc", "x", "bpa_1500", (1001, 1003),
                              resolution=(1920, 1080))
    composed = Usd.Stage.Open(str(qc.path))
    cam = UsdGeom.Camera(composed.GetPrimAtPath(qc.camera))
    for frame in (1001, 1002, 1003):
        h, v = cam.GetHorizontalApertureAttr().Get(frame), cam.GetVerticalApertureAttr().Get(frame)
        assert stage.storm_height(1920, h, v) == 1080


def test_qc_stage_leaves_the_camera_alone_without_a_resolution(tmp_path):
    from pxr import Sdf
    qc = stage.build_qc_stage(_master(tmp_path), tmp_path / "qc", "x", "bpa_1500")
    overrides = Sdf.Layer.FindOrOpen(str(qc.path.parent / "x_overrides.usda"))
    assert overrides.GetPrimAtPath(qc.camera) is None


def test_run_qc_passes_the_height_through(tmp_path):
    _shot_master(tmp_path, "cfx")
    seen = {}

    def record_(stage_path, camera, frame_range, pattern, **kw):
        seen.update(kw)
        return _fake_record(stage_path, camera, frame_range, pattern)
    rep = run.run_qc("A6", "bpa", "bpa_1500", "animation", 6, item="propTongue_rig", frame_range=(1001, 1001),
                     root=tmp_path, width=1920, height=1080, make_daily=False, record=record_)
    assert rep["status"] == "rendered" and rep["resolution"] == [1920, 1080] and seen["width"] == 1920
