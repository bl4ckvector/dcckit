# animx_cache_stage.py
# ---------------------------------
# Stage the CFX master in Maya exactly as downstream composes it, plus the
# legacy per-prim transform re-apply.
#
# The master already embeds the baked transform overlays and the published camera
# (customLayerData metalTransformsEmbedded / metalCameraEmbedded), so the
# transform JSON is NOT re-applied on top - that would double the world
# translate, the exact failure the flag exists to prevent. The re-apply here runs
# only for masters built before the embed landed, which carry no flag.
#
# maya.cmds is imported inside the functions that need it, so this module stays
# importable (and testable) outside Maya.
# ---------------------------------

import os
from pathlib import Path

from anim_pipeline.utils.animx_cache_qc import (
    _read_json,
    get_asset_latest_transform_json,
    get_asset_transform_json,
    get_cfx_master_usd,
    read_master_embed_flags,
    resolve_shot_frame_range,
)


# ---------------------------------------------------------------------------
# TRANSFORM RE-APPLY (LEGACY MASTERS ONLY)
# ---------------------------------------------------------------------------

def _pad_list(arr, n, default=0.0):
    """Pad or trim list to length n."""
    if not arr:
        return [default] * n
    arr = list(arr)
    if len(arr) >= n:
        return arr[:n]
    return arr + [arr[-1] if arr else default] * (n - len(arr))


