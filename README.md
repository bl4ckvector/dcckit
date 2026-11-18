# DCCKIT

The studio's **on-DCC artist tool silo** — the toolbelt that rides *inside* each DCC
(Maya / Houdini / Nuke) alongside TARS. Renamed from `PIPELINETOOLS`.

DCCKIT is its own independently-versioned repo. **TARS does not reimplement these
tools** — it *deploys* DCCKIT to the workstation and *boots* it on DCC launch. This
repo is the deployable **backbone**: the shared loader layer, the per-DCC boot glue,
and the deploy tooling. The actual tools (RigX, QubeX, AnimX, …) drop into the
`{Maya,Houdini,Nuke}/` trees unchanged.

## Layout

```
dcckit/
  version_manifest.json      the tool registry (the Maya loader is data-driven off it)
  Maya/
    PipelineTools.py         Initialize(department) — the entry TARS calls at launch
    common_utils/            path_resolver · shelf_policy · manifest (DCC-light, CI-testable)
    <RigX/ QubeX/ AnimX/ …>  the tools (dropped in; not in this backbone)
  Houdini/                   HOUDINI_PATH discovery root (see Houdini/README.md)
    <CommonTools/ FXTools/ …>
  Nuke/
    init.py · menu.py        dispatcher — fans each Nuke tool subdir onto the plugin path
    _dispatch.py             (Nuke does not recurse NUKE_PATH; this does)
    <CommonTools/ CompTools/ …>
  bin/deploy.py              build/deploy: copy or zip -> C:\tars\dcckit
  tests/                     unit tests (no DCC needed)
```

## How TARS boots it

The TARS launcher sets `TARS_DCCKIT_ROOT` to the deployed root, and the DCC bootstrap
seam adds DCCKIT's per-DCC subdir to each DCC's own discovery path:

| DCC | TARS adds | DCCKIT entry that runs |
|-----|-----------|------------------------|
| Maya | `{root}/Maya` → `PYTHONPATH` | `PipelineTools.Initialize(TARS_DEPARTMENT)` (fired by `tars.dccui.maya.bootstrap`) |
| Houdini | `{root}/Houdini` → `HOUDINI_PATH` | Houdini auto-discovers menus/shelves/python libs |
| Nuke | `{root}/Nuke` → `NUKE_PATH` | `init.py`/`menu.py` dispatch each tool subdir |

The department gates **shelves only** (`shelf_policy`): a tool's code is always
importable; the mapping of department → shelf is data (overridable by a
`DCCKIT_SHELF_POLICY` JSON file), not a code branch, because one tool serves many
departments.

## Deploy

```
python bin/deploy.py                  # copy -> C:\tars\dcckit (Phase-A interim)
python bin/deploy.py --zip dcckit.zip # or build a zip
python bin/deploy.py --dry-run        # preview
```

Phase C swaps this interim copy/zip for rez packages generated per tool from
`version_manifest.json`, frozen per show (see the TARS deployment plan).

## Rez packaging (Phase C)

Each tool is an independently-versioned rez package (`dcckit_<tool>`), so a show's
frozen context pins exactly the tools it uses. Generate the package graph from the
manifest:

```
python bin/gen_rez_packages.py --list   # preview the 26 packages
python bin/gen_rez_packages.py          # write the rez/ tree
```

This emits `rez/<pkg>/{package.py,_payload.txt}` plus the shared `rez/_rezbuild.py`
staging helper. Each package's `commands()` wires the tool into its DCC:

| Package | `requires` | `commands()` |
|---------|-----------|--------------|
| Maya tool | `dcckit_common_utils`, `maya` | `{TOOL}_PATH = {root}/<tool>` + `{root}/<tool>/src` on PYTHONPATH |
| `dcckit_common_utils` (core) | — | `{root}` on PYTHONPATH (stages `PipelineTools.py` + `common_utils/` + manifest) |
| Houdini tool | `houdini` | `{root}/<tool>` on `HOUDINI_PATH` |
| Nuke tool | `nuke` | `{root}/<tool>` on `NUKE_PATH` |
| Standalone | `python` | `{root}/<tool>` on PYTHONPATH |

**One loader, both models.** rez sets each tool's `{TOOL}_PATH`, which `path_resolver`
already honors, so the same manifest-driven `PipelineTools.Initialize(dept)` loads
whatever the context resolved — department-gated, skipping tools the show didn't pin.
No `DCCKIT_ROOT` is needed under rez.

`rez build` / `rez env` run against a live rez in **tars-ops** (the freeze CI bakes a
per-show `.rxt`); this repo produces the package graph that feeds it. The `rez/` tree
is generated and excluded from the Phase-A C:\ payload.

## Dev

Tools resolve DCCKIT-root-first: set `DCCKIT_ROOT`, or run straight from a checkout
(the loader infers the root from its own location). A single tool can be overridden
from a working copy with `{TOOL}_PATH` (e.g. `RIGX_PATH`).

```
pip install pytest
pytest            # the backbone is fully unit-tested with no DCC
```
