"""Derived (trimmed) env variants — envMarket BvA = AvA minus some props.

The published format stays a flat, complete assembly; the lineage lives in the
variant's work layer and as additive sidecar keys. These cover the core rules
headlessly and the stage side against a real usd-core stage, with only a stub
`maya.cmds` for the scene path.
"""

import json
import sys
import types
from dataclasses import replace

import pytest
from pxr import Usd

from assembly_pipeline.core import variants
from assembly_pipeline.core.assembly import (
    AssemblyElement,
    AssemblyError,
    publish_assembly,
    read_assembly,
    write_assembly,
)
from assembly_pipeline.tools import publisher, stage_builder

ASSET = "envColosseum"


def _element(show, asset, prim_name=None, translate=(0.0, 0.0, 0.0), **kwargs):
    return AssemblyElement(
        prim_name=prim_name or asset,
        asset_name=asset,
        master_usda=str(show.masters[asset]),
        model_variant="AvA",
        translate=translate,
        **kwargs,
    )


@pytest.fixture
def base_elements(show):
    return [
        _element(show, "propChair", translate=(1.0, 0.0, 0.0)),
        _element(show, "propJug", translate=(2.0, 0.0, 0.0)),
        _element(show, "propJug", "propJug1", translate=(3.0, 0.0, 0.0)),
        _element(show, "propTable", translate=(4.0, 0.0, 0.0)),
    ]


@pytest.fixture
def lineage():
    return variants.VariantLineage(variant="BvA", base_variant="AvA", base_version="v001")


# ---------------------------------------------------------------------------
# Lineage
# ---------------------------------------------------------------------------


def test_lineage_round_trips_through_layer_data(lineage):
    data = {variants.LINEAGE_KEY: lineage.to_layer_data(), "other": 1}
    assert variants.lineage_from_layer_data(data) == lineage


@pytest.mark.parametrize(
    "data",
    [None, {}, {"envx": "nope"}, {"envx": {"variant": "BvA"}}, {"envx": {"base_variant": "AvA"}}],
)
def test_main_and_legacy_work_layers_have_no_lineage(data):
    assert variants.lineage_from_layer_data(data) is None


@pytest.mark.parametrize(
    "name, released, ok",
    [
        ("BvA", ["AvA"], True),
        ("Market_trim2", [], True),
        ("", [], False),
        ("B vA", [], False),
        ("../AvA", [], False),
        ("master", [], False),
        ("AvA", ["AvA"], False),
    ],
)
def test_variant_name_rules(name, released, ok):
    assert (variants.variant_name_problem(name, released) is None) is ok


def test_release_guard_allows_the_main_layer_any_variant():
    assert variants.release_variant_problem(None, "AvA") is None
    assert variants.release_variant_problem(None, "CvA") is None


def test_release_guard_allows_a_variant_its_own_name(lineage):
    assert variants.release_variant_problem(lineage, "BvA") is None


def test_release_guard_refuses_a_trimmed_variant_over_its_base(lineage):
    """The dangerous default: METAL's release window preselects AvA."""
    problem = variants.release_variant_problem(lineage, "AvA")
    assert problem and "'BvA'" in problem and "'AvA'" in problem


# ---------------------------------------------------------------------------
# Rebase rule
# ---------------------------------------------------------------------------


def test_rebase_follows_the_base_keeps_pruning_and_variant_only_elements(show, base_elements):
    current = [
        replace(base_elements[0], translate=(99.0, 0.0, 0.0)),   # edited in B: base wins
        replace(base_elements[1], active=False),                 # pruned in B
        base_elements[2],
        _element(show, "charHero", translate=(7.0, 0.0, 0.0)),   # only in B
    ]
    newer_base = [
        replace(base_elements[0], translate=(1.5, 0.0, 0.0)),    # moved in A
        base_elements[1],
        base_elements[2],
        base_elements[3],                                        # in A, not in B's copy
    ]

    rebased, lost = variants.rebase_elements(newer_base, current)

    by_name = {element.prim_name: element for element in rebased}
    assert [e.prim_name for e in rebased] == [
        "propChair", "propJug", "propJug1", "propTable", "charHero",
    ]
    assert by_name["propChair"].translate == (1.5, 0.0, 0.0)
    assert by_name["propJug"].active is False
    assert by_name["propJug1"].active is True
    assert by_name["propTable"].active is True
    assert by_name["charHero"].translate == (7.0, 0.0, 0.0)
    assert lost == []


