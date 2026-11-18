"""
validator.py — validate tokens and authored conventions before they reach the DB.

Two layers:

* ``validate_token_value()`` — charset rules for a new vocabulary entry.
* ``validate_convention()``  — a full five-token convention: every token
  present, in the show vocabulary, and the composed name unique.

Nothing here touches the database; callers pass in the vocabulary and the
existing sheet. That keeps validation testable without a .db file and lets the
UI validate a row the artist is still typing.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable, Sequence

from .schema import (
    CAMEL_FIELDS,
    FIELDS,
    FIELD_LABELS,
    NAME_TEMPLATE,
    SEPARATOR,
    NamingConvention,
    TokenEntry,
)

#: A token is alphanumeric only. The separator is deliberately excluded: a
#: token containing "_" makes the composed name impossible to parse back into
#: five fields, which silently corrupts every downstream consumer.
TOKEN_PATTERN = re.compile(r"^[A-Za-z0-9]+$")

#: Stricter rule for the four fields that run together in camelCase
#: (CAMEL_FIELDS). There, the ONLY thing marking a token boundary is a capital
#: letter, so a token must:
#:
#:   * start with a lowercase letter — a token starting with a digit would be
#:     composed with no capital in front of it and leave no boundary at all
#:     (`char` + `2d` -> `char2d`, indistinguishable from one token)
#:   * contain no capitals of its own — an inner capital reads as a boundary
#:     and splits one token into two (`whiteWater` -> `white`, `Water`)
#:
#: `variation` is exempt: it sits after the separator and is never decomposed,
#: which is why the studio's numeric variants (`010`) are legal there and
#: nowhere else.
CAMEL_TOKEN_PATTERN = re.compile(r"^[a-z][a-z0-9]*$")


def token_pattern(field: str) -> re.Pattern:
    return CAMEL_TOKEN_PATTERN if field in CAMEL_FIELDS else TOKEN_PATTERN


def _charset_message(field: str, value: str) -> str:
    if field in CAMEL_FIELDS:
        return (
            f"'{value}' must start with a lowercase letter and hold only "
            f"lowercase letters and digits - it is run together with the other "
            f"tokens in camelCase ({NAME_TEMPLATE}), where a capital marks a "
            f"token boundary"
        )
    return f"'{value}' must be letters and digits only (no spaces, dots, or dashes)"

MAX_TOKEN_LENGTH = 24

ERROR = "ERROR"
WARNING = "WARNING"


@dataclass(frozen=True)
class Issue:
    """One validation finding. ``field`` is "" for whole-row findings."""
    severity: str
    field: str
    message: str

    @property
    def is_error(self) -> bool:
        return self.severity == ERROR

    def __str__(self) -> str:
        label = FIELD_LABELS.get(self.field, self.field)
        return f"[{self.severity}] {label + ': ' if label else ''}{self.message}"


def has_errors(issues: Iterable[Issue]) -> bool:
    return any(i.is_error for i in issues)


# ---------------------------------------------------------------------------
# Token vocabulary
# ---------------------------------------------------------------------------

def validate_token_value(field: str, value: str, existing: Sequence[TokenEntry] = ()) -> list[Issue]:
    """Validate a value the supe is adding to the vocabulary for *field*."""
    issues: list[Issue] = []

    if field not in FIELDS:
        return [Issue(ERROR, "", f"'{field}' is not a naming convention field")]

    value = (value or "").strip()
    if not value:
        return [Issue(ERROR, field, "value cannot be empty")]

    if SEPARATOR in value:
        issues.append(Issue(
            ERROR, field,
            f"'{value}' contains '{SEPARATOR}', which separates tokens in the "
            f"name - the name could not be parsed back into its fields",
        ))
    elif not token_pattern(field).match(value):
        issues.append(Issue(ERROR, field, _charset_message(field, value)))

    if len(value) > MAX_TOKEN_LENGTH:
        issues.append(Issue(
            ERROR, field,
            f"'{value}' is {len(value)} characters; the limit is {MAX_TOKEN_LENGTH}",
        ))

    clash = next(
        (t for t in existing if t.field == field and t.value.lower() == value.lower()),
        None,
    )
    if clash is not None:
        if clash.active:
            issues.append(Issue(ERROR, field, f"'{clash.value}' is already in the vocabulary"))
        else:
            issues.append(Issue(
                WARNING, field,
                f"'{clash.value}' exists but is retired - re-activate it instead of adding a duplicate",
            ))

    return issues


# ---------------------------------------------------------------------------
# Conventions
# ---------------------------------------------------------------------------

def validate_convention(
    conv: NamingConvention,
    vocabulary: Sequence[TokenEntry] = (),
    existing: Sequence[NamingConvention] = (),
    *,
    strict_vocabulary: bool = True,
) -> list[Issue]:
    """Validate one authored convention.

    *vocabulary* is the show's token list, *existing* the conventions already
    on the sheet (the row being edited is excluded by ``id``, so re-saving an
    unchanged row is not a duplicate).

    ``strict_vocabulary=False`` downgrades off-vocabulary tokens to warnings —
    used when importing a sheet authored before a token was retired, so the
    import reports the drift instead of refusing the whole file.
    """
    issues: list[Issue] = []

    allowed = {f: {t.value for t in vocabulary if t.field == f and t.active} for f in FIELDS}
    known = {f: {t.value for t in vocabulary if t.field == f} for f in FIELDS}

    for field in FIELDS:
        value = (getattr(conv, field) or "").strip()

        if not value:
            issues.append(Issue(ERROR, field, "required - all five tokens must be set"))
            continue

        if SEPARATOR in value:
            issues.append(Issue(
                ERROR, field,
                f"'{value}' contains '{SEPARATOR}' - tokens cannot contain the separator",
            ))
        elif not token_pattern(field).match(value):
            issues.append(Issue(ERROR, field, _charset_message(field, value)))

        if not vocabulary:
            continue
        if value in allowed[field]:
            continue

        severity = ERROR if strict_vocabulary else WARNING
        if value in known[field]:
            issues.append(Issue(
                severity, field,
                f"'{value}' is retired from this show's vocabulary",
            ))
        else:
            issues.append(Issue(
                severity, field,
                f"'{value}' is not in this show's {FIELD_LABELS[field]} vocabulary - "
                f"add it in Token Vocabulary first",
            ))

    # Uniqueness is only meaningful once the tokens themselves are well formed.
    if not has_errors(issues):
        # A row is excluded from its own clash check by id, but only when it
        # HAS an id: every not-yet-saved row carries id=None, and treating
        # None == None as "same row" would let two identical unsaved rows pass.
        def is_self(candidate: NamingConvention) -> bool:
            return conv.id is not None and candidate.id == conv.id

        clash = next(
            (
                c for c in existing
                if c.active and not is_self(c) and c.full_name == conv.full_name
            ),
            None,
        )
        if clash is not None:
            issues.append(Issue(ERROR, "", f"'{conv.full_name}' is already on the sheet"))

    return issues


def unusable_tokens(vocabulary: Sequence[TokenEntry]) -> list[TokenEntry]:
    """Vocabulary entries that can no longer appear in a composed name.

    Existing values are only validated when the supe edits them, so a token
    authored under the old underscore-joined format can sit in a sheet unnoticed
    until someone tries to build a name from it. The move to camelCase made two
    kinds of value unusable in the four CAMEL_FIELDS: any with a capital of its
    own (`lowRes` composes to a name that decomposes into five runs, not four)
    and any starting with a digit.

    Returns the ACTIVE offenders, so a caller can tell the supe which entries
    need renaming. Retired ones are left out: they cannot be picked, and the
    names that used them stay resolvable.
    """
    return [
        token for token in vocabulary
        if token.active
        and token.field in CAMEL_FIELDS
        and not token_pattern(token.field).match(token.value)
    ]


def validate_sheet(
    conventions: Sequence[NamingConvention],
    vocabulary: Sequence[TokenEntry] = (),
    *,
    strict_vocabulary: bool = True,
) -> dict[int, list[Issue]]:
    """Validate a whole sheet before saving.

    Returns ``{row_index: issues}`` for rows with findings only, so the caller
    can highlight exactly those rows. Each row is checked against every other
    row, so a duplicate pair is reported on both rows rather than only the
    second one — the supe needs to see both to decide which to change.
    """
    result: dict[int, list[Issue]] = {}
    for index, conv in enumerate(conventions):
        others = [c for i, c in enumerate(conventions) if i != index]
        issues = validate_convention(
            conv, vocabulary, others, strict_vocabulary=strict_vocabulary
        )
        if issues:
            result[index] = issues
    return result


def validate_name(
    name: str,
    vocabulary: Sequence[TokenEntry] = (),
    conventions: Sequence[NamingConvention] = (),
) -> list[Issue]:
    """Check an artist-supplied cache name against the show's authored sheet.

    This is the downstream entry point (Houdini/Maya publish checks): a name is
    valid only when the supe authored it. Off-sheet names are errors even when
    every individual token is legal, because the sheet — not the token lists —
    is what the supe signed off on.

    The sheet check is unconditional: an empty *conventions* means nothing is
    approved, so every name fails. Anything else would silently approve every
    well-formed name on a show whose sheet is empty or fully retired — exactly
    the case a publish check exists to catch.
    """
    from .schema import parse_name

    try:
        conv = parse_name(name)
    except ValueError as exc:
        return [Issue(ERROR, "", str(exc))]

    issues = validate_convention(conv, vocabulary, (), strict_vocabulary=True)
    if has_errors(issues):
        return issues

    if not any(c.active and c.full_name == conv.full_name for c in conventions):
        return [Issue(
            ERROR, "",
            f"'{name}' is not an approved element for this show - "
            f"ask the FX supervisor to add it to the naming sheet",
        )]
    return issues
