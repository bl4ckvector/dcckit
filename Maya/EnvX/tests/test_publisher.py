"""Tests for the Maya-free parts of assembly_pipeline.tools.publisher.

publisher imports stage_builder, which must stay importable outside Maya (its
DCC imports are lazy). These tests would fail loudly if that ever regressed.
"""

from pathlib import Path

import pytest

from assembly_pipeline.core import paths as _paths
from assembly_pipeline.core.assembly import AssemblyElement, publish_assembly
from assembly_pipeline.tools import publisher


@pytest.fixture
def good_element(show):
    return AssemblyElement(
        prim_name="propChair",
        asset_name="propChair",
        master_usda=str(show.masters["propChair"]),
        model_variant="AvA",
    )


# ---------------------------------------------------------------------------
# validate_elements
# ---------------------------------------------------------------------------

def test_validate_accepts_a_good_element(good_element):
    assert publisher.validate_elements([good_element]) == []


def test_validate_rejects_empty_assembly():
    problems = publisher.validate_elements([])
    assert len(problems) == 1
    assert "empty" in problems[0].lower()


def test_validate_flags_missing_master(show):
    element = AssemblyElement(
        prim_name="propGhost",
        asset_name="propGhost",
        master_usda=str(show.assets_path / "propGhost" / "publish" / "master" / "propGhost_master.usda"),
        model_variant="AvA",
    )
    problems = publisher.validate_elements([element])
    assert any("master USD not found" in p for p in problems)


def test_validate_flags_missing_variant(show):
    element = AssemblyElement(
        prim_name="propChair",
        asset_name="propChair",
        master_usda=str(show.masters["propChair"]),
        model_variant="",
    )
    problems = publisher.validate_elements([element])
    assert any("no modelVariant" in p for p in problems)


def test_validate_flags_zero_scale(show):
    element = AssemblyElement(
        prim_name="propChair",
        asset_name="propChair",
        master_usda=str(show.masters["propChair"]),
        model_variant="AvA",
        scale=(0.0, 0.0, 0.0),
    )
    problems = publisher.validate_elements([element])
    assert any("scale is zero" in p for p in problems)


def test_validate_flags_missing_asset_name(show):
    element = AssemblyElement(
        prim_name="mystery",
        asset_name="",
        master_usda=str(show.masters["propChair"]),
        model_variant="AvA",
    )
    problems = publisher.validate_elements([element])
    assert any("source asset name" in p for p in problems)


def test_validate_reports_every_problem_at_once(show):
    """The artist should see all problems in one dialog, not one per attempt."""
    element = AssemblyElement(
        prim_name="broken",
        asset_name="",
        master_usda=str(show.assets_path / "nope" / "nope_master.usda"),
        model_variant="",
        scale=(0.0, 0.0, 0.0),
    )
    assert len(publisher.validate_elements([element])) == 4


# ---------------------------------------------------------------------------
# Release discovery
# ---------------------------------------------------------------------------

def test_latest_release_none_when_nothing_published(show):
    assert publisher.latest_release(show.assets_path, "envColosseum", "AvA") is None


def test_latest_release_returns_newest_version(show, good_element):
    publish_assembly(show.assets_path, "envColosseum", "AvA", [good_element])
    publish_assembly(show.assets_path, "envColosseum", "AvA", [good_element])

    latest = publisher.latest_release(show.assets_path, "envColosseum", "AvA")
    assert latest is not None
    assert latest.parent.name == "v002"


def test_list_releases_empty(show):
    assert publisher.list_releases(show.assets_path, "envColosseum") == []


def test_list_releases_across_variants_and_versions(show, good_element):
    publish_assembly(show.assets_path, "envColosseum", "AvA", [good_element])
    publish_assembly(show.assets_path, "envColosseum", "AvA", [good_element])
    publish_assembly(show.assets_path, "envColosseum", "BvA", [good_element])

    releases = publisher.list_releases(show.assets_path, "envColosseum")
    assert [(variant, version) for variant, version, _ in releases] == [
        ("AvA", "v001"),
        ("AvA", "v002"),
        ("BvA", "v001"),
    ]


