import json
from pathlib import Path

import pytest

from fakes import HOUDINI_20_5, touch
from seqr import launch
from seqr.core import jobgraph

# The job variables METAL's _build_houdini_env / _parse_job_vars hand Houdini.
# If METAL adds one its Houdini tools need, add it to launch.houdini_env too.
METAL_JOB_VARS = {"JOB_PATH", "JOB", "PRODUCTION_PATH", "ROOT_PATH", "SHOW", "SEQUENCE",
                  "SHOT", "DEPARTMENT", "OCIO"}


def _env(tmp_path, tools="Q:/METAL/integrations/houdini", api="Q:/METAL/api"):
    base = {"PATH": "C:/x", "PYTHONPATH": "C:/stale", "PXR_PLUGINPATH_NAME": "C:/p", "USERNAME": "artist"}
    return launch.houdini_env("A6", "EP001", "EP001_0010", tmp_path / "m.json", tmp_path,
                              base, tools, api)


def test_env_carries_metal_job_vars_and_seqr_vars(tmp_path):
    env = _env(tmp_path)
    assert METAL_JOB_VARS <= set(env)
    assert env["JOB_PATH"].endswith("/Production/Shots/EP001/EP001_0010/lighting")
    assert env["SHOT"] == env["SEQR_SHOT"] == "EP001_0010"
    assert env["DEPARTMENT"] == "lighting"
    assert env["SEQR_MANIFEST"].endswith("/m.json") and "\\" not in env["SEQR_MANIFEST"]
    assert env["PRODUCTION_PATH"] == str(tmp_path / "projects" / "A6" / "Production")


def test_env_drops_inherited_search_paths(tmp_path):
    env = _env(tmp_path)
    assert "PATH" not in env and "PXR_PLUGINPATH_NAME" not in env
    assert env["PYTHONPATH"].split(";" if ";" in env["PYTHONPATH"] else ":")[0] == \
        "Q:/METAL/integrations/houdini/python3.10libs"
    assert "C:/stale" not in env["PYTHONPATH"]
    assert env["USERNAME"] == "artist"


def test_env_without_metal_package(tmp_path):
    env = _env(tmp_path, tools=None)
    assert "METALTOOLS" not in env and env["PYTHONPATH"] == "Q:/METAL/api"


def test_metal_tools_read_from_package(tmp_path):
    package = launch.metal_package_path(tmp_path)
    assert package == tmp_path / "Documents" / "houdini20.5" / "packages" / "Metal.json"
    assert launch.metal_tools_path(package) is None
    package.parent.mkdir(parents=True)
    package.write_text(json.dumps({"path": "Q:/METAL/integrations/houdini"}))
    assert launch.metal_tools_path(package) == "Q:/METAL/integrations/houdini"
    package.write_text("{broken")
    assert launch.metal_tools_path(package) is None


def test_launch_prefers_houdinifx(tmp_path):
    install = jobgraph.HoudiniInstall(tmp_path / "Houdini 20.5.522")
    with pytest.raises(FileNotFoundError):
        launch.houdini_executable(install)
    touch(install.root / "bin" / "houdini.exe")
    assert launch.houdini_executable(install).name == "houdini.exe"
    touch(install.root / "bin" / "houdinifx.exe")
    calls = []
    launch.launch_houdini(Path("X:/a.hip"), {"K": "V"}, install,
                          popen=lambda argv, env, cwd: calls.append((argv, env, cwd)))
    (argv, env, cwd), = calls
    assert argv[0].endswith("houdinifx.exe") and argv[1].endswith("a.hip")
    assert env == {"K": "V"}
