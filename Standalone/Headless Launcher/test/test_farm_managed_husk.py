"""test/test_farm_managed_husk.py

Phase 3 (husk backend) pieces that need no Houdini license: the backend switch,
renderer lookup, job planning, the worker wrapper, the worker husk task, the
fallback gate, and an end-to-end submit against a capturing mock
deadlinecommand. Nothing runs hython or husk.

    python -m test.test_farm_managed_husk

ASCII only.
"""
import json
import os
import shutil
import sys
import tempfile

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from func.farm_managed import drivers, husk_jobs, wrapper  # noqa: E402
from func.farm_managed.mode import BACKEND_HUSK, BACKEND_HYTHON, managed_backend  # noqa: E402
from func.farm_managed.renderer import find_pass_info, pass_renderer  # noqa: E402
from func.farm_managed.submitter import ManagedDeadlineSubmitter  # noqa: E402
from func.farm_managed.worker import husk_task  # noqa: E402

LIMITS = {"hython": "houdini_hython", "karma": "karma_husk", "rman": "rman_husk"}
KARMA = {"family": "karma", "delegate": "BRAY_HdKarma"}
RMAN = {"family": "renderman", "delegate": "HdPrmanLoaderRendererPlugin"}
PATHS = {k: "Q:/shots/SPG_0010/hip/_deadline_scripts/managed %s" % k for k in (
    "wrapper_hython", "wrapper_python", "export_driver", "denoise_driver",
    "husk_task", "spec", "manifest")}
CTX = {"username": "artist_a", "priority": 50, "pools": ["lgt_houdini"],
       "batch_name": "LGT__FFR__SPG_0010", "chunk_size": 1}


def _job(**over):
    job = {"name": "SPG_0010_lighting_v001__beauty", "rop_path": "/stage/beauty",
           "hip_file": "Q:/shots/SPG_0010/hip/SPG_0010_lighting_v001.hip",
           "output": "Q:/renders/beauty/v001/beauty.$F4.exr",
           "frames": "1001-1010x1", "f_mode": "FFR", "f_start": 1001, "f_end": 1010,
           "f_step": 1, "extra_env": {"BATCHRENDER_DENOISE": "1"}}
    job.update(over)
    return job


# ---- switch -------------------------------------------------------------------

def test_backend_fails_closed_to_hython():
    for cfg in (None, {}, {"managed_backend": "Husk "}, {"managed_backend": "hysk"},
                {"managed_backend": 1}):
        expected = BACKEND_HUSK if cfg == {"managed_backend": "Husk "} else BACKEND_HYTHON
        assert managed_backend(cfg) == expected, cfg


# ---- renderer lookup ------------------------------------------------------------

def _rop_info(family="karma", effective="BRAY_HdKarmaXPU", stem="SPG_0010_lighting_v001"):
    return {("q:/shots/spg_0010/hip/%s.hip" % stem.lower(), "/stage/beauty"): {
        "source_file": "Q:/shots/SPG_0010/hip/%s.hip" % stem,
        "renderer": {"settings_family": family, "effective": effective}}}


def test_renderer_matches_job_back_to_its_pass():
    assert pass_renderer(_rop_info(), _job()) == {"family": "karma", "delegate": "BRAY_HdKarmaXPU"}


def test_renderer_family_mismatch_uses_family_default_and_zebu_is_renderman():
    got = pass_renderer(_rop_info("zebu", "BRAY_HdKarma"), _job())
    assert got == RMAN


def test_renderer_unknown_or_ambiguous_is_none():
    assert pass_renderer(_rop_info(family=None), _job()) is None
    assert pass_renderer(_rop_info(stem="OTHER_hip"), _job()) is None
    both = dict(_rop_info())
    both[("q:/elsewhere/spg_0010_lighting_v001.hip", "/stage/beauty")] = list(_rop_info().values())[0]
    assert find_pass_info(both, _job()) is None


# ---- job planning ---------------------------------------------------------------

def test_frames_rules_match_legacy():
    assert husk_jobs.normalize_frames("1001-1010x1", "FFR") == "1001-1010"
    assert husk_jobs.normalize_frames("1001-1100x2", "CFR") == "1001-1100x2"
    assert husk_jobs.normalize_frames("1001,1043", "FML") == "1001,1043"
    assert husk_jobs.first_frame(_job(frames="1043,1001", f_mode="FML")) == 1043
    assert husk_jobs.render_chunk(_job(f_mode="FML"), 5) == 1
    assert husk_jobs.render_chunk(_job(), 5) == 5


def _info(job, key):
    return dict(line.split("=", 1) for line in job[key])