def load_transform_data_to_usd_prim(prim, control_data, start_frame=1.0):
    """
    Apply transform data from a control dict to a USD prim using UsdGeom.Xformable.
    Writes translate (and optionally rotate, scale) with time samples when animated.

    Args:
        prim: Usd.Prim (must be Xformable and Xformable).
        control_data: dict with "translate", "rotate", "scale" (each optional, with "x","y","z" lists or values).
        start_frame: start time for samples (usually from JSON "start_frame").

    Returns:
        bool: True if any transform was applied.
    """
    from pxr import UsdGeom, Gf, Usd  # type: ignore

    if not prim or not prim.IsValid() or not prim.IsA(UsdGeom.Xformable):
        return False

    start_frame = float(start_frame) if start_frame is not None else 1.0
    prim_path_str = prim.GetPath().pathString
    print(f"[CacheQC][USD] Applying transform cache to prim: {prim_path_str}, start_frame={start_frame}")

    translate_data = control_data.get("translate", {})
    tx = translate_data.get("x", [])
    ty = translate_data.get("y", [])
    tz = translate_data.get("z", [])
    if not isinstance(tx, list):
        tx = [tx] if tx is not None else [0]
    if not isinstance(ty, list):
        ty = [ty] if ty is not None else [0]
    if not isinstance(tz, list):
        tz = [tz] if tz is not None else [0]

    num_frames = max(len(tx), len(ty), len(tz))
    if num_frames <= 0:
        print(f"[CacheQC][USD]   No translate samples found for prim {prim_path_str}")
        return False

    tx = _pad_list(tx, num_frames, 0.0)
    ty = _pad_list(ty, num_frames, 0.0)
    tz = _pad_list(tz, num_frames, 0.0)

    # Get or create the translate op on this prim so we write onto
    # the same transform op that downstream readers actually use.
    xformable = UsdGeom.Xformable(prim)
    translate_op = None
    for op in xformable.GetOrderedXformOps():
        if op.GetOpType() == UsdGeom.XformOp.TypeTranslate:
            translate_op = op
            break
    if translate_op is None:
        # Capture raw xformOpOrder before AddTranslateOp rewrites it on the session layer.
        # xformOpOrder is a value attr - session layer wins completely, stripping all ops
        # from referenced sub-layers. We must rebuild it manually to preserve:
        #   - "!resetXformStack!" token (must stay first - marks prim as world-space anchor)
        #   - any other pre-existing ops from referenced layers
        existing_order = list(prim.GetAttribute("xformOpOrder").Get() or [])
        translate_op = xformable.AddTranslateOp(UsdGeom.XformOp.PrecisionDouble)
        reset_tokens = [t for t in existing_order if t == "!resetXformStack!"]
        other_tokens = [t for t in existing_order if t != "!resetXformStack!" and t != translate_op.GetOpName()]
        # Order: reset first, then translate (world-space values), then any remaining ops.
        new_order = reset_tokens + [translate_op.GetOpName()] + other_tokens
        prim.GetAttribute("xformOpOrder").Set(new_order)

    print(f"[CacheQC][USD]   Writing {num_frames} translate samples on {translate_op.GetOpName()}")
    for i in range(num_frames):
        t = Gf.Vec3d(float(tx[i]), float(ty[i]), float(tz[i]))
        translate_op.Set(t, Usd.TimeCode(float(start_frame + i)))

    rotate_data = control_data.get("rotate", {})
    rx = rotate_data.get("x", [0])
    ry = rotate_data.get("y", [0])
    rz = rotate_data.get("z", [0])
    if rx or ry or rz:
        if not isinstance(rx, list):
            rx = [rx]
        if not isinstance(ry, list):
            ry = [ry]
        if not isinstance(rz, list):
            rz = [rz]
        nr = max(len(rx), len(ry), len(rz), 1)
        rx = _pad_list(rx, nr, 0.0)
        ry = _pad_list(ry, nr, 0.0)
        rz = _pad_list(rz, nr, 0.0)
        # Reuse existing rotate XYZ op if present, otherwise add one.
        rotate_op = None
        for op in xformable.GetOrderedXformOps():
            if op.GetOpType() == UsdGeom.XformOp.TypeRotateXYZ:
                rotate_op = op
                break
        if rotate_op is None:
            rotate_op = xformable.AddRotateXYZOp(UsdGeom.XformOp.PrecisionDouble)
        print(f"[CacheQC][USD]   Writing rotate samples ({min(nr, num_frames)} frames) on {rotate_op.GetOpName()}")
        for i in range(min(nr, num_frames)):
            r = Gf.Vec3f(float(rx[i]), float(ry[i]), float(rz[i]))
            rotate_op.Set(r, Usd.TimeCode(float(start_frame + i)))

    scale_data = control_data.get("scale", {})
    sx = scale_data.get("x", [])
    sy = scale_data.get("y", [])
    sz = scale_data.get("z", [])
    if sx or sy or sz:
        if not isinstance(sx, list):
            sx = [sx]
        if not isinstance(sy, list):
            sy = [sy]
        if not isinstance(sz, list):
            sz = [sz]
        ns = max(len(sx), len(sy), len(sz), 1)
        sx = _pad_list(sx, ns, 1.0)
        sy = _pad_list(sy, ns, 1.0)
        sz = _pad_list(sz, ns, 1.0)
        scale_op = None
        for op in xformable.GetOrderedXformOps():
            if op.GetOpType() == UsdGeom.XformOp.TypeScale:
                scale_op = op
                break
        if scale_op is None:
            scale_op = xformable.AddScaleOp(UsdGeom.XformOp.PrecisionFloat)
        print(f"[CacheQC][USD]   Writing scale samples ({min(ns, num_frames)} frames) on {scale_op.GetOpName()}")
        for i in range(min(ns, num_frames)):
            s = Gf.Vec3f(float(sx[i]), float(sy[i]), float(sz[i]))
            scale_op.Set(s, Usd.TimeCode(float(start_frame + i)))
    return True


def _iter_asset_prims(stage):
    """Yield the variant prims one level under each scope beneath /Shot.

    These are the prims dept masters and the baked overlays author transforms on
    (/Shot/{scope}/{variant_key}).
    """
    shot_prim = stage.GetPrimAtPath("/Shot") if stage else None
    if not shot_prim or not shot_prim.IsValid():
        print("[CacheQC] No /Shot prim on stage.")
        return
    for scope in shot_prim.GetChildren():
        if not scope.IsValid():
            continue
        for child in scope.GetChildren():
            if child.IsValid():
                yield child


