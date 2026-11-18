from datetime import datetime
from pathlib import Path

import pytest

from seqr.core import jobgraph, manifest as mf
from seqr.core.jobgraph import Job, JobGraphError
from seqr.core.status import MasterStatus
from seqr.farm import deadline

HOUDINI = jobgraph.houdini_install("C:/Program Files/Side Effects Software/Houdini 20.5.522")


def _manifest(tmp_path, passes=("beauty", "util"), renderer="karma"):
    rows = [
        {"name": "EP001_0010", "cut_in": 1001, "cut_out": 1010, "resolution": "2048x858"},
        {"name": "EP001_0020", "cut_in": None, "cut_out": None, "resolution": "2048x858"},
    ]
    return mf.build_manifest("A6", "EP001", rows, root=tmp_path, passes=passes, renderer=renderer,
                             status_fn=lambda _p: MasterStatus.CURRENT, now=datetime(2026, 10, 1))


def _jobs(tmp_path, **kw):
    return jobgraph.build_shot_jobs(
        _manifest(tmp_path, **kw), "EP001_0010", 4,
        hip_path=tmp_path / "EP001_lighting_v002.hip",
        manifest_file=tmp_path / "seqr_manifest.json",
        houdini=HOUDINI, batch_id="EP001 lighting 20261001-1200",
    )


# ---- houdini version gate ---------------------------------------------------

@pytest.mark.parametrize("path", [
    "C:/Program Files/Side Effects Software/Houdini 21.0.559",
    "C:/Program Files/Side Effects Software/Houdini 20.0.751",
    "C:/somewhere/else",
])
def test_only_houdini_20_5_is_accepted(path):
    with pytest.raises(JobGraphError, match="20.5"):
        jobgraph.houdini_install(path)


def test_houdini_binaries(tmp_path):
    assert HOUDINI.hython.name == "hython.exe" and HOUDINI.husk.name == "husk.exe"


# ---- job graph --------------------------------------------------------------

def test_graph_is_export_then_one_render_per_pass(tmp_path):
    jobs = _jobs(tmp_path)
    assert [j.key for j in jobs] == ["export", "render/beauty", "render/util"]
    assert all(j.depends_on == ("export",) for j in jobs[1:])


def test_export_runs_hython_once_on_the_first_frame(tmp_path, monkeypatch):
    monkeypatch.delenv("SEQR_FARM_ROOT", raising=False)
    export = _jobs(tmp_path)[0]
    info, plugin = export.job_info, export.plugin_info
    assert info["Frames"] == "1001" and info["LimitGroups"] == ""
    assert info["Pool"] == "lgt_houdini" and info["Group"] == "none"
    assert plugin["Executable"] == r"C:\Windows\System32\cmd.exe" and plugin["Shell"] == "True"
    args = plugin["Arguments"]
    wrapper = r"/c Q:\METAL\tools\PIPELINETOOLS\Standalone\SequenceRender\seqr\farm\houdini_run.bat"
    assert args.startswith(wrapper + " hython 20.5.522 ")
    assert "--shot EP001_0010" in args and "--passes beauty,util" in args
    assert export.outputs[0].endswith("v004/EP001_0010_render_v004.usd")


def test_export_asks_for_a_core_licence_and_renders_do_not(tmp_path):
    export, beauty = _jobs(tmp_path)[:2]
    assert "HOUDINI_SCRIPT_LICENSE=houdinicore" in export.job_info.values()
    assert "HOUDINI_SCRIPT_LICENSE=houdinicore" not in beauty.job_info.values()
    assert any(v.startswith("SEQR_OCIO=") for v in beauty.job_info.values())


def test_tool_root_override_moves_wrapper_and_export_script(tmp_path, monkeypatch):
    monkeypatch.setenv("SEQR_FARM_ROOT", "X:/dev/seqr")
    args = _jobs(tmp_path)[0].plugin_info["Arguments"]
    assert args.startswith(r"/c X:\dev\seqr\seqr\farm\houdini_run.bat hython")
    assert "X:/dev/seqr/seqr/houdini/export.py" in args
    farm = jobgraph.FarmSettings(tool_root="D:/ZBU_DEV/x")
    jobs = jobgraph.build_shot_jobs(_manifest(tmp_path), "EP001_0010", 1, "h.hip", "m.json", HOUDINI, "b", farm)
    assert jobs[1].plugin_info["Arguments"].startswith(r"/c D:\ZBU_DEV\x\seqr\farm\houdini_run.bat husk 20.5.522")


def test_render_is_single_frame_husk_karma(tmp_path):
    beauty = _jobs(tmp_path)[1]
    info, plugin = beauty.job_info, beauty.plugin_info
    assert info["Frames"] == "1001-1010" and info["ChunkSize"] == "1"
    assert "seqr_pass=beauty" in info.values()
    args = plugin["Arguments"]
    assert " husk 20.5.522 " in args
    assert "--renderer BRAY_HdKarma" in args
    assert "--settings /Render/beauty" in args
    assert "--frame <STARTFRAME> --frame-count 1" in args
    assert "EP001_0010_beauty_v004.$F4.exr" in args


