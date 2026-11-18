"""
variants.py — trimmed env variants derived from another release.

Qt-free and Maya-free.

A *derived variant* is an env assembly released under its own variant folder
(e.g. envMarket BvA) that started life as a copy of another release (AvA v004)
with some elements pruned. The published file is still a complete, flat
assembly — the format METAL and the envx plugin read is unchanged — so the
"B is A minus some props" relationship lives only on the authoring side:

* the work layer carries it in customLayerData under LINEAGE_KEY, which is what
  Rebase and the release guard read;
* the release sidecar records it as the additive `base` / `pruned` keys, so the
  lineage survives into a new scene that only has the release to start from.

Pruning is `active = false`, not visibility: a deactivated element is not
composed at all downstream, so it costs nothing and cannot leak into a render,
yet it stays in the layer — which is what lets Rebase carry it forward and a
shot re-activate it if one ever has to.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from .assembly import AssemblyElement

#: customLayerData key on a variant work layer.
LINEAGE_KEY = "envx"

#: Variant folder names. Same alphabet as the rest of the release tree; anything
#: else would put a path separator or a space into a release path.
_VARIANT_NAME_RE = re.compile(r"^[A-Za-z0-9_]+$")


@dataclass(frozen=True)
class VariantLineage:
    """Which release a derived variant was built from."""

    variant: str
    base_variant: str
    base_version: str

    def to_layer_data(self) -> Dict[str, str]:
        return {
            "variant": self.variant,
            "base_variant": self.base_variant,
            "base_version": self.base_version,
        }

    def to_sidecar(self) -> Dict[str, str]:
        return {"variant": self.base_variant, "version": self.base_version}


def lineage_from_layer_data(custom_data) -> Optional[VariantLineage]:
    """Read a lineage out of a layer's customLayerData, or None.

    None for every layer that is not a derived variant's — the main work layer
    and every work layer written before derived variants existed.
    """
    entry = (custom_data or {}).get(LINEAGE_KEY)
    if not isinstance(entry, dict):
        return None
    variant = str(entry.get("variant") or "")
    base_variant = str(entry.get("base_variant") or "")
    if not variant or not base_variant:
        return None
    return VariantLineage(
        variant=variant,
        base_variant=base_variant,
        base_version=str(entry.get("base_version") or ""),
    )


def lineage_from_release(usda_path) -> Optional[VariantLineage]:
    """Read a released variant's lineage from its sidecar JSON, or None.

    A release made from a derived variant records `base`; any other release —
    including every envx-plugin release — has no such key and returns None.
    An unreadable sidecar also returns None: the USD layer is the authority on
    content, and losing the lineage only costs the Rebase shortcut.
    """
    json_path = Path(usda_path).with_suffix(".json")
    try:
        payload = json.loads(json_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    base = payload.get("base")
    variant = str(payload.get("variant") or "")
    if not isinstance(base, dict) or not variant or not base.get("variant"):
        return None
    return VariantLineage(
        variant=variant,
        base_variant=str(base["variant"]),
        base_version=str(base.get("version") or ""),
    )


def release_identity(usda_path) -> Tuple[str, str]:
    """(variant, version) of a release from its path: release/{variant}/v###/x.usda."""
    usda_path = Path(usda_path)
    return usda_path.parent.parent.name, usda_path.parent.name


def variant_name_problem(name: str, released: Sequence[str] = ()) -> Optional[str]:
    """Why `name` cannot be a new derived variant, or None when it can."""
    if not name:
        return "Enter a variant name."
    if not _VARIANT_NAME_RE.match(name):
        return f"'{name}' is not a valid variant name — use letters, digits and _ only."
    if name.lower() == "master":
        return "'master' is reserved for the asset master."
    if name in released:
        return (
            f"'{name}' is already released. Load that release instead — it "
            f"reopens the variant with its pruning intact."
        )
    return None


def pruned_prim_names(elements: Sequence[AssemblyElement]) -> List[str]:
    """Prim names of every pruned (inactive) element, in order."""
    return [element.prim_name for element in elements if not element.active]


def rebase_elements(
    base_elements: Sequence[AssemblyElement],
    current_elements: Sequence[AssemblyElement],
) -> Tuple[List[AssemblyElement], List[str]]:
    """Rebuild a derived variant on a newer base release.

    Returns (elements, lost) where `lost` names pruned prims the new base no
    longer has — nothing to prune any more, reported so the artist knows.

    The rule, by prim name:
      * every base element is taken as the base has it now (placement, variant)
        — following the base is the point of rebasing;
      * an element pruned in the variant stays pruned;
      * an element only the variant has (added after it was derived) is kept —
        unless it is pruned: then it is a base element the base has since
        removed, and carrying it forward would resurrect it in the layer.
    """
    pruned = set(pruned_prim_names(current_elements))
    base_names = {element.prim_name for element in base_elements}

    rebased = [
        replace(element, active=False) if element.prim_name in pruned else element
        for element in base_elements
    ]
    rebased.extend(
        element for element in current_elements
        if element.prim_name not in base_names and element.active
    )
    lost = [name for name in pruned_prim_names(current_elements) if name not in base_names]
    return rebased, lost


def release_variant_problem(
    lineage: Optional[VariantLineage], requested: str
) -> Optional[str]:
    """Why a work layer must not be released as `requested`, or None.

    METAL's release window defaults to AvA. Releasing a trimmed BvA work layer
    there would publish the trimmed layout as the newest AvA, and every parent
    env that nests AvA would silently lose those props. Only a derived variant's
    layer knows which variant it is; the main layer releases as anything, as
    it always has.
    """
    if lineage is None or requested == lineage.variant:
        return None
    return (
        f"This stage is the work layer of variant '{lineage.variant}' (derived "
        f"from {lineage.base_variant} {lineage.base_version}), but the release "
        f"was asked for '{requested}'. Pick '{lineage.variant}' in the release "
        f"window, or switch EnvX back to the main work layer."
    )
