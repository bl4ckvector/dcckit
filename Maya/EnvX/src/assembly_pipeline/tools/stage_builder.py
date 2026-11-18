"""
stage_builder.py — build and read the live Maya USD stage the artist lays out in.

Runs inside Maya. All DCC imports are lazy (module level would crash any
headless import of the package, including the tests).

Workflow this backs
-------------------
1. The tool creates an in-memory USD stage holding /{env}/geo.
2. Each picked prop becomes an instanceable Xform under /geo referencing the
   prop's master USD with a modelVariant selection. A picked ENV is placed the
   same way but un-instanced — see core.assembly.is_nested_env.
3. The artist moves the props with Maya's normal manipulators.
4. Release reads the xform ops back off each prim and writes the assembly.

The stage is backed by a real .usda in the artist's work area, NOT an anonymous
in-memory layer. This matters: mayaUsd's save options include "Save the Maya
scene file only (USD edits will not be saved)", under which an anonymous layer's
contents are discarded on save. Reopening then gives a proxy shape with an empty
stage — the layout is gone, and toggling Load Payload cannot bring it back
because there are no prims to load. A file-backed layer that EnvX saves
after every edit survives that regardless of the artist's save preference.

References are authored as ABSOLUTE paths while in Maya so they resolve
identically wherever the work layer lives; core.assembly rewrites them as
relative paths at release time.
"""

from __future__ import annotations

import os
from dataclasses import replace
from pathlib import Path
from typing import List, Optional, Tuple

from ..core import discovery as _discovery
from ..core import variants as _variants
from ..core.assembly import (
    GEO_SCOPE,
    LOOKDEV_VARIANT_SET,
    MODEL_VARIANT_SET,
    AssemblyElement,
    is_nested_env,
    read_assembly,
    write_assembly,
)

PROXY_SHAPE_TYPE = "mayaUsdProxyShape"


class StageError(RuntimeError):
    """Raised when the Maya USD stage cannot be created or read."""


# ---------------------------------------------------------------------------
# Lazy DCC imports
# ---------------------------------------------------------------------------

def _cmds():
    import maya.cmds as cmds  # type: ignore
    return cmds


def _usd():
    from pxr import Gf, Sdf, Usd, UsdGeom  # type: ignore
    return Gf, Sdf, Usd, UsdGeom


def _mayausd():
    import mayaUsd.ufe  # type: ignore
    return mayaUsd


def ensure_plugin() -> None:
    """Load mayaUsdPlugin if it is not already loaded."""
    cmds = _cmds()
    if not cmds.pluginInfo("mayaUsdPlugin", query=True, loaded=True):
        try:
            cmds.loadPlugin("mayaUsdPlugin")
        except Exception as exc:  # pragma: no cover - Maya only
            raise StageError(f"Could not load mayaUsdPlugin: {exc}") from exc


# ---------------------------------------------------------------------------
# Stage lifecycle
# ---------------------------------------------------------------------------

def stage_node_name(asset: str) -> str:
    """Return the transform name used for an asset's assembly stage."""
    return f"{asset}_assembly_stage"


def find_stage_shape(asset: str) -> Optional[str]:
    """Return the proxy shape holding this asset's assembly stage, or None.

    Looked up by transform name first, then by which work layer each proxy shape
    in the scene is pointed at. The second pass matters because the layer file is
    what actually identifies an assembly stage: a shape whose transform was
    renamed, re-parented or never renamed at all is still that asset's stage, and
    missing it would create a *second* proxy shape over the same file-backed
    layer — every prim in the assembly would then appear twice in the viewport.
    """
    cmds = _cmds()

    transform = stage_node_name(asset)
    if cmds.objExists(transform):
        shapes = cmds.listRelatives(transform, shapes=True, fullPath=True) or []
        for shape in shapes:
            if cmds.nodeType(shape) == PROXY_SHAPE_TYPE:
                return shape

    return _find_shape_by_layer(asset)


def _normalised(path) -> str:
    """Spell a path the one way filePath comparisons can rely on."""
    return os.path.normcase(os.path.normpath(str(path)))