def test_whitelist_environment_and_test_frames(tmp_path):
    farm = jobgraph.FarmSettings(pool="none", whitelist=("ZASBGRWKR004",),
                                 environment=(("ENVIRONMENT", "dev"),), render_frames="1001,1010")
    export, beauty, _ = jobgraph.build_shot_jobs(_manifest(tmp_path), "EP001_0010", 1, "h.hip", "m.json",
                                                 HOUDINI, "b", farm)
    for job in (export, beauty):
        assert job.job_info["Whitelist"] == "ZASBGRWKR004" and job.job_info["Pool"] == "none"
        assert job.job_info["EnvironmentKeyValue0"] == "ENVIRONMENT=dev"
    assert export.job_info["Frames"] == "1001" and beauty.job_info["Frames"] == "1001,1010"
    assert "Whitelist" not in _jobs(tmp_path)[0].job_info


@pytest.mark.parametrize("frame_range,count,expected", [
    ([1001, 1241], 3, "1001,1121,1241"), ([1001, 1002], 3, "1001,1002"), ([1001, 1001], 3, "1001"),
    ([1001, 1010], 1, "1001"),
])
def test_key_frames(frame_range, count, expected):
    assert jobgraph.key_frames(frame_range, count) == expected


def test_install_build_is_read_from_the_folder():
    assert HOUDINI.build == "20.5.522"
    assert jobgraph.HoudiniInstall(Path("C:/x/Houdini 20.5")).build == "20.5"


def test_paths_with_spaces_are_quoted(tmp_path):
    spaced = tmp_path / "my show"
    jobs = jobgraph.build_shot_jobs(
        _manifest(spaced), "EP001_0010", 1, hip_path=spaced / "a.hip",
        manifest_file=spaced / "m.json", houdini=HOUDINI, batch_id="b")
    assert '"' + str(spaced).replace("\\", "/") in jobs[0].plugin_info["Arguments"]


def test_disabled_or_unknown_shots_refuse(tmp_path):
    data = _manifest(tmp_path)
    with pytest.raises(JobGraphError, match="no frame range"):
        jobgraph.build_shot_jobs(data, "EP001_0020", 1, "h.hip", "m.json", HOUDINI, "b")
    with pytest.raises(JobGraphError, match="not in the manifest"):
        jobgraph.build_shot_jobs(data, "EP001_9999", 1, "h.hip", "m.json", HOUDINI, "b")


def test_non_karma_renderer_refuses(tmp_path):
    with pytest.raises(JobGraphError, match="Karma only"):
        _jobs(tmp_path, renderer="prman")


# ---- deadline submission ----------------------------------------------------

class FakeDeadline:
    def __init__(self, refuse=None):
        self.calls, self.refuse, self.n = [], refuse, 0

    def __call__(self, argv):
        job = dict(line.split("=", 1) for line in Path(argv[1]).read_text().splitlines())
        plugin = dict(line.split("=", 1) for line in Path(argv[2]).read_text().splitlines())
        self.calls.append((job, plugin))
        if self.refuse and self.refuse in job["Name"]:
            return 1, "", "Error: pool p_lighting does not exist"
        self.n += 1
        return 0, f"Deadline Command 10.3\nResult=Success\nJobID=job{self.n}\n", ""


def test_submit_wires_dependencies_to_deadline_ids(tmp_path):
    fake = FakeDeadline()
    result = deadline.submit_graph(_jobs(tmp_path), runner=fake, command=Path("dc.exe"))
    assert [(s.key, s.job_id) for s in result] == [
        ("export", "job1"), ("render/beauty", "job2"), ("render/util", "job3")]
    export_info, _ = fake.calls[0]
    assert "JobDependencies" not in export_info
    beauty_info, beauty_plugin = fake.calls[1]
    assert beauty_info["JobDependencies"] == "job1"
    assert beauty_info["IsFrameDependent"] == "false"
    assert beauty_info["OutputFilename0"].endswith("$F4.exr")
    assert " husk " in beauty_plugin["Arguments"]


def test_submit_orders_dependencies_first():
    jobs = [Job("b", {"Name": "b"}, {}, depends_on=("a",)), Job("a", {"Name": "a"}, {})]
    fake = FakeDeadline()
    deadline.submit_graph(jobs, runner=fake, command=Path("dc.exe"))
    assert [c[0]["Name"] for c in fake.calls] == ["a", "b"]


def test_refusal_names_the_jobs_already_on_the_farm(tmp_path):
    fake = FakeDeadline(refuse="util")
    with pytest.raises(deadline.SubmitError) as exc:
        deadline.submit_graph(_jobs(tmp_path), runner=fake, command=Path("dc.exe"))
    message = str(exc.value)
    assert "render/util" in message and "pool p_lighting does not exist" in message
    assert "export=job1, render/beauty=job2" in message


def test_success_exit_without_job_id_is_a_failure():
    with pytest.raises(deadline.SubmitError):
        deadline.submit_graph([Job("a", {"Name": "a"}, {})],
                              runner=lambda argv: (0, "Result=Success", ""), command=Path("dc"))


@pytest.mark.parametrize("jobs,match", [
    ([Job("a", {}, {}, depends_on=("ghost",))], "unknown job 'ghost'"),
    ([Job("a", {}, {}, depends_on=("b",)), Job("b", {}, {}, depends_on=("a",))], "cycle"),
])
def test_bad_graphs_are_rejected_before_submitting(jobs, match):
    with pytest.raises(deadline.SubmitError, match=match):
        deadline.order_jobs(jobs)


def test_deadline_command_env_override(monkeypatch):
    monkeypatch.setenv("DEADLINE_COMMAND", "X:/dl/deadlinecommand.exe")
    assert deadline.deadline_command() == Path("X:/dl/deadlinecommand.exe")