def test_karma_pass_is_export_then_render_with_right_limits():
    jobs = husk_jobs.plan_pass_jobs(_job(), KARMA, LIMITS, PATHS, CTX)
    assert [j["key"] for j in jobs] == ["export", "render"]   # no denoise for Karma
    export, render = (_info(j, "job_info") for j in jobs)
    assert export["LimitGroups"] == "houdini_hython" and export["Frames"] == "1001"
    assert render["LimitGroups"] == "karma_husk" and render["Frames"] == "1001-1010"
    assert render["Name"] == "SPG_0010_lighting_v001__beauty"
    assert render["OutputFilename0"] == "beauty.$F4.exr"
    assert render["EnvironmentKeyValue0"] == "BATCHRENDER_DENOISE=1"
    assert jobs[1]["depends_on"] == ["export"]
    args = _info(jobs[1], "plugin_info")["Arguments"]
    assert "<STARTFRAME>" in args and '"<STARTFRAME>"' not in args
    assert '"%s"' % PATHS["husk_task"] in args   # spaces -> quoted


def test_renderman_pass_adds_denoise_only_when_on():
    jobs = husk_jobs.plan_pass_jobs(_job(), RMAN, LIMITS, PATHS, CTX)
    assert [j["key"] for j in jobs] == ["export", "render", "denoise"]
    assert _info(jobs[1], "job_info")["LimitGroups"] == "rman_husk"
    assert _info(jobs[2], "job_info")["LimitGroups"] == "houdini_hython"
    assert jobs[2]["depends_on"] == ["render"]
    off = _job(extra_env={"BATCHRENDER_DENOISE": "0"})
    assert [j["key"] for j in husk_jobs.plan_pass_jobs(off, RMAN, LIMITS, PATHS, CTX)] == \
        ["export", "render"]


def test_pass_spec_carries_overrides_and_manifest():
    spec = husk_jobs.pass_spec(_job(locked_version="v003", res_x=1920), KARMA, "m.json")
    assert spec["locked_version"] == "v003" and spec["res_x"] == 1920
    assert spec["renderer"] == KARMA and spec["manifest"] == "m.json"


# ---- wrapper --------------------------------------------------------------------

def test_wrapper_is_ascii_complete_and_parameterised():
    text = wrapper.build_wrapper("husk-task", wrapper.EXE_BUNDLED_PYTHON, "20.5", "20.5.445", "")
    text.encode("ascii")
    assert "__" not in text.replace("__KIND__", "")  # every placeholder replaced
    assert 'set "HOU_FULL=20.5.445"' in text and 'set "HOU_VER=20.5"' in text
    assert "python311\\python.exe" in text and "python313\\python.exe" in text
    assert 'set "HFS=!TARGET_HFS!"' in text and '"!TARGET_EXE!" %*' in text


def test_scene_versions_reads_hip_header():
    work = tempfile.mkdtemp(prefix="husk_hip_")
    try:
        hip = os.path.join(work, "a.hip")
        with open(hip, "w", encoding="utf-8") as f:
            f.write("INDX houdini version 20.5.445\n" + "x" * 2048)
        assert wrapper.scene_versions(hip) == ("20.5", "20.5.445")
    finally:
        shutil.rmtree(work, ignore_errors=True)


# ---- worker husk task -------------------------------------------------------------

MANIFEST = {"usd": "Q:/x/beauty.$F4.usd", "settings": "/Render/rs", "delegate": "BRAY_HdKarma"}


def test_frame_expansion_and_call_plan():
    assert husk_task.expand_frame("a.$F4.usd", 7) == "a.0007.usd"
    assert husk_task.expand_frame("a.$F.usd", 1001) == "a.1001.usd"
    calls = husk_task.plan_calls("husk.exe", MANIFEST, 1001, 1003, 2)
    assert [c[-1] for c in calls] == ["Q:/x/beauty.1001.usd", "Q:/x/beauty.1003.usd"]
    single = dict(MANIFEST, usd="Q:/x/beauty.usd")
    (call,) = husk_task.plan_calls("husk.exe", single, 1001, 1010, 1)
    assert call[call.index("--frame") + 1] == "1001"
    assert call[call.index("--frame-count") + 1] == "10"
    assert call[call.index("--renderer") + 1] == "BRAY_HdKarma"


def test_task_creates_aov_dirs_and_stops_on_failure():
    work = tempfile.mkdtemp(prefix="husk_task_")
    try:
        hfs = os.path.join(work, "hfs")
        os.makedirs(os.path.join(hfs, "bin"))
        open(os.path.join(hfs, "bin", "husk.exe"), "w").close()
        aov = os.path.join(work, "renders", "beauty", "depth")
        man = os.path.join(work, "m.json")
        with open(man, "w", encoding="utf-8") as f:
            json.dump(dict(MANIFEST, aov_dirs=[aov]), f)
        calls = []
        orig_call, orig_hfs = husk_task.subprocess.call, os.environ.get("HFS")
        husk_task.subprocess.call = lambda argv: calls.append(argv) or (1 if len(calls) == 2 else 0)
        os.environ["HFS"] = hfs
        try:
            code = husk_task.main(["--manifest", man, "--start", "1001", "--end", "1003"])
        finally:
            husk_task.subprocess.call = orig_call
            if orig_hfs is None:
                os.environ.pop("HFS", None)
            else:
                os.environ["HFS"] = orig_hfs
        assert os.path.isdir(aov), "AOV folder must exist before husk runs"
        assert code == 1 and len(calls) == 2, "must stop at the first failed frame"
        with open(man, "w", encoding="utf-8") as f:
            json.dump({"usd": "x.usd"}, f)
        os.environ["HFS"] = hfs
        try:
            assert husk_task.main(["--manifest", man, "--start", "1", "--end", "1"]) == 2
        finally:
            os.environ.pop("HFS", None) if orig_hfs is None else os.environ.update(HFS=orig_hfs)
    finally:
        shutil.rmtree(work, ignore_errors=True)


