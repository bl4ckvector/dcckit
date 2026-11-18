"""
assembly.py — read and write the env assembly USD + sidecar manifest.

Qt-free and Maya-free.

The format is fixed by METAL's EnvX plugin so both tools are interchangeable
readers and writers of one file:

    #usda 1.0
    (
        defaultPrim = "envColosseum"
    )

    def Xform "envColosseum"
    {
        float3 xformOp:rotateXYZ
        float3 xformOp:scale
        double3 xformOp:translate
        uniform token[] xformOpOrder = ["xformOp:translate", "xformOp:rotateXYZ", "xformOp:scale"]

        def Scope "geo"
        {
            def Xform "propChair" (
                instanceable = true
                prepend references = @../../../../../propChair/publish/master/propChair_master.usda@</propChair>
                variants = {
                    string lookdevVariant = "AvA"
                    string modelVariant = "AvA"
                }
            )
            {
                float3 xformOp:rotateXYZ = (0, 0, 0)
                float3 xformOp:scale = (1, 1, 1)
                double3 xformOp:translate = (0, 0, 0)
                uniform token[] xformOpOrder = ["xformOp:translate", "xformOp:rotateXYZ", "xformOp:scale"]
            }
        }
    }

Authoring goes through the Sdf API rather than Usd.Stage on purpose: Sdf writes
the layer without resolving the references, so an assembly can be written (and
tested) when the referenced masters are unreachable — an offline artist, a
partial local mirror, or a unit test with no show on disk.

Note that the root Xform's three ops are declared with no value. That is EnvX's
output and it is deliberate: the assembly root carries an *overridable* xform
stack for downstream shot layout, not an opinion of its own.

`instanceable = true` above is the COMPONENT case. An element that is itself an
env assembly is written without it — see is_nested_env for why instancing one
locks every prop inside it against being pruned or hidden downstream.

Both variant selections are authored together. METAL's EnvX plugin and older
releases of this tool wrote only modelVariant, which composes the referenced master's
default look — fine for the A model, wrong for any other, because a lookdev's
bindings target one model variant's prim paths. Assemblies written before this
are repaired downstream by METAL's env asset master, which fills in the pairing
for any element that lacks one; reading such a file here still works and simply
reports an empty lookdev_variant.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

try:
    from pxr import Gf, Sdf, Vt  # type: ignore
except Exception:  # pragma: no cover - exercised only where USD is absent
    Gf = Sdf = Vt = None  # type: ignore[assignment]

from . import paths as _paths

GEO_SCOPE = "geo"
MODEL_VARIANT_SET = "modelVariant"
LOOKDEV_VARIANT_SET = "lookdevVariant"

XFORM_OP_ORDER = ("xformOp:translate", "xformOp:rotateXYZ", "xformOp:scale")

Vec3 = Tuple[float, float, float]


class AssemblyError(RuntimeError):
    """Raised when an assembly cannot be written or read."""


@dataclass(frozen=True)
class AssemblyElement:
    """One placed asset inside an env assembly."""

    prim_name: str
    asset_name: str
    master_usda: str          # absolute path to {asset}_master.usda
    model_variant: str
    # The look authored against model_variant. Empty means "not resolved yet" —
    # publisher.pair_lookdev_variants() fills it from the master before release.
    # It must be authored alongside model_variant: selecting a model variant on
    # its own leaves the master's default look, which for anything but the A
    # model composes bindings against prim paths the geometry does not have.
    lookdev_variant: str = ""
    translate: Vec3 = (0.0, 0.0, 0.0)
    rotate: Vec3 = (0.0, 0.0, 0.0)
    scale: Vec3 = (1.0, 1.0, 1.0)
    visible: bool = True
    active: bool = True
    proxy: bool = False
    reference_type: str = "reference"


def _require_usd() -> None:
    if Sdf is None:
        raise AssemblyError(
            "USD (pxr) is not available. Run inside Maya with mayaUsdPlugin "
            "loaded, or install usd-core for headless use."
        )


# ---------------------------------------------------------------------------
# Instancing policy
# ---------------------------------------------------------------------------

#: `kind` on the root prim of an env asset master. METAL's usdManager writes it
#: (ENV_MASTER_KIND) and reads it back to decide the same thing this module
#: does, so **this rule has two copies and editing it is a two-repo change** —
#: a DCC module cannot import metal.utils. METAL's copy is the backstop: it
#: de-instances assemblies again when it builds the env asset master, so an
#: assembly released as instanceable by an older EnvX is still repaired.
ASSEMBLY_KIND = "assembly"


def referenced_root_kind(master_usda) -> str:
    """`kind` on the root prim of an asset master, or "".

    Read with Sdf rather than by composing a stage: the kind is a local opinion
    on every master this pipeline writes, and composing would pull in the whole
    asset to learn one token. Unreadable, missing or half-written returns "" —
    this runs during a release and must never be the thing that fails one.

    It reports the failure, though: "" is also the answer for a perfectly
    readable component, and the two need telling apart. An unreadable master
    leaves its element instanceable, and without a line in the log there is
    nothing to explain why one nested env came back locked.
    """
    if Sdf is None:
        return ""
    try:
        layer = Sdf.Layer.FindOrOpen(str(master_usda).replace("\\", "/"))
    except Exception as exc:
        print(f"[EnvX] Could not read kind from {master_usda}: {exc}")
        return ""
    if not layer:
        print(f"[EnvX] Could not open {master_usda} to read its kind")
        return ""
    root_name = str(layer.defaultPrim or "").lstrip("/")
    if not root_name:
        return ""
    spec = layer.GetPrimAtPath(f"/{root_name}")
    if spec is None:
        return ""
    try:
        return str(spec.GetInfo("kind") or "")
    except Exception:
        return ""


def is_nested_env(master_usda) -> bool:
    """True when a placed element is itself an env assembly, not a component.

    Such an element must NOT be marked instanceable. Everything below an
    instance root is an instance proxy, and USD refuses every opinion authored
    on one — silently, for a text layer. Instancing an assembly therefore costs
    the ability to prune, hide or re-point any prop inside it, and buys a
    prototype holding a Scope and a few Xforms. The props inside carry their own
    instanceable flag and go on sharing all of the geometry regardless.

    Unknown kind is treated as a component, which keeps the previous behaviour:
    pinning nothing is better than pinning a maybe, and METAL repairs an
    assembly that slips through when it writes the env asset master.
    """
    return referenced_root_kind(master_usda) == ASSEMBLY_KIND


# ---------------------------------------------------------------------------
# Prim naming
# ---------------------------------------------------------------------------

def unique_prim_name(asset_name: str, taken: Iterable[str]) -> str:
    """Return a unique prim name for an asset, matching EnvX's numbering.

    The first instance uses the bare asset name; later instances get an integer
    suffix (propJug, propJug1, propJug2 ...).
    """
    taken = set(taken)
    if asset_name not in taken:
        return asset_name
    index = 1
    while f"{asset_name}{index}" in taken:
        index += 1
    return f"{asset_name}{index}"


def assign_prim_names(elements: Sequence[AssemblyElement]) -> List[AssemblyElement]:
    """Return elements with unique prim names, preserving order."""
    taken: List[str] = []
    result: List[AssemblyElement] = []
    for element in elements:
        name = element.prim_name or element.asset_name
        if name in taken:
            name = unique_prim_name(element.asset_name, taken)
        taken.append(name)
        result.append(replace(element, prim_name=name))
    return result


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------

def _declare_xform_ops(
    prim_spec,
    translate: Optional[Vec3] = None,
    rotate: Optional[Vec3] = None,
    scale: Optional[Vec3] = None,
) -> None:
    """Declare translate/rotateXYZ/scale plus xformOpOrder on a prim spec.

    Values are omitted when None, which produces a declared-but-unauthored op
    (the assembly root's behaviour).
    """
    translate_attr = Sdf.AttributeSpec(
        prim_spec, "xformOp:translate", Sdf.ValueTypeNames.Double3
    )
    rotate_attr = Sdf.AttributeSpec(
        prim_spec, "xformOp:rotateXYZ", Sdf.ValueTypeNames.Float3
    )
    scale_attr = Sdf.AttributeSpec(
        prim_spec, "xformOp:scale", Sdf.ValueTypeNames.Float3
    )

    if translate is not None:
        translate_attr.default = Gf.Vec3d(*[float(v) for v in translate])
    if rotate is not None:
        rotate_attr.default = Gf.Vec3f(*[float(v) for v in rotate])
    if scale is not None:
        scale_attr.default = Gf.Vec3f(*[float(v) for v in scale])

    order_attr = Sdf.AttributeSpec(
        prim_spec,
        "xformOpOrder",
        Sdf.ValueTypeNames.TokenArray,
        Sdf.VariabilityUniform,
    )
    order_attr.default = Vt.TokenArray(list(XFORM_OP_ORDER))


def write_assembly(
    out_path,
    root_prim: str,
    elements: Sequence[AssemblyElement],
    absolute_refs: bool = False,
    layer_data: Optional[Dict] = None,
) -> Path:
    """Write an env assembly USD layer.

    Args:
        out_path: Destination .usda. Parent directories are created.
        root_prim: Root Xform name — the env asset (e.g. envColosseum).
        elements: Placed assets. Prim names are made unique automatically.
        absolute_refs: Reference masters by absolute path. Releases never do
            (see paths.usd_relpath); a Maya work layer does, so it resolves the
            same wherever the artist's scene lives.
        layer_data: customLayerData for the layer — a derived variant's work
            layer records its lineage there (core.variants).

    Returns:
        The written path.
    """
    _require_usd()

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    layer_dir = out_path.parent

    # CreateNew refuses to clobber; releases always go to a fresh version folder,
    # but be explicit so a caller reusing a path gets a replaced layer, not a throw.
    identifier = str(out_path).replace("\\", "/")
    layer = Sdf.Layer.CreateNew(identifier)
    if layer is None:
        raise AssemblyError(f"Could not create USD layer: {out_path}")

    layer.defaultPrim = root_prim
    if layer_data:
        layer.customLayerData = dict(layer_data)

    root_spec = Sdf.PrimSpec(layer, root_prim, Sdf.SpecifierDef, "Xform")
    _declare_xform_ops(root_spec)

    geo_spec = Sdf.PrimSpec(root_spec, GEO_SCOPE, Sdf.SpecifierDef, "Scope")

    for element in assign_prim_names(elements):
        prim_spec = Sdf.PrimSpec(
            geo_spec, element.prim_name, Sdf.SpecifierDef, "Xform"
        )
        prim_spec.instanceable = not is_nested_env(element.master_usda)

        if absolute_refs:
            asset_path = str(element.master_usda).replace("\\", "/")
        else:
            asset_path = _paths.usd_relpath(element.master_usda, layer_dir)
        prim_spec.referenceList.prependedItems.append(
            Sdf.Reference(asset_path, Sdf.Path(f"/{element.asset_name}"))
        )

        if element.model_variant:
            prim_spec.variantSelections[MODEL_VARIANT_SET] = element.model_variant
        if element.lookdev_variant:
            prim_spec.variantSelections[LOOKDEV_VARIANT_SET] = element.lookdev_variant

        _declare_xform_ops(
            prim_spec,
            translate=element.translate,
            rotate=element.rotate,
            scale=element.scale,
        )

        # Only "invisible" is ever authored: an unauthored visibility already
        # means inherited, and writing "inherited" on every element would make
        # every release differ from an envx-plugin one for no reason.
        if not element.visible:
            visibility = Sdf.AttributeSpec(
                prim_spec, "visibility", Sdf.ValueTypeNames.Token
            )
            visibility.default = "invisible"

        if not element.active:
            prim_spec.active = False

    if not layer.Save():
        raise AssemblyError(f"Failed to save USD layer: {out_path}")
    return out_path


def write_sidecar_json(
    usda_path,
    root_prim: str,
    variant: str,
    elements: Sequence[AssemblyElement],
    base: Optional[Dict[str, str]] = None,
) -> Path:
    """Write the {asset}_env.json manifest beside an assembly USD.

    Matches EnvX's schema, including two quirks that must be preserved for the
    two tools to stay interchangeable:

    * 'data' is keyed by *asset* name, not per instance, so N placed copies of
      one prop collapse to a single entry (first occurrence wins). The USD layer
      is the authority on instances; this manifest is a per-asset summary.
    * 'variant' holds the element/asset name and 'version' holds the model
      variant, and the booleans are stringified ("True"/"False").

    Two additive keys, written only when they say something, so an ordinary
    release is unchanged: 'base' ({variant, version}) on a derived variant's
    release, and 'pruned' (prim names, per instance — 'data' cannot say which
    of N copies is pruned) whenever any element is inactive.
    """
    usda_path = Path(usda_path)
    json_path = usda_path.with_suffix(".json")

    data: Dict[str, Dict[str, str]] = {}
    for element in elements:
        if element.asset_name in data:
            continue
        data[element.asset_name] = {
            "asset": root_prim,
            "variant": element.asset_name,
            "version": element.model_variant,
            "model_usd": os.path.normpath(str(element.master_usda)),
            "reference_type": element.reference_type,
            "visibility": str(bool(element.visible)),
            "active": str(bool(element.active)),
            "proxy": str(bool(element.proxy)),
        }

    payload = {
        "env_file": os.path.normpath(str(usda_path)),
        "data": data,
        "asset_name": root_prim,
        "variant": variant,
    }
    if base:
        payload["base"] = dict(base)
    pruned = [
        element.prim_name for element in assign_prim_names(elements)
        if not element.active
    ]
    if pruned:
        payload["pruned"] = pruned

    json_path.parent.mkdir(parents=True, exist_ok=True)
    with open(json_path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
    return json_path


def publish_assembly(
    assets_path,
    asset: str,
    variant: str,
    elements: Sequence[AssemblyElement],
    base: Optional[Dict[str, str]] = None,
) -> Tuple[Path, Path]:
    """Write a new versioned assembly release for an env asset.

    `base` is a derived variant's {variant, version} origin, for the sidecar.

    Returns (usda_path, json_path).
    """
    if not elements:
        raise AssemblyError("Cannot publish an assembly with no elements.")

    variant_dir = _paths.assembly_release_dir(assets_path, asset, variant)
    version_dir = _paths.next_version_dir(variant_dir)
    usda_path = version_dir / _paths.assembly_file_name(asset)

    try:
        write_assembly(usda_path, asset, elements)
        json_path = write_sidecar_json(usda_path, asset, variant, elements, base)
    except Exception:
        # Leave no half-written version folder behind for the next publish to
        # trip over — but only remove it if we created it empty-ish.
        try:
            for stray in version_dir.iterdir():
                stray.unlink()
            version_dir.rmdir()
        except OSError:
            pass
        raise

    return usda_path, json_path


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------

def _vec3_from_spec(prim_spec, attr_name: str, default: Vec3) -> Vec3:
    attr = prim_spec.attributes.get(attr_name)
    if attr is None:
        return default
    value = attr.default
    if value is None:
        return default
    try:
        return (float(value[0]), float(value[1]), float(value[2]))
    except (TypeError, IndexError):
        return default


def _visibility_of(prim_spec) -> str:
    attr = prim_spec.attributes.get("visibility")
    return str(attr.default) if attr is not None and attr.default else ""


def _first_reference(prim_spec):
    """Return the first authored reference on a prim spec, or None."""
    ref_list = prim_spec.referenceList
    for items in (
        ref_list.prependedItems,
        ref_list.explicitItems,
        ref_list.appendedItems,
        ref_list.addedItems,
    ):
        for item in items:
            return item
    return None


def read_assembly(usda_path) -> Tuple[str, List[AssemblyElement]]:
    """Read an env assembly layer back into (root_prim, elements).

    Reads the layer directly, so missing referenced masters do not prevent
    loading an assembly for editing.
    """
    _require_usd()

    usda_path = Path(usda_path)
    if not usda_path.is_file():
        raise AssemblyError(f"Assembly not found: {usda_path}")

    layer = Sdf.Layer.FindOrOpen(str(usda_path).replace("\\", "/"))
    if layer is None:
        raise AssemblyError(f"Could not open assembly layer: {usda_path}")

    root_prim_name = str(getattr(layer, "defaultPrim", "") or "")
    root_spec = layer.GetPrimAtPath("/" + root_prim_name) if root_prim_name else None
    if root_spec is None:
        roots = list(layer.rootPrims)
        if len(roots) != 1:
            raise AssemblyError(
                f"Cannot determine the assembly root prim in {usda_path} "
                f"(found {len(roots)} root prims and no usable defaultPrim)."
            )
        root_spec = roots[0]
        root_prim_name = root_spec.name

    geo_spec = root_spec.nameChildren.get(GEO_SCOPE)
    if geo_spec is None:
        return root_prim_name, []

    layer_dir = usda_path.parent
    elements: List[AssemblyElement] = []
    for prim_spec in geo_spec.nameChildren:
        reference = _first_reference(prim_spec)
        if reference is None:
            continue

        master_usda = _paths.resolve_usd_relpath(reference.assetPath, layer_dir)

        prim_path = getattr(reference, "primPath", None)
        if prim_path and str(prim_path):
            asset_name = str(prim_path).lstrip("/").split("/")[0]
        else:
            # Fall back to the master filename stem: propChair_master.usda.
            stem = master_usda.stem
            asset_name = stem[: -len("_master")] if stem.endswith("_master") else stem

        elements.append(
            AssemblyElement(
                prim_name=prim_spec.name,
                asset_name=asset_name,
                master_usda=str(master_usda),
                model_variant=prim_spec.variantSelections.get(MODEL_VARIANT_SET, ""),
                lookdev_variant=prim_spec.variantSelections.get(LOOKDEV_VARIANT_SET, ""),
                translate=_vec3_from_spec(prim_spec, "xformOp:translate", (0.0, 0.0, 0.0)),
                rotate=_vec3_from_spec(prim_spec, "xformOp:rotateXYZ", (0.0, 0.0, 0.0)),
                scale=_vec3_from_spec(prim_spec, "xformOp:scale", (1.0, 1.0, 1.0)),
                visible=_visibility_of(prim_spec) != "invisible",
                active=bool(getattr(prim_spec, "active", True)),
            )
        )
    return root_prim_name, elements
