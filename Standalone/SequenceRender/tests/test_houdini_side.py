import json
import sys
from datetime import datetime
from pathlib import Path

import pytest

from fake_hou import FakeHou, FakeNode, FakeStage
from fakes import make_master
from seqr.core import manifest as mf
from seqr.core.status import master_status
from seqr.houdini import bridge, export, hda_install, rules
from seqr.houdini import manifest_reader as mr

ROWS = [
    {"name": "EP001_0010", "cut_in": 1001, "cut_out": 1010, "resolution": "2048x858"},
    {"name": "EP001_0020", "cut_in": 1001, "cut_out": 1004, "resolution": None},
    {"name": "EP001_0030", "cut_in": None, "cut_out": None, "resolution": None},
]


@pytest.fixture
def manifest_file(tmp_path):
    for shot in ("EP001_0010", "EP001_0020"):
        make_master(tmp_path, "A6", "EP001", shot)
    data = mf.build_manifest("A6", "EP001", ROWS, root=tmp_path, passes=["beauty", "util"],
                             status_fn=master_status, now=datetime(2026, 10, 1))
    target = tmp_path / "projects/A6/Production/Shots/EP001/_seq/lighting/publish/seqr/seqr_manifest.json"
    mf.write_manifest(data, target)
    mr._cache.clear()
    return target


@pytest.fixture
def hou(monkeypatch):
    fake = FakeHou()
    monkeypatch.setitem(sys.modules, "hou", fake)
    monkeypatch.delenv("SEQR_MANIFEST", raising=False)
    monkeypatch.delenv("SEQR_SHOT", raising=False)
    monkeypatch.setattr(bridge, "_env_shot_applied", False)
    return fake


# ---- manifest_reader ----------------------------------------------------------

def test_manifest_path_order(tmp_path):
    hip = tmp_path / "_seq/lighting/work/houdini/EP001_lighting_v001.hip"
    assert mr.manifest_path(str(hip), "", {}) == (tmp_path / "_seq/lighting/publish/seqr/seqr_manifest.json").resolve()
    assert mr.manifest_path(str(hip), "", {"SEQR_MANIFEST": "X:/env.json"}) == Path("X:/env.json")
    assert mr.manifest_path(str(hip), "Y:/node.json", {"SEQR_MANIFEST": "X:/env.json"}) == Path("Y:/node.json")
    assert mr.manifest_path(None, "", {}) is None


def test_reader_agrees_with_core_writer(manifest_file):
    data = mr.load(manifest_file)
    assert data == mf.load_manifest(manifest_file)
    assert mr.shot_names(data) == ["EP001_0010", "EP001_0020", "EP001_0030"]


def test_reader_cache_sees_a_rewrite(manifest_file):
    first = mr.load(manifest_file)
    changed = dict(first, sequence="EP001_renamed_for_test_padding")
    mf.write_manifest(changed, manifest_file)
    assert mr.load(manifest_file)["sequence"] == "EP001_renamed_for_test_padding"


def test_reader_errors(tmp_path):
    with pytest.raises(mr.ManifestUnavailable, match="No SEQR manifest"):
        mr.load(tmp_path / "none.json")
    bad = tmp_path / "bad.json"
    bad.write_text('{"schema": 7}')
    with pytest.raises(mr.ManifestUnavailable, match="not schema 1"):
        mr.load(bad)
    with pytest.raises(mr.ManifestUnavailable, match="not in the SEQR manifest"):
        mr.shot_entry({"shots": {}, "sequence": "EP001"}, "X")


# ---- rules ----------------------------------------------------------------------

@pytest.mark.parametrize("shot,expected", [
    ("SPG_4541", 1), ("SPG_4800", 2), ("SPG_4810", 2), ("SPG_7070", 0), ("", 0), ("spg_4541", 0),
])
def test_first_matching_rule_wins(shot, expected):
    assert rules.active_input(shot, ["SPG_4541", "SPG_48*, SPG_4541", ""]) == expected


def test_overlap_and_unmatched_reports():
    shots = ["A_1", "A_2", "B_1"]
    rule_list = ["A_*", "A_2"]
    assert rules.overlapping(shots, rule_list) == {"A_2": [1, 2]}
    assert rules.unmatched_shots(shots, rule_list) == ["B_1"]


# ---- hda_install --------------------------------------------------------------------

def test_zhda_root_resolution(tmp_path):
    base = tmp_path / "zhda"
    release = base / "releases" / "zhda_1.5.1_abc"
    release.mkdir(parents=True)
    assert hda_install.resolve_zhda_root({}, base) == base
    (base / "current.json").write_text(json.dumps({"path": str(release)}))
    assert hda_install.resolve_zhda_root({}, base) == release
    dev = tmp_path / "dev_hda"
    dev.mkdir()
    assert hda_install.resolve_zhda_root({"ENVIRONMENT": "dev", "DEV_ZHDA_PATH": str(dev)}, base) == dev
    assert hda_install.resolve_zhda_root({"ENVIRONMENT": "rel", "DEV_ZHDA_PATH": str(dev)}, base) == release