def test_rebase_reports_pruned_elements_the_base_dropped(show, base_elements):
    current = [replace(base_elements[3], active=False)]
    rebased, lost = variants.rebase_elements(base_elements[:3], current)
    assert lost == ["propTable"]
    assert all(element.active for element in rebased)


# ---------------------------------------------------------------------------
# Format: pruned / hidden elements and the sidecar
# ---------------------------------------------------------------------------


def test_pruned_and_hidden_elements_round_trip(show, base_elements, tmp_path):
    elements = [
        replace(base_elements[0], active=False),
        replace(base_elements[1], visible=False),
        base_elements[2],
    ]
    out = write_assembly(tmp_path / "a.usda", ASSET, elements)

    _, read = read_assembly(out)
    assert [(e.prim_name, e.active, e.visible) for e in read] == [
        ("propChair", False, True),
        ("propJug", True, False),
        ("propJug1", True, True),
    ]


def test_visibility_is_only_authored_when_hidden(show, base_elements, tmp_path):
    """An ordinary element must stay byte-compatible with envx-plugin output."""
    out = write_assembly(tmp_path / "a.usda", ASSET, base_elements)
    assert "visibility" not in out.read_text(encoding="utf-8")


def test_an_ordinary_release_sidecar_gains_no_keys(show, base_elements):
    _, json_path = publish_assembly(show.assets_path, ASSET, "AvA", base_elements)
    payload = json.loads(json_path.read_text(encoding="utf-8"))
    assert set(payload) == {"env_file", "data", "asset_name", "variant"}


def test_a_derived_release_records_base_and_per_instance_pruning(show, base_elements, lineage):
    elements = [base_elements[0], base_elements[1], replace(base_elements[2], active=False)]
    usda, json_path = publish_assembly(
        show.assets_path, ASSET, "BvA", elements, base=lineage.to_sidecar()
    )

    payload = json.loads(json_path.read_text(encoding="utf-8"))
    assert payload["base"] == {"variant": "AvA", "version": "v001"}
    # Per instance: 'data' collapses propJug/propJug1 into one entry.
    assert payload["pruned"] == ["propJug1"]
    assert variants.lineage_from_release(usda) == lineage


def test_lineage_from_an_ordinary_or_missing_release_is_none(show, base_elements, tmp_path):
    usda, _ = publish_assembly(show.assets_path, ASSET, "AvA", base_elements)
    assert variants.lineage_from_release(usda) is None
    assert variants.lineage_from_release(tmp_path / "nothing.usda") is None


def test_release_identity_reads_variant_and_version(show, base_elements):
    usda, _ = publish_assembly(show.assets_path, ASSET, "AvA", base_elements)
    assert variants.release_identity(usda) == ("AvA", "v001")


def test_work_layer_form_uses_absolute_refs_and_carries_layer_data(show, base_elements, tmp_path, lineage):
    out = write_assembly(
        tmp_path / "work" / "w.usda", ASSET, base_elements,
        absolute_refs=True,
        layer_data={variants.LINEAGE_KEY: lineage.to_layer_data()},
    )
    text = out.read_text(encoding="utf-8")
    assert str(show.masters["propChair"]).replace("\\", "/") in text
    stage = Usd.Stage.Open(str(out))
    assert stage_builder.stage_lineage(stage) == lineage


# ---------------------------------------------------------------------------
# Stage side (real usd-core stage, stub maya.cmds)
# ---------------------------------------------------------------------------