def _find_shape_by_layer(asset: str) -> Optional[str]:
    """Return any proxy shape already pointed at one of this asset's work layers.

    Any of them: the main layer or a derived variant's. A stage switched to a
    variant layer is still the asset's one stage.
    """
    cmds = _cmds()

    try:
        main_layer = assembly_layer_path(asset)
    except StageError:
        # No scene and no JOB_PATH — there is no layer to match against.
        return None

    for shape in cmds.ls(type=PROXY_SHAPE_TYPE, long=True) or []:
        try:
            file_path = cmds.getAttr(shape + ".filePath")
        except Exception:
            continue
        if file_path and _work_variant_of(asset, file_path, main_layer)[0]:
            return shape
    return None


#: Folder names that mark a path as immutable production data. The work layer
#: must never land inside one — it is EnvX's scratch, rewritten on every edit.
PROTECTED_FOLDERS = ("release", "publish")


def _is_protected(path) -> bool:
    """True when `path` sits anywhere inside a release/ or publish/ folder."""
    return any(part.lower() in PROTECTED_FOLDERS for part in Path(path).parts)


def _work_area_layer_path(asset: str, scene: str) -> Path:
    """The artist's own work area under JOB_PATH — the fallback placement."""
    job_path = os.environ.get("JOB_PATH") or ""
    if not job_path:
        why = (
            f"the Maya scene is inside a released folder ({Path(scene).parent})"
            if scene else "the Maya scene is unsaved"
        )
        raise StageError(
            "Cannot decide where to put the assembly work layer: "
            f"{why} and JOB_PATH is not set. Save the scene into your work area "
            "first."
        )
    user = os.environ.get("USER") or os.environ.get("USERNAME") or "unknown"
    user = "".join(c if c.isalnum() else "_" for c in user)
    return Path(job_path) / "maya" / user / f"{asset}_assembly.usda"


def assembly_layer_path(asset: str) -> Path:
    """Return the on-disk work layer backing an asset's assembly stage.

    Beside the current Maya scene when it has been saved — the same placement
    METAL's functions.create_usd_stage() uses for layout stages — otherwise in
    the artist's work area under JOB_PATH.

    Never beside a scene that lives in a release/ or publish/ folder, and that
    exception is not tidiness. The EnvX publisher saves the released scene INTO
    `env/release/{variant}/v###/`, so opening it and building a stage dropped
    `{asset}_assembly.usda` right next to the real `{asset}_env.usda`. The
    release then held two USDs, METAL's publish took the alphabetically-first,
    and `_assembly` beats `_env`: three envColosseum publishes shipped a work
    layer of absolute `//zasbgrstr006/...` references instead of the release's
    relative ones. `env_variant_publishes` looks for `{asset}_env.usda` by name,
    found nothing, and the asset never got a master — so it could not be
    gathered into a shot or nested in another assembly at all.

    METAL now selects the release USD by name rather than by directory order, so
    neither side alone reproduces it. This side stops the stray existing.
    """
    cmds = _cmds()

    scene = cmds.file(query=True, sceneName=True) or ""
    if scene and not _is_protected(Path(scene).parent):
        return Path(scene).parent / f"{asset}_assembly.usda"

    return _work_area_layer_path(asset, scene)


def _ensure_layer_file(asset: str, layer_path: Path) -> Path:
    """Create the work layer on disk if it does not exist yet."""
    if layer_path.is_file():
        return layer_path

    _, Sdf, _, _ = _usd()
    layer_path.parent.mkdir(parents=True, exist_ok=True)

    layer = Sdf.Layer.CreateNew(str(layer_path).replace("\\", "/"))
    if layer is None:
        raise StageError(f"Could not create the assembly work layer: {layer_path}")

    layer.defaultPrim = asset
    root_spec = Sdf.PrimSpec(layer, asset, Sdf.SpecifierDef, "Xform")
    Sdf.PrimSpec(root_spec, GEO_SCOPE, Sdf.SpecifierDef, "Scope")
    layer.Save()
    return layer_path


def create_stage(asset: str, layer_path: Optional[Path] = None) -> str:
    """Create a file-backed USD stage for an asset's assembly.

    `layer_path` defaults to the main work layer; a derived variant passes its own.

    Returns the proxy shape's full DAG path.

    A proxy shape pointed at a real .usda, rather than mayaUsd's
    "stage with new layer" (which is anonymous and in-memory). See the module
    docstring for why that distinction decides whether an artist's layout
    survives a save/reopen.
    """
    ensure_plugin()
    cmds = _cmds()

    layer_path = _ensure_layer_file(asset, layer_path or assembly_layer_path(asset))

    transform_name = stage_node_name(asset)
    shape = cmds.createNode(
        PROXY_SHAPE_TYPE, skipSelect=True, name=f"{transform_name}Shape"
    )
    # Without this the stage does not follow Maya's timeline.
    try:
        cmds.connectAttr("time1.outTime", shape + ".time")
    except Exception as exc:
        print(f"[EnvX] Could not connect time to the stage: {exc}")

    cmds.setAttr(
        shape + ".filePath", str(layer_path).replace("\\", "/"), type="string"
    )

    shape = _home_shape_under(shape, transform_name)

    print(f"[EnvX] Assembly stage backed by: {layer_path}")
    return shape


