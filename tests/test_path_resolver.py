from pathlib import Path

from common_utils import path_resolver as pr


def test_dcckit_root_from_env(monkeypatch):
    monkeypatch.setenv("DCCKIT_ROOT", r"C:\tars\dcckit" + "\\")
    assert pr.dcckit_root() == "C:/tars/dcckit"  # normalised, trailing slash stripped


def test_dcckit_root_inferred_from_file_when_unset(monkeypatch):
    monkeypatch.delenv("DCCKIT_ROOT", raising=False)
    # .../Maya/common_utils/path_resolver.py -> the repo root (holds version_manifest.json).
    assert (Path(pr.dcckit_root()) / "version_manifest.json").is_file()


def test_dcc_root_composes_subdir(monkeypatch):
    monkeypatch.setenv("DCCKIT_ROOT", "C:/tars/dcckit")
    assert pr.dcc_root("maya") == "C:/tars/dcckit/Maya"
    assert pr.dcc_root("nuke") == "C:/tars/dcckit/Nuke"


def test_tool_path_found_and_missing(monkeypatch, tmp_path):
    (tmp_path / "Maya" / "RigX").mkdir(parents=True)
    monkeypatch.setenv("DCCKIT_ROOT", str(tmp_path))
    monkeypatch.delenv("RIGX_PATH", raising=False)
    assert pr.tool_path("RigX", "maya") == (tmp_path / "Maya" / "RigX").as_posix()
    assert pr.tool_path("Nope", "maya") is None


def test_tool_path_env_override_wins(monkeypatch, tmp_path):
    dev = tmp_path / "dev" / "RigX"
    dev.mkdir(parents=True)
    monkeypatch.setenv("DCCKIT_ROOT", "C:/tars/dcckit")  # would not exist on disk
    monkeypatch.setenv("RIGX_PATH", str(dev))
    assert pr.tool_path("RigX", "maya") == dev.as_posix()


def test_tool_path_override_accepts_a_rez_root_with_src(monkeypatch, tmp_path):
    # rez sets {TOOL}_PATH to the package {root}, a dir named for the package (not the
    # tool) that directly contains src/. The resolver must use it as-is.
    root = tmp_path / "dcckit_rigx" / "RigX"
    (root / "src").mkdir(parents=True)
    monkeypatch.setenv("DCCKIT_ROOT", "C:/tars/dcckit")
    monkeypatch.setenv("RIGX_PATH", str(root))
    assert pr.tool_path("RigX", "maya") == root.as_posix()


def test_tool_path_override_parent_holding_dcc_tool(monkeypatch, tmp_path):
    # An override pointing at a parent that holds Maya/<tool> still resolves nested.
    (tmp_path / "Maya" / "RigX").mkdir(parents=True)
    monkeypatch.setenv("RIGX_PATH", str(tmp_path))
    assert pr.tool_path("RigX", "maya") == (tmp_path / "Maya" / "RigX").as_posix()