@pytest.fixture
def scene(monkeypatch, tmp_path):
    """A saved scene in the work area; maya.cmds just enough for paths/saves."""
    scene_dir = tmp_path / "work" / "artist"
    scene_dir.mkdir(parents=True)
    module = types.ModuleType("maya.cmds")
    module.file = lambda query=False, sceneName=False, **_: str(scene_dir / "env_v001.ma")
    module.warning = lambda message: print(message)
    maya_module = types.ModuleType("maya")
    maya_module.cmds = module
    monkeypatch.setitem(sys.modules, "maya", maya_module)
    monkeypatch.setitem(sys.modules, "maya.cmds", module)
    return scene_dir


def _released(show, elements, variant="AvA", base=None):
    usda, _ = publish_assembly(show.assets_path, ASSET, variant, elements, base=base)
    return usda


def test_variant_layers_live_beside_the_main_one(scene):
    assert stage_builder.variant_layer_path(ASSET, None) == scene / f"{ASSET}_assembly.usda"
    assert stage_builder.variant_layer_path(ASSET, "BvA") == scene / f"{ASSET}_BvA_assembly.usda"


def test_work_variants_are_discovered_and_foreign_layers_ignored(scene):
    for name in (
        f"{ASSET}_assembly.usda",
        f"{ASSET}_BvA_assembly.usda",
        f"{ASSET}_night_trim_assembly.usda",
        "envOther_BvA_assembly.usda",
        f"{ASSET}_BvA.usda",
    ):
        (scene / name).write_text("#usda 1.0\n", encoding="utf-8")

    assert stage_builder.list_work_variants(ASSET) == ["BvA", "night_trim"]


def test_create_variant_layer_seeds_from_the_release(scene, show, base_elements, lineage):
    seed = _released(show, base_elements)

    path = stage_builder.create_variant_layer(ASSET, lineage, seed)

    stage = Usd.Stage.Open(str(path))
    assert stage_builder.stage_lineage(stage) == lineage
    names = [e.prim_name for e in stage_builder.list_elements(stage, ASSET)]
    assert names == ["propChair", "propJug", "propJug1", "propTable"]


def test_create_variant_layer_never_overwrites_pruning(scene, show, base_elements, lineage):
    seed = _released(show, base_elements)
    stage_builder.create_variant_layer(ASSET, lineage, seed)
    with pytest.raises(stage_builder.StageError):
        stage_builder.create_variant_layer(ASSET, lineage, seed)


def test_pruned_elements_are_read_off_the_stage(scene, show, base_elements, lineage):
    """GetChildren() skips inactive prims — a pruned prop used to vanish from
    the release instead of being written as `active = false`."""
    path = stage_builder.create_variant_layer(ASSET, lineage, _released(show, base_elements))
    stage = Usd.Stage.Open(str(path))

    stage_builder.set_element_active(stage, ASSET, "propJug1", False)

    elements = stage_builder.list_elements(stage, ASSET)
    assert [(e.prim_name, e.active) for e in elements] == [
        ("propChair", True), ("propJug", True), ("propJug1", False), ("propTable", True),
    ]
    assert elements[2].translate == (3.0, 0.0, 0.0)
    assert elements[2].master_usda


def test_load_keeps_prim_names_and_pruned_state(scene, show, base_elements, tmp_path):
    """Prune lists match by name: a gap (propJug, propJug2) must not renumber."""
    elements = [
        base_elements[1],
        replace(base_elements[2], prim_name="propJug2", active=False),
        replace(base_elements[3], visible=False),
    ]
    layer = stage_builder._ensure_layer_file(ASSET, tmp_path / "w.usda")
    stage = Usd.Stage.Open(str(layer))

    stage_builder.load_elements(stage, ASSET, elements)

    read = stage_builder.list_elements(stage, ASSET)
    assert [(e.prim_name, e.active, e.visible) for e in read] == [
        ("propJug", True, True), ("propJug2", False, True), ("propTable", True, False),
    ]


