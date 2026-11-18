import sys
from pathlib import Path

_BIN = Path(__file__).resolve().parents[1] / "bin"
if str(_BIN) not in sys.path:
    sys.path.insert(0, str(_BIN))

import gen_rez_packages as g  # noqa: E402

MANIFEST = {
    "tools": {
        "RigX": {"dcc": "Maya", "version": "2.2.0", "src_path": "Maya/RigX/src"},
        "HoudiniCommonTools": {"dcc": "Houdini", "version": "1.6.0", "src_path": "Houdini/CommonTools/src"},
        "NukeCompTools": {"dcc": "Nuke", "version": "1.0.0", "src_path": "Nuke/CompTools"},
        "TextureConverter": {"dcc": "Standalone", "version": "1.1.0", "src_path": "Standalone/TextureConverter"},
    },
    "shared": {"common_utils": {"dcc": "Maya", "version": "1.0.0", "src_path": "Maya/common_utils"}},
}


def _pkgs(manifest=MANIFEST):
    return {p[0]: p for p in g.iter_packages(manifest)}


def test_pkg_name_prefixes_and_lowercases():
    assert g.pkg_name("RigX") == "dcckit_rigx"
    assert g.pkg_name("HoudiniCommonTools") == "dcckit_houdinicommontools"


def test_payload_subpath_strips_trailing_src():
    assert g.payload_subpath({"src_path": "Maya/RigX/src"}) == "Maya/RigX"
    assert g.payload_subpath({"src_path": "Nuke/CompTools"}) == "Nuke/CompTools"


def test_one_package_per_tool_plus_core():
    pkgs = _pkgs()
    assert set(pkgs) == {"dcckit_rigx", "dcckit_houdinicommontools",
                         "dcckit_nukecomptools", "dcckit_textureconverter",
                         "dcckit_common_utils"}


def test_maya_tool_requires_core_and_maya_and_wires_tool_path():
    _n, version, requires, commands, payload = _pkgs()["dcckit_rigx"]
    assert version == "2.2.0"
    assert requires == ["dcckit_common_utils", "maya"]
    assert 'env.RIGX_PATH = "{root}/RigX"' in commands
    assert 'env.PYTHONPATH.append("{root}/RigX/src")' in commands
    assert payload == ["Maya/RigX"]


def test_dcc_commands_use_the_right_search_path():
    pkgs = _pkgs()
    assert pkgs["dcckit_houdinicommontools"][3] == ['env.HOUDINI_PATH.append("{root}/CommonTools")']
    assert pkgs["dcckit_houdinicommontools"][2] == ["houdini"]
    assert pkgs["dcckit_nukecomptools"][3] == ['env.NUKE_PATH.append("{root}/CompTools")']
    assert pkgs["dcckit_nukecomptools"][2] == ["nuke"]
    assert pkgs["dcckit_textureconverter"][3] == ['env.PYTHONPATH.append("{root}/TextureConverter")']
    assert pkgs["dcckit_textureconverter"][2] == ["python"]


def test_core_package_stages_loader_and_manifest():
    _n, version, requires, commands, payload = _pkgs()["dcckit_common_utils"]
    assert requires == []  # a leaf library
    assert commands == ['env.PYTHONPATH.append("{root}")']
    # the payload makes `import PipelineTools` and `from common_utils import ...` both work
    assert payload == ["Maya/common_utils", "Maya/PipelineTools.py", "version_manifest.json"]


def test_render_package_is_valid_python_with_the_key_fields():
    text = g.render_package("dcckit_rigx", "2.2.0", ["dcckit_common_utils", "maya"],
                            ['env.RIGX_PATH = "{root}/RigX"'])
    ns = {}
    exec(compile(text, "package.py", "exec"), ns)  # must be importable rez package.py
    assert ns["name"] == "dcckit_rigx"
    assert ns["version"] == "2.2.0"
    assert ns["requires"] == ["dcckit_common_utils", "maya"]
    assert ns["build_command"] == "python {root}/../_rezbuild.py"
    assert callable(ns["commands"])


def test_generate_writes_the_tree(tmp_path):
    names = g.generate(MANIFEST, tmp_path)
    assert (tmp_path / "_rezbuild.py").is_file()
    for name in names:
        assert (tmp_path / name / "package.py").is_file()
        assert (tmp_path / name / "_payload.txt").is_file()
    assert "dcckit_rigx" in names and "dcckit_common_utils" in names


def test_real_manifest_generates_every_tool():
    import json
    manifest = json.loads((g.REPO / "version_manifest.json").read_text(encoding="utf-8"))
    names = {p[0] for p in g.iter_packages(manifest)}
    # 10 Maya + 5 Houdini + 2 Nuke + 8 Standalone + 1 core
    assert len(names) == 26
    assert "dcckit_rigx" in names and "dcckit_textureconverter" in names
