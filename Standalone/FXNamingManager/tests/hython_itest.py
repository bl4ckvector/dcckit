"""In-Houdini integration test: naming databases -> eFX publish HDA -> publish gate.

NOT collected by pytest (it needs hou). Run it after changing either side of the
bridge - fx_naming/houdini.py or the HDA's PythonModule / DialogScript:

    hython tests/hython_itest.py

Exits non-zero if any expectation failed. Uses a temp production root, so it
never touches the share.

READ-ONLY on the HDA definition: never call setParmTemplateGroup() or
definition.save() here. Those write through to ZebuFX.FxRelease.1.hda on disk -
an earlier probe silently corrupted the committed binary that way.
"""
import json
import os
import shutil
import sys
import tempfile

ROOT = tempfile.mkdtemp(prefix="fxnaming_itest_")
SHOW = "A-Lib"
TOOL = r"D:/ZBU_DEV/PIPELINETOOLS/Standalone/FXNamingManager"
HDA = r"D:/ZBU_DEV/ZHDA/hda/efx/zebuFxRelease.otl/ZebuFX.FxRelease.1.hda"

os.environ["FX_NAMING_ROOT"] = ROOT
os.environ["FX_NAMING_PATH"] = TOOL
for _var in ("FX_NAMING_DB", "FX_NAMING_DEFAULTS_DB", "FX_NAMING_LEGACY_JSON"):
    os.environ.pop(_var, None)
os.environ["JOB_PATH"] = "{}/projects/{}/Production/Shots/TEST/SH010/efx".format(ROOT, SHOW)
sys.path.insert(0, TOOL)

import hou

from fx_naming.core import defaults
from fx_naming.core.paths import legacy_json_path
from fx_naming.core.schema import NamingConvention

FAILURES = []


def check(label, got, expected):
    ok = got == expected
    print("{:5} {:<52} got={!r}".format("OK" if ok else "FAIL", label, got), flush=True)
    if not ok:
        FAILURES.append("{}: expected {!r}, got {!r}".format(label, expected, got))


def report(label, value):
    print("      {:<52} {!r}".format(label, value), flush=True)


def section(title):
    print("\n=== {} ===".format(title), flush=True)


def set_tokens(node, **parms):
    for name, value in parms.items():
        node.parm(name).set(value)


section("1. nothing authored at all -> built-in defaults, publish allowed")
hou.hda.installFile(HDA, force_use_assets=True)
type_name = hou.hda.definitionsInFile(HDA)[0].nodeTypeName()
geo = hou.node("/obj").createNode("geo", "itest", run_init_scripts=False)
node = geo.createNode(type_name)
mod = node.hdaModule()

check("menus work with no databases at all", node.parm("type").menuItems(), ("char", "env"))
status = mod.status_label(node)
report("status", status)
check("no sheet -> NOT ENFORCED", status.startswith("NOT ENFORCED"), True)
check("status names the fallback source", "built-in defaults" in status, True)
mod.assert_approved(node)
print("  -> gate allowed the publish (rollout-safe), as designed", flush=True)


section("2. studio defaults, migrated from the deprecated JSON")
path = legacy_json_path()
path.parent.mkdir(parents=True, exist_ok=True)
with open(path, "w", encoding="utf-8") as fh:
    json.dump({
        "type": ["char", "env", "prop"],
        "element": ["smoke", "fire", "water", "debris"],
        "layer": ["default", "fg", "mg", "bg"],
        "variant": ["010", "020"],
        "kind": ["geo", "points", "volume"],
    }, fh)
report("migrate_legacy_json", defaults.migrate_legacy_json(user="td"))

check("menus now come from the studio defaults DB",
      node.parm("type").menuItems(), ("char", "env", "prop"))
status = mod.status_label(node)
check("still NOT ENFORCED (no show sheet yet)", status.startswith("NOT ENFORCED"), True)
check("status names the studio defaults", "studio defaults" in status, True)
set_tokens(node, type="prop", element="fire", layer="mg", variant="020", kind="geo")
check("a name composes from the studio defaults",
      node.evalParm("package_name"), "propFireMgGeo_020")
mod.assert_approved(node)
print("  -> gate allowed the publish from studio defaults", flush=True)


section("3. supe authors the show sheet -> it wins over the defaults")
db, created, seed_source = defaults.create_show_database(SHOW)
report("create_show_database", (created, seed_source))
check("new show seeded from the studio defaults", seed_source, "studio defaults")
check("seeded vocabulary carried over",
      {t.value for t in db.tokens("asset_type")}, {"char", "env", "prop"})

sheet = [
    NamingConvention(asset_type="char", element="smoke", lod="fg", variation="010", cache_type="volume"),
    NamingConvention(asset_type="char", element="debris", lod="bg", variation="020", cache_type="geo"),
    NamingConvention(asset_type="env", element="water", lod="default", variation="010", cache_type="volume"),
]
report("save_sheet", db.save_sheet(sheet, user="supe"))
report("approved names", [c.full_name for c in db.conventions()])

db.add_token("asset_type", "showonly", "Show-only type")
check("show sheet vocabulary is what the menus use now",
      "showonly" in node.parm("type").menuItems(), True)
db.retire_token("asset_type", "showonly")

defaults_db, _ = defaults.ensure_defaults()
defaults_db.add_token("asset_type", "addedtodefaults")
check("later studio-defaults edits do NOT leak into an authored show",
      "addedtodefaults" not in node.parm("type").menuItems(), True)