def test_new_element_does_not_reuse_a_pruned_elements_name(scene, show, base_elements, lineage):
    path = stage_builder.create_variant_layer(ASSET, lineage, _released(show, base_elements))
    stage = Usd.Stage.Open(str(path))
    stage_builder.set_element_active(stage, ASSET, "propJug1", False)

    name = stage_builder.add_element(stage, ASSET, "propJug", show.masters["propJug"], "AvA")

    assert name == "propJug2"


def test_rebase_stage_follows_the_newer_base(scene, show, base_elements, lineage):
    path = stage_builder.create_variant_layer(ASSET, lineage, _released(show, base_elements))
    stage = Usd.Stage.Open(str(path))
    stage_builder.set_element_active(stage, ASSET, "propJug", False)

    moved = [replace(base_elements[0], translate=(5.0, 5.0, 5.0))] + base_elements[1:]
    newer = _released(show, moved)  # AvA v002

    count, lost = stage_builder.rebase_stage(stage, ASSET, newer)

    elements = {e.prim_name: e for e in stage_builder.list_elements(stage, ASSET)}
    assert count == 4 and lost == []
    assert elements["propChair"].translate == (5.0, 5.0, 5.0)
    assert elements["propJug"].active is False
    assert stage_builder.stage_lineage(stage).base_version == "v002"


def test_rebase_refuses_the_main_layer(scene, show, base_elements, tmp_path):
    stage = Usd.Stage.Open(str(stage_builder._ensure_layer_file(ASSET, tmp_path / "w.usda")))
    with pytest.raises(stage_builder.StageError):
        stage_builder.rebase_stage(stage, ASSET, _released(show, base_elements))


# ---------------------------------------------------------------------------
# Release
# ---------------------------------------------------------------------------


@pytest.fixture
def variant_stage(scene, show, base_elements, lineage, monkeypatch):
    path = stage_builder.create_variant_layer(ASSET, lineage, _released(show, base_elements))
    stage = Usd.Stage.Open(str(path))
    stage_builder.set_element_active(stage, ASSET, "propJug1", False)
    monkeypatch.setattr(stage_builder, "get_stage", lambda shape: stage)
    monkeypatch.setattr(stage_builder, "save_stage", lambda stage: True)
    return stage


def test_release_refuses_a_trimmed_variant_as_its_base(variant_stage, show):
    before = sorted((show.assets_path / ASSET / "env" / "release" / "AvA").iterdir())

    with pytest.raises(AssemblyError) as excinfo:
        publisher.release_from_stage("shape", ASSET, "AvA", show.assets_path)

    assert "BvA" in str(excinfo.value)
    after = sorted((show.assets_path / ASSET / "env" / "release" / "AvA").iterdir())
    assert after == before, "a refused release must not allocate a version"


def test_release_refusal_ignores_skip_validation(variant_stage, show):
    with pytest.raises(AssemblyError):
        publisher.release_from_stage(
            "shape", ASSET, "AvA", show.assets_path, skip_validation=True
        )


def test_release_writes_the_trimmed_variant(variant_stage, show):
    result = publisher.release_from_stage("shape", ASSET, "BvA", show.assets_path)

    assert result.usda_path.parent.parent.name == "BvA"
    _, released = read_assembly(result.usda_path)
    assert {e.prim_name: e.active for e in released}["propJug1"] is False
    payload = json.loads(result.json_path.read_text(encoding="utf-8"))
    assert payload["base"] == {"variant": "AvA", "version": "v001"}
    assert payload["pruned"] == ["propJug1"]
    # Relative, like every release — the work layer's absolute refs do not leak.
    assert "../../../../../propChair" in result.usda_path.read_text(encoding="utf-8")


def test_validate_refuses_an_all_pruned_variant(show, base_elements):
    problems = publisher.validate_elements(
        [replace(element, active=False) for element in base_elements]
    )
    assert any("pruned" in problem for problem in problems)
