"""
discovery.py — find published assets under a show and read their variants.

Qt-free and Maya-free.

An asset counts as "published" when its master USD exists:

    {ASSETS_PATH}/{asset}/publish/master/{asset}_master.usda

Variants are read from that layer with the Sdf API rather than Usd.Stage.Open.
The master references per-variant model and lookdev masters, so composing it
would open a dozen more layers per asset — far too slow when populating a
browser over a whole show, and it fails noisily for assets whose downstream
layers are missing. Reading the layer's variantSet specs needs neither.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

try:
    from pxr import Sdf  # type: ignore
except Exception:  # pragma: no cover - exercised only where USD is absent
    Sdf = None  # type: ignore[assignment]

from . import paths as _paths

# Asset-name prefixes used by the show naming convention. Anything else is
# reported as "other" rather than dropped, so a new prefix never silently
# hides assets from the browser.
ASSET_TYPE_PREFIXES = ("char", "prop", "env", "vhcl", "crowd", "set", "fx")
OTHER_TYPE = "other"

# Folders under Assets/ that are not assets.
_NON_ASSET_DIRS = {"publish", "release", "master", "work"}

MODEL_VARIANT_SET = "modelVariant"
LOOKDEV_VARIANT_SET = "lookdevVariant"


@dataclass(frozen=True)
class PublishedAsset:
    """A show asset that has a master USD on disk."""

    name: str
    asset_type: str
    master_usda: Path
    model_variants: Tuple[str, ...] = ()
    lookdev_variants: Tuple[str, ...] = ()
    thumbnail: Optional[Path] = None

    @property
    def default_model_variant(self) -> str:
        """First model variant, or the pipeline's first variant if none found."""
        return self.model_variants[0] if self.model_variants else _paths.FIRST_VARIANT


def infer_asset_type(asset_name: str) -> str:
    """Return the asset type implied by the name prefix (char/prop/env/...)."""
    lowered = asset_name.lower()
    for prefix in ASSET_TYPE_PREFIXES:
        if lowered.startswith(prefix):
            return prefix
    return OTHER_TYPE


def read_master_variants(master_usda) -> Dict[str, Tuple[str, ...]]:
    """Return {variantSetName: (variantNames...)} declared in a master layer.

    Returns an empty dict when USD is unavailable or the layer cannot be read,
    so a browser can still list the asset with no variants rather than failing.
    """
    if Sdf is None:
        return {}
    master_usda = Path(master_usda)
    if not master_usda.is_file():
        return {}
    try:
        layer = Sdf.Layer.FindOrOpen(str(master_usda).replace("\\", "/"))
    except Exception:
        return {}
    if layer is None:
        return {}

    prim_spec = _root_prim_spec(layer)
    if prim_spec is None:
        return {}

    variants: Dict[str, Tuple[str, ...]] = {}
    try:
        for set_name, set_spec in prim_spec.variantSets.items():
            variants[set_name] = tuple(sorted(set_spec.variants.keys()))
    except Exception:
        return {}
    return variants


def _root_prim_spec(layer):
    """Return the layer's defaultPrim spec, or its only root prim spec."""
    default_prim = getattr(layer, "defaultPrim", None)
    if default_prim:
        spec = layer.GetPrimAtPath("/" + str(default_prim))
        if spec is not None:
            return spec
    roots = list(layer.rootPrims)
    return roots[0] if len(roots) == 1 else None


def find_thumbnail(assets_path, asset: str, variant: Optional[str] = None) -> Optional[Path]:
    """Return a thumbnail for an asset from its model release folders.

    Prefers the requested variant, then any variant. Returns None when the
    asset has no released model thumbnail.
    """
    release_root = Path(assets_path) / asset / "model" / "release"
    if not release_root.is_dir():
        return None

    candidates: List[str] = []
    if variant:
        candidates.append(variant)
    try:
        candidates.extend(
            sorted(d.name for d in release_root.iterdir() if d.is_dir())
        )
    except OSError:
        return None

    seen = set()
    for variant_name in candidates:
        if variant_name in seen:
            continue
        seen.add(variant_name)
        version_dir = _paths.latest_version_dir(release_root / variant_name)
        if version_dir is None:
            continue
        thumbnail = version_dir / "thumbnail.jpg"
        if thumbnail.is_file():
            return thumbnail
    return None


