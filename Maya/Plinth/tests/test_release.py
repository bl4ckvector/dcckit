import json

import pytest

from daily_pipeline.core import release

ASSET_ROOT = "Q:/METAL/projects/A6/Production/Assets/charZebuHuman"


def test_daily_root_sits_in_the_asset_folder():
    assert release.daily_root(ASSET_ROOT) == f"{ASSET_ROOT}/daily"
    assert release.daily_root(ASSET_ROOT.replace("/", "\\") + "\\") == f"{ASSET_ROOT}/daily"


def test_next_version_follows_the_highest_vnnn_folder():
    assert release.next_version([]) == 1
    assert release.next_version(["v001", "v003", "notes", "v2", "v010_old"]) == 4


def test_camera_target():
    folder, name = release.camera_target(f"{ASSET_ROOT}/daily", "charZebuHuman", 3)
    assert folder == f"{ASSET_ROOT}/daily/camera/v003"
    assert name == "charZebuHuman_dailyCam_v003.usd"


def test_template_target_is_the_maya_template_folder():
    folder, name = release.template_target(f"{ASSET_ROOT}/daily", "charZebuHuman", 12)
    assert folder == f"{ASSET_ROOT}/daily/template/maya/v012"
    assert name == "charZebuHuman_dailyTemplate_v012.ma"


def test_sidecar_path_is_beside_the_file():
    assert release.sidecar_path("C:/x/v001/a_dailyCam_v001.usd") == "C:/x/v001/a_dailyCam_v001.json"


def test_write_sidecar(tmp_path):
    path = release.write_sidecar(str(tmp_path / "a.json"), {"asset": "charZebuHuman", "frames": [1001, 1120]})
    assert json.loads(open(path, encoding="utf-8").read())["frames"] == [1001, 1120]


# ---- the baked USD camera --------------------------------------------------------

pxr = pytest.importorskip("pxr")


def _samples():
    # camera at z = 500 looking down -Z on frame 1; 90 degrees round on frame 2
    still = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 100, 500, 1]
    turned = [0, 0, -1, 0, 0, 1, 0, 0, 1, 0, 0, 0, 500, 100, 0, 1]
    return [
        release.CameraSample(1, still, 50.0, 8.0, 480.0, 1.417, 0.945, 0.1, 10000.0),
        release.CameraSample(2, turned, 50.0, 2.8, 470.0, 1.417, 0.945, 0.1, 10000.0),
    ]


def test_usd_camera_is_baked_in_world_space_with_animated_lens(tmp_path):
    from pxr import Gf, Usd, UsdGeom

    path = str(tmp_path / "cam.usd")
    release.write_usd_camera(path, _samples(), fps=24.0, name="dailyCam", aspect=16.0 / 9.0)
    stage = Usd.Stage.Open(path)
    assert UsdGeom.GetStageMetersPerUnit(stage) == pytest.approx(0.01)
    assert UsdGeom.GetStageUpAxis(stage) == UsdGeom.Tokens.y
    assert (stage.GetStartTimeCode(), stage.GetEndTimeCode()) == (1, 2)
    assert stage.GetTimeCodesPerSecond() == 24.0
    prim = stage.GetDefaultPrim()
    assert prim.GetPath() == "/dailyCam"
    camera = UsdGeom.Camera(prim)

    world = UsdGeom.Xformable(prim).ComputeLocalToWorldTransform(Usd.TimeCode(2))
    assert world.ExtractTranslation() == Gf.Vec3d(500, 100, 0)
    assert camera.GetFStopAttr().Get(1) == pytest.approx(8.0)
    assert camera.GetFStopAttr().Get(2) == pytest.approx(2.8)
    assert camera.GetFocusDistanceAttr().Get(2) == pytest.approx(470.0)
    assert camera.GetFocalLengthAttr().Get(1) == pytest.approx(50.0)
    # apertures in mm (tenths of a cm scene unit), shaped to the 16:9 daily
    assert camera.GetHorizontalApertureAttr().Get() == pytest.approx(1.417 * 25.4)
    assert camera.GetVerticalApertureAttr().Get() == pytest.approx(1.417 * 25.4 * 9 / 16)
    assert tuple(camera.GetClippingRangeAttr().Get()) == pytest.approx((0.1, 10000.0))


def test_usd_camera_needs_samples(tmp_path):
    with pytest.raises(ValueError):
        release.write_usd_camera(str(tmp_path / "c.usd"), [], fps=24.0, name="c", aspect=1.0)


def test_versions_are_listed_newest_first():
    assert release.versions(["v001", "notes", "v010", "v002", "v3"]) == ["v010", "v002", "v001"]


def test_read_sidecar_tolerates_a_missing_or_broken_file(tmp_path):
    assert release.read_sidecar(str(tmp_path / "missing.json")) == {}
    broken = tmp_path / "b.json"
    broken.write_text("{nope", encoding="utf-8")
    assert release.read_sidecar(str(broken)) == {}
    good = release.write_sidecar(str(tmp_path / "g.json"), {"frames": [1, 9]})
    assert release.read_sidecar(good) == {"frames": [1, 9]}


MA_HEADER = """//Maya ASCII 2024 scene
//Name: charHero_dailyTemplate_v001.ma
requires maya "2024";
requires -nodeType "zSolver" -nodeType "zTissue"
\t\t "ziva-v02-maya2015" "1.0";
requires "maxwell" "5.0";
requires -nodeType "aiOptions" "mtoa" "5.3.4";
currentUnit -l centimeter -a degree -t film;
createNode transform -n "Plinth_TT_GRP";
\taddAttr -ci true -sn "requires" -ln "requires" -at "bool";
"""


def test_template_keeps_only_mayas_own_requires():
    out = release.strip_plugin_requires(MA_HEADER)
    assert 'requires maya "2024";' in out
    for plugin in ("ziva", "maxwell", "mtoa", "zSolver"):
        assert plugin not in out
    # everything that is not a requires statement is untouched
    assert "currentUnit -l centimeter" in out
    assert 'createNode transform -n "Plinth_TT_GRP";' in out
    assert '-ln "requires"' in out


def test_display_date_is_day_month_year():
    assert release.display_date("2026-10-03T14:05:09") == "03-10-2026"
    assert release.display_date("2026-10-03") == "03-10-2026"
    assert release.display_date("") == ""
    assert release.display_date("yesterday") == "yesterday"  # not ISO: shown as written