def _short_name(dag_path: str) -> str:
    """Return the node name at the end of a DAG path."""
    return str(dag_path).rsplit("|", 1)[-1]


def _proxy_shape_under(transform: str) -> Optional[str]:
    """Return the proxy shape parented under a transform, or None."""
    cmds = _cmds()
    for candidate in cmds.listRelatives(transform, shapes=True, fullPath=True) or []:
        if cmds.nodeType(candidate) == PROXY_SHAPE_TYPE:
            return candidate
    return None


def _home_shape_under(shape: str, transform_name: str) -> str:
    """Put a freshly created proxy shape under `transform_name`.

    find_stage_shape() looks the stage up by this transform name, so a shape left
    parented to Maya's auto-named transform is a stage nothing can find again —
    the next Add to Stage would build yet another one over the same work layer,
    compounding the assembly into two, three, four copies of itself.

    The awkward case is a transform that already holds the name but carries no
    proxy shape (usually a leftover after someone deleted just the shape). The
    new shape is re-parented under it rather than orphaned beside it.
    """
    cmds = _cmds()

    parents = cmds.listRelatives(shape, parent=True, fullPath=True) or []
    if not parents:
        return cmds.ls(shape, long=True)[0]

    auto_transform = parents[0]

    # createNode names a shape's auto-created parent by stripping a trailing
    # "Shape", so in a fresh scene the transform arrives already called
    # transform_name and there is nothing to do. Falling through would make
    # objExists() report the name as taken by "something else" and re-parent the
    # shape under the parent it already has — which Maya does not treat as a
    # no-op: it warns "already a child of the parent" and then raises
    # `Maya command error`, aborting every stage creation in a blank scene.
    if _short_name(auto_transform) == transform_name:
        return _proxy_shape_under(auto_transform) or cmds.ls(shape, long=True)[0]

    if not cmds.objExists(transform_name):
        transform = cmds.rename(auto_transform, transform_name)
        return cmds.listRelatives(transform, shapes=True, fullPath=True)[0]

    taken = cmds.ls(transform_name, long=True, type="transform") or []
    if not taken:
        # The name belongs to something that cannot hold a shape. Renaming would
        # let Maya uniquify it into a name the lookup misses, so refuse loudly
        # rather than build an unfindable stage.
        cmds.delete(auto_transform)
        raise StageError(
            f"'{transform_name}' already exists and is not a transform, so the "
            f"assembly stage cannot be created under its expected name. Rename "
            f"or delete that node and try again."
        )

    moved = cmds.parent(shape, taken[0], shape=True, relative=True)[0]
    cmds.delete(auto_transform)
    return cmds.ls(moved, long=True)[0]


def pending_layer_elements(asset: str) -> List[AssemblyElement]:
    """Elements sitting in the asset's work layer with no live stage to show them.

    A work layer is file-backed and outlives the Maya scene that wrote it, so
    reopening (or starting a new scene in the same folder) leaves the layout on
    disk with no proxy shape in the scene. Reading the layer directly is what
    lets the UI show that content instead of an empty assembly — an empty
    assembly reads as "nothing here yet", and the artist re-adds props that are
    already placed, ending up with two of everything.

    Returns [] when a stage is already live (the stage is the truth then), when
    no layer has been written yet, or when the layer cannot be read.
    """
    if find_stage_shape(asset) is not None:
        return []

    try:
        layer_path = assembly_layer_path(asset)
    except StageError:
        return []

    if not layer_path.is_file():
        return []

    try:
        _, elements = read_assembly(layer_path)
    except Exception as exc:
        print(f"[EnvX] Could not read the existing work layer {layer_path}: {exc}")
        return []
    return elements


