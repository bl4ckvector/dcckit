"""Tests for assembly_pipeline.core.assembly — the EnvX-compatible file format."""

import json
from pathlib import Path

import pytest

from assembly_pipeline.core import paths
from assembly_pipeline.core.assembly import (
    AssemblyElement,
    AssemblyError,
    assign_prim_names,
    publish_assembly,
    read_assembly,
    unique_prim_name,
    write_assembly,
    write_sidecar_json,
)

# A verbatim excerpt of an assembly authored by METAL's EnvX plugin
# (A-Lib/Production/Assets/envHouse/env/release/AvA/v001/envHouse_env.usda).
# Kept inline rather than read off Q: so the interop guarantee is testable
# offline and does not silently pass when the share is unmounted.
ENVX_AUTHORED = """#usda 1.0
(
    defaultPrim = "envHouse"
)

def Xform "envHouse"
{
    float3 xformOp:rotateXYZ
    float3 xformOp:scale
    double3 xformOp:translate
    uniform token[] xformOpOrder = ["xformOp:translate", "xformOp:rotateXYZ", "xformOp:scale"]

    def Scope "geo"
    {
        def Xform "propJug" (
            instanceable = true
            prepend references = @../../../../../propJug/publish/master/propJug_master.usda@</propJug>
            variants = {
                string modelVariant = "AvA"
            }
        )
        {
            float3 xformOp:rotateXYZ = (0, 0, 0)
            float3 xformOp:scale = (1, 1, 1)
            double3 xformOp:translate = (0, 0, 0)
            uniform token[] xformOpOrder = ["xformOp:translate", "xformOp:rotateXYZ", "xformOp:scale"]
        }

        def Xform "propJug1" (
            instanceable = true
            prepend references = @../../../../../propJug/publish/master/propJug_master.usda@</propJug>
            variants = {
                string modelVariant = "BvA"
            }
        )
        {
            float3 xformOp:rotateXYZ = (0, 0, 0)
            float3 xformOp:scale = (1, 1, 1)
            double3 xformOp:translate = (0, 0, 3.5029818020244075)
            uniform token[] xformOpOrder = ["xformOp:translate", "xformOp:rotateXYZ", "xformOp:scale"]
        }

        def Xform "propChair" (
            instanceable = true
            prepend references = @../../../../../propChair/publish/master/propChair_master.usda@</propChair>
            variants = {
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
"""


@pytest.fixture
def elements(show):
    """Three elements: two instances of propJug plus one propChair."""
    return [
        AssemblyElement(
            prim_name="",
            asset_name="propJug",
            master_usda=str(show.masters["propJug"]),
            model_variant="AvA",
        ),
        AssemblyElement(
            prim_name="",
            asset_name="propJug",
            master_usda=str(show.masters["propJug"]),
            model_variant="BvA",
            translate=(0.0, 0.0, 3.5029818020244075),
        ),
        AssemblyElement(
            prim_name="",
            asset_name="propChair",
            master_usda=str(show.masters["propChair"]),
            model_variant="AvA",
            translate=(1.5, 0.0, -2.0),
            rotate=(0.0, 90.0, 0.0),
            scale=(2.0, 2.0, 2.0),
        ),
    ]


@pytest.fixture
def release_dir(show):
    return show.assets_path / "envColosseum" / "env" / "release" / "AvA" / "v001"


# ---------------------------------------------------------------------------
# Prim naming
# ---------------------------------------------------------------------------

def test_unique_prim_name_first_instance_is_bare():
    assert unique_prim_name("propJug", []) == "propJug"


def test_unique_prim_name_suffixes_later_instances():
    assert unique_prim_name("propJug", ["propJug"]) == "propJug1"
    assert unique_prim_name("propJug", ["propJug", "propJug1"]) == "propJug2"


def test_unique_prim_name_skips_taken_suffixes():
    assert unique_prim_name("propJug", ["propJug", "propJug1", "propJug3"]) == "propJug2"


