"""
schema.py — data model for the FX naming convention sheet.

An FX naming convention is a five-token name authored by the FX supervisor
before the show starts. Four of the tokens run together in camelCase; the
variation follows after a single underscore:

    <asset_type><Element><Lod><CacheType>_<variation>
    charSmokeFgVolume_010

The form is set by the eFX release HDA (ZHDA ``zebuFxRelease``), whose
``package_name`` parm expression composes exactly this and turns it into a
directory on disk. This module has to agree with that expression byte for
byte or the publish gate rejects names the HDA itself produced.

Every token comes from a per-show controlled vocabulary (see ``TokenEntry``)
so that two artists cannot spell the same element two ways. The vocabulary is
seeded with studio defaults on first use and is editable by the supe from the
UI — the defaults here are a starting point, not a fixed list.

Both dataclasses are frozen: edits produce a new object via ``replace()``.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, replace
from typing import Iterable, Mapping

# ---------------------------------------------------------------------------
# Fields
# ---------------------------------------------------------------------------

#: Token fields in name order. This tuple defines the naming convention —
#: changing it changes the composed name, so it is the single source of truth
#: for the DB columns, the UI column order, and the parser.
FIELDS: tuple[str, ...] = ("asset_type", "element", "lod", "variation", "cache_type")

FIELD_LABELS: dict[str, str] = {
    "asset_type": "Asset Type",
    "element":    "Element",
    "lod":        "LOD",
    "variation":  "Variation",
    "cache_type": "Cache Type",
}

#: Token separator. It appears exactly once in a composed name, between the
#: camelCase head and the variation tail. Tokens may not contain it — enforced
#: by validator.py.
SEPARATOR = "_"

#: Fields that run together in camelCase at the head of the composed name, in
#: name order. Note this is NOT ``FIELDS`` order: ``cache_type`` comes before
#: ``variation`` in the name, while ``FIELDS`` keeps the sheet/DB column order
#: the supe reads left to right. Two different orders, both deliberate.
CAMEL_FIELDS: tuple[str, ...] = ("asset_type", "element", "lod", "cache_type")

#: The single field carried after the separator.
TAIL_FIELD: str = "variation"

assert set(CAMEL_FIELDS) | {TAIL_FIELD} == set(FIELDS),     "CAMEL_FIELDS + TAIL_FIELD must cover FIELDS exactly"

#: Splits a camelCase head back into its tokens: a leading lowercase run, then
#: one run per capital. Round-tripping is only unambiguous because a token is
#: required to start with a lowercase letter and hold no capitals of its own
#: (validator.CAMEL_TOKEN_PATTERN) — otherwise a capital inside a token would
#: read as a token boundary, and a token starting with a digit would leave no
#: boundary at all.
_CAMEL_RUN = re.compile(r"[^A-Z]+|[A-Z][^A-Z]*")


def _cap(token: str) -> str:
    """First character upper, rest untouched — what the HDA's toupper() does."""
    return token[:1].upper() + token[1:]


def _uncap(token: str) -> str:
    return token[:1].lower() + token[1:]


def compose_name(tokens: Mapping[str, str]) -> str:
    """Compose ``charSmokeFgVolume_010`` from a mapping of field -> token.

    The single source of truth for the name format. Everything that needs a
    composed name goes through here or ``NamingConvention.full_name``.
    """
    head = "".join(
        token if index == 0 else _cap(token)
        for index, token in enumerate(tokens[f] for f in CAMEL_FIELDS)
    )
    return head + SEPARATOR + tokens[TAIL_FIELD]


# ---------------------------------------------------------------------------
# Controlled vocabulary
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TokenEntry:
    """One allowed value for one field of the naming convention."""
    field: str
    value: str
    label: str = ""
    sort_order: int = 0
    active: bool = True
    id: int | None = None

    @property
    def display(self) -> str:
        return f"{self.value}  -  {self.label}" if self.label else self.value


#: Studio defaults, seeded into a brand-new show database.
#:
#: These values are the studio's existing FX vocabulary, carried over from the
#: hand-maintained ``Q:/METAL/data/naming_convention.json`` that the eFX publish
#: HDA read before this tool existed. Keeping them identical means a show seeded
#: here matches what FX artists already pick in the HDA menus.
#:
#: The supe extends or retires these per show from the Token Vocabulary dialog;
#: nothing here is hardcoded into validation.
DEFAULT_VOCABULARY: dict[str, tuple[tuple[str, str], ...]] = {
    "asset_type": (
        ("char", "Character"),
        ("env",  "Environment"),
    ),
    "element": (
        ("water",      "Water"),
        ("whitewater", "Whitewater / foam"),
        ("magic",      "Magic / energy"),
        ("debris",     "Debris"),
        ("smoke",      "Smoke"),
        ("fire",       "Fire"),
        ("leaves",     "Leaves"),
        ("mud",        "Mud"),
        ("ground",     "Ground"),
        ("dripping",   "Dripping"),
    ),
    # Studio values are depth/layer bands (fg/mg/bg), not resolution tiers —
    # the field is named `lod` after the convention spec, but the vocabulary is
    # whatever the supe puts in it. The HDA exposes this same token as "Layer".
    "lod": (
        ("default", "Default layer"),
        ("large",   "Large-scale layer"),
        ("fg",      "Foreground"),
        ("mg",      "Midground"),
        ("bg",      "Background"),
    ),
    "variation": (
        ("010", "Variant 010"),
        ("020", "Variant 020"),
        ("030", "Variant 030"),
        ("040", "Variant 040"),
        ("050", "Variant 050"),
    ),
    "cache_type": (
        ("geo",    "Geometry"),
        ("points", "Points"),
        ("volume", "Volume"),
    ),
}