def test_list_releases_skips_version_dirs_without_the_usda(show, good_element):
    publish_assembly(show.assets_path, "envColosseum", "AvA", [good_element])
    stray = show.assets_path / "envColosseum" / "env" / "release" / "AvA" / "v007"
    stray.mkdir(parents=True)

    releases = publisher.list_releases(show.assets_path, "envColosseum")
    assert [version for _, version, _ in releases] == ["v001"]


# ---------------------------------------------------------------------------
# Mount-spelling normalisation
# ---------------------------------------------------------------------------

def test_normalise_master_paths_rebases_unc_onto_the_show_root(show):
    """Reproduces the reported release failure: the master came off the Maya
    stage as a UNC path while the release folder was on the Q: mapped drive."""
    unc = (
        r"\\zasbgrstr006\zfxstorage\METAL\projects\A-Lib\Production"
        r"\Assets\propChair\publish\master\propChair_master.usda"
    )
    element = AssemblyElement(
        prim_name="propChair",
        asset_name="propChair",
        master_usda=unc,
        model_variant="AvA",
    )

    normalised = publisher.normalise_master_paths([element], show.assets_path)

    assert len(normalised) == 1
    # Rebased onto the show root, so it now points at a file that exists.
    assert Path(normalised[0].master_usda) == Path(str(show.masters["propChair"]))
    assert Path(normalised[0].master_usda).is_file()


def test_normalise_master_paths_preserves_everything_else(show):
    unc = (
        r"\\srv\share\Production\Assets\propChair\publish\master\propChair_master.usda"
    )
    element = AssemblyElement(
        prim_name="propChair7",
        asset_name="propChair",
        master_usda=unc,
        model_variant="BvA",
        translate=(1.0, 2.0, 3.0),
        scale=(2.0, 2.0, 2.0),
        active=False,
    )

    result = publisher.normalise_master_paths([element], show.assets_path)[0]

    assert result.prim_name == "propChair7"
    assert result.model_variant == "BvA"
    assert result.translate == (1.0, 2.0, 3.0)
    assert result.scale == (2.0, 2.0, 2.0)
    assert result.active is False


def test_normalise_master_paths_is_a_noop_for_correct_paths(show, good_element):
    result = publisher.normalise_master_paths([good_element], show.assets_path)
    assert result[0] == good_element


def test_normalise_restores_a_relative_reference(show):
    """The actual reported failure. Both spellings may name a reachable file, so
    existence checks pass either way — what breaks is relpath across mounts, and
    only normalising restores the relative reference the format needs."""
    unc = (
        r"\\zasbgrstr006\zfxstorage\METAL\projects\A-Lib\Production"
        r"\Assets\propChair\publish\master\propChair_master.usda"
    )
    release_dir = (
        r"Q:\METAL\projects\A-Lib\Production\Assets\envColosseum\env\release\AvA\v001"
    )
    drive_assets = r"Q:\METAL\projects\A-Lib\Production\Assets"

    # Un-normalised: cannot be related, so it degrades to an absolute reference.
    before = _paths.usd_relpath(unc, release_dir)
    assert not before.startswith("..")

    element = AssemblyElement(
        prim_name="propChair",
        asset_name="propChair",
        master_usda=unc,
        model_variant="AvA",
    )
    normalised = publisher.normalise_master_paths([element], drive_assets)[0]

    after = _paths.usd_relpath(normalised.master_usda, release_dir)
    assert after == "../../../../../propChair/publish/master/propChair_master.usda"


# ---------------------------------------------------------------------------
# Work-layer creation (Maya-free: only touches Sdf)
# ---------------------------------------------------------------------------

def test_ensure_layer_file_creates_a_valid_assembly_layer(tmp_path):
    """The work layer must be a real file with the assembly's root hierarchy —
    an anonymous in-memory layer is what loses an artist's layout on save."""
    from assembly_pipeline.tools import stage_builder

    layer_path = tmp_path / "work" / "envColosseum_assembly.usda"
    created = stage_builder._ensure_layer_file("envColosseum", layer_path)

    assert created.is_file()
    text = created.read_text(encoding="utf-8")
    assert 'defaultPrim = "envColosseum"' in text
    assert 'def Xform "envColosseum"' in text
    assert 'def Scope "geo"' in text