def test_assign_prim_names_matches_envx_numbering(elements):
    named = assign_prim_names(elements)
    assert [e.prim_name for e in named] == ["propJug", "propJug1", "propChair"]


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------

def test_write_assembly_layer_metadata(elements, release_dir):
    out = write_assembly(release_dir / "envColosseum_env.usda", "envColosseum", elements)
    text = out.read_text(encoding="utf-8")
    assert text.startswith("#usda 1.0")
    assert 'defaultPrim = "envColosseum"' in text


def test_write_assembly_root_ops_are_declared_without_values(elements, release_dir):
    """The root's xform stack is declared but unauthored — downstream shot layout
    overrides it. Authoring identity values here would defeat that."""
    out = write_assembly(release_dir / "envColosseum_env.usda", "envColosseum", elements)
    text = out.read_text(encoding="utf-8")
    root_block = text.split('def Scope "geo"')[0]
    assert "float3 xformOp:rotateXYZ\n" in root_block
    assert "float3 xformOp:scale\n" in root_block
    assert "double3 xformOp:translate\n" in root_block
    assert "xformOp:translate = " not in root_block


def test_write_assembly_uses_geo_scope(elements, release_dir):
    out = write_assembly(release_dir / "envColosseum_env.usda", "envColosseum", elements)
    assert 'def Scope "geo"' in out.read_text(encoding="utf-8")


def test_write_assembly_elements_are_instanceable(elements, release_dir):
    """Components are where all of the geometry sharing is — every prop stays
    instanceable."""
    out = write_assembly(release_dir / "envColosseum_env.usda", "envColosseum", elements)
    text = out.read_text(encoding="utf-8")
    assert text.count("instanceable = true") == 3


def test_write_assembly_does_not_instance_a_nested_env(elements, release_dir, env_master):
    """An env placed inside an env must NOT be instanceable.

    Everything below an instance root is an instance proxy and USD refuses every
    opinion authored on one — silently, for a text layer. Instancing an assembly
    locks every prop inside it against pruning, hiding and re-pointing, in
    exchange for a prototype holding a Scope and a few Xforms.
    """
    nested = AssemblyElement(
        prim_name="",
        asset_name="envWing",
        master_usda=str(env_master),
        model_variant="AvA",
    )
    out = write_assembly(
        release_dir / "envColosseum_env.usda", "envColosseum", elements + [nested]
    )
    text = out.read_text(encoding="utf-8")

    wing_block = text.split('def Xform "envWing"')[1].split("}")[0]
    assert "instanceable = true" not in wing_block, (
        "a nested env element must not be instanceable"
    )
    # ...and the props beside it are untouched.
    assert text.count("instanceable = true") == 3


def test_an_unreadable_master_is_treated_as_a_component(elements, release_dir, tmp_path):
    """Placement must not fail, nor silently de-instance, when the master cannot
    be read — an unmounted share or a half-written file. Unknown kind keeps the
    old behaviour and METAL repairs it when it builds the env master."""
    missing = AssemblyElement(
        prim_name="",
        asset_name="propGhost",
        master_usda=str(tmp_path / "nope" / "propGhost_master.usda"),
        model_variant="AvA",
    )
    out = write_assembly(
        release_dir / "envColosseum_env.usda", "envColosseum", elements + [missing]
    )
    assert out.read_text(encoding="utf-8").count("instanceable = true") == 4


def test_write_assembly_references_are_relative(elements, release_dir):
    """Absolute Q: paths would break the moment a show is mirrored locally."""
    out = write_assembly(release_dir / "envColosseum_env.usda", "envColosseum", elements)
    text = out.read_text(encoding="utf-8")
    assert (
        "prepend references = "
        "@../../../../../propJug/publish/master/propJug_master.usda@</propJug>"
    ) in text
    assert ":/" not in text.split('def Scope "geo"')[1]