def save_stage(stage) -> bool:
    """Persist the stage's root layer to disk.

    Called after every tool-driven edit so the layout is never held only in
    memory. Without this, mayaUsd's "Save the Maya scene file only (USD edits
    will not be saved)" option silently discards the artist's work.

    Returns False (with a warning) when the root layer is anonymous — which
    happens for stages created before EnvX became file-backed.
    """
    cmds = _cmds()
    try:
        root_layer = stage.GetRootLayer()
        if root_layer.anonymous:
            cmds.warning(
                "This assembly stage has an anonymous root layer, so its layout "
                "cannot be saved to disk and will be lost unless Maya's USD save "
                "option is 'Save all edits (including USD) to the Maya scene "
                "file'. Rebuild the stage with EnvX to get a file-backed one."
            )
            return False
        root_layer.Save()
        return True
    except Exception as exc:
        cmds.warning(f"Could not save the assembly work layer: {exc}")
        return False


# ---------------------------------------------------------------------------
# Derived-variant work layers
# ---------------------------------------------------------------------------
#
# A trimmed variant (envMarket BvA = AvA minus some props) is laid out in its
# own work layer, `{asset}_{variant}_assembly.usda`, beside the main one. The
# asset keeps ONE proxy shape; switching variants repoints its filePath. Each
# variant layer records its lineage in customLayerData (core.variants), which is
# what the release guard and Rebase read.

_WORK_LAYER_SUFFIX = "_assembly.usda"


def variant_layer_path(asset: str, variant: Optional[str]) -> Path:
    """The work layer for a derived variant, or the main one for None."""
    main_layer = assembly_layer_path(asset)
    if not variant:
        return main_layer
    return main_layer.with_name(f"{asset}_{variant}{_WORK_LAYER_SUFFIX}")


def _work_variant_of(asset: str, file_path, main_layer: Path) -> Tuple[bool, Optional[str]]:
    """(is one of this asset's work layers, its variant or None for the main one)."""
    path = Path(file_path)
    if _normalised(path.parent) != _normalised(main_layer.parent):
        return False, None
    if _normalised(path) == _normalised(main_layer):
        return True, None
    name = path.name
    prefix = f"{asset}_"
    if name.startswith(prefix) and name.endswith(_WORK_LAYER_SUFFIX):
        variant = name[len(prefix):-len(_WORK_LAYER_SUFFIX)]
        if variant:
            return True, variant
    return False, None


def list_work_variants(asset: str) -> List[str]:
    """Derived variants with a work layer beside the main one, sorted."""
    try:
        main_layer = assembly_layer_path(asset)
    except StageError:
        return []
    if not main_layer.parent.is_dir():
        return []
    found = []
    for candidate in main_layer.parent.glob(f"{asset}_*{_WORK_LAYER_SUFFIX}"):
        is_ours, variant = _work_variant_of(asset, candidate, main_layer)
        if is_ours and variant:
            found.append(variant)
    return sorted(found)


def current_work_variant(asset: str) -> Optional[str]:
    """The derived variant the live stage is on, or None (main layer / no stage)."""
    shape = find_stage_shape(asset)
    if shape is None:
        return None
    try:
        file_path = _cmds().getAttr(shape + ".filePath")
        main_layer = assembly_layer_path(asset)
    except Exception:
        return None
    return _work_variant_of(asset, file_path or "", main_layer)[1]


def stage_lineage(stage) -> Optional[_variants.VariantLineage]:
    """The derived-variant lineage of the stage's work layer, or None."""
    return _variants.lineage_from_layer_data(stage.GetRootLayer().customLayerData)


def set_stage_lineage(stage, lineage: _variants.VariantLineage) -> None:
    root_layer = stage.GetRootLayer()
    data = dict(root_layer.customLayerData)
    data[_variants.LINEAGE_KEY] = lineage.to_layer_data()
    root_layer.customLayerData = data


def create_variant_layer(
    asset: str, lineage: _variants.VariantLineage, seed_usda
) -> Path:
    """Write a derived variant's work layer, seeded from a released assembly.

    Written straight to disk with Sdf (no live stage needed), with absolute
    references like every work layer. Refuses to overwrite: an existing variant
    layer holds the artist's pruning, and the UI switches to it instead.
    """
    path = variant_layer_path(asset, lineage.variant)
    if path.exists():
        raise StageError(
            f"Variant '{lineage.variant}' already has a work layer: {path}"
        )
    _, elements = read_assembly(seed_usda)
    write_assembly(
        path,
        asset,
        elements,
        absolute_refs=True,
        layer_data={_variants.LINEAGE_KEY: lineage.to_layer_data()},
    )
    return path


