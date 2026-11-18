"""Integration tests for the Maya loader (PipelineTools.Initialize).

Exercised with a fake ``maya`` and a temporary on-disk tool tree, so the whole
department-gated load path runs with no Maya session.
"""
import sys

import PipelineTools
from common_utils import path_resolver


def _make_tool(root, name, with_shelf=True):
    """A minimal deployed tool under {root}/Maya/{name}: src/ (+ a shelf .mel)."""
    base = root / "Maya" / name
    (base / "src").mkdir(parents=True)
    (base / "config" / "icons").mkdir(parents=True)
    if with_shelf:
        shelves = base / "config" / "shelves"
        shelves.mkdir(parents=True)
        (shelves / ("shelf_%s.mel" % name)).write_text("// shelf")
    return base


def _only(monkeypatch, tools):
    """Pin the manifest's Maya tools to ``tools`` for one test."""
    monkeypatch.setattr(PipelineTools.manifest, "tools_for_dcc", lambda dcc: tools)


def test_initialize_sources_shelf_for_allowed_department(monkeypatch, tmp_path, fake_maya):
    _make_tool(tmp_path, "RigX")
    monkeypatch.setenv("DCCKIT_ROOT", str(tmp_path))
    monkeypatch.delenv("RIGX_PATH", raising=False)
    _only(monkeypatch, {"RigX": {"maya_load": {"shelf": "config/shelves/shelf_RigX.mel"}}})

    failed = PipelineTools.Initialize("rig")

    assert failed == []
    sourced = "".join(str(c) for c in fake_maya.mel.eval.call_args_list)
    assert "shelf_RigX.mel" in sourced and "source" in sourced
    assert path_resolver.tool_path("RigX", "maya") + "/src" in [p.replace("\\", "/") for p in sys.path]


def test_initialize_skips_shelf_when_department_not_allowed(monkeypatch, tmp_path, fake_maya):
    _make_tool(tmp_path, "RigX")
    monkeypatch.setenv("DCCKIT_ROOT", str(tmp_path))
    monkeypatch.delenv("RIGX_PATH", raising=False)
    _only(monkeypatch, {"RigX": {"maya_load": {"shelf": "config/shelves/shelf_RigX.mel"}}})

    # animation gets AnimX, not RigX: the shelf must not be sourced...
    PipelineTools.Initialize("animation")
    fake_maya.mel.eval.assert_not_called()
    # ...but the code is still made importable (gating is shelf-only).
    assert any("RigX" in p and p.rstrip("/\\").endswith("src") for p in sys.path)


def test_initialize_loads_menu_tool_without_a_shelf(monkeypatch, tmp_path, fake_maya):
    _make_tool(tmp_path, "EnvX", with_shelf=False)
    monkeypatch.setenv("DCCKIT_ROOT", str(tmp_path))
    monkeypatch.delenv("ENVX_PATH", raising=False)
    _only(monkeypatch, {"EnvX": {"maya_load": {"shelf": None}}})

    assert PipelineTools.Initialize("env") == []
    fake_maya.mel.eval.assert_not_called()  # no shelf to source


def test_initialize_skips_a_tool_not_on_disk(monkeypatch, tmp_path, fake_maya):
    monkeypatch.setenv("DCCKIT_ROOT", str(tmp_path))  # empty root, nothing deployed
    monkeypatch.delenv("GHOSTX_PATH", raising=False)
    _only(monkeypatch, {"GhostX": {"maya_load": {"shelf": "config/shelves/shelf_GhostX.mel"}}})

    assert PipelineTools.Initialize("rig") == []  # missing tool is skipped, not a failure


def test_initialize_reports_a_failing_tool(monkeypatch, tmp_path, fake_maya):
    _only(monkeypatch, {"BoomX": {"maya_load": {}}})
    monkeypatch.setattr(PipelineTools, "_load_tool",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))

    assert PipelineTools.Initialize("rig") == ["BoomX"]  # isolated + reported, never raised