def test_write_assembly_authors_variant_selections(elements, release_dir):
    out = write_assembly(release_dir / "envColosseum_env.usda", "envColosseum", elements)
    text = out.read_text(encoding="utf-8")
    assert 'string modelVariant = "AvA"' in text
    assert 'string modelVariant = "BvA"' in text


def test_write_assembly_op_precision_matches_envx(elements, release_dir):
    """double3 translate / float3 rotate / float3 scale — same as EnvX, so a
    downstream diff between the two tools' output is empty."""
    out = write_assembly(release_dir / "envColosseum_env.usda", "envColosseum", elements)
    text = out.read_text(encoding="utf-8")
    assert "double3 xformOp:translate = (1.5, 0, -2)" in text
    assert "float3 xformOp:rotateXYZ = (0, 90, 0)" in text
    assert "float3 xformOp:scale = (2, 2, 2)" in text


def test_write_assembly_creates_parent_dirs(elements, show):
    out = write_assembly(
        show.assets_path / "envColosseum" / "env" / "release" / "ZvZ" / "v009" / "x_env.usda",
        "envColosseum",
        elements,
    )
    assert out.is_file()


def test_write_assembly_replaces_an_existing_layer(elements, release_dir):
    """Releases always target a fresh version folder, so this should never fire in
    practice — but writing to an occupied path must replace it, not append to or
    throw on the old content."""
    target = release_dir / "envColosseum_env.usda"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        '#usda 1.0\n(\n    defaultPrim = "STALE"\n)\n\ndef Xform "STALE"\n{\n}\n',
        encoding="utf-8",
    )

    out = write_assembly(target, "envColosseum", elements)
    text = out.read_text(encoding="utf-8")
    assert "STALE" not in text
    assert 'defaultPrim = "envColosseum"' in text

    _, back = read_assembly(out)
    assert len(back) == 3


def test_write_assembly_marks_inactive_elements(show, release_dir):
    element = AssemblyElement(
        prim_name="propChair",
        asset_name="propChair",
        master_usda=str(show.masters["propChair"]),
        model_variant="AvA",
        active=False,
    )
    out = write_assembly(release_dir / "envColosseum_env.usda", "envColosseum", [element])
    assert "active = false" in out.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# Sidecar JSON
# ---------------------------------------------------------------------------

def test_sidecar_json_schema(elements, release_dir):
    usda = write_assembly(release_dir / "envColosseum_env.usda", "envColosseum", elements)
    js = write_sidecar_json(usda, "envColosseum", "AvA", elements)

    payload = json.loads(js.read_text(encoding="utf-8"))
    assert payload["asset_name"] == "envColosseum"
    assert payload["variant"] == "AvA"
    assert Path(payload["env_file"]) == usda
    assert set(payload["data"]) == {"propJug", "propChair"}


def test_sidecar_json_collapses_instances_to_one_entry_per_asset(elements, release_dir):
    """EnvX's manifest is a per-asset summary, not a per-instance list; the USD
    layer is the authority on instances. Two propJugs must yield one entry."""
    usda = write_assembly(release_dir / "envColosseum_env.usda", "envColosseum", elements)
    js = write_sidecar_json(usda, "envColosseum", "AvA", elements)
    payload = json.loads(js.read_text(encoding="utf-8"))

    assert len(payload["data"]) == 2
    # First occurrence wins, so propJug records AvA (not the second instance's BvA).
    assert payload["data"]["propJug"]["version"] == "AvA"


def test_sidecar_json_field_semantics(elements, release_dir):
    """'variant' holds the element name and 'version' the model variant, and the
    booleans are stringified. Odd, but it is EnvX's schema."""
    usda = write_assembly(release_dir / "envColosseum_env.usda", "envColosseum", elements)
    js = write_sidecar_json(usda, "envColosseum", "AvA", elements)
    entry = json.loads(js.read_text(encoding="utf-8"))["data"]["propChair"]

    assert entry["asset"] == "envColosseum"
    assert entry["variant"] == "propChair"
    assert entry["version"] == "AvA"
    assert entry["reference_type"] == "reference"
    assert entry["visibility"] == "True"
    assert entry["active"] == "True"
    assert entry["proxy"] == "False"