def _find_reset_xform_prim(root):
    """First prim in a subtree with resetXformStack set, or None.

    The transform JSON holds world-space values, so they must land on the prim
    that anchors world space - the one carrying resetXformStack (set on animated
    geo prims by fixAnimRelease). Writing them on an ancestor instead would have
    no effect, because resetXformStack discards ancestor transforms.
    """
    from pxr import UsdGeom  # type: ignore

    if root.IsA(UsdGeom.Xformable) and UsdGeom.Xformable(root).GetResetXformStack():
        return root
    for child in root.GetChildren():
        found = _find_reset_xform_prim(child)
        if found:
            return found
    return None


def apply_transform_caches_to_master_stage(stage, shot_path):
    """Re-apply each asset's transform cache onto the staged prims.

    ONLY for masters that do not embed the baked overlays (no
    metalTransformsEmbedded flag). Applying this on top of an embedded master
    would double the world translate, which is the failure mode the flag exists
    to prevent.

    Returns the number of prims that had a transform applied.
    """
    from pxr import UsdGeom  # type: ignore

    shot_path = Path(shot_path)
    anim_publish = shot_path / "publish" / "animation"
    applied = 0

    for prim in _iter_asset_prims(stage):
        variant_key = prim.GetName()

        transform_json = get_asset_transform_json(shot_path, variant_key)
        if not transform_json and anim_publish.is_dir():
            transform_json = get_asset_latest_transform_json(anim_publish, variant_key)
        if not transform_json:
            continue

        data = _read_json(transform_json)
        controls = data.get("controls") or {}
        if not controls:
            print(f"[CacheQC]   {variant_key}: transform JSON has no controls")
            continue
        control_data = controls.get(variant_key) or next(iter(controls.values()))
        start_frame = float(data.get("start_frame", 1))

        target = _find_reset_xform_prim(prim)
        if target is None:
            if not prim.IsA(UsdGeom.Xformable):
                print(f"[CacheQC]   {variant_key}: not xformable and no resetXformStack "
                      "descendant - skipping")
                continue
            target = prim

        print(f"[CacheQC]   {variant_key}: target prim {target.GetPath().pathString}")
        if load_transform_data_to_usd_prim(target, control_data, start_frame=start_frame):
            applied += 1
        else:
            print(f"[CacheQC]   {variant_key}: failed to apply the transform to "
                  f"{target.GetPath().pathString}")

    return applied


# ---------------------------------------------------------------------------
# STAGING
# ---------------------------------------------------------------------------

def _find_staged_proxy_shape(master_usd):
    """Locate the mayaUsdProxyShape that was just created for master_usd.

    animx_pipeline_utils.stage_usd_file_in_maya returns None, so the node has to
    be resolved here: prefer the selection it leaves behind, then fall back to
    matching every proxy shape's filePath against the master (staging the same
    file twice uniquifies node names, so name-based lookup is unreliable).
    """
    import maya.cmds as cmds  # type: ignore

    for node in cmds.ls(sl=True) or []:
        shapes = cmds.listRelatives(node, shapes=True, type="mayaUsdProxyShape") or []
        if shapes:
            return shapes[0]
        if cmds.objectType(node) == "mayaUsdProxyShape":
            return node

    target = os.path.normpath(str(master_usd)).lower()
    matches = []
    for shape in cmds.ls(type="mayaUsdProxyShape") or []:
        try:
            path = cmds.getAttr(shape + ".filePath") or ""
        except Exception:
            continue
        if os.path.normpath(path).lower() == target:
            matches.append(shape)
    return matches[-1] if matches else None


def _is_under(path, root):
    """True if path lives inside root (both normalised, case-insensitive)."""
    try:
        return os.path.normcase(os.path.normpath(str(path))).startswith(
            os.path.normcase(os.path.normpath(str(root))) + os.sep
        )
    except (TypeError, ValueError):
        return False


