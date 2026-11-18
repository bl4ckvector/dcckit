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

## Dev

Tools resolve DCCKIT-root-first: set `DCCKIT_ROOT`, or run straight from a checkout
(the loader infers the root from its own location). A single tool can be overridden
from a working copy with `{TOOL}_PATH` (e.g. `RIGX_PATH`).

```
pip install pytest
pytest            # the backbone is fully unit-tested with no DCC
```
