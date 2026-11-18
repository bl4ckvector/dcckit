from common_utils import manifest


def test_manifest_loads_and_has_tools():
    data = manifest.load_manifest()
    assert data.get("repo") == "DCCKIT"
    assert "RigX" in data.get("tools", {})


def test_tools_for_dcc_filters_by_dcc():
    maya = manifest.tools_for_dcc("Maya")
    assert "RigX" in maya and "QubeX" in maya
    assert "HoudiniCommonTools" not in maya and "NukeCompTools" not in maya
    # case-insensitive match
    assert "RigX" in manifest.tools_for_dcc("maya")


def test_nuke_tools_present():
    nuke = manifest.tools_for_dcc("Nuke")
    assert set(nuke) == {"NukeCommonTools", "NukeCompTools"}


def test_maya_load_block_present_for_shelf_tool():
    rigx = manifest.tools_for_dcc("Maya")["RigX"]
    assert rigx["maya_load"]["shelf"].endswith("shelf_RigX.mel")
    # a menu-launched tool has a null shelf
    assert manifest.tools_for_dcc("Maya")["EnvX"]["maya_load"]["shelf"] is None
