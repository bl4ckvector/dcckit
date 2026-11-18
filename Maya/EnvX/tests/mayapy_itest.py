"""Real-Maya checks for EnvX derived (trimmed) variants. Not collected by pytest.

    "C:/Program Files/Autodesk/Maya2024/bin/mayapy.exe" tests/mayapy_itest.py

Drives a live mayaUsd proxy shape through the whole flow: release AvA, derive
BvA, switch the one stage between work layers, prune, release under the right
name (and be refused under the wrong one), then rebase on a newer AvA.
The window itself needs a GUI session.
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import maya.standalone  # noqa: E402

maya.standalone.initialize()
import maya.cmds as cmds  # noqa: E402

from assembly_pipeline.core import variants  # noqa: E402
from assembly_pipeline.core.assembly import AssemblyError, read_assembly  # noqa: E402
from assembly_pipeline.tools import publisher, stage_builder  # noqa: E402

ASSET = "envItest"
FAILURES = []

MASTER = """#usda 1.0
(
    defaultPrim = "{asset}"
)

def Xform "{asset}" (
    variants = {{
        string modelVariant = "AvA"
    }}
    prepend variantSets = "modelVariant"
)
{{
    variantSet "modelVariant" = {{
        "AvA" {{
            def Cube "geo"
            {{
            }}
        }}
    }}
}}
"""


def check(name, condition, detail=""):
    print(("PASS " if condition else "FAIL ") + name + (f"  ({detail})" if detail else ""))
    if not condition:
        FAILURES.append(name)


def make_show(root: Path) -> Path:
    assets = root / "Production" / "Assets"
    for asset in ("propChair", "propJug"):
        master = assets / asset / "publish" / "master" / f"{asset}_master.usda"
        master.parent.mkdir(parents=True)
        master.write_text(MASTER.format(asset=asset), encoding="utf-8")
    (assets / ASSET / "env").mkdir(parents=True)
    return assets


def elements_of(stage):
    return {e.prim_name: e for e in stage_builder.list_elements(stage, ASSET)}


def main():
    root = Path(tempfile.mkdtemp(prefix="envx_itest_"))
    assets = make_show(root)
    work = root / "work" / "artist"
    work.mkdir(parents=True)

    cmds.file(new=True, force=True)
    cmds.file(rename=str(work / f"{ASSET}_env_v001.ma"))
    cmds.file(save=True, type="mayaAscii")

    # -- AvA on the main layer -------------------------------------------
    shape = stage_builder.find_or_create_stage(ASSET)
    stage = stage_builder.get_stage(shape)
    for asset in ("propChair", "propJug", "propJug"):
        stage_builder.add_element(
            stage, ASSET, asset,
            assets / asset / "publish" / "master" / f"{asset}_master.usda", "AvA",
        )
    stage_builder.save_stage(stage)
    ava1 = publisher.release_from_stage(shape, ASSET, "AvA", assets)
    check("AvA v001 released", ava1.version == "v001" and ava1.element_count == 3)

    # -- derive BvA and switch the stage to it -----------------------------
    lineage = variants.VariantLineage("BvA", "AvA", ava1.version)
    stage_builder.create_variant_layer(ASSET, lineage, ava1.usda_path)
    switched = stage_builder.switch_work_layer(ASSET, "BvA")
    check("switch keeps the one proxy shape", switched == shape, switched)
    check("stage is on BvA", stage_builder.current_work_variant(ASSET) == "BvA")
    check("lookup finds the shape by its variant layer",
          stage_builder._find_shape_by_layer(ASSET) == shape)
    check("work variants listed", stage_builder.list_work_variants(ASSET) == ["BvA"])

    stage = stage_builder.get_stage(shape)
    check("lineage read off the live stage", stage_builder.stage_lineage(stage) == lineage)
    check("seeded with every AvA element", sorted(elements_of(stage)) == ["propChair", "propJug", "propJug1"])

    # -- prune and release ----------------------------------------------
    stage_builder.set_element_active(stage, ASSET, "propJug1", False)
    stage_builder.save_stage(stage)
    check("pruned element still listed, inactive", elements_of(stage)["propJug1"].active is False)

    try:
        publisher.release_from_stage(shape, ASSET, "AvA", assets)
        check("BvA refused as AvA", False, "released")
    except AssemblyError as exc:
        check("BvA refused as AvA", "BvA" in str(exc))
    avas = sorted(p.name for p in (assets / ASSET / "env" / "release" / "AvA").iterdir())
    check("refusal allocated no AvA version", avas == ["v001"], avas)

    bva1 = publisher.release_from_stage(shape, ASSET, "BvA", assets)
    _, released = read_assembly(bva1.usda_path)
    check("BvA release keeps propJug1 inactive",
          {e.prim_name: e.active for e in released} == {"propChair": True, "propJug": True, "propJug1": False})
    sidecar = json.loads(bva1.json_path.read_text(encoding="utf-8"))
    check("sidecar base + pruned", sidecar.get("base") == {"variant": "AvA", "version": "v001"}
          and sidecar.get("pruned") == ["propJug1"], sidecar)

    # -- main layer untouched, pruning survives a round trip ------------
    stage_builder.switch_work_layer(ASSET, None)
    stage = stage_builder.get_stage(shape)
    check("main layer untouched", all(e.active for e in elements_of(stage).values()))
    check("main layer has no lineage", stage_builder.stage_lineage(stage) is None)

    # Move propChair on AvA and release v002.
    chair = stage.GetPrimAtPath(f"/{ASSET}/geo/propChair")
    chair.GetAttribute("xformOp:translate").Set((10.0, 0.0, 0.0))
    stage_builder.save_stage(stage)
    ava2 = publisher.release_from_stage(shape, ASSET, "AvA", assets)

    stage_builder.switch_work_layer(ASSET, "BvA")
    stage = stage_builder.get_stage(shape)
    check("pruning survives switching away and back", elements_of(stage)["propJug1"].active is False)

    # -- rebase -----------------------------------------------------------
    count, lost = stage_builder.rebase_stage(stage, ASSET, ava2.usda_path)
    rebased = elements_of(stage)
    check("rebase count", count == 3 and lost == [], (count, lost))
    check("rebase follows AvA placement", rebased["propChair"].translate == (10.0, 0.0, 0.0),
          rebased["propChair"].translate)
    check("rebase keeps pruning", rebased["propJug1"].active is False)
    check("rebase bumps lineage", stage_builder.stage_lineage(stage).base_version == "v002")

    print("\n" + ("ALL PASSED" if not FAILURES else f"{len(FAILURES)} FAILED: {FAILURES}"))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    code = main()
    maya.standalone.uninitialize()
    sys.exit(code)
