"""Real-Maya checks for the Maya side of Plinth. Not collected by pytest.

    "C:/Program Files/Autodesk/Maya2024/bin/mayapy.exe" tests/mayapy_itest.py

Covers the live focus-guide network, the turntable builder and focus keying.
The playblast itself needs a viewport, so it is checked in a GUI session.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import maya.standalone  # noqa: E402

maya.standalone.initialize()
import maya.cmds as cmds  # noqa: E402

from daily_pipeline.core import lens  # noqa: E402
from daily_pipeline.tools import camera as cam  # noqa: E402
from daily_pipeline.tools import focus_guide, focus_keys, turntable  # noqa: E402

FAILURES = []


def check(name, condition, detail=""):
    print(("PASS " if condition else "FAIL ") + name + (f"  ({detail})" if detail else ""))
    if not condition:
        FAILURES.append(name)


def close(a, b, tol=1e-3):
    return all(abs(x - y) < tol for x, y in zip(a, b))


def world(node):
    return cmds.xform(node, q=True, ws=True, t=True)


def all_in_frame(shape, points, frame, aspect=16.0 / 9.0):
    """True when every point projects inside the 16:9 horizontal-fit frame at ``frame``."""
    cmds.currentTime(frame)
    m = cmds.xform(cam.transform(shape), q=True, ws=True, matrix=True)
    right, up, fwd = m[0:3], m[4:7], [-v for v in m[8:11]]
    pos = cam.position(shape)
    half_w = cmds.getAttr(f"{shape}.horizontalFilmAperture") * 25.4 / (2 * cmds.getAttr(f"{shape}.focalLength"))
    half_h = half_w / aspect
    for p in points:
        d = [a - b for a, b in zip(p, pos)]
        x, y, z = (sum(a * b for a, b in zip(d, axis)) for axis in (right, up, fwd))
        if z <= 0 or abs(x) / z > half_w or abs(y) / z > half_h:
            return False
    return True


def guide_follows_the_camera():
    cmds.file(new=True, force=True)
    camera = cmds.camera(name="shotCam")[0]
    shape = cam.shape(camera)
    cmds.setAttr(f"{camera}.translate", 10, 20, 30)
    cmds.setAttr(f"{camera}.rotate", -20, 35, 5)  # pitch and roll must be ignored
    cmds.setAttr(f"{shape}.focusDistance", 150)
    focus_guide.build(shape)

    expected = [p + f * 150 for p, f in zip(cam.position(shape), cam.forward(shape))]
    check("plane sits on the focus point", close(world(focus_guide.FRAME), expected),
          f"{world(focus_guide.FRAME)} vs {expected}")

    rx, _, rz = cmds.xform(focus_guide.FRAME, q=True, ws=True, ro=True)
    check("plane stays world-upright", abs(rx) < 1e-3 and abs(rz) < 1e-3, f"rx={rx} rz={rz}")

    # plane normal (+Z) points back at the camera, horizontally
    m = cmds.xform(focus_guide.FRAME, q=True, ws=True, matrix=True)
    fwd = cam.forward(shape)
    horiz = math.hypot(fwd[0], fwd[2])
    check("plane faces the camera", close((m[8], m[10]), (-fwd[0] / horiz, -fwd[2] / horiz)))

    focal = cmds.getAttr(f"{shape}.focalLength")
    w, h = lens.plane_size(150, focal, cmds.getAttr(f"{shape}.horizontalFilmAperture"),
                           cmds.getAttr(f"{shape}.verticalFilmAperture"))
    sx, sy = cmds.getAttr(f"{focus_guide.SIZE}.scaleX"), cmds.getAttr(f"{focus_guide.SIZE}.scaleY")
    check("plane matches the frustum", close((sx, sy), (w, h)), f"{(sx, sy)} vs {(w, h)}")

    # live: change focal length, move the camera -- no rebuild
    cmds.setAttr(f"{shape}.focalLength", 85)
    cmds.setAttr(f"{camera}.translate", -50, 5, 0)
    cmds.setAttr(f"{shape}.focusDistance", 42)
    expected = [p + f * 42 for p, f in zip(cam.position(shape), cam.forward(shape))]
    check("guide updates live", close(world(focus_guide.FRAME), expected))
    w85, _ = lens.plane_size(42, 85, cmds.getAttr(f"{shape}.horizontalFilmAperture"), 1)
    check("size updates with focal length", close([cmds.getAttr(f"{focus_guide.SIZE}.scaleX")], [w85]))

    line = cmds.listRelatives(focus_guide.LINE, shapes=True)[0]
    check("distance line runs camera -> focus",
          close(cmds.pointPosition(f"{line}.cv[0]"), cam.position(shape))
          and close(cmds.pointPosition(f"{line}.cv[1]"), expected))

    check("guide camera is recorded", focus_guide.guide_camera() == shape)
    plane_shape = cmds.listRelatives(focus_guide.PLANE, shapes=True)[0]
    check("plane is not renderable", not cmds.getAttr(f"{plane_shape}.primaryVisibility"))

    focus_guide.build(shape)  # rebuilding must not leave duplicates behind
    check("rebuild leaves one network", len(cmds.ls("Plinth_Focus_camPos*")) == 1)
    focus_guide.remove()
    leftovers = cmds.ls("Plinth_Focus_*")
    check("remove deletes everything", not leftovers, str(leftovers))


def turntable_frames_the_asset_and_keys_focus():
    cmds.file(new=True, force=True)
    body = cmds.polyCube(width=40, height=180, depth=30, name="creatureBody")[0]
    cmds.setAttr(f"{body}.translate", 100, 90, -50)
    head = cmds.polySphere(radius=10, name="creatureHead")[0]
    cmds.setAttr(f"{head}.translate", 100, 170, -35)

    camera = turntable.build([body], start=1001, count=97, elevation=10,
                             framing=turntable.FRAMING_FIT)
    shape = cam.shape(camera)
    check("turntable camera built", camera == turntable.CAMERA)
    check("pivot at the grid origin", close(world(turntable.ROOT), (0, 0, 0)))
    check("asset stays where it was", close(world(body), (100, 90, -50)))
    cmds.currentTime(1001)
    p0 = world(camera)
    cmds.currentTime(1001 + 48)
    p180 = world(camera)
    check("camera circles the world Y axis",
          close((p180[0], p180[1], p180[2]), (-p0[0], p0[1], -p0[2])), f"{p0} vs {p180}")
    corners = [(x, y, z) for x in (80, 120) for y in (0, 180) for z in (-65, -35)]
    outside = [f for f in range(1001, 1097, 6) if not all_in_frame(shape, corners, f)]
    check("off-origin asset stays in frame for the whole turn", not outside, str(outside))
    keys = turntable.controller_keys(turntable.SPIN)
    check("orbit keyed over the frame count, both ends shot", keys == [1001.0, 1097.0], str(keys))
    check("timeline set to the turn",
          (cmds.playbackOptions(q=True, min=True), cmds.playbackOptions(q=True, max=True)) == (1001, 1097))
    from daily_pipeline.tools import daily_run
    shot = daily_run.turntable_frames()
    check("the daily shoots every frame of the timeline", shot == list(range(1001, 1098)),
          f"{shot[0]}-{shot[-1]} ({len(shot)}f)")

    cmds.currentTime(1001 + 48)
    check("half way is 180 degrees", abs(cmds.getAttr(f"{turntable.SPIN}.rotateY") - 180) < 1e-3)

    cmds.currentTime(1001)
    centre_depth = cam.depth_to(shape, (100, 90, -50))
    check("initial focus is the asset centre",
          abs(cmds.getAttr(f"{shape}.focusDistance") - centre_depth) < 1e-2)

    # whole body inside the frustum at every quarter turn
    for frame in (1001, 1025, 1049, 1073):
        cmds.currentTime(frame)
        check(f"asset in front of the camera at {frame}", cam.depth_to(shape, (100, 90, -50)) > 0)

    keyed, skipped = focus_keys.key_focus(shape, [head], [1001, 1025, 1049, 1073])
    check("focus keyed at every frame", len(keyed) == 4 and not skipped, f"{keyed} {skipped}")
    cmds.currentTime(1025)
    expected = cam.depth_to(shape, cam.selection_center([head]))
    check("keyed focus tracks the head",
          abs(cmds.getAttr(f"{shape}.focusDistance") - expected) < 1e-2)
    distances = [d for _, d in keyed]
    check("focus changes as the head orbits", max(distances) - min(distances) > 1.0, str(distances))

    cmds.currentTime(1030)
    cam.set_lens_value(shape, cam.FOCUS, 77.0)
    focus_ctl = f"{turntable.ROOT}.focusDistance"
    check("editing animated focus keys it on the turntable group",
          1030.0 in (cmds.keyframe(focus_ctl, q=True, timeChange=True) or []))
    check("no keys hide under the camera shape",
          not cmds.keyframe(f"{shape}.focusDistance", q=True, keyframeCount=True))

    tangents = set(cmds.keyTangent(focus_ctl, q=True, outTangentType=True))
    check("focus keys are linear", tangents == {"linear"}, str(tangents))

    turntable.remove()
    check("turntable removed, asset untouched",
          not cmds.objExists(turntable.ROOT) and close(world(body), (100, 90, -50)))


def front_fit_frames_the_selection_not_the_origin():
    cmds.file(new=True, force=True)
    # a creature well away from the origin; the front camera left at its default
    body = cmds.polyCube(width=200, height=120, depth=260, name="creature")[0]
    cmds.setAttr(f"{body}.translate", 300, 160, -40)
    box = cmds.exactWorldBoundingBox(body)
    corners = [(x, y, z) for x in (box[0], box[3]) for y in (box[1], box[4])
               for z in (box[2], box[5])]

    camera = turntable.build([body], start=1, count=121)  # front fit is the default
    shape = cam.shape(camera)
    cmds.currentTime(1)
    pos = cam.position(shape)
    check("frame one looks straight from the front", close(cam.forward(shape), (0, 0, -1)))
    check("frame one is centred on the selection, not the origin",
          close(pos[:2], (300, 160)), str(pos))
    outside = [f for f in range(1, 121, 3) if not all_in_frame(shape, corners, f)]
    check("the whole box stays in frame for the whole turn", not outside, str(outside))
    hap = cmds.getAttr(f"{shape}.horizontalFilmAperture") * 25.4
    expected = lens.front_distance(box, 50.0, hap, 16.0 / 9.0, 0.0, 1.1)
    check("pulled back only as far as the turn needs", abs(pos[2] - expected) < 1e-3,
          f"{pos[2]} vs {expected}")
    cmds.currentTime(1)
    check("focus starts on the selection's centre",
          abs(cmds.getAttr(f"{shape}.focusDistance") - cam.depth_to(shape, (300, 160, -40))) < 1e-2)
    cmds.currentTime(61)
    check("still turns about the grid origin",
          close(cam.position(shape), (-pos[0], pos[1], -pos[2])), str(cam.position(shape)))

    turntable.remove()
    try:
        turntable.build([], start=1, count=120)
        check("building without a selection is refused", False)
    except ValueError:
        check("building without a selection is refused, no rig", not cmds.objExists(turntable.ROOT))


def lens_controls_and_ground_live_on_the_turntable_group():
    cmds.file(new=True, force=True)
    asset = cmds.polyCube(width=60, height=120, depth=40, name="asset")[0]
    cmds.setAttr(f"{asset}.translate", 0, 70, 0)  # base at y = 10
    camera = turntable.build([asset], start=1, count=48, focal_mm=35.0, fstop=4.0)
    shape = cam.shape(camera)
    root = turntable.ROOT

    channels = cmds.listAttr(root, keyable=True) or []
    check("the channel box shows only the lens",
          sorted(channels) == sorted(["focalLength", "fStop", "focusDistance"]), str(channels))
    check("group values are the build lens",
          (cmds.getAttr(f"{root}.focalLength"), cmds.getAttr(f"{root}.fStop")) == (35.0, 4.0))
    check("lens edits resolve to the group", cam.lens_plug(shape, cam.FSTOP) == f"{root}.fStop")

    # the artist animates f-stop and focus per frame on the group
    cmds.setKeyframe(root, attribute="fStop", time=1, value=2.0)
    cmds.setKeyframe(root, attribute="fStop", time=48, value=16.0)
    cmds.currentTime(48)
    check("keyed group f-stop drives the camera", cmds.getAttr(f"{shape}.fStop") == 16.0)
    cam.set_lens_value(shape, cam.FOCUS, 123.0)
    check("a window edit lands on the group", cmds.getAttr(f"{root}.focusDistance") == 123.0
          and cmds.getAttr(f"{shape}.focusDistance") == 123.0)
    cmds.currentTime(10)
    cam.key_lens(shape)
    check("Key Lens keys all three on the group", all(
        10.0 in (cmds.keyframe(f"{root}.{a}", q=True, timeChange=True) or [])
        for a in ("focalLength", "fStop", "focusDistance")))
    check("burn-in reports keyed focus", cam.info(shape).endswith("focus keyed"), cam.info(shape))

    focus_guide.build(shape)
    cmds.cutKey(root, attribute="focusDistance")
    cmds.setAttr(f"{root}.focusDistance", 80.0)
    expected = [p + f * 80 for p, f in zip(cam.position(shape), cam.forward(shape))]
    check("focus plane follows the group's focus", close(world(focus_guide.FRAME), expected))
    focus_guide.remove()

    ground = f"{root}|{turntable.GROUND}"
    check("ground disc built, hidden by default", cmds.objExists(ground)
          and not cmds.getAttr(f"{ground}.visibility"))
    top = cmds.exactWorldBoundingBox(ground)[4]
    check("ground top sits at the asset's base", abs(top - 10.0) < 1e-3, str(top))
    gbox = cmds.exactWorldBoundingBox(ground)
    check("ground centred on the turntable axis", close(((gbox[0] + gbox[3]) / 2, (gbox[2] + gbox[5]) / 2), (0, 0)))
    check("ground can be shown after building", turntable.set_ground_visible(True)
          and cmds.getAttr(f"{ground}.visibility"))
    turntable.remove()
    check("no ground without a turntable", turntable.set_ground_visible(True) is False)

    turntable.build([asset], start=1, count=48, ground=True)
    check("ground can be built visible", cmds.getAttr(f"{root}|{turntable.GROUND}.visibility"))


def releases_bake_the_camera_and_save_the_rig_without_the_model():
    import tempfile
    from types import SimpleNamespace

    from daily_pipeline.tools import release as releaser

    cmds.file(new=True, force=True)
    asset = cmds.polyCube(width=60, height=120, depth=40, name="charHeroGeo")[0]
    cmds.setAttr(f"{asset}.translate", 0, 60, 0)
    camera = turntable.build([asset], start=1001, count=24, ground=True)
    shape = cam.shape(camera)
    cmds.setKeyframe(turntable.ROOT, attribute="fStop", time=1001, value=2.0)
    cmds.setKeyframe(turntable.ROOT, attribute="fStop", time=1024, value=11.0)
    focus_guide.build(shape)
    # junk the artist's scene hangs off the default shading group must stay out
    junk = cmds.shadingNode("displacementShader", asShader=True, name="sceneJunkDisp")
    cmds.connectAttr(f"{junk}.displacement", "initialShadingGroup.displacementShader", force=True)

    root = Path(tempfile.mkdtemp()) / "Assets" / "charHero"
    job = SimpleNamespace(flow="asset", asset="charHero", show="A6", department="model",
                          entity_root=root)
    frames = list(range(1001, 1025))
    usd = releaser.release_camera(job, shape, frames, 24.0, 16.0 / 9.0)
    check("camera released to daily/camera/v001",
          usd.endswith("charHero/daily/camera/v001/charHero_dailyCam_v001.usd"), usd)
    usd2 = releaser.release_camera(job, shape, frames, 24.0, 16.0 / 9.0)
    check("a second release is v002", "/v002/" in usd2, usd2)

    from pxr import Usd, UsdGeom
    stage = Usd.Stage.Open(usd)
    usd_cam = UsdGeom.Camera(stage.GetDefaultPrim())
    cmds.currentTime(1013)
    maya_pos = cam.position(shape)
    usd_pos = UsdGeom.Xformable(usd_cam).ComputeLocalToWorldTransform(Usd.TimeCode(1013)).ExtractTranslation()
    check("baked USD camera matches Maya mid-turn", close(tuple(usd_pos), maya_pos), f"{usd_pos} vs {maya_pos}")
    check("baked f-stop follows the group keys",
          abs(usd_cam.GetFStopAttr().Get(1013) - cmds.getAttr(f"{shape}.fStop")) < 1e-4)
    check("baked frame range", (stage.GetStartTimeCode(), stage.GetEndTimeCode()) == (1001, 1024))
    check("camera sidecar written", Path(usd).with_suffix(".json").is_file())

    ma = releaser.release_template(job, frames, 24.0)
    check("template released to daily/template/maya/v001",
          ma.endswith("charHero/daily/template/maya/v001/charHero_dailyTemplate_v001.ma"), ma)
    check("template sidecar written", Path(ma).with_suffix(".json").is_file())
    ma_text = Path(ma).read_text(encoding="utf-8")
    check("template carries none of the scene's shading junk", "sceneJunkDisp" not in ma_text)
    check("template requires only Maya", all(
        line.startswith("requires maya ") for line in ma_text.splitlines() if line.startswith("requires ")))

    cmds.file(new=True, force=True)
    cmds.file(ma, open=True, force=True)
    check("template holds the rig", cmds.objExists(turntable.ROOT) and cmds.objExists(turntable.CAMERA)
          and cmds.objExists(turntable.GROUND))
    check("template has no model", not cmds.ls("charHeroGeo*"))
    check("template has no focus plane", not cmds.ls("Plinth_Focus_*"))
    check("template keeps the orbit and lens keys",
          cmds.keyframe(turntable.SPIN, attribute="rotateY", q=True, keyframeCount=True) == 2
          and cmds.keyframe(turntable.ROOT, attribute="fStop", q=True, keyframeCount=True) == 2)
    cmds.currentTime(1024)
    check("template lens still drives the camera",
          cmds.getAttr(f"{cam.shape(turntable.CAMERA)}.fStop") == 11.0)

    try:
        releaser.release_camera(SimpleNamespace(flow="shot"), shape, frames, 24.0, 1.0)
        check("a shot job cannot release", False)
    except ValueError:
        check("a shot job cannot release", True)

    # ---- Template tab: the released rig and camera on a model already in a scene ----
    cmds.file(new=True, force=True)
    cmds.polySphere(radius=40, name="otherModel")
    templates = releaser.list_released(job, releaser.TEMPLATE)
    cameras = releaser.list_released(job, releaser.CAMERA)
    check("releases listed newest first", [c.version for c in cameras] == ["v002", "v001"]
          and [t.version for t in templates] == ["v001"], f"{[c.version for c in cameras]}")
    check("release label shows frames and artist", "1001-1024" in cameras[0].label(), cameras[0].label())

    loaded = releaser.load_template(templates[0])
    check("template loads its turntable", loaded == turntable.CAMERA and turntable.exists())
    check("template load sets the timeline", (cmds.playbackOptions(q=True, min=True),
                                              cmds.playbackOptions(q=True, max=True)) == (1001, 1024))
    check("the scene's own model is kept", cmds.objExists("otherModel"))
    from daily_pipeline.tools import daily_run
    check("a loaded template shoots its turn", daily_run.turntable_frames() == list(range(1001, 1025)))

    cmds.playbackOptions(minTime=1, maxTime=5)
    loaded_cam = releaser.load_camera(cameras[0])
    check("camera loads as Plinth_release_cam", loaded_cam == releaser.LOADED_CAMERA, loaded_cam)
    check("camera load sets the timeline", (cmds.playbackOptions(q=True, min=True),
                                            cmds.playbackOptions(q=True, max=True)) == (1001, 1024))
    loaded_shape = cam.shape(loaded_cam)
    cmds.currentTime(1013)
    tt_shape = cam.shape(turntable.CAMERA)
    check("loaded camera matches the released turntable camera mid-turn",
          close(cam.position(loaded_shape), cam.position(tt_shape)),
          f"{cam.position(loaded_shape)} vs {cam.position(tt_shape)}")
    check("loaded camera's f-stop is animated", cmds.keyframe(f"{loaded_shape}.fStop", q=True,
                                                               keyframeCount=True) > 1)
    releaser.load_camera(cameras[1])
    check("loading again replaces the camera", len(cmds.ls(f"{releaser.LOADED_CAMERA}*", type="transform")) == 1,
          str(cmds.ls(f"{releaser.LOADED_CAMERA}*", type="transform")))


def _make_dailyx_era_rig():
    """A turntable exactly as DailyX (Plinth's old name) left it in scenes and templates."""
    body = cmds.polyCube(width=40, height=100, depth=30, name="legacyAsset")[0]
    cmds.setAttr(f"{body}.translate", 0, 50, 0)
    turntable.build([body], start=1001, count=12, ground=True)
    root = turntable.ROOT
    cmds.addAttr(root, longName="dailyxLensControls", attributeType="bool", hidden=True)
    cmds.deleteAttr(f"{root}.{cam.LENS_CONTROLS}")
    cmds.rename(f"|{root}|{turntable.SPIN}|{turntable.CAMERA}", "DailyX_TT_cam")
    cmds.rename(f"|{root}|{turntable.SPIN}", "DailyX_TT_spin")
    cmds.rename(f"|{root}|{turntable.GROUND}", "DailyX_TT_ground")
    cmds.rename(f"|{root}", "DailyX_TT_GRP")
    return body


def dailyx_era_rigs_and_templates_still_work():
    import tempfile
    from daily_pipeline.tools import daily_run
    from daily_pipeline.tools import release as releaser

    cmds.file(new=True, force=True)
    _make_dailyx_era_rig()
    check("a DailyX rig is not seen before adoption", not turntable.exists())
    old_shape = cam.shape("DailyX_TT_cam")
    check("old lens marker still routes edits to the group",
          cam.lens_plug(old_shape, cam.FSTOP) == "DailyX_TT_GRP.fStop")
    check("adopting renames it to Plinth", turntable.adopt_legacy() and turntable.exists()
          and cmds.objExists(turntable.CAMERA) and cmds.objExists(turntable.GROUND)
          and not cmds.ls("DailyX_TT_*"))
    check("adopted rig shoots its turn", daily_run.turntable_frames() == list(range(1001, 1013)))
    check("adopting twice is a no-op", turntable.adopt_legacy() is False)

    # a template released before the rename, loaded onto another scene
    cmds.file(new=True, force=True)
    _make_dailyx_era_rig()
    folder = Path(tempfile.mkdtemp())
    old_template = str(folder / "legacy_dailyTemplate_v001.ma").replace("\\", "/")
    cmds.select("DailyX_TT_GRP")
    cmds.file(old_template, force=True, exportSelected=True, type="mayaAscii")
    cmds.file(new=True, force=True)
    cmds.polySphere(name="sceneModel")
    item = releaser.Released(releaser.TEMPLATE, "v001", old_template, {"frames": [1001, 1012]})
    loaded = releaser.load_template(item)
    shape = cam.shape(loaded)
    check("a DailyX template loads as a Plinth turntable",
          loaded == turntable.CAMERA and turntable.exists() and not cmds.ls("DailyX_TT_*"))
    check("its lens is keyed on the Plinth group",
          cam.lens_plug(shape, cam.FOCUS) == f"{turntable.ROOT}.focusDistance")

    # a focus plane left in a scene from before the rename is cleaned up
    focus_guide.build(shape)
    cmds.rename(focus_guide.ROOT, "DailyX_Focus_GRP")
    for node in cmds.ls("Plinth_Focus_*"):
        if cmds.objExists(node):
            cmds.rename(node, node.replace("Plinth_", "DailyX_"))
    focus_guide.remove()
    check("old focus planes are removed", not cmds.ls("DailyX_Focus_*"), str(cmds.ls("DailyX_Focus_*")))


def locked_and_animated_lenses_are_respected():
    cmds.file(new=True, force=True)
    camera = cmds.camera()[0]
    shape = cam.shape(camera)
    head = cmds.polySphere()[0]
    cmds.setAttr(f"{head}.translate", 0, 0, -50)

    cmds.setKeyframe(shape, attribute="fStop", time=1, value=2.8)
    cmds.setKeyframe(shape, attribute="fStop", time=10, value=11)
    focus_keys.key_focus(shape, [head], [1, 5, 10])
    check("an animated f-stop is left alone",
          cmds.keyframe(f"{shape}.fStop", q=True, keyframeCount=True) == 2)

    cmds.cutKey(shape, attribute="focusDistance")
    cmds.setAttr(f"{shape}.focusDistance", lock=True)
    try:
        focus_keys.key_focus(shape, [head], [1])
        check("locked focus is refused", False)
    except ValueError as exc:
        check("locked focus is refused", "locked" in str(exc), str(exc))
    try:
        cam.set_lens_value(shape, cam.FOCUS, 10)
        check("locked focus edit is refused", False)
    except ValueError:
        check("locked focus edit is refused", True)
    cmds.setAttr(f"{shape}.focusDistance", lock=False)

    cmds.select(head)
    focus_guide.build(shape)
    check("building the guide keeps the selection",
          cmds.ls(sl=True) == [head], str(cmds.ls(sl=True)))
    cmds.undo()
    check("guide build is one undo step", not cmds.objExists(focus_guide.ROOT)
          and not cmds.ls("Plinth_Focus_*"), str(cmds.ls("Plinth_Focus_*")))


def _pose_job(asset_name):
    import tempfile
    from types import SimpleNamespace

    root = Path(tempfile.mkdtemp()) / "Assets" / asset_name
    return SimpleNamespace(flow="asset", asset=asset_name, show="A6", department="model",
                           entity_root=root)


def _cam_state(camera, frame):
    cmds.currentTime(frame)
    return world(camera), cmds.getAttr(f"{turntable.ROOT}.focalLength")


def pose_camera_holds_each_keyed_angle():
    from daily_pipeline.core import naming
    from daily_pipeline.tools import daily_run, poses
    from daily_pipeline.tools import release as releaser

    cmds.file(new=True, force=True)
    asset = cmds.polyCube(width=60, height=120, depth=40, name="charPoseGeo")[0]
    cmds.setAttr(f"{asset}.translate", 0, 60, 0)
    camera = turntable.build([asset], start=1001, count=24, orbit=False, pose_hold=10)
    check("pose camera built", camera == turntable.CAMERA, camera)
    check("pose camera does not spin", poses.spin_span() is None, str(poses.spin_span()))
    check("pose camera keys its rest pose", poses.pose_keys() == [1001.0], str(poses.pose_keys()))
    check("timeline shows the first pose's hold",
          cmds.playbackOptions(q=True, max=True) == 1010, str(cmds.playbackOptions(q=True, max=True)))
    check("hold is stored on the rig", turntable.pose_hold() == 10, str(turntable.pose_hold()))

    node = poses.camera_node()
    first_pos, first_focal = _cam_state(camera, 1001)
    frame = poses.go_to_next_pose()
    check("next pose follows the first hold", frame == 1011, str(frame))
    cmds.setAttr(f"{node}.translateX", 150.0)
    cmds.setAttr(f"{node}.rotateY", 35.0)
    cmds.setAttr(f"{turntable.ROOT}.focalLength", 85.0)
    poses.key_pose()
    poses.go_to_next_pose()
    cmds.setAttr(f"{node}.translateX", -150.0)
    poses.key_pose()

    check("three poses", poses.pose_count() == 3, str(poses.pose_count()))
    check("daily shoots every hold", daily_run.turntable_frames() == list(range(1001, 1031)),
          str(daily_run.turntable_frames()[::10]))
    check("timeline stretched to the last hold",
          cmds.playbackOptions(q=True, max=True) == 1030, str(cmds.playbackOptions(q=True, max=True)))
    pos, focal = _cam_state(camera, 1005)
    check("pose 1 holds its angle and lens", close(pos, first_pos) and focal == first_focal,
          f"{pos} {focal}")
    pos, focal = _cam_state(camera, 1019)
    check("pose 2 holds to the end of its hold", abs(cmds.getAttr(f"{node}.translateX") - 150.0) < 1e-3
          and focal == 85.0, f"{pos} {focal}")
    cmds.currentTime(1021)
    check("pose 3 steps, never drifts", abs(cmds.getAttr(f"{node}.translateX") + 150.0) < 1e-3,
          str(cmds.getAttr(f"{node}.translateX")))
    check("daily mode is poses", naming.rig_mode(False, poses.pose_count()) == naming.MODE_POSES)

    job = _pose_job("charPose")
    shape = cam.shape(camera)
    frames = daily_run.turntable_frames()
    usd = releaser.release_camera(job, shape, frames, 24.0, 16.0 / 9.0)
    from pxr import Usd, UsdGeom
    stage = Usd.Stage.Open(usd)
    usd_cam = UsdGeom.Camera(stage.GetDefaultPrim())
    check("released camera keeps each pose's lens",
          abs(usd_cam.GetFocalLengthAttr().Get(1015) - 85.0) < 1e-3
          and abs(usd_cam.GetFocalLengthAttr().Get(1005) - first_focal) < 1e-3)
    template = releaser.release_template(job, frames, 24.0)
    info = releaser.release.read_sidecar(releaser.release.sidecar_path(template))
    check("template sidecar lists the poses", info.get("poses") == [1001.0, 1011.0, 1021.0]
          and info.get("pose_hold") == 10 and info.get("turn") is None, str(info))

    cmds.file(new=True, force=True)
    cmds.polyCube(name="otherModel")
    item = releaser.list_released(job, releaser.TEMPLATE)[0]
    releaser.load_template(item)
    check("a loaded pose template keeps its poses and hold",
          poses.pose_keys() == [1001.0, 1011.0, 1021.0] and turntable.pose_hold() == 10)
    check("loading sets the timeline to the poses",
          cmds.playbackOptions(q=True, max=True) == 1030, str(cmds.playbackOptions(q=True, max=True)))

    cmds.currentTime(1011)
    poses.remove_pose()
    check("a pose can be removed", poses.pose_keys() == [1001.0, 1021.0], str(poses.pose_keys()))
    cmds.currentTime(1001)
    try:
        poses.remove_pose()
        check("the rest pose cannot be removed", False)
    except ValueError:
        check("the rest pose cannot be removed", True)


def poses_after_a_turntable_leave_the_turn_alone():
    from daily_pipeline.core import naming
    from daily_pipeline.tools import daily_run, poses

    cmds.file(new=True, force=True)
    asset = cmds.polyCube(width=60, height=120, depth=40, name="charTurnGeo")[0]
    cmds.setAttr(f"{asset}.translate", 0, 60, 0)
    camera = turntable.build([asset], start=1001, count=24, pose_hold=12)
    node = poses.camera_node()
    before = {f: _cam_state(camera, f) for f in (1001, 1012, 1024)}
    check("a turntable alone is not poses", poses.pose_count() == 0, str(poses.pose_count()))

    frame = poses.go_to_next_pose()
    check("the first pose follows the turn", frame == 1025, str(frame))
    cmds.setAttr(f"{node}.translateY", 400.0)
    cmds.setAttr(f"{node}.rotateX", -60.0)
    cmds.setAttr(f"{turntable.ROOT}.focalLength", 120.0)
    poses.key_pose()

    after = {f: _cam_state(camera, f) for f in (1001, 1012, 1024)}
    check("the turn keeps its camera and lens",
          all(close(before[f][0], after[f][0]) and before[f][1] == after[f][1] for f in before),
          f"{before} {after}")
    _, focal = _cam_state(camera, 1030)
    check("the pose after the turn has its own lens", focal == 120.0, str(focal))
    check("daily shoots the turn then the pose",
          daily_run.turntable_frames() == list(range(1001, 1037)),
          str(daily_run.turntable_frames()[-1]))
    check("daily mode is turntable + poses",
          naming.rig_mode(True, poses.pose_count()) == naming.MODE_TURNTABLE_POSES)
    check("focus keying sees the turn and the pose",
          poses.rig_keys() == [1001.0, 1024.0, 1025.0], str(poses.rig_keys()))

    # a rig from before poses: its camera carries no keys
    cmds.cutKey(node, attribute=list(turntable.CAMERA_CHANNELS), clear=True)
    for attr in ("focalLength", "fStop", "focusDistance"):
        cmds.cutKey(turntable.ROOT, attribute=attr, clear=True)
    cmds.setAttr(f"{turntable.ROOT}.focalLength", 50.0)
    cmds.currentTime(1030)
    try:
        poses.key_pose()
        check("an old rig refuses a pose until Next Pose", False)
    except ValueError:
        check("an old rig refuses a pose until Next Pose", True)
    rest = _cam_state(camera, 1010)
    frame = poses.go_to_next_pose()
    cmds.setAttr(f"{node}.translateZ", 999.0)
    cmds.setAttr(f"{turntable.ROOT}.focalLength", 35.0)
    poses.key_pose()
    again = _cam_state(camera, 1010)
    check("Next Pose saves an old rig's rest camera and lens",
          close(rest[0], again[0]) and rest[1] == again[1] == 50.0, f"{rest} {again}")


def recipes_shoot_each_frame_in_every_mode():
    from daily_pipeline.core import recipe
    from daily_pipeline.tools import daily_run, poses

    cmds.file(new=True, force=True)
    asset = cmds.polyCube(width=60, height=120, depth=40, name="charRecipeGeo")[0]
    cmds.setAttr(f"{asset}.translate", 0, 60, 0)
    turntable.build([asset], start=1001, count=4, pose_hold=3)
    poses.go_to_next_pose()
    cmds.setAttr(f"{poses.camera_node()}.translateY", 300.0)
    poses.key_pose()
    frames = daily_run.turntable_frames()
    check("turn plus one held pose", frames == list(range(1001, 1008)), str(frames))

    order = (recipe.SHADED, recipe.WIREFRAME, recipe.WIRE_ON_SHADED, recipe.TEXTURED, recipe.LIT)
    on_poses = recipe.Recipe(enabled=True, modes=order, off=(recipe.LIT,),
                             apply_to=recipe.APPLY_POSES)
    shot_frames, modes = daily_run.recipe_shots(on_poses, frames)
    check("only the pose frame is shot in every ticked mode, in order",
          shot_frames == [1001, 1002, 1003, 1004, 1005, 1005, 1005, 1005, 1006, 1007]
          and modes[4:8] == list(order[:4]) and modes[0] == recipe.DEFAULT_MODE,
          f"{shot_frames} {modes}")

    lit = recipe.Recipe(enabled=True, modes=(recipe.LIT,), apply_to=recipe.APPLY_FRAMES,
                        frames="1002")
    try:
        daily_run.recipe_shots(lit, frames)
        check("Lit without a scene light is refused", False)
    except ValueError:
        check("Lit without a scene light is refused", True)
    cmds.directionalLight(name="keyLight")
    shot_frames, modes = daily_run.recipe_shots(lit, frames)
    check("Lit with a light shoots", modes.count(recipe.LIT) == 1 and len(shot_frames) == 7)

    no_poses = recipe.Recipe(enabled=True, apply_to=recipe.APPLY_POSES)
    cmds.file(new=True, force=True)
    turntable.build([cmds.polyCube()[0]], start=1, count=4)
    try:
        daily_run.recipe_shots(no_poses, daily_run.turntable_frames())
        check("a pose recipe on a rig without poses is refused", False)
    except ValueError:
        check("a pose recipe on a rig without poses is refused", True)


guide_follows_the_camera()
recipes_shoot_each_frame_in_every_mode()
pose_camera_holds_each_keyed_angle()
poses_after_a_turntable_leave_the_turn_alone()
turntable_frames_the_asset_and_keys_focus()
front_fit_frames_the_selection_not_the_origin()
lens_controls_and_ground_live_on_the_turntable_group()
releases_bake_the_camera_and_save_the_rig_without_the_model()
dailyx_era_rigs_and_templates_still_work()
locked_and_animated_lenses_are_respected()
maya.standalone.uninitialize()
print(f"\n{len(FAILURES)} failure(s)" + (": " + ", ".join(FAILURES) if FAILURES else ""))
sys.exit(1 if FAILURES else 0)
