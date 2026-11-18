"""
publisher.py — release the live Maya stage as a versioned env assembly.

Thin orchestration between tools.stage_builder (live Maya stage) and
core.assembly (file format). Kept separate from the UI so the same release path
can be driven from a shelf button, a script, or a test double.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

from ..core import discovery as _discovery
from ..core import paths as _paths
from ..core import variants as _variants
from ..core.assembly import AssemblyElement, AssemblyError, publish_assembly
from . import stage_builder


@dataclass(frozen=True)
class ReleaseResult:
    """Outcome of a successful assembly release."""

    usda_path: Path
    json_path: Path
    element_count: int
    variant: str

    @property
    def version(self) -> str:
        return self.usda_path.parent.name


def validate_elements(elements: Sequence[AssemblyElement]) -> List[str]:
    """Return human-readable problems that would make a release wrong.

    Checked before writing rather than after: a released version folder is
    permanent, so it is better to refuse than to publish an assembly whose
    references do not resolve.
    """
    problems: List[str] = []

    if not elements:
        problems.append("The assembly is empty — add at least one asset.")
        return problems

    if all(not element.active for element in elements):
        problems.append(
            "Every element is pruned — the variant would release an empty env."
        )

    for element in elements:
        label = element.prim_name or element.asset_name
        master = Path(element.master_usda)
        if not element.asset_name:
            problems.append(f"'{label}': could not determine the source asset name.")
        if not master.is_file():
            problems.append(f"'{label}': master USD not found — {master}")
        if not element.model_variant:
            problems.append(f"'{label}': no modelVariant selected.")
        if element.scale == (0.0, 0.0, 0.0):
            problems.append(f"'{label}': scale is zero.")
    return problems


def collect_elements(shape: str, root_prim: str, save: bool = False) -> List[AssemblyElement]:
    """Read the current placement of every element off the live stage.

    `save` persists the work layer first, so a released layout is never left
    only in memory — the WIP on disk then matches what was published.
    """
    stage = stage_builder.get_stage(shape)
    if save:
        stage_builder.save_stage(stage)
    return stage_builder.list_elements(stage, root_prim)


def normalise_master_paths(
    elements: Sequence[AssemblyElement], assets_path
) -> List[AssemblyElement]:
    """Re-root every element's master USD under the canonical Assets directory.

    Master paths that come back off a live Maya stage may be spelled differently
    than the show root the tool resolved from PRODUCTION_PATH — most commonly a
    UNC path (\\\\server\\share\\...) where PRODUCTION_PATH is a mapped drive
    (Q:\\...). They name the same file, but Windows treats them as different
    mounts, so the relative reference the assembly format needs cannot be
    computed until both are spelled the same way.

    This is the single funnel for stage-derived paths, so normalising here keeps
    the fix out of the format layer.
    """
    normalised: List[AssemblyElement] = []
    for element in elements:
        rebased = _paths.rebase_onto_assets(element.master_usda, assets_path)
        if str(rebased) != str(element.master_usda):
            normalised.append(replace(element, master_usda=str(rebased)))
        else:
            normalised.append(element)
    return normalised


def pair_lookdev_variants(
    elements: Sequence[AssemblyElement],
) -> List[AssemblyElement]:
    """Fill in each element's lookdev_variant from its master, where missing.

    A modelVariant selection authored on its own is stronger than the master's,
    but lookdevVariant then falls back to the master default — typically AvA —
    so a model B element composes model A's look and its bindings land on prim
    paths the geometry does not have. Pairing here, in the release funnel, keeps
    the rule out of both the Maya-facing stage reader and the format layer.

    An element that already carries a lookdev_variant is left alone: that is a
    deliberate choice and must survive a re-release. An asset whose master
    declares no matching look is also left alone rather than guessed at — the
    master's default is the only honest answer.
    """
    paired: List[AssemblyElement] = []
    for element in elements:
        if element.lookdev_variant or not element.model_variant:
            paired.append(element)
            continue
        lookdev = _discovery.paired_lookdev_variant(
            element.master_usda, element.model_variant
        )
        paired.append(
            replace(element, lookdev_variant=lookdev) if lookdev else element
        )
    return paired


def release_from_stage(
    shape: str,
    asset: str,
    variant: str,
    assets_path,
    skip_validation: bool = False,
) -> ReleaseResult:
    """Read the stage and write a new versioned assembly release.

    Args:
        shape: Proxy shape DAG path holding the assembly stage.
        asset: Env asset name — becomes the assembly root prim.
        variant: Release variant folder (e.g. AvA).
        assets_path: {PRODUCTION_PATH}/Assets.
        skip_validation: Publish even when validation reports problems. The UI
            exposes this only behind an explicit confirmation.

    Raises:
        AssemblyError: When validation fails or the write fails.
    """
    # Before anything is read or written: a derived variant's work layer must
    # release under its own name, never over its base. Not skippable — unlike
    # the validation below, getting this wrong damages a different variant.
    lineage = stage_builder.stage_lineage(stage_builder.get_stage(shape))
    mismatch = _variants.release_variant_problem(lineage, variant)
    if mismatch:
        raise AssemblyError(mismatch)

    # Normalise before validating: validate_elements() checks the master exists
    # on disk, and a mismatched mount spelling would fail that check too.
    elements = normalise_master_paths(
        collect_elements(shape, asset, save=True), assets_path
    )
    # Pair after normalising — the lookdev codes are read out of the master, so
    # its path has to be spelled correctly first.
    elements = pair_lookdev_variants(elements)

    if not skip_validation:
        problems = validate_elements(elements)
        if problems:
            raise AssemblyError(
                "Assembly is not ready to release:\n  - " + "\n  - ".join(problems)
            )

    usda_path, json_path = publish_assembly(
        assets_path, asset, variant, elements,
        base=lineage.to_sidecar() if lineage else None,
    )
    return ReleaseResult(
        usda_path=usda_path,
        json_path=json_path,
        element_count=len(elements),
        variant=variant,
    )


def latest_release(assets_path, asset: str, variant: str) -> Optional[Path]:
    """Return the newest released assembly USD for a variant, or None."""
    variant_dir = _paths.assembly_release_dir(assets_path, asset, variant)
    version_dir = _paths.latest_version_dir(variant_dir)
    if version_dir is None:
        return None
    usda_path = version_dir / _paths.assembly_file_name(asset)
    return usda_path if usda_path.is_file() else None


def list_releases(assets_path, asset: str) -> List[Tuple[str, str, Path]]:
    """Return (variant, version, usda_path) for every released assembly, newest last."""
    releases: List[Tuple[str, str, Path]] = []
    for variant in _paths.list_variants(assets_path, asset):
        variant_dir = _paths.assembly_release_dir(assets_path, asset, variant)
        if not variant_dir.is_dir():
            continue
        for version_dir in sorted(variant_dir.iterdir(), key=lambda p: p.name):
            if not version_dir.is_dir():
                continue
            usda_path = version_dir / _paths.assembly_file_name(asset)
            if usda_path.is_file():
                releases.append((variant, version_dir.name, usda_path))
    return releases