def switch_work_layer(asset: str, variant: Optional[str]) -> str:
    """Point the asset's stage at a variant's work layer (None = main layer).

    Saves the layer being left first, so switching never drops an edit. Creates
    the stage if the scene has none. Returns the proxy shape.
    """
    path = variant_layer_path(asset, variant)
    if variant is None:
        _ensure_layer_file(asset, path)
    elif not path.is_file():
        raise StageError(f"Variant '{variant}' has no work layer: {path}")

    shape = find_stage_shape(asset)
    if shape is None:
        return create_stage(asset, layer_path=path)

    save_stage(get_stage(shape))
    _cmds().setAttr(shape + ".filePath", str(path).replace("\\", "/"), type="string")
    print(f"[EnvX] Assembly stage now backed by: {path}")
    return shape


def rebase_stage(stage, asset: str, base_usda) -> Tuple[int, List[str]]:
    """Rebuild a derived variant's stage on a newer release of its base.

    See core.variants.rebase_elements for the rule. Returns (element count,
    pruned names the new base no longer has).
    """
    lineage = stage_lineage(stage)
    if lineage is None:
        raise StageError("This work layer is not a derived variant - nothing to rebase.")

    _, base_elements = read_assembly(base_usda)
    rebased, lost = _variants.rebase_elements(
        base_elements, list_elements(stage, asset)
    )
    count = load_elements(stage, asset, rebased)
    _, version = _variants.release_identity(base_usda)
    set_stage_lineage(stage, replace(lineage, base_version=version))
    save_stage(stage)
    return count, lost


def find_or_create_stage(asset: str) -> str:
    """Return the asset's assembly proxy shape, creating the stage if needed."""
    existing = find_stage_shape(asset)
    if existing:
        ensure_plugin()
        return existing
    return create_stage(asset)


def get_stage(shape: str):
    """Return the Usd.Stage for a proxy shape.

    mayaUsd.ufe.getStage() wants a UFE path string, which for a proxy shape is
    its full DAG path (`|transform|shape`) — the same form METAL's
    functions.py builds by hand. Short names are normalised here so callers do
    not have to care which they hold.
    """
    ensure_plugin()
    cmds = _cmds()
    mayaUsd = _mayausd()

    full = cmds.ls(shape, long=True)
    ufe_path = full[0] if full else shape

    stage = mayaUsd.ufe.getStage(ufe_path)
    if stage is None:
        raise StageError(
            f"No USD stage on '{ufe_path}'. The proxy shape exists but mayaUsd "
            f"returned no stage for it."
        )
    return stage


def ensure_hierarchy(stage, root_prim: str):
    """Ensure /{root_prim} (Xform) and /{root_prim}/geo (Scope) exist.

    Returns the geo prim.
    """
    _, _, _, UsdGeom = _usd()

    root_path = f"/{root_prim}"
    geo_path = f"{root_path}/{GEO_SCOPE}"

    if not stage.GetPrimAtPath(root_path).IsValid():
        UsdGeom.Xform.Define(stage, root_path)
    stage.SetDefaultPrim(stage.GetPrimAtPath(root_path))

    geo_prim = stage.GetPrimAtPath(geo_path)
    if not geo_prim.IsValid():
        UsdGeom.Scope.Define(stage, geo_path)
        geo_prim = stage.GetPrimAtPath(geo_path)
    return geo_prim


# ---------------------------------------------------------------------------
# Elements
# ---------------------------------------------------------------------------

def existing_prim_names(stage, root_prim: str) -> List[str]:
    """Return the names of prims currently under /{root_prim}/geo."""
    geo_prim = stage.GetPrimAtPath(f"/{root_prim}/{GEO_SCOPE}")
    if not geo_prim.IsValid():
        return []
    # Pruned (inactive) elements still own their names.
    return [child.GetName() for child in geo_prim.GetAllChildren()]