def test_sidecar_json_sits_beside_the_usda(elements, release_dir):
    usda = write_assembly(release_dir / "envColosseum_env.usda", "envColosseum", elements)
    js = write_sidecar_json(usda, "envColosseum", "AvA", elements)
    assert js == release_dir / "envColosseum_env.json"


# ---------------------------------------------------------------------------
# Reading / round trip
# ---------------------------------------------------------------------------

def test_round_trip_preserves_elements(elements, release_dir):
    usda = write_assembly(release_dir / "envColosseum_env.usda", "envColosseum", elements)
    root, back = read_assembly(usda)

    assert root == "envColosseum"
    assert [e.prim_name for e in back] == ["propJug", "propJug1", "propChair"]
    assert [e.asset_name for e in back] == ["propJug", "propJug", "propChair"]
    assert [e.model_variant for e in back] == ["AvA", "BvA", "AvA"]


def test_round_trip_preserves_transforms(elements, release_dir):
    usda = write_assembly(release_dir / "envColosseum_env.usda", "envColosseum", elements)
    _, back = read_assembly(usda)
    chair = next(e for e in back if e.prim_name == "propChair")

    assert chair.translate == pytest.approx((1.5, 0.0, -2.0))
    assert chair.rotate == pytest.approx((0.0, 90.0, 0.0))
    assert chair.scale == pytest.approx((2.0, 2.0, 2.0))


def test_round_trip_resolves_references_back_to_absolute(elements, release_dir, show):
    usda = write_assembly(release_dir / "envColosseum_env.usda", "envColosseum", elements)
    _, back = read_assembly(usda)
    chair = next(e for e in back if e.prim_name == "propChair")

    assert Path(chair.master_usda) == Path(str(show.masters["propChair"]))
    assert Path(chair.master_usda).is_file()


def test_read_envx_authored_assembly(tmp_path):
    """The headline interop guarantee: this tool must read what METAL's EnvX
    plugin wrote."""
    release_dir = tmp_path / "Assets" / "envHouse" / "env" / "release" / "AvA" / "v001"
    release_dir.mkdir(parents=True)
    usda = release_dir / "envHouse_env.usda"
    usda.write_text(ENVX_AUTHORED, encoding="utf-8")

    root, elements = read_assembly(usda)

    assert root == "envHouse"
    assert [e.prim_name for e in elements] == ["propJug", "propJug1", "propChair"]
    assert [e.asset_name for e in elements] == ["propJug", "propJug", "propChair"]
    assert [e.model_variant for e in elements] == ["AvA", "BvA", "AvA"]
    jug1 = elements[1]
    assert jug1.translate == pytest.approx((0.0, 0.0, 3.5029818020244075))
    # Relative reference resolves five levels up into Assets/.
    assert Path(jug1.master_usda) == (
        tmp_path / "Assets" / "propJug" / "publish" / "master" / "propJug_master.usda"
    )


def test_read_assembly_missing_file(tmp_path):
    with pytest.raises(AssemblyError):
        read_assembly(tmp_path / "nope.usda")


def test_read_assembly_without_geo_scope(tmp_path):
    usda = tmp_path / "empty_env.usda"
    usda.write_text(
        '#usda 1.0\n(\n    defaultPrim = "envColosseum"\n)\n\n'
        'def Xform "envColosseum"\n{\n}\n',
        encoding="utf-8",
    )
    root, elements = read_assembly(usda)
    assert root == "envColosseum"
    assert elements == []