def test_ensure_layer_file_reads_back_as_an_empty_assembly(tmp_path):
    from assembly_pipeline.core.assembly import read_assembly
    from assembly_pipeline.tools import stage_builder

    layer_path = tmp_path / "envColosseum_assembly.usda"
    stage_builder._ensure_layer_file("envColosseum", layer_path)

    root, elements = read_assembly(layer_path)
    assert root == "envColosseum"
    assert elements == []


def test_ensure_layer_file_does_not_clobber_existing_work(tmp_path):
    """Reopening a scene must not wipe the layout already on disk."""
    from assembly_pipeline.tools import stage_builder

    layer_path = tmp_path / "envColosseum_assembly.usda"
    stage_builder._ensure_layer_file("envColosseum", layer_path)
    layer_path.write_text(
        layer_path.read_text(encoding="utf-8") + '\n# artist work marker\n',
        encoding="utf-8",
    )

    stage_builder._ensure_layer_file("envColosseum", layer_path)
    assert "# artist work marker" in layer_path.read_text(encoding="utf-8")


def test_stage_builder_imports_without_maya():
    """Guards the lazy-import contract: importing the Maya-side module headlessly
    must not pull in maya.cmds."""
    import sys

    from assembly_pipeline.tools import stage_builder  # noqa: F401

    assert "maya.cmds" not in sys.modules


# ---------------------------------------------------------------------------
# pair_lookdev_variants
#
# Why this exists: an element carrying only a modelVariant selection composes
# the referenced master's DEFAULT look, because the selection authored on the
# element is stronger than the master's modelVariant but says nothing about
# lookdevVariant. Model B geometry then gets model A's look, whose bindings
# target prim paths the geometry does not have, and the prop arrives at the
# shot unbound.
# ---------------------------------------------------------------------------

def _jug(show, model_variant, lookdev_variant=""):
    return AssemblyElement(
        prim_name="propJug",
        asset_name="propJug",
        master_usda=str(show.masters["propJug"]),
        model_variant=model_variant,
        lookdev_variant=lookdev_variant,
    )


def test_pair_lookdev_fills_in_the_matching_look(show):
    paired = publisher.pair_lookdev_variants([_jug(show, "BvA")])
    assert paired[0].lookdev_variant == "BvA"


def test_pair_lookdev_leaves_an_authored_choice_alone(show):
    """A deliberate look must survive an edit/re-release cycle."""
    paired = publisher.pair_lookdev_variants([_jug(show, "AvA", "AvB")])
    assert paired[0].lookdev_variant == "AvB"


def test_pair_lookdev_declines_when_no_look_matches(show, good_element):
    """propChair has a B model but only an A look. Leaving it empty keeps the
    master's default rather than binding B geometry to A's look."""
    element = AssemblyElement(
        prim_name="propChair",
        asset_name="propChair",
        master_usda=str(show.masters["propChair"]),
        model_variant="BvA",
    )
    assert publisher.pair_lookdev_variants([element])[0].lookdev_variant == ""


def test_pair_lookdev_is_a_noop_without_a_model_variant(show):
    assert publisher.pair_lookdev_variants([_jug(show, "")])[0].lookdev_variant == ""


def test_pair_lookdev_does_not_mutate_its_input(show):
    """AssemblyElement is frozen and the funnel returns new objects."""
    original = _jug(show, "BvA")
    publisher.pair_lookdev_variants([original])
    assert original.lookdev_variant == ""


def test_released_assembly_authors_both_variant_selections(show):
    """End to end through the format: both axes land in the written layer."""
    usda_path, _ = publish_assembly(
        show.assets_path,
        show.env_asset,
        "AvA",
        publisher.pair_lookdev_variants([_jug(show, "BvA")]),
    )
    text = usda_path.read_text(encoding="utf-8")
    assert 'string modelVariant = "BvA"' in text
    assert 'string lookdevVariant = "BvA"' in text