def add_element(
    stage,
    root_prim: str,
    asset_name: str,
    master_usda,
    model_variant: str = "",
    prim_name: str = "",
) -> str:
    """Add one referenced element under /{root_prim}/geo.

    Instanceable when the element is a component, un-instanced when it is itself
    an env assembly (core.assembly.is_nested_env).

    `prim_name` keeps a known name (loading a release) when it is free; prune
    lists and Rebase match elements by name, so renumbering propJug2 into
    propJug1 on load would prune the wrong copy.

    Returns the prim name that was created.
    """
    from ..core.assembly import unique_prim_name

    Gf, Sdf, _, UsdGeom = _usd()
    ensure_hierarchy(stage, root_prim)

    taken = existing_prim_names(stage, root_prim)
    if not prim_name or prim_name in taken:
        prim_name = unique_prim_name(asset_name, taken)
    prim_path = f"/{root_prim}/{GEO_SCOPE}/{prim_name}"

    xform = UsdGeom.Xform.Define(stage, prim_path)
    prim = xform.GetPrim()

    # Absolute while in Maya; core.assembly relativises on release.
    asset_path = str(Path(master_usda)).replace("\\", "/")
    prim.GetReferences().AddReference(
        Sdf.Reference(asset_path, Sdf.Path(f"/{asset_name}"))
    )

    if model_variant:
        _set_variant_selection(stage, prim, model_variant)
        _apply_paired_lookdev(stage, prim, asset_path, model_variant)

    # Author an explicit identity stack so the artist has manipulable ops and the
    # release reads real values rather than falling back to defaults.
    #
    # Clear first: if the referenced master happens to declare its own xform ops,
    # the composed order would already be non-empty and AddTranslateOp would stack
    # onto it, producing something the assembly format cannot represent.
    if xform.GetOrderedXformOps():
        xform.ClearXformOpOrder()
    xform.AddTranslateOp().Set(Gf.Vec3d(0.0, 0.0, 0.0))
    xform.AddRotateXYZOp().Set(Gf.Vec3f(0.0, 0.0, 0.0))
    xform.AddScaleOp().Set(Gf.Vec3f(1.0, 1.0, 1.0))

    # A nested env is placed un-instanced so its props stay overridable
    # downstream; see core.assembly.is_nested_env for why that costs nothing.
    prim.SetInstanceable(not is_nested_env(master_usda))
    return prim_name


def _set_variant_selection(
    stage, prim, variant: str, set_name: str = MODEL_VARIANT_SET
) -> None:
    """Select a variant, falling back to authoring the spec directly.

    The Usd path needs the variantSet to have composed in, which it will not have
    when the referenced master is unreachable. Authoring the selection on the
    edit target's prim spec still records the artist's intent so the released
    assembly is correct once the master resolves.
    """
    variant_sets = prim.GetVariantSets()
    if variant_sets.HasVariantSet(set_name):
        variant_sets.GetVariantSet(set_name).SetVariantSelection(variant)
        return

    layer = stage.GetEditTarget().GetLayer()
    prim_spec = layer.GetPrimAtPath(prim.GetPath())
    if prim_spec is not None:
        prim_spec.variantSelections[set_name] = variant


def _apply_paired_lookdev(stage, prim, master_usda: str, model_variant: str) -> None:
    """Select the look authored against model_variant, in the viewport too.

    The release funnel pairs these anyway, but doing it here as well means the
    artist sees the look they are actually publishing. Without it, placing a B
    model would show A's look while assembling and something else after release.
    """
    if not model_variant:
        return
    if not master_usda:
        _, master_usda = _reference_of(prim)
    if not master_usda:
        return
    lookdev = _discovery.paired_lookdev_variant(master_usda, model_variant)
    if lookdev:
        _set_variant_selection(stage, prim, lookdev, LOOKDEV_VARIANT_SET)


def set_element_variant(stage, root_prim: str, prim_name: str, model_variant: str) -> None:
    """Change the modelVariant selection on an existing element."""
    prim = stage.GetPrimAtPath(f"/{root_prim}/{GEO_SCOPE}/{prim_name}")
    if not prim.IsValid():
        raise StageError(f"No element prim named '{prim_name}'.")
    _set_variant_selection(stage, prim, model_variant)
    _apply_paired_lookdev(stage, prim, "", model_variant)


def set_element_active(stage, root_prim: str, prim_name: str, active: bool) -> None:
    """Prune (deactivate) or restore an element.

    Pruning is `active = false`: the prim stays in the layer, so a derived
    variant's release records what it dropped and Rebase can carry it forward,
    but nothing under it is composed — downstream it costs nothing.
    """
    prim = stage.GetPrimAtPath(f"/{root_prim}/{GEO_SCOPE}/{prim_name}")
    if not prim.IsValid():
        raise StageError(f"No element prim named '{prim_name}'.")
    prim.SetActive(bool(active))


