"""Make the Maya loader importable under CI and offer a fake ``maya``.

``Maya/`` goes on sys.path so ``import PipelineTools`` / ``from common_utils import
...`` resolve with no Maya install. The ``maya`` package is Qt/DCC-coupled, so tests
that reach a shelf-touching path inject the ``fake_maya`` fixture.
"""
import sys
import types
from pathlib import Path
from unittest import mock

import pytest

_MAYA = Path(__file__).resolve().parents[1] / "Maya"
if str(_MAYA) not in sys.path:
    sys.path.insert(0, str(_MAYA))


@pytest.fixture
def fake_maya(monkeypatch):
    """A fake ``maya`` (+ ``maya.mel``/``maya.utils``/``maya.cmds``). ``mel.eval``
    records calls; ``executeDeferred`` runs its callback inline; ``cmds.about``
    answers batch=True so shelf removal is a clean no-op."""
    maya = types.ModuleType("maya")
    mel = types.ModuleType("maya.mel")
    mel.eval = mock.MagicMock(name="mel.eval")
    utils = types.ModuleType("maya.utils")
    utils.executeDeferred = lambda fn: fn()
    cmds = mock.MagicMock(name="maya.cmds")
    cmds.about.return_value = True  # batch -> remove_shelf returns early
    maya.mel, maya.utils, maya.cmds = mel, utils, cmds
    for name, mod in (("maya", maya), ("maya.mel", mel),
                      ("maya.utils", utils), ("maya.cmds", cmds)):
        monkeypatch.setitem(sys.modules, name, mod)
    return maya