def lock_stage_for_qc(stage, shot_path):
    """Make the staged master safe to poke at. Returns the locked layer identifiers.

    The proxy shape opens the CFX master as the stage's ROOT layer, so the default
    edit target IS the published master: hiding a prim or nudging a transform in
    the Outliner authors straight into the file lighting/CFX/FX consume, and
    Maya's "save USD edits back to USD files" would push it to the share. This is
    a QC tool - it must never be able to modify what it is inspecting.

    Two guards:
      1. Edit target -> the session layer. Every UFE edit, and this tool's own
         visibility/transform edits, land in memory and are never written to a
         file on the share.
      2. Every file-backed layer under {shot}/publish/ is set permission-to-edit
         and permission-to-save False, so an edit target switched by hand in the
         USD Layer Editor is refused outright instead of silently corrupting a
         publish.

    Asset-side layers (Assets/{asset}/publish/...) are deliberately left
    writable: they arrive through reference arcs, Outliner edits cannot reach them
    while the session layer is the target, and other Maya tools in the same
    session (e.g. the Env Variant Set Editor) legitimately edit them.

    The lock is not lifted when the window closes - a stale QC stage left in the
    scene must stay harmless. Call unlock_stage_layers() if a later tool in the
    same Maya session genuinely needs to write one of these files.
    """
    session_layer = stage.GetSessionLayer()
    stage.SetEditTarget(session_layer)

    publish_root = Path(shot_path) / "publish"
    locked = []
    for layer in stage.GetUsedLayers():
        if layer == session_layer or layer.anonymous:
            continue
        if not _is_under(layer.realPath or layer.identifier, publish_root):
            continue
        layer.SetPermissionToEdit(False)
        layer.SetPermissionToSave(False)
        locked.append(layer.identifier)

    print(f"[CacheQC] Read-only preview: edit target is the session layer, "
          f"{len(locked)} published layer(s) locked against edits.")
    return locked


def unlock_stage_layers(stage, shot_path):
    """Escape hatch: undo lock_stage_for_qc for this stage's published layers.

    Only needed when another tool in the same Maya session must write a file the
    QC preview locked. Editing published dept masters by hand from Maya is not a
    supported workflow - prefer re-publishing.
    """
    publish_root = Path(shot_path) / "publish"
    unlocked = []
    for layer in stage.GetUsedLayers():
        if layer.anonymous:
            continue
        if not _is_under(layer.realPath or layer.identifier, publish_root):
            continue
        layer.SetPermissionToEdit(True)
        layer.SetPermissionToSave(True)
        unlocked.append(layer.identifier)
    print(f"[CacheQC] Unlocked {len(unlocked)} published layer(s).")
    return unlocked


def _hide_environment(stage):
    """Hide /Shot/Environment for the preview (set dressing is heavy context).

    purpose=guide is always paired with visibility=invisible: guide alone still
    draws in Solaris. lock_stage_for_qc has pointed the edit target at the session
    layer by this point, so the opinion lives in memory only - nothing is written
    to the production share.
    """
    from pxr import UsdGeom  # type: ignore

    env_prim = stage.GetPrimAtPath("/Shot/Environment") if stage else None
    if not env_prim or not env_prim.IsValid() or not env_prim.IsA(UsdGeom.Imageable):
        return False
    try:
        imageable = UsdGeom.Imageable(env_prim)
        imageable.CreatePurposeAttr(UsdGeom.Tokens.guide)
        imageable.CreateVisibilityAttr(UsdGeom.Tokens.invisible)
        print("[CacheQC] /Shot/Environment set to purpose=guide, visibility=invisible")
        return True
    except Exception as e:
        print(f"[CacheQC] Could not hide /Shot/Environment: {e}")
        return False


def _report_camera(stage, camera_embedded):
    """Log which camera the master composes. Returns the camera prim path or None."""
    cameras_prim = stage.GetPrimAtPath("/Shot/Cameras") if stage else None
    if not cameras_prim or not cameras_prim.IsValid():
        print("[CacheQC] No /Shot/Cameras prim in the master.")
        return None
    children = [c for c in cameras_prim.GetChildren() if c.IsValid()]
    if not children:
        print("[CacheQC] /Shot/Cameras is empty.")
        return None
    path = children[0].GetPath().pathString
    source = "animated camera from the animation publish" if camera_embedded else "static layout camera"
    print(f"[CacheQC] Camera: {path} ({source})")
    return path