def remove_element(stage, root_prim: str, prim_name: str) -> None:
    """Remove an element prim from the stage."""
    prim_path = f"/{root_prim}/{GEO_SCOPE}/{prim_name}"
    if stage.GetPrimAtPath(prim_path).IsValid():
        stage.RemovePrim(prim_path)


def _decompose_matrix(matrix):
    """Return (translate, rotateXYZ_degrees, scale) from a Gf.Matrix4d."""
    Gf, _, _, _ = _usd()
    transform = Gf.Transform(matrix)
    translation = transform.GetTranslation()
    scale = transform.GetScale()
    rotation = transform.GetRotation().Decompose(
        Gf.Vec3d(1, 0, 0), Gf.Vec3d(0, 1, 0), Gf.Vec3d(0, 0, 1)
    )
    return (
        (translation[0], translation[1], translation[2]),
        (rotation[0], rotation[1], rotation[2]),
        (scale[0], scale[1], scale[2]),
    )


def read_xform(prim):
    """Return (translate, rotate, scale) from a prim's ordered xform ops.

    Reads through GetOrderedXformOps rather than fixed attribute names because
    Maya's manipulators do not always author the same op set — a matrix op or a
    non-XYZ rotation order both show up in practice.
    """
    _, _, _, UsdGeom = _usd()

    translate = (0.0, 0.0, 0.0)
    rotate = (0.0, 0.0, 0.0)
    scale = (1.0, 1.0, 1.0)

    xformable = UsdGeom.Xformable(prim)
    if not xformable:
        return translate, rotate, scale

    unsupported = []
    for op in xformable.GetOrderedXformOps():
        value = op.Get()
        if value is None:
            continue
        op_type = op.GetOpType()

        if op_type == UsdGeom.XformOp.TypeTranslate:
            translate = (float(value[0]), float(value[1]), float(value[2]))
        elif op_type == UsdGeom.XformOp.TypeScale:
            scale = (float(value[0]), float(value[1]), float(value[2]))
        elif op_type == UsdGeom.XformOp.TypeRotateXYZ:
            rotate = (float(value[0]), float(value[1]), float(value[2]))
        elif op_type == UsdGeom.XformOp.TypeTransform:
            translate, rotate, scale = _decompose_matrix(value)
        elif op_type in (
            UsdGeom.XformOp.TypeRotateXZY,
            UsdGeom.XformOp.TypeRotateYXZ,
            UsdGeom.XformOp.TypeRotateYZX,
            UsdGeom.XformOp.TypeRotateZXY,
            UsdGeom.XformOp.TypeRotateZYX,
        ):
            # The assembly format only carries rotateXYZ. Take the values so the
            # rotation is not silently lost, but say so — the order differs.
            rotate = (float(value[0]), float(value[1]), float(value[2]))
            unsupported.append(str(op.GetOpName()))
        elif op_type != UsdGeom.XformOp.TypeInvalid:
            unsupported.append(str(op.GetOpName()))

    if unsupported:
        _cmds().warning(
            f"{prim.GetPath()}: xform ops {unsupported} are not representable in "
            f"the env assembly format (which stores translate/rotateXYZ/scale). "
            f"Values were taken as-is; verify the released placement."
        )
    return translate, rotate, scale


def list_elements(stage, root_prim: str) -> List[AssemblyElement]:
    """Read every element under /{root_prim}/geo back out of the live stage."""
    geo_prim = stage.GetPrimAtPath(f"/{root_prim}/{GEO_SCOPE}")
    if not geo_prim.IsValid():
        return []

    elements: List[AssemblyElement] = []
    # GetAllChildren, not GetChildren: the default predicate skips inactive
    # prims, and a pruned element must reach the release as `active = false`
    # rather than vanish from it — Rebase and downstream both need it there.
    for prim in geo_prim.GetAllChildren():
        asset_name, master_usda = _reference_of(prim)
        if not master_usda:
            continue

        variant_sets = prim.GetVariantSets()
        model_variant = ""
        if variant_sets.HasVariantSet(MODEL_VARIANT_SET):
            model_variant = variant_sets.GetVariantSet(
                MODEL_VARIANT_SET
            ).GetVariantSelection()
        if not model_variant:
            model_variant = _authored_variant_selection(stage, prim)

        # Read back rather than re-derive: an element placed with a deliberate
        # look must keep it across an edit/re-release cycle. Empty is normal —
        # publisher.pair_lookdev_variants() fills it in before writing.
        lookdev_variant = ""
        if variant_sets.HasVariantSet(LOOKDEV_VARIANT_SET):
            lookdev_variant = variant_sets.GetVariantSet(
                LOOKDEV_VARIANT_SET
            ).GetVariantSelection()
        if not lookdev_variant:
            lookdev_variant = _authored_variant_selection(
                stage, prim, LOOKDEV_VARIANT_SET
            )

        translate, rotate, scale = read_xform(prim)

        elements.append(
            AssemblyElement(
                prim_name=prim.GetName(),
                asset_name=asset_name,
                master_usda=master_usda,
                model_variant=model_variant,
                lookdev_variant=lookdev_variant,
                translate=translate,
                rotate=rotate,
                scale=scale,
                visible=_is_visible(prim),
                active=prim.IsActive(),
            )
        )
    return elements