def default_vocabulary() -> list[TokenEntry]:
    """Flatten DEFAULT_VOCABULARY into TokenEntry rows ready for insertion."""
    entries: list[TokenEntry] = []
    for field, values in DEFAULT_VOCABULARY.items():
        for order, (value, label) in enumerate(values):
            entries.append(TokenEntry(field=field, value=value, label=label, sort_order=order))
    return entries


# ---------------------------------------------------------------------------
# Naming convention
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class NamingConvention:
    """One authored FX element name for a show.

    ``full_name`` is always derived, never stored on the instance — a stored
    copy could drift from the tokens after an edit. The DB does persist it as
    a generated-at-write column so downstream tools can query by name without
    reimplementing the join.
    """
    asset_type: str
    element: str
    lod: str
    variation: str
    cache_type: str
    notes: str = ""
    department: str = "fx"
    created_by: str = ""
    created_at: str = ""
    updated_at: str = ""
    active: bool = True
    id: int | None = None

    # ---- derived -----------------------------------------------------------

    @property
    def full_name(self) -> str:
        return compose_name(self.tokens)

    @property
    def tokens(self) -> dict[str, str]:
        return {f: getattr(self, f) for f in FIELDS}

    # ---- immutable update --------------------------------------------------

    def with_tokens(self, **changes: str) -> "NamingConvention":
        """Return a copy with the given token fields replaced."""
        unknown = set(changes) - set(FIELDS)
        if unknown:
            raise ValueError(f"Not naming-convention fields: {sorted(unknown)}")
        return replace(self, **changes)

    def with_meta(self, **changes) -> "NamingConvention":
        """Return a copy with non-token fields (notes, active, ...) replaced."""
        return replace(self, **changes)


def _placeholder(field: str, first: bool) -> str:
    """`cache_type` -> `<CacheType>`, or `<assetType>` in first position."""
    head, *rest = field.split("_")
    camel = (head if first else _cap(head)) + "".join(_cap(w) for w in rest)
    return f"<{camel}>"


#: What a well-formed name looks like, for error messages.
NAME_TEMPLATE = (
    "".join(_placeholder(f, i == 0) for i, f in enumerate(CAMEL_FIELDS))
    + SEPARATOR + _placeholder(TAIL_FIELD, True)
)


def parse_name(name: str) -> NamingConvention:
    """Parse ``charSmokeFgVolume_010`` back into a NamingConvention.

    The exact inverse of ``compose_name``. Raises ValueError when the name is
    not well formed — a caller validating an artist's cache name needs that to
    be an error, not a silently short-filled object.

    Two ways to be malformed, reported separately because they mean different
    things to whoever sees the message: the wrong number of separators (the
    name is not this convention at all), and the wrong number of camelCase
    runs (right shape, wrong token count — usually a name typed all in
    lowercase, which is the single most likely mistake here).
    """
    name = name.strip()
    parts = name.split(SEPARATOR)
    if len(parts) != 2:
        raise ValueError(
            f"'{name}' has {len(parts) - 1} '{SEPARATOR}' separator(s), expected 1: "
            f"{NAME_TEMPLATE}"
        )

    head, variation = parts
    runs = _CAMEL_RUN.findall(head)
    if len(runs) != len(CAMEL_FIELDS):
        raise ValueError(
            f"'{name}' has {len(runs)} camelCase token(s) before '{SEPARATOR}', "
            f"expected {len(CAMEL_FIELDS)}: {NAME_TEMPLATE}"
        )

    tokens = dict(zip(CAMEL_FIELDS, [runs[0]] + [_uncap(r) for r in runs[1:]]))
    tokens[TAIL_FIELD] = variation
    return NamingConvention(**tokens)


def sort_key(conv: NamingConvention) -> tuple:
    """Stable sheet ordering: grouped by asset type, then element, then LOD."""
    return tuple(getattr(conv, f).lower() for f in FIELDS)


def duplicates(conventions: Iterable[NamingConvention]) -> list[str]:
    """Full names appearing more than once among *active* conventions."""
    seen: dict[str, int] = {}
    for conv in conventions:
        if conv.active:
            seen[conv.full_name] = seen.get(conv.full_name, 0) + 1
    return sorted(name for name, count in seen.items() if count > 1)