def test_lighting_hdas_skip_backups_and_other_departments(tmp_path):
    for rel in ("general/zebuStageMaster/ZebuFX.StageMaster.1.hda",
                "general/zebuStageMaster/backup/ZebuFX.StageMaster.1_bak1.hda",
                "lighting/zebuSeqrShotInput.otl/ZebuFX.SeqrShotInput.1.hda",
                "lighting/lop_x.renderPass.1.0.hda",
                "lighting/notes.txt",
                "groom/ZebuFX.GroomRelease.1.hda"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text("x")
    names = [p.name for p in hda_install.lighting_hda_files(tmp_path, templates=None)]
    assert names == ["ZebuFX.StageMaster.1.hda", "lop_x.renderPass.1.0.hda", "ZebuFX.SeqrShotInput.1.hda"]


def test_install_keeps_going_after_a_bad_library(tmp_path, monkeypatch):
    (tmp_path / "lighting").mkdir()
    for name in ("a.hda", "b.hda"):
        (tmp_path / "lighting" / name).write_text("x")
    monkeypatch.setattr(hda_install, "DEPRECATED_TEMPLATES", tmp_path / "none")

    class Hou:
        installed = []

        class hda:  # noqa: N801
            @staticmethod
            def installFile(path, oplibraries_file=None):  # noqa: N802
                assert oplibraries_file == hda_install.SCANNED_LIBRARIES
                if path.endswith("a.hda"):
                    raise RuntimeError("locked")
                Hou.installed.append(path)
    installed, failures = hda_install.install_lighting_hdas(
        Hou, {"ENVIRONMENT": "dev", "DEV_ZHDA_PATH": str(tmp_path)})
    assert [p.name for p in installed] == ["b.hda"] and failures == ["a.hda: locked"]


# ---- bridge -------------------------------------------------------------------------

def _input_node(manifest_file, **parms):
    return FakeNode("seqrShotInput1", "/stage/seqrShotInput1",
                    parms={"manifest_override": str(manifest_file), "apply_playbar": 1, **parms})


def test_resolved_master_needs_a_shot(hou, manifest_file):
    with pytest.raises(mr.ManifestUnavailable, match="No shot set"):
        bridge.resolved_master(_input_node(manifest_file))


def test_resolved_master_follows_the_context_option(hou, manifest_file):
    node = _input_node(manifest_file)
    hou.context["shot"] = "EP001_0010"
    assert bridge.resolved_master(node).endswith("EP001_0010/publish/master/lighting/EP001_0010_lighting.usda")
    hou.context["shot"] = "EP001_0020"
    assert bridge.resolved_master(node).endswith("EP001_0020_lighting.usda")
    hou.context["shot"] = "EP001_0030"
    with pytest.raises(mr.ManifestUnavailable, match="no lighting master"):
        bridge.resolved_master(node)
    hou.context["shot"] = "NOPE"
    with pytest.raises(mr.ManifestUnavailable, match="not in the SEQR manifest"):
        bridge.resolved_master(node)


def test_hip_relative_manifest_when_no_override(hou, manifest_file):
    hou.hip_path = str(manifest_file.parents[2] / "work" / "houdini" / "EP001_lighting_v001.hip")
    hou.context["shot"] = "EP001_0010"
    assert bridge.resolved_master(_input_node("")).endswith("EP001_0010_lighting.usda")


def test_shot_menu_marks_status_and_disabled(hou, manifest_file):
    menu = bridge.shot_menu(_input_node(manifest_file))
    assert menu[0::2] == ["EP001_0010", "EP001_0020", "EP001_0030"]
    assert menu[1] == "EP001_0010   current" and menu[5].endswith("missing  [off]")
    assert bridge.shot_menu(_input_node("Z:/none.json"))[1].startswith("(no manifest")


def test_picking_and_stepping_shots_sets_context_and_playbar(hou, manifest_file):
    hou.ui = True
    node = _input_node(manifest_file, shot_menu="EP001_0020")
    bridge.on_shot_picked(node)
    assert hou.context["shot"] == "EP001_0020" and hou.playbar_range == (1001, 1004)
    bridge.step_shot(node, 1)
    assert hou.context["shot"] == "EP001_0030"
    bridge.step_shot(node, 1)
    assert hou.context["shot"] == "EP001_0010" and hou.playbar_range == (1001, 1010)


def test_playbar_untouched_in_batch(hou, manifest_file):
    node = _input_node(manifest_file, shot_menu="EP001_0020")
    bridge.on_shot_picked(node)
    assert hou.playbar_range is None


def test_seqr_shot_env_is_adopted_once(hou, manifest_file, monkeypatch):
    monkeypatch.setenv("SEQR_SHOT", "EP001_0020")
    node = _input_node(manifest_file)
    bridge.on_loaded(node)
    assert hou.context["shot"] == "EP001_0020"
    hou.context["shot"] = "EP001_0010"
    bridge.on_loaded(node)
    assert hou.context["shot"] == "EP001_0010"


def test_info_text(hou, manifest_file):
    hou.context["shot"] = "EP001_0030"
    text = bridge.info_text(_input_node(manifest_file))
    assert "DISABLED in SEQR" in text and "Problem: no frame range" in text


def _switch(manifest_file, patterns, connected):
    inputs = [object() if c else None for c in connected]
    parms = {"rules": len(patterns), "manifest_override": str(manifest_file)}
    parms.update({f"pattern{i}": p for i, p in enumerate(patterns, start=1)})
    return FakeNode("seqrShotSwitch1", "/stage/seqrShotSwitch1", type_name="zebu.SeqrShotSwitch::seqrShotSwitch::1",
                    parms=parms, inputs=inputs)


def test_switch_index_and_unconnected_rule(hou, manifest_file):
    node = _switch(manifest_file, ["EP001_0010", "EP001_00[23]0"], [True, True, False])
    hou.context["shot"] = "EP001_0010"
    assert bridge.active_index(node) == 1
    hou.context["shot"] = "EP001_9999"
    assert bridge.active_index(node) == 0
    hou.context["shot"] = "EP001_0020"
    with pytest.raises(ValueError, match="input 2 is not connected"):
        bridge.active_index(node)


def test_switch_info_reports_overlap(hou, manifest_file):
    node = _switch(manifest_file, ["EP001_*", "EP001_0020"], [True, True, True])
    hou.context["shot"] = "EP001_0020"
    info = bridge.switch_info(node)
    assert info.startswith("Shot EP001_0020 -> input 1")
    assert "Overlap: EP001_0020 matches inputs [1, 2]" in info
    assert "3 of 3 shots take a rule" in info


# ---- export -------------------------------------------------------------------------

GOOD_STAGE = {"/Render/beauty": "RenderSettings", "/Render/util": "RenderSettings", "/World": "Xform",
              "/Shot/Cameras/cam": "Camera"}


def _args(manifest_file, tmp_path, shot="EP001_0010", passes="beauty,util"):
    return export.parse_args(["--manifest", str(manifest_file), "--shot", shot,
                              "--hip", str(tmp_path / "EP001_lighting_v001.hip"),
                              "--out", str(tmp_path / "out" / "v001" / f"{shot}_render_v001.usd"),
                              "--passes", passes])


def _export_hou(stage_prims, out_name="SEQR_OUT", switch=None):
    hou = FakeHou()
    nodes = [FakeNode(out_name, f"/stage/{out_name}", stage=FakeStage(stage_prims), parms={"_display": True})]
    if switch:
        nodes.append(switch)
    hou.nodes = nodes
    return hou


def test_export_end_to_end(manifest_file, tmp_path, monkeypatch):
    monkeypatch.setattr(hda_install, "resolve_zhda_root", lambda env: tmp_path / "no_zhda")
    switch = FakeNode("sw", "/stage/sw", type_name="zebu.SeqrShotSwitch::seqrShotSwitch::1", parms={"active_index": 1})
    hou = _export_hou(GOOD_STAGE, switch=switch)
    environ = {}
    report = export.run(hou, _args(manifest_file, tmp_path), environ)

    assert hou.loaded == [str(tmp_path / "EP001_lighting_v001.hip")]
    assert hou.context["shot"] == "EP001_0010" and hou.frames == [1001]
    assert hou.rendered == [("/stage/SEQR_OUT", (1001, 1010))]
    rop = hou.rops[0]
    assert rop.values["trange"] == 1 and rop.values["f"] == (1001, 1010, 1) and rop.destroyed
    out = tmp_path / "out/v001/EP001_0010_render_v001.usd"
    assert out.is_file()
    assert (out.parent / "beauty").is_dir() and (out.parent / "util").is_dir()
    saved = json.loads(Path(f"{out}.seqr.json").read_text())
    assert saved == report and saved["switches"] == [{"node": "/stage/sw", "input": 1}]
    assert environ["SHOT"] == "EP001_0010" and environ["DEPARTMENT"] == "lighting"
    assert environ["JOB_PATH"].endswith("Shots/EP001/EP001_0010/lighting")
    assert environ["SHOW"] == "A6" and environ["SEQUENCE"] == "EP001"
    assert Path(environ["SEQR_PATH"], "seqr", "houdini", "bridge.py").is_file()


def test_export_fails_on_missing_pass_and_lists_what_exists(manifest_file, tmp_path, monkeypatch):
    monkeypatch.setattr(hda_install, "resolve_zhda_root", lambda env: tmp_path / "no_zhda")
    hou = _export_hou({"/Render/rendersettings": "RenderSettings", "/Render/util": "RenderSettings"})
    with pytest.raises(export.ExportError) as exc:
        export.run(hou, _args(manifest_file, tmp_path), {})
    assert "['beauty']" in str(exc.value) and "/Render/rendersettings" in str(exc.value)
    assert hou.rendered == []


def test_export_falls_back_to_display_node(manifest_file, tmp_path, monkeypatch):
    monkeypatch.setattr(hda_install, "resolve_zhda_root", lambda env: tmp_path / "no_zhda")
    hou = _export_hou(GOOD_STAGE, out_name="karma_out")
    export.run(hou, _args(manifest_file, tmp_path), {})
    assert hou.rendered[0][0] == "/stage/karma_out"


def test_export_refuses_two_output_nodes(manifest_file, tmp_path, monkeypatch):
    monkeypatch.setattr(hda_install, "resolve_zhda_root", lambda env: tmp_path / "no_zhda")
    hou = _export_hou(GOOD_STAGE)
    hou.nodes.append(FakeNode("SEQR_OUT", "/stage/sub/SEQR_OUT", stage=FakeStage(GOOD_STAGE)))
    with pytest.raises(export.ExportError, match="More than one SEQR_OUT"):
        export.run(hou, _args(manifest_file, tmp_path), {})


@pytest.mark.parametrize("shot,match", [("EP001_0030", "disabled"), ("NOPE", "not in the SEQR manifest")])
def test_export_refuses_unrenderable_shots(manifest_file, tmp_path, shot, match):
    with pytest.raises(export.ExportError, match=match):
        export.run(_export_hou(GOOD_STAGE), _args(manifest_file, tmp_path, shot=shot), {})


def test_main_reports_failure_as_one_line(manifest_file, tmp_path, monkeypatch, capsys):
    monkeypatch.setitem(sys.modules, "hou", _export_hou(GOOD_STAGE))
    code = export.main(["--manifest", str(manifest_file), "--shot", "EP001_0030", "--hip", "h.hip",
                        "--out", str(tmp_path / "o.usd"), "--passes", "beauty"])
    assert code == 1
    err = capsys.readouterr().err
    assert err.startswith("SEQR export FAILED for EP001_0030:") and err.isascii()


@pytest.mark.parametrize("cameras,shot,expected", [
    (["/Shot/Cameras/bpa_1500_lyt_cam"], "bpa_1500", "/Shot/Cameras/bpa_1500_lyt_cam"),
    (["/Shot/Cameras/SPG_4541_cam"], "SPG_4541", "/Shot/Cameras/SPG_4541_cam"),
    (["/Shot/Cameras/witness_cam", "/Shot/Cameras/bpa_1500_lyt_cam"], "bpa_1500", "/Shot/Cameras/bpa_1500_lyt_cam"),
])
def test_pick_camera(cameras, shot, expected):
    assert bridge.pick_camera(cameras, shot) == expected


@pytest.mark.parametrize("cameras,match", [
    ([], "No camera under /Shot/Cameras"),
    (["/Shot/Cameras/a", "/Shot/Cameras/b"], "none uniquely names"),
    (["/Shot/Cameras/bpa_1500_a", "/Shot/Cameras/bpa_1500_b"], "none uniquely names"),
])
def test_pick_camera_refuses_to_guess(cameras, match):
    with pytest.raises(mr.ManifestUnavailable, match=match):
        bridge.pick_camera(cameras, "bpa_1500")


@pytest.mark.parametrize("camera,expected", [(None, "(no camera)"), ("/Shot/Cameras/gone", "/Shot/Cameras/gone"),
                                             ("/World", "/World")])
def test_export_fails_when_render_camera_is_unusable(manifest_file, tmp_path, monkeypatch, camera, expected):
    monkeypatch.setattr(hda_install, "resolve_zhda_root", lambda env: tmp_path / "no_zhda")
    hou = _export_hou({})
    hou.nodes[0]._stage = FakeStage(GOOD_STAGE, camera=camera)
    with pytest.raises(export.ExportError, match="Render camera missing") as exc:
        export.run(hou, _args(manifest_file, tmp_path), {})
    assert expected in str(exc.value) and hou.rendered == []