def _authored_variant_selection(stage, prim, set_name: str = MODEL_VARIANT_SET) -> str:
    """Read a variant selection straight off the layer stack."""
    for layer in stage.GetLayerStack():
        prim_spec = layer.GetPrimAtPath(prim.GetPath())
        if prim_spec is None:
            continue
        selection = prim_spec.variantSelections.get(set_name)
        if selection:
            return selection
    return ""


def _is_visible(prim) -> bool:
    _, _, _, UsdGeom = _usd()
    imageable = UsdGeom.Imageable(prim)
    if not imageable:
        return True
    attr = imageable.GetVisibilityAttr()
    if not attr or not attr.HasAuthoredValue():
        return True
    return attr.Get() != UsdGeom.Tokens.invisible


def _reference_of(prim):
    """Return (asset_name, absolute_master_path) for a referenced element prim."""
    _, Sdf, Usd, _ = _usd()

    stack = prim.GetPrimStack()
    for prim_spec in stack:
        ref_list = prim_spec.referenceList
        for items in (
            ref_list.prependedItems,
            ref_list.explicitItems,
            ref_list.appendedItems,
            ref_list.addedItems,
        ):
            for reference in items:
                asset_path = reference.assetPath
                if not asset_path:
                    continue
                prim_path = str(getattr(reference, "primPath", "") or "")
                if prim_path:
                    asset_name = prim_path.lstrip("/").split("/")[0]
                else:
                    stem = Path(asset_path).stem
                    asset_name = (
                        stem[: -len("_master")] if stem.endswith("_master") else stem
                    )
                return asset_name, asset_path
    return "", ""


def load_elements(stage, root_prim: str, elements) -> int:
    """Replace the stage's geo contents with the given elements.

    Used by "Load Existing" so a released assembly can be reopened and edited.
    Returns the number of elements added.
    """
    Gf, _, _, UsdGeom = _usd()

    geo_path = f"/{root_prim}/{GEO_SCOPE}"
    if stage.GetPrimAtPath(geo_path).IsValid():
        stage.RemovePrim(geo_path)
    ensure_hierarchy(stage, root_prim)

    count = 0
    for element in elements:
        prim_name = add_element(
            stage,
            root_prim,
            element.asset_name,
            element.master_usda,
            element.model_variant,
            prim_name=element.prim_name,
        )
        prim = stage.GetPrimAtPath(f"{geo_path}/{prim_name}")
        xformable = UsdGeom.Xformable(prim)
        for op in xformable.GetOrderedXformOps():
            op_type = op.GetOpType()
            if op_type == UsdGeom.XformOp.TypeTranslate:
                op.Set(Gf.Vec3d(*element.translate))
            elif op_type == UsdGeom.XformOp.TypeRotateXYZ:
                op.Set(Gf.Vec3f(*element.rotate))
            elif op_type == UsdGeom.XformOp.TypeScale:
                op.Set(Gf.Vec3f(*element.scale))
        if not element.visible:
            UsdGeom.Imageable(prim).MakeInvisible()
        # Last: an inactive prim still takes opinions, but deactivating first
        # would hide it from anything above that walks the default predicate.
        if not element.active:
            prim.SetActive(False)
        count += 1
    return count


def select_element(shape: str, root_prim: str, prim_name: str) -> None:
    """Select an element prim in Maya so the artist can manipulate it."""
    cmds = _cmds()
    ufe_path = f"{shape},/{root_prim}/{GEO_SCOPE}/{prim_name}"
    try:
        cmds.select(ufe_path, replace=True)
    except Exception as exc:  # pragma: no cover - Maya only
        cmds.warning(f"Could not select '{ufe_path}': {exc}")
