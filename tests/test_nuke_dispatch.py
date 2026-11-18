import sys
from pathlib import Path
from unittest import mock

_NUKE = Path(__file__).resolve().parents[1] / "Nuke"
if str(_NUKE) not in sys.path:
    sys.path.insert(0, str(_NUKE))

import _dispatch  # noqa: E402


def test_tool_dirs_lists_subdirs_skipping_private(tmp_path):
    (tmp_path / "CompTools").mkdir()
    (tmp_path / "CommonTools").mkdir()
    (tmp_path / "_dispatch_stuff").mkdir()  # private, skipped
    (tmp_path / ".hidden").mkdir()          # hidden, skipped
    (tmp_path / "menu.py").write_text("x")  # a file, not a dir
    dirs = _dispatch.tool_dirs(str(tmp_path))
    assert [Path(d).name for d in dirs] == ["CommonTools", "CompTools"]  # sorted, dirs only


def test_tool_dirs_empty_for_missing_root(tmp_path):
    assert _dispatch.tool_dirs(str(tmp_path / "nope")) == []


def test_register_adds_each_tool_to_plugin_path(tmp_path):
    (tmp_path / "CompTools").mkdir()
    (tmp_path / "CommonTools").mkdir()
    nuke = mock.MagicMock(name="nuke")
    added = _dispatch.register(nuke, str(tmp_path))
    assert [Path(a).name for a in added] == ["CommonTools", "CompTools"]
    assert nuke.pluginAddPath.call_count == 2


def test_register_survives_a_bad_tool(tmp_path):
    (tmp_path / "GoodTools").mkdir()
    (tmp_path / "BadTools").mkdir()
    nuke = mock.MagicMock(name="nuke")
    nuke.pluginAddPath.side_effect = [RuntimeError("boom"), None]  # first tool blows up
    added = _dispatch.register(nuke, str(tmp_path))
    # the second tool still registered despite the first failing
    assert any(Path(a).name == "GoodTools" for a in added)
