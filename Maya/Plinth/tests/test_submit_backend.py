"""Plinth submission picks the daily backend of the pipeline that launched Maya."""
import sys
import types

import pytest

from daily_pipeline.tools import submit


def _module(name, **attrs):
    mod = types.ModuleType(name)
    mod.__dict__.update(attrs)
    return mod


@pytest.fixture
def no_pipelines(monkeypatch):
    for name in ("tars", "tars.dcc", "tars.dcc.maya", "tars.dccui", "tars.dccui.maya",
                 "MayaMetalTools", "MayaMetalTools.utils"):
        monkeypatch.setitem(sys.modules, name, None)


def _install_tars(monkeypatch, calls):
    daily = _module(
        "tars.dcc.maya.daily",
        build_command=lambda **kw: calls.append(("build", kw)) or ["exe"],
        describe_result=lambda rc, out: ("ok", "done %d" % rc),
        job_in=lambda: "JOB", context_label=lambda job: "label:%s" % job,
        playblast_dir=lambda job, user, task: "/dailies/%s/%s/%s" % (job, user, task),
        submission_warnings=lambda job, scene: ["w"],
        get_user_name_from_machine=lambda: "artist")

    class Dialog(object):
        def __init__(self, cmd, parent=None):
            calls.append(("dialog", cmd))
            self.finished_daily = types.SimpleNamespace(connect=self._connect)

        def _connect(self, fn):
            self._fn = fn

        def start(self):
            self._fn(0, "")

        def deleteLater(self):  # noqa: N802
            calls.append(("deleted",))

    progress = _module("tars.dccui.maya.daily_progress", DailyProgressDialog=Dialog)
    dcc_maya = _module("tars.dcc.maya", daily=daily)
    dccui_maya = _module("tars.dccui.maya", daily_progress=progress)
    for name, mod in (("tars", _module("tars")), ("tars.dcc", _module("tars.dcc", maya=dcc_maya)),
                      ("tars.dcc.maya", dcc_maya), ("tars.dcc.maya.daily", daily),
                      ("tars.dccui", _module("tars.dccui", maya=dccui_maya)),
                      ("tars.dccui.maya", dccui_maya),
                      ("tars.dccui.maya.daily_progress", progress)):
        monkeypatch.setitem(sys.modules, name, mod)


def test_no_pipeline_means_playblast_only(no_pipelines):
    assert submit.backend() is None
    assert not submit.available()
    assert submit.job() is None
    assert submit.context_label(None) == "No pipeline context -- playblast only"
    assert submit.playblast_folder(None, "assetDaily", "C:/s/x.ma") == "C:/s/dailies"


def test_tars_backend_is_used_when_tars_launched_maya(no_pipelines, monkeypatch):
    calls = []
    _install_tars(monkeypatch, calls)
    assert submit.backend().name == "TARS"
    assert submit.job() == "JOB"
    assert submit.context_label("JOB") == "label:JOB"
    assert submit.playblast_folder("JOB", "assetDaily", "") == "/dailies/JOB/artist/assetDaily"
    assert submit.submission_warnings("JOB", "x.ma") == ["w"]
    verdict = []
    submit.start("JOB", "m.mov", "1-10", "assetDaily", "", "internal",
                 on_finished=lambda level, msg: verdict.append((level, msg)))
    build = calls[0][1]
    assert build["job"] == "JOB" and build["description"] == "-" and build["cam_info"] == ""
    assert calls[1] == ("dialog", ["exe"]) and verdict == [("ok", "done 0")]


def test_tars_settings_override_config_and_rv(monkeypatch, tmp_path):
    cfg = tmp_path / "daily_data.json"
    cfg.write_text('{"tasks": ["animDaily", "assetQc"], "for": ["client"]}')
    monkeypatch.setenv("TARS_DAILY_CONFIG", str(cfg))
    assert submit.daily_tasks() == ["assetQc", "animDaily"]
    assert submit.daily_for() == ["client"]
    monkeypatch.setenv("TARS_RV_BIN", str(tmp_path / "rv.exe"))
    assert submit.open_in_rv("m.mov") == "RV not found at %s" % (tmp_path / "rv.exe")


def test_config_path_follows_the_pipeline(no_pipelines, monkeypatch):
    monkeypatch.delenv("TARS_DAILY_CONFIG", raising=False)
    assert submit._config_path() == submit.DAILY_CONFIG            # no TARS: METAL's
    pb = _module("tars.dcc.maya.playblast", DAILY_CONFIG="Q:/TARS/data/daily_data.json")
    dcc_maya = _module("tars.dcc.maya", playblast=pb)
    for name, mod in (("tars", _module("tars")), ("tars.dcc", _module("tars.dcc", maya=dcc_maya)),
                      ("tars.dcc.maya", dcc_maya), ("tars.dcc.maya.playblast", pb)):
        monkeypatch.setitem(sys.modules, name, mod)
    assert submit._config_path() == "Q:/TARS/data/daily_data.json"  # TARS: its data folder
    monkeypatch.setenv("TARS_DAILY_CONFIG", "C:/local/daily_data.json")
    assert submit._config_path() == "C:/local/daily_data.json"     # explicit copy wins
