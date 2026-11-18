"""Validator tests — token charset, controlled vocabulary, uniqueness."""
from __future__ import annotations

import pytest

from fx_naming.core.schema import NamingConvention, TokenEntry
from fx_naming.core.validator import (
    ERROR,
    WARNING,
    has_errors,
    unusable_tokens,
    validate_convention,
    validate_name,
    validate_sheet,
    validate_token_value,
)


@pytest.fixture
def vocabulary() -> list[TokenEntry]:
    values = {
        "asset_type": ["chr", "prp"],
        "element":    ["smoke", "fire"],
        "lod":        ["hi", "lo"],
        "variation":  ["A", "B"],
        "cache_type": ["vdb", "bgeo"],
    }
    return [
        TokenEntry(field=field, value=value)
        for field, entries in values.items()
        for value in entries
    ]


def make(**overrides) -> NamingConvention:
    base = dict(asset_type="chr", element="smoke", lod="hi", variation="A", cache_type="vdb")
    base.update(overrides)
    return NamingConvention(**base)


class TestValidateTokenValue:
    def test_accepts_alphanumeric(self):
        assert validate_token_value("element", "smoke01") == []

    def test_rejects_empty(self):
        issues = validate_token_value("element", "  ")
        assert has_errors(issues)

    def test_rejects_separator(self):
        issues = validate_token_value("element", "hero_smoke")
        assert has_errors(issues)
        assert "separates tokens" in issues[0].message

    @pytest.mark.parametrize("value", ["hero smoke", "smoke-01", "smoke.a", "smøke"])
    def test_rejects_illegal_characters(self, value):
        assert has_errors(validate_token_value("element", value))

    @pytest.mark.parametrize("field", ["asset_type", "element", "lod", "cache_type"])
    def test_rejects_a_capital_in_a_camel_field(self, field):
        # An inner capital is a token boundary in the composed name, so
        # "whiteWater" would parse back out as two tokens.
        issues = validate_token_value(field, "whiteWater")
        assert has_errors(issues)
        assert "camelCase" in issues[0].message

    @pytest.mark.parametrize("field", ["asset_type", "element", "lod", "cache_type"])
    def test_rejects_a_leading_digit_in_a_camel_field(self, field):
        # "2d" composes with no capital in front of it, leaving no boundary at
        # all: char + 2d -> "char2d", which reads as one token.
        assert has_errors(validate_token_value(field, "2d"))

    def test_accepts_a_trailing_digit_in_a_camel_field(self):
        # A digit that is not leading keeps its boundary: char + Bg2 -> "charBg2".
        assert validate_token_value("lod", "bg2") == []

    def test_variation_still_accepts_capitals_and_digits(self):
        # variation is the tail after the separator and is never decomposed,
        # which is why the studio's numeric variants are legal there.
        assert validate_token_value("variation", "010") == []
        assert validate_token_value("variation", "A") == []

    def test_rejects_over_length(self):
        issues = validate_token_value("element", "s" * 25)
        assert has_errors(issues)
        assert "limit is 24" in issues[0].message

    def test_rejects_unknown_field(self):
        issues = validate_token_value("nope", "smoke")
        assert has_errors(issues)

    def test_rejects_duplicate_active_value(self, vocabulary):
        issues = validate_token_value("element", "smoke", vocabulary)
        assert has_errors(issues)
        assert "already in the vocabulary" in issues[0].message

    def test_duplicate_check_is_case_insensitive(self, vocabulary):
        assert has_errors(validate_token_value("element", "SMOKE", vocabulary))

    def test_retired_duplicate_is_a_warning_not_an_error(self):
        retired = [TokenEntry(field="element", value="smoke", active=False)]
        issues = validate_token_value("element", "smoke", retired)
        assert not has_errors(issues)
        assert issues[0].severity == WARNING