section("4. approved combination publishes")
set_tokens(node, type="char", element="smoke", layer="fg", variant="010", kind="volume")
check("package_name composes as the HDA always did",
      node.evalParm("package_name"), "charSmokeFgVolume_010")
status = mod.status_label(node)
report("status", status)
check("approved -> OK", status.startswith("OK"), True)
mod.assert_approved(node)
print("  -> gate allowed the publish", flush=True)


section("5. unapproved COMBINATION is blocked")
set_tokens(node, layer="mg")   # every token legal; the combination is not on the sheet
report("package_name", node.evalParm("package_name"))
detail = mod.status_label(node)
report("status", detail)
check("unapproved -> REJECTED", detail.startswith("REJECTED"), True)
blocked = False
try:
    mod.assert_approved(node)
except hou.NodeError:
    blocked = True
check("gate BLOCKS the publish", blocked, True)
check("rejection explains itself", "not an approved element" in detail, True)


section("6. an ordinal parm cannot even hold an off-vocabulary token")
# Belt and braces: the token parms are ordinals bound to the resolved vocabulary,
# so an expression yielding an unknown token cannot produce a rogue name -
# Houdini falls back to index 0. The parm type enforces the VOCABULARY; the gate
# enforces the SHEET.
set_tokens(node, layer="fg")
node.parm("element").setExpression('"unicorn"', hou.exprLanguage.Hscript)
resolved = node.evalParm("package_name")
report("package_name with element='unicorn'", resolved)
check("unknown token never reaches the name", "unicorn" not in resolved, True)
node.parm("element").deleteAllKeyframes()
set_tokens(node, element="smoke")
check("back to approved", mod.check(node).approved, True)


section("7. a hand-overridden package_name is what gets checked")
node.parm("package_name").deleteAllKeyframes()
node.parm("package_name").set("rogue_folder_name")
detail = mod.status_label(node)
report("status", detail)
check("override rejected", detail.startswith("REJECTED"), True)
blocked = False
try:
    mod.assert_approved(node)
except hou.NodeError:
    blocked = True
check("gate blocks the override", blocked, True)
# Revert rather than restate the expression: the HDA is the authority on how
# package_name composes, and a copy here would silently rot the next time it
# changes (it has, once already -- underscores to camelCase).
node.parm("package_name").revertToDefaults()
check("restored expression is approved again", mod.check(node).approved, True)


section("8. retiring the element un-approves it")
db.save_sheet([c for c in sheet if c.full_name != "charSmokeFgVolume_010"], user="supe")
check("retired name no longer approved", mod.check(node).approved, False)
blocked = False
try:
    mod.assert_approved(node)
except hou.NodeError:
    blocked = True
check("gate blocks a name retired after the scene was saved", blocked, True)


section("9. status parm is written by the token callback")
node.parm("naming_status").set("")
mod.on_token_changed(node)
report("naming_status", node.evalParm("naming_status"))
check("status parm populated", bool(node.evalParm("naming_status")), True)


section("10. the gate really is in the publish chain")
# The version is no longer allocated inside the cook -- the Release button
# reserves it up front via metal_publish.begin_release. (That fixed a race:
# topnetmgr saves the scene when the cook starts, so out-of-process ROP Fetch
# work items loaded a scene written before the version was bumped.) So the
# "gate runs before the folder is created" invariant now has to hold in the
# button, and Validate_Naming_Version keeps its gate as the second line of
# defence for a topnet cooked directly. (The node was called Version_create
# before the export network was reworked.)
gate_src = node.node("Export/Validate_Naming_Version").parm("script").rawValue()
check("Validate_Naming_Version calls assert_approved", "assert_approved" in gate_src, True)
check("Validate_Naming_Version no longer allocates a version",
      "get_next_version_parameter" not in gate_src, True)
check("gate runs before the reservation guard",
      gate_src.index("assert_approved") < gate_src.index("check_slot"), True)

release_src = node.type().definition().sections()["PythonModule"].contents()
_release_body = release_src[release_src.index("def release(node):"):]
check("Release button gates before it reserves",
      _release_body.index("assert_approved") < _release_body.index("begin_release"), True)

check("Save_Metadata is cp1252-safe",
      node.node("Export/Save_Metadata").parm("script").rawValue().isascii(), True)


section("11. unreachable share warns, does not block")
os.environ["FX_NAMING_ROOT"] = ROOT + "_gone"
check("unreachable -> not enforced", mod.check(node).enforced, False)
check("menus still usable from the built-in defaults",
      node.parm("type").menuItems(), ("char", "env"))
mod.assert_approved(node)
print("  -> gate allowed the publish (a network blip must not stop a release)", flush=True)
os.environ["FX_NAMING_ROOT"] = ROOT


section("12. nothing reads naming_convention.json at runtime")
legacy = legacy_json_path()
legacy.unlink()
check("legacy JSON deleted", legacy.exists(), False)
check("menus unaffected", node.parm("type").menuItems(), ("char", "env", "prop"))
check("still enforcing from the show sheet", mod.check(node).enforced, True)
print("  -> the JSON is fully deprecated", flush=True)


print("\n" + "=" * 64, flush=True)
if FAILURES:
    print("FAILURES ({}):".format(len(FAILURES)))
    for f in FAILURES:
        print("  -", f)
else:
    print("ALL INTEGRATION CHECKS PASSED")
print("=" * 64, flush=True)
shutil.rmtree(ROOT, ignore_errors=True)
shutil.rmtree(ROOT + "_gone", ignore_errors=True)
sys.exit(1 if FAILURES else 0)