def stage_cfx_master(shot_path, hide_environment=True):
    """Stage the shot's CFX master in Maya exactly as downstream composes it.

    The stage is read-only by construction: lock_stage_for_qc points the edit
    target at the session layer and locks every published layer, so nothing an
    artist does in the viewport or Outliner can reach the files downstream reads.

    Args:
        shot_path: shot root.
        hide_environment: hide /Shot/Environment set dressing in the preview.

    Returns:
        dict with keys: master, stage_transform, proxy_shape, frame_range,
        flags, transforms_applied, camera, locked_layers.

    Raises:
        RuntimeError if the CFX master has not been built for this shot.
    """
    import maya.cmds as cmds  # type: ignore
    from anim_pipeline.utils.animx_pipeline_utils import stage_usd_file_in_maya

    shot_path = Path(shot_path)
    master = get_cfx_master_usd(shot_path)
    if not master:
        raise RuntimeError(
            f"No CFX master for {shot_path.name} at "
            f"publish/master/cfx/{shot_path.name}_cfx.usda.\n\n"
            "It is built on the first animation publish (and needs a published "
            "layout first)."
        )

    if not cmds.pluginInfo("mayaUsdPlugin", query=True, loaded=True):
        cmds.loadPlugin("mayaUsdPlugin")

    result = {
        "master": master,
        "stage_transform": None,
        "proxy_shape": None,
        "frame_range": None,
        "flags": read_master_embed_flags(master),
        "transforms_applied": 0,
        "camera": None,
        "locked_layers": [],
    }

    stage_usd_file_in_maya(master, stage_name=None)
    proxy_shape = _find_staged_proxy_shape(master)
    if not proxy_shape:
        raise RuntimeError(f"Could not find the proxy shape created for {master}")
    result["proxy_shape"] = proxy_shape
    parents = cmds.listRelatives(proxy_shape, parent=True) or []
    result["stage_transform"] = parents[0] if parents else None

    # Drive proxy shape Time with the Maya timeline so USD time samples evaluate
    # when scrubbing.
    if cmds.objExists("time1"):
        src, dst = "time1.outTime", f"{proxy_shape}.time"
        try:
            if not cmds.isConnected(src, dst):
                cmds.connectAttr(src, dst, force=True)
        except Exception as e:
            print(f"[CacheQC] Could not connect time to proxy: {e}")

    # Dept masters author no startTimeCode/endTimeCode, so stage_usd_file_in_maya
    # cannot set a usable range - resolve it from the stage_layout and set it here.
    frame_range = resolve_shot_frame_range(shot_path, master)
    result["frame_range"] = frame_range
    if frame_range:
        start, end = frame_range
        cmds.playbackOptions(animationStartTime=start, animationEndTime=end, min=start, max=end)
        cmds.currentTime(start)
        print(f"[CacheQC] Frame range: {start:.0f} - {end:.0f}")
    else:
        print("[CacheQC] Could not resolve a frame range for this shot - timeline left as is.")

    try:
        import mayaUsd.lib as mayaUsdLib  # type: ignore
        stage = mayaUsdLib.GetPrim(proxy_shape).GetStage()
    except Exception as e:
        print(f"[CacheQC] Could not get the USD stage: {e}")
        return result

    # Before ANY edit - including this tool's own - make the publish read-only and
    # redirect the edit target to the session layer.
    result["locked_layers"] = lock_stage_for_qc(stage, shot_path)

    if hide_environment:
        _hide_environment(stage)

    result["camera"] = _report_camera(stage, result["flags"].get("camera"))

    if result["flags"].get("transforms"):
        print("[CacheQC] Transforms are embedded in the master "
              "(publish/master/xform) - not re-applying the JSON. This is exactly "
              "what downstream composes.")
    else:
        applied = apply_transform_caches_to_master_stage(stage, shot_path)
        result["transforms_applied"] = applied
        print(f"[CacheQC] Master does not embed transforms - re-applied the cache "
              f"to {applied} prim(s) for the preview only.")

    return result


def gather_shot_master_with_cache(shot_path, apply_transform_caches=True):
    """Back-compat wrapper around stage_cfx_master.

    apply_transform_caches is ignored: whether the transform cache is re-applied
    is decided by the master's metalTransformsEmbedded flag, never by the caller.
    """
    return stage_cfx_master(shot_path)