class TestValidateConvention:
    def test_accepts_in_vocabulary_convention(self, vocabulary):
        assert validate_convention(make(), vocabulary) == []

    def test_rejects_missing_token(self, vocabulary):
        issues = validate_convention(make(variation=""), vocabulary)
        assert has_errors(issues)
        assert issues[0].field == "variation"

    def test_rejects_off_vocabulary_token(self, vocabulary):
        issues = validate_convention(make(element="magic"), vocabulary)
        assert has_errors(issues)
        assert "not in this show's Element vocabulary" in issues[0].message

    def test_off_vocabulary_is_a_warning_when_not_strict(self, vocabulary):
        issues = validate_convention(make(element="magic"), vocabulary, strict_vocabulary=False)
        assert not has_errors(issues)
        assert issues[0].severity == WARNING

    def test_retired_token_reports_as_retired(self):
        vocab = [
            TokenEntry(field="asset_type", value="chr"),
            TokenEntry(field="element", value="smoke", active=False),
            TokenEntry(field="lod", value="hi"),
            TokenEntry(field="variation", value="A"),
            TokenEntry(field="cache_type", value="vdb"),
        ]
        issues = validate_convention(make(), vocab)
        assert has_errors(issues)
        assert "retired" in issues[0].message

    def test_empty_vocabulary_skips_the_vocabulary_check(self):
        assert validate_convention(make(element="anything")) == []

    def test_rejects_separator_in_token(self, vocabulary):
        issues = validate_convention(make(element="hero_smoke"), vocabulary)
        assert has_errors(issues)

    def test_rejects_duplicate_of_existing_row(self, vocabulary):
        existing = [make(id=1)]
        issues = validate_convention(make(id=None), vocabulary, existing)
        assert has_errors(issues)
        assert "already on the sheet" in issues[-1].message

    def test_row_does_not_clash_with_itself(self, vocabulary):
        existing = [make(id=7)]
        assert validate_convention(make(id=7), vocabulary, existing) == []

    def test_retired_existing_row_does_not_block_a_re_add(self, vocabulary):
        existing = [make(id=1).with_meta(active=False)]
        assert validate_convention(make(), vocabulary, existing) == []

    def test_two_unsaved_rows_clash(self, vocabulary):
        """Both rows carry id=None before their first save; that must not read
        as 'the same row' and skip the duplicate check."""
        issues = validate_convention(make(id=None), vocabulary, [make(id=None)])
        assert has_errors(issues)
        assert "already on the sheet" in issues[-1].message


class TestUnusableTokens:
    """Values authored before camelCase that can no longer compose a name.

    Real case this exists for: the studio defaults shipped `lod=lowRes` and
    `lod=highRes`. Neither was ever used in an authored convention, so nothing
    on disk broke — but both would silently stop composing, and existing
    vocabulary is only validated when the supe edits it.
    """

    def test_flags_an_inner_capital(self):
        tokens = [TokenEntry(field="lod", value="lowRes")]
        assert [t.value for t in unusable_tokens(tokens)] == ["lowRes"]

    def test_flags_a_leading_digit(self):
        tokens = [TokenEntry(field="element", value="2dSmoke")]
        assert len(unusable_tokens(tokens)) == 1

    def test_ignores_retired_values(self):
        # A retired value cannot be picked, and names that already used it stay
        # resolvable - reporting it would be noise the supe cannot act on.
        tokens = [TokenEntry(field="lod", value="lowRes", active=False)]
        assert unusable_tokens(tokens) == []

    def test_ignores_the_variation_field(self):
        # variation is the tail after the separator and is never decomposed.
        tokens = [TokenEntry(field="variation", value="A")]
        assert unusable_tokens(tokens) == []

    def test_clean_vocabulary_reports_nothing(self, vocabulary):
        assert unusable_tokens(vocabulary) == []


class TestValidateSheet:
    def test_clean_sheet_has_no_issues(self, vocabulary):
        rows = [make(), make(element="fire")]
        assert validate_sheet(rows, vocabulary) == {}

    def test_duplicate_pair_is_reported_on_both_rows(self, vocabulary):
        rows = [make(), make()]
        issues = validate_sheet(rows, vocabulary)
        assert set(issues) == {0, 1}

    def test_only_offending_rows_are_returned(self, vocabulary):
        rows = [make(), make(element="magic")]
        issues = validate_sheet(rows, vocabulary)
        assert set(issues) == {1}


class TestValidateName:
    def test_accepts_an_authored_name(self, vocabulary):
        assert validate_name("chrSmokeHiVdb_A", vocabulary, [make()]) == []

    def test_rejects_malformed_name(self, vocabulary):
        issues = validate_name("chr_smoke", vocabulary, [make()])
        assert has_errors(issues)

    def test_rejects_legal_tokens_that_are_not_on_the_sheet(self, vocabulary):
        issues = validate_name("chrFireLoBgeo_B", vocabulary, [make()])
        assert has_errors(issues)
        assert "not an approved element" in issues[0].message

    def test_rejects_off_vocabulary_token(self, vocabulary):
        issues = validate_name("chrMagicHiVdb_A", vocabulary, [make()])
        assert has_errors(issues)

    def test_retired_sheet_row_is_not_approved(self, vocabulary):
        issues = validate_name("chrSmokeHiVdb_A", vocabulary, [make().with_meta(active=False)])
        assert has_errors(issues)

    def test_empty_sheet_approves_nothing(self, vocabulary):
        """A show with no authored conventions must reject every name, not fall
        through to 'all tokens legal, so fine'."""
        issues = validate_name("chrSmokeHiVdb_A", vocabulary, [])
        assert has_errors(issues)
        assert "not an approved element" in issues[0].message


class TestIssue:
    def test_str_includes_field_label(self):
        issues = validate_token_value("cache_type", "")
        assert str(issues[0]) == f"[{ERROR}] Cache Type: value cannot be empty"

    def test_str_omits_label_for_row_level_issues(self, vocabulary):
        issues = validate_convention(make(), vocabulary, [make(id=1)])
        assert str(issues[-1]) == f"[{ERROR}] 'chrSmokeHiVdb_A' is already on the sheet"
