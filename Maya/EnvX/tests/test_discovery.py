"""Tests for assembly_pipeline.core.discovery."""

import pytest

from assembly_pipeline.core import discovery


def test_infer_asset_type():
    assert discovery.infer_asset_type("propChair") == "prop"
    assert discovery.infer_asset_type("charHero") == "char"
    assert discovery.infer_asset_type("envColosseum") == "env"
    assert discovery.infer_asset_type("vhclMIG21Tony") == "vhcl"


def test_infer_asset_type_unknown_prefix_is_other():
    """An unrecognised prefix must not make an asset vanish from the browser."""
    assert discovery.infer_asset_type("weaponSword") == "other"


def test_find_published_assets_lists_only_published(show):
    found = discovery.find_published_assets(show.assets_path)
    names = [asset.name for asset in found]
    assert names == ["charHero", "propChair", "propJug", "propTable"]
    assert "propUnpublished" not in names
    assert "envColosseum" not in names


def test_find_published_assets_filters_by_type(show):
    props = discovery.find_published_assets(show.assets_path, asset_types=("prop",))
    assert [asset.name for asset in props] == ["propChair", "propJug", "propTable"]


def test_find_published_assets_reads_model_variants(show):
    found = {a.name: a for a in discovery.find_published_assets(show.assets_path)}
    assert found["propChair"].model_variants == ("AvA", "BvA", "CvA")
    assert found["propTable"].model_variants == ("AvA",)
    assert found["propJug"].model_variants == ("AvA", "BvA")


def test_find_published_assets_reads_lookdev_variants(show):
    found = {a.name: a for a in discovery.find_published_assets(show.assets_path)}
    assert found["propChair"].lookdev_variants == ("AvA",)


def test_default_model_variant_falls_back(show):
    found = {a.name: a for a in discovery.find_published_assets(show.assets_path)}
    assert found["propChair"].default_model_variant == "AvA"


def test_find_published_assets_finds_thumbnail(show):
    found = {a.name: a for a in discovery.find_published_assets(show.assets_path)}
    assert found["propChair"].thumbnail is not None
    assert found["propChair"].thumbnail.name == "thumbnail.jpg"
    # v002 is the latest release, so its thumbnail wins.
    assert found["propChair"].thumbnail.parent.name == "v002"
    assert found["propTable"].thumbnail is None


def test_find_published_assets_missing_assets_path():
    assert discovery.find_published_assets("Z:/nope/Assets") == []


def test_read_master_variants(show):
    variants = discovery.read_master_variants(show.masters["propChair"])
    assert variants["modelVariant"] == ("AvA", "BvA", "CvA")


def test_read_master_variants_missing_file(tmp_path):
    assert discovery.read_master_variants(tmp_path / "nope.usda") == {}


def test_read_master_variants_unparseable_layer(tmp_path):
    """A corrupt master must degrade to 'no variants', not raise — one bad asset
    should never break the whole browser listing."""
    bad = tmp_path / "broken_master.usda"
    bad.write_text("this is not usda at all {{{", encoding="utf-8")
    assert discovery.read_master_variants(bad) == {}


# ---------------------------------------------------------------------------
# Multi-select variant resolution
# ---------------------------------------------------------------------------

def test_common_model_variants_single_asset(show):
    found = {a.name: a for a in discovery.find_published_assets(show.assets_path)}
    assert discovery.common_model_variants([found["propChair"]]) == ["AvA", "BvA", "CvA"]


def test_common_model_variants_intersection(show):
    """propChair has AvA/BvA/CvA and propJug has AvA/BvA — only the overlap is a
    valid choice for a selection containing both."""
    found = {a.name: a for a in discovery.find_published_assets(show.assets_path)}
    common = discovery.common_model_variants([found["propChair"], found["propJug"]])
    assert common == ["AvA", "BvA"]


def test_common_model_variants_narrows_to_one(show):
    found = {a.name: a for a in discovery.find_published_assets(show.assets_path)}
    common = discovery.common_model_variants(
        [found["propChair"], found["propJug"], found["propTable"]]
    )
    assert common == ["AvA"]


def test_common_model_variants_empty_selection():
    assert discovery.common_model_variants([]) == []


def test_common_model_variants_no_overlap():
    a = discovery.PublishedAsset("propA", "prop", None, model_variants=("AvA",))
    b = discovery.PublishedAsset("propB", "prop", None, model_variants=("ZvZ",))
    assert discovery.common_model_variants([a, b]) == []


def test_resolve_model_variant_honours_a_published_request(show):
    found = {a.name: a for a in discovery.find_published_assets(show.assets_path)}
    assert discovery.resolve_model_variant(found["propChair"], "CvA") == ("CvA", False)


def test_resolve_model_variant_substitutes_when_unpublished(show):
    """propTable publishes only AvA, so a CvA request must fall back and say so."""
    found = {a.name: a for a in discovery.find_published_assets(show.assets_path)}
    variant, substituted = discovery.resolve_model_variant(found["propTable"], "CvA")
    assert (variant, substituted) == ("AvA", True)


def test_resolve_model_variant_empty_request_uses_default(show):
    found = {a.name: a for a in discovery.find_published_assets(show.assets_path)}
    assert discovery.resolve_model_variant(found["propJug"], "") == ("AvA", False)


def test_resolve_model_variant_asset_without_variants_accepts_request():
    """No declared variants means no variantSet to validate against — the request
    passes through rather than being reported as a substitution."""
    asset = discovery.PublishedAsset("propBare", "prop", None, model_variants=())
    assert discovery.resolve_model_variant(asset, "BvA") == ("BvA", False)


def test_available_asset_types_ordering(show):
    found = discovery.find_published_assets(show.assets_path)
    assert discovery.available_asset_types(found) == ["char", "prop"]


# ---------------------------------------------------------------------------
# Lookdev pairing (XvY = model X, look Y)
#
# The rule is duplicated in METAL's usdManager.paired_lookdev because EnvX
# cannot import metal.utils. metal/tests/test_env_asset_master.py asserts the
# same table against that copy — keep the two in step.
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "lookdevs, model_variant, expected",
    [
        # Exact letter match wins.
        (("AvA", "AvB", "BvA"), "BvA", "BvA"),
        # Several looks for the model letter: the 'A' look is preferred, because
        # that is what an artist placing a model without stating a look expects.
        (("BvA", "BvB"), "BvA", "BvA"),
        (("BvB", "BvC"), "BvA", "BvB"),
        # No look authored against that model — decline rather than guess. The
        # master's own default is the only honest answer.
        (("AvA",), "BvA", ""),
        # Nothing to pair against.
        (("AvA",), "", ""),
        ((), "AvA", ""),
    ],
)
def test_pair_lookdev_for_model(lookdevs, model_variant, expected):
    assert discovery.pair_lookdev_for_model(lookdevs, model_variant) == expected


def test_paired_lookdev_variant_reads_the_master(show):
    """propJug publishes AvA, AvB and BvA looks, so a B model pairs to BvA."""
    assert discovery.paired_lookdev_variant(show.masters["propJug"], "BvA") == "BvA"
    assert discovery.paired_lookdev_variant(show.masters["propJug"], "AvA") == "AvA"


def test_paired_lookdev_variant_declines_when_no_matching_look(show):
    """propChair has B and C models but only an A look."""
    assert discovery.paired_lookdev_variant(show.masters["propChair"], "BvA") == ""


def test_paired_lookdev_variant_missing_master_is_empty(tmp_path):
    assert discovery.paired_lookdev_variant(tmp_path / "nope.usda", "AvA") == ""