def find_published_assets(
    assets_path,
    asset_types: Optional[Sequence[str]] = None,
    with_thumbnails: bool = True,
) -> List[PublishedAsset]:
    """Return every published asset under assets_path, sorted by name.

    Args:
        assets_path: {PRODUCTION_PATH}/Assets.
        asset_types: Restrict to these types (e.g. ("prop",)). None means all.
        with_thumbnails: Look up release thumbnails. Set False for a faster
            listing when the caller does not render icons.
    """
    assets_path = Path(assets_path)
    if not assets_path.is_dir():
        return []

    wanted = {t.lower() for t in asset_types} if asset_types else None

    found: List[PublishedAsset] = []
    for entry in sorted(assets_path.iterdir(), key=lambda p: p.name.lower()):
        if not entry.is_dir() or entry.name.lower() in _NON_ASSET_DIRS:
            continue

        asset_type = infer_asset_type(entry.name)
        if wanted is not None and asset_type not in wanted:
            continue

        master = _paths.master_usda_for(assets_path, entry.name)
        if not master.is_file():
            continue

        variant_sets = read_master_variants(master)
        model_variants = variant_sets.get(MODEL_VARIANT_SET, ())
        lookdev_variants = variant_sets.get(LOOKDEV_VARIANT_SET, ())

        thumbnail = None
        if with_thumbnails:
            first_variant = model_variants[0] if model_variants else None
            thumbnail = find_thumbnail(assets_path, entry.name, first_variant)

        found.append(
            PublishedAsset(
                name=entry.name,
                asset_type=asset_type,
                master_usda=master,
                model_variants=model_variants,
                lookdev_variants=lookdev_variants,
                thumbnail=thumbnail,
            )
        )
    return found


def pair_lookdev_for_model(lookdev_variants: Sequence[str], model_variant: str) -> str:
    """The lookdev code authored against a model variant, or "".

    A variant code XvY means model X, look Y, so a lookdev's bindings target one
    model variant's prim paths. The two variant sets are independent, so
    selecting a modelVariant without a matching lookdevVariant leaves the
    master's own default — typically AvA — and pairing model B with model A's
    lookdev resolves to unbound geometry. Author both, or neither.

    Prefers the 'A' look for the matching model letter, which is what an artist
    placing an asset without stating a look expects.

    This rule is duplicated from METAL (`usdManager.paired_lookdev`) on purpose:
    EnvX runs inside Maya and cannot import `metal.utils`. Both copies are
    covered by tests asserting the same pairing table — change them together.
    """
    if not model_variant:
        return ""
    letter = model_variant[0].upper()
    candidates = sorted(n for n in lookdev_variants if n and n[0].upper() == letter)
    if not candidates:
        return ""
    for candidate in candidates:
        if len(candidate) >= 3 and candidate[2].upper() == "A":
            return candidate
    return candidates[0]


def paired_lookdev_variant(master_usda, model_variant: str) -> str:
    """`pair_lookdev_for_model` against the lookdev variants a master declares."""
    variant_sets = read_master_variants(master_usda)
    return pair_lookdev_for_model(
        variant_sets.get(LOOKDEV_VARIANT_SET, ()), model_variant
    )


def common_model_variants(assets: Sequence[PublishedAsset]) -> List[str]:
    """Return the model variants published by *every* asset given, sorted.

    Used to decide what a multi-asset selection may be assigned. Offering a
    variant only some assets publish would author a selection that cannot
    compose on the others. An empty result means there is no single valid
    choice and each asset must fall back to its own default.
    """
    if not assets:
        return []
    common = set(assets[0].model_variants)
    for asset in assets[1:]:
        common &= set(asset.model_variants)
    return sorted(common)


def resolve_model_variant(asset: PublishedAsset, requested: str) -> Tuple[str, bool]:
    """Pick the variant to author for one asset.

    Returns (variant, substituted). `substituted` is True only when a real
    request had to be replaced because the asset does not publish it — the
    caller should surface that, since it silently changes what gets built.

    An asset with no declared variants accepts the request as-is: its master
    has no modelVariant set to validate against.
    """
    if requested:
        if not asset.model_variants or requested in asset.model_variants:
            return requested, False
        return asset.default_model_variant, True
    return asset.default_model_variant, False


def available_asset_types(assets: Sequence[PublishedAsset]) -> List[str]:
    """Return the distinct asset types present, in ASSET_TYPE_PREFIXES order."""
    present = {a.asset_type for a in assets}
    ordered = [t for t in ASSET_TYPE_PREFIXES if t in present]
    if OTHER_TYPE in present:
        ordered.append(OTHER_TYPE)
    return ordered