# ---- gate + end-to-end submit -------------------------------------------------------

class _FakeLegacy:
    def __init__(self, deadlinecommand=None):
        self.deadlinecommand = deadlinecommand
        self.calls = []

    def submit_job(self, job_data, dependencies=None, parent_job_id=None, batch_name=None):
        self.calls.append(job_data)
        return "LEGACY1"


def test_husk_request_falls_back_until_drivers_are_ready():
    assert drivers.ready() is False
    legacy = _FakeLegacy(deadlinecommand="dc.exe")
    sub = ManagedDeadlineSubmitter({"farm_mode": "managed", "managed_backend": "husk"}, {},
                                   legacy_factory=lambda d, a: legacy, pass_info=_rop_info())
    assert sub.submit_job(_job()) == "LEGACY1"
    assert legacy.calls[0]["extra_job_info"] == ["LimitGroups=houdini_hython"]


def _capture_dc(work):
    py = os.path.join(work, "dc.py")
    log = os.path.join(work, "dc_log.jsonl")
    with open(py, "w", encoding="utf-8") as f:
        f.write(
            "import sys, json, uuid\n"
            "args = sys.argv[1:]\n"
            "entry = {'args': args}\n"
            "if args and not args[0].startswith('-'):\n"
            "    entry['job'] = open(args[0], encoding='utf-8').read().splitlines()\n"
            "    entry['plugin'] = open(args[1], encoding='utf-8').read().splitlines()\n"
            "    entry['id'] = uuid.uuid4().hex[:24]\n"
            "    print('JobID=' + entry['id'])\n"
            "open(%r, 'a', encoding='utf-8').write(json.dumps(entry) + '\\n')\n" % log)
    bat = os.path.join(work, "dc.bat")
    with open(bat, "w", encoding="utf-8") as f:
        f.write('@echo off\r\n"%s" "%s" %%*\r\n' % (sys.executable, py))
    return bat, log


def test_end_to_end_husk_submit_orders_and_holds_export():
    work = tempfile.mkdtemp(prefix="husk_submit_")
    saved = (drivers.EXPORT_DRIVER_SCRIPT, drivers.DENOISE_DRIVER_SCRIPT)
    try:
        hip = os.path.join(work, "hip", "SPG_0010_lighting_v001.hip")
        os.makedirs(os.path.dirname(hip))
        with open(hip, "w", encoding="utf-8") as f:
            f.write("INDX houdini version 20.5.445\n" + "x" * 2048)
        bat, log = _capture_dc(work)
        drivers.EXPORT_DRIVER_SCRIPT = "# export placeholder\n"
        drivers.DENOISE_DRIVER_SCRIPT = "# denoise placeholder\n"
        info = _rop_info(family="renderman", effective="HdPrmanLoaderRendererPlugin")
        sub = ManagedDeadlineSubmitter({"farm_mode": "managed", "managed_backend": "husk"}, {},
                                       legacy_factory=lambda d, a: _FakeLegacy(bat),
                                       pass_info=info)
        render_id = sub.submit_job(_job(hip_file=hip), batch_name="LGT__FFR__SPG_0010")

        entries = [json.loads(line) for line in open(log, encoding="utf-8")]
        submits = [e for e in entries if "job" in e]
        assert len(submits) == 3
        names = [dict(x.split("=", 1) for x in e["job"])["Name"] for e in submits]
        assert names == ["SPG_0010_lighting_v001__beauty__export",
                         "SPG_0010_lighting_v001__beauty",
                         "SPG_0010_lighting_v001__beauty__denoise"]
        export, render, denoise = (dict(x.split("=", 1) for x in e["job"]) for e in submits)
        assert export["InitialStatus"] == "Suspended"
        assert render["JobDependencies"] == submits[0]["id"]
        assert denoise["JobDependencies"] == submits[1]["id"]
        assert entries[-1]["args"] == ["-ResumeJob", submits[0]["id"]], "export resumed last"
        assert render_id == submits[1]["id"]

        scripts = os.path.join(os.path.dirname(hip), "_deadline_scripts")
        written = sorted(os.listdir(scripts))
        assert "driver_latest.py" not in written and "wrapper_latest.bat" not in written
        assert all(n.startswith("managed_") for n in written), written
        spec = json.load(open(os.path.join(scripts, [n for n in written if "spec" in n][0])))
        assert spec["renderer"]["family"] == "renderman"
    finally:
        drivers.EXPORT_DRIVER_SCRIPT, drivers.DENOISE_DRIVER_SCRIPT = saved
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    for _name, _fn in sorted(globals().items()):
        if _name.startswith("test_") and callable(_fn):
            _fn()
            print("[OK] " + _name)
    print("[OK] farm managed husk tests passed")
