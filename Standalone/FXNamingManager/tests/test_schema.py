"""Schema tests — name composition, parsing, immutability."""
from __future__ import annotations

import pytest

from fx_naming.core.schema import (
    FIELDS,
    NamingConvention,
    default_vocabulary,
    duplicates,
    parse_name,
    sort_key,
)


def make(**overrides) -> NamingConvention:
    base = dict(
        asset_type="chr", element="smoke", lod="hi", variation="A", cache_type="vdb"
    )
    base.update(overrides)
    return NamingConvention(**base)


class TestFullName:
    def test_composes_five_tokens_in_field_order(self):
        assert make().full_name == "chrSmokeHiVdb_A"

    def test_tokens_maps_every_field(self):
        assert make().tokens == {
            "asset_type": "chr", "element": "smoke", "lod": "hi",
            "variation": "A", "cache_type": "vdb",
        }

    def test_full_name_follows_token_edits(self):
        conv = make().with_tokens(element="fire", lod="lo")
        assert conv.full_name == "chrFireLoVdb_A"


class TestImmutability:
    def test_with_tokens_returns_a_new_object(self):
        original = make()
        updated = original.with_tokens(element="fire")
        assert original.element == "smoke"
        assert updated.element == "fire"
        assert original is not updated

    def test_with_tokens_rejects_non_token_fields(self):
        with pytest.raises(ValueError, match="notes"):
            make().with_tokens(notes="nope")

    def test_with_meta_updates_non_token_fields(self):
        conv = make().with_meta(notes="hero element", active=False)
        assert conv.notes == "hero element"
        assert conv.active is False
        assert conv.full_name == "chrSmokeHiVdb_A"

    def test_frozen(self):
        with pytest.raises(Exception):
            make().element = "fire"  # type: ignore[misc]


class TestParseName:
    def test_round_trips(self):
        conv = parse_name("prpDebrisLoBgeo_B")
        assert conv.tokens == {
            "asset_type": "prp", "element": "debris", "lod": "lo",
            "variation": "B", "cache_type": "bgeo",
        }
        assert conv.full_name == "prpDebrisLoBgeo_B"

    @pytest.mark.parametrize(
        "name",
        [
            "chrSmokeHi_A",            # three camel tokens, not four
            "chrSmokeHiVdbExtra_A",    # five
            "chr_A",                   # one
            "chrsmokehivdb_A",         # all lowercase: no boundaries at all
            "chrSmokeHiVdb",           # no separator, so no variation
            "chrSmokeHiVdb_A_B",       # two separators
            "chr",
            "",
        ],
    )
    def test_rejects_wrong_token_count(self, name):
        with pytest.raises(ValueError):
            parse_name(name)

    def test_error_names_the_expected_format(self):
        with pytest.raises(ValueError, match="<assetType><Element><Lod><CacheType>_<variation>"):
            parse_name("chrSmoke_A")

    def test_a_lowercase_name_is_reported_as_a_token_count_problem(self):
        # The likeliest mistake: an artist types the old all-lowercase form.
        # It has the right separator count, so the message has to point at the
        # camelCase runs rather than at the separator.
        with pytest.raises(ValueError, match="camelCase token"):
            parse_name("charsmokefgvolume_010")


class TestSortAndDuplicates:
    def test_sort_key_is_case_insensitive_and_field_ordered(self):
        rows = [make(element="Water"), make(element="fire"), make(element="dust")]
        assert [c.element for c in sorted(rows, key=sort_key)] == ["dust", "fire", "Water"]

    def test_duplicates_reports_repeated_active_names(self):
        rows = [make(), make(), make(element="fire")]
        assert duplicates(rows) == ["chrSmokeHiVdb_A"]

    def test_duplicates_ignores_retired_rows(self):
        rows = [make(), make().with_meta(active=False)]
        assert duplicates(rows) == []


class TestDefaultVocabulary:
    def test_covers_every_field(self):
        fields = {t.field for t in default_vocabulary()}
        assert fields == set(FIELDS)

    def test_values_are_separator_free(self):
        assert all("_" not in t.value for t in default_vocabulary())

    def test_sort_order_restarts_per_field(self):
        first = {t.field: t.sort_order for t in reversed(default_vocabulary())}
        assert set(first.values()) == {0}