def test_read_assembly_skips_prims_without_references(tmp_path):
    """A stray Xform the artist created by hand is not an assembly element."""
    usda = tmp_path / "stray_env.usda"
    usda.write_text(
        '#usda 1.0\n(\n    defaultPrim = "envColosseum"\n)\n\n'
        'def Xform "envColosseum"\n{\n    def Scope "geo"\n    {\n'
        '        def Xform "justAGroup"\n        {\n        }\n'
        "    }\n}\n",
        encoding="utf-8",
    )
    _, elements = read_assembly(usda)
    assert elements == []


# ---------------------------------------------------------------------------
# publish_assembly
# ---------------------------------------------------------------------------

def test_publish_assembly_writes_both_files(show, elements):
    usda, js = publish_assembly(show.assets_path, "envColosseum", "AvA", elements)
    assert usda.is_file() and js.is_file()
    assert usda.name == "envColosseum_env.usda"
    assert js.name == "envColosseum_env.json"


def test_publish_assembly_uses_expected_layout(show, elements):
    usda, _ = publish_assembly(show.assets_path, "envColosseum", "AvA", elements)
    expected = (
        show.assets_path / "envColosseum" / "env" / "release" / "AvA" / "v001"
        / "envColosseum_env.usda"
    )
    assert usda == expected


def test_publish_assembly_versions_up(show, elements):
    first, _ = publish_assembly(show.assets_path, "envColosseum", "AvA", elements)
    second, _ = publish_assembly(show.assets_path, "envColosseum", "AvA", elements)
    assert first.parent.name == "v001"
    assert second.parent.name == "v002"


def test_publish_assembly_separate_variants_version_independently(show, elements):
    publish_assembly(show.assets_path, "envColosseum", "AvA", elements)
    other, _ = publish_assembly(show.assets_path, "envColosseum", "BvA", elements)
    assert other.parent.name == "v001"
    assert paths.list_variants(show.assets_path, "envColosseum") == ["AvA", "BvA"]


def test_publish_assembly_rejects_empty(show):
    with pytest.raises(AssemblyError):
        publish_assembly(show.assets_path, "envColosseum", "AvA", [])


def test_publish_assembly_round_trips(show, elements):
    usda, _ = publish_assembly(show.assets_path, "envColosseum", "AvA", elements)
    root, back = read_assembly(usda)
    assert root == "envColosseum"
    assert len(back) == 3


# ---------------------------------------------------------------------------
# lookdevVariant round-trip
# ---------------------------------------------------------------------------

def test_write_and_read_round_trips_lookdev_variant(tmp_path, show):
    out = tmp_path / "envColosseum_env.usda"
    write_assembly(out, "envColosseum", [
        AssemblyElement(
            prim_name="propJug",
            asset_name="propJug",
            master_usda=str(show.masters["propJug"]),
            model_variant="BvA",
            lookdev_variant="BvA",
        ),
    ])
    _, elements = read_assembly(out)
    assert elements[0].model_variant == "BvA"
    assert elements[0].lookdev_variant == "BvA"


def test_lookdev_variant_is_omitted_when_empty(tmp_path, show):
    """No selection authored means the master's default look applies — the
    writer must not invent one."""
    out = tmp_path / "envColosseum_env.usda"
    write_assembly(out, "envColosseum", [
        AssemblyElement(
            prim_name="propJug",
            asset_name="propJug",
            master_usda=str(show.masters["propJug"]),
            model_variant="AvA",
        ),
    ])
    assert "lookdevVariant" not in out.read_text(encoding="utf-8")


def test_reading_an_envx_assembly_reports_no_lookdev(tmp_path):
    """METAL's EnvX plugin and older releases of this tool wrote only
    modelVariant. Reading one back must
    work and report the gap rather than fabricating a pairing — METAL's env
    asset master is what repairs these."""
    out = tmp_path / "envHouse_env.usda"
    out.write_text(ENVX_AUTHORED, encoding="utf-8")
    _, elements = read_assembly(out)
    by_name = {e.prim_name: e for e in elements}
    assert by_name["propJug1"].model_variant == "BvA"
    assert by_name["propJug1"].lookdev_variant == ""
