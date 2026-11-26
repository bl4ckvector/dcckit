"""The AnimX tool windows import under a PySide6-only host (Maya 2025+).

Every AnimX UI imports Qt through ``anim_pipeline.qt_compat``. This test blocks
PySide2 / shiboken2, stubs ``maya``, and imports each window module, so a new hard
``from PySide2 import ...`` fails here and not in an artist's Maya 2025.
"""
import ast
import importlib
import sys
import types
from pathlib import Path
from unittest import mock

import pytest

pytest.importorskip("PySide6")

_SRC = Path(__file__).resolve().parent.parent / "src" / "anim_pipeline"

UI_MODULES = (
    "anim_pipeline.tools.SyncEngine.ui.sync_engine_ui",
    "anim_pipeline.tools.ui.animx_curve_hub",
    "anim_pipeline.tools.ui.animx_rig_model_validation_ui",
    "anim_pipeline.tools.ui.animx_transfer_anim_to_rig_ui",
    "anim_pipeline.tools.ui.animx_transfer_attributes_ui",
    "anim_pipeline.utils.animx_cache_gather",
)


def _fake_maya():
    maya = types.ModuleType("maya")
    mods = {"maya": maya}
    for name in ("cmds", "mel", "utils", "OpenMaya", "OpenMayaUI", "OpenMayaAnim", "api"):
        sub = mock.MagicMock(name="maya." + name)
        setattr(maya, name, sub)
        mods["maya." + name] = sub
    for name in ("mayaUsd", "mayaUsd.lib", "mayaUsd.ufe", "ufe", "pxr", "pxr.Usd",
                 "pxr.Sdf", "pxr.UsdGeom", "pxr.Gf", "pxr.UsdSkel"):
        mods.setdefault(name, mock.MagicMock(name=name))
    return mods


@pytest.fixture
def pyside6_only_host(monkeypatch):
    for name, mod in _fake_maya().items():
        if name.startswith("pxr") and name in sys.modules:
            continue  # real usd-core stays
        monkeypatch.setitem(sys.modules, name, mod)
    monkeypatch.setitem(sys.modules, "PySide2", None)  # import raises ImportError
    monkeypatch.setitem(sys.modules, "shiboken2", None)
    for name in list(sys.modules):
        if name.startswith("anim_pipeline"):
            monkeypatch.delitem(sys.modules, name)


@pytest.mark.parametrize("module", UI_MODULES)
def test_ui_imports_with_pyside6_only(pyside6_only_host, module):
    importlib.import_module(module)
    from anim_pipeline import qt_compat

    assert qt_compat.IS_PYSIDE6


def test_no_hard_pyside2_import_outside_the_shim():
    """Only qt_compat (and a guarded fallback) may name PySide2 / shiboken2."""
    offenders = []
    for path in _SRC.rglob("*.py"):
        if path.name == "qt_compat.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Try):
                continue
            mods = []
            if isinstance(node, ast.ImportFrom) and node.module:
                mods = [node.module]
            elif isinstance(node, ast.Import):
                mods = [a.name for a in node.names]
            if any(m.split(".")[0] in ("PySide2", "shiboken2") for m in mods):
                if not _inside_except(tree, node):
                    offenders.append("%s:%d" % (path.relative_to(_SRC), node.lineno))
    assert offenders == []


def _inside_except(tree, target):
    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler):
            if any(child is target for child in ast.walk(node)):
                return True
    return False
