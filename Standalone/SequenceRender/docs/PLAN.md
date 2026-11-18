# SEQR — Sequence Render (Standalone)

> Design record. Status: **phases 0, 1, 2 done; farm submit (phase 3) next, 2026-10-01**.
> Modelled on MPC's Katana-based SQR (SequenceRender), rebuilt on METAL's USD department
> masters, Houdini 20.5 Solaris, Karma, Deadline, Nuke and the RV review plugin.

## Decisions (2026-10-01)

| Decision | Choice |
|---|---|
| Home | `PIPELINETOOLS/Standalone/SequenceRender/`, package `seqr`. Standalone PySide6 app |
| Sequence-level folder | **Add** `Production/Shots/{seq}/_seq/` |
| Renderer | **Karma first** (CPU for finals, XPU for previews). RenderMan (hdPrman under husk) comes later |
| Publish QC | **Hydra Storm via `usdrecord`**: grey, licence-free, full range, on every shot-level department publish (section 8, decided 2026-10-01) |
| Houdini | **20.5 only**: `hython` / `husk` from `env.json` `HOUDINI_PATH` |

Still open: which Deadline plugin to use (CommandLine now, maybe a custom Husk plugin
later), and how much of comp SEQR owns. Licence counts are answered in section 5c.

---

## 1. SQR -> SEQR mapping

| SQR / Katana | SEQR / Solaris |
|---|---|
| Graph State Variable `shot` | Houdini **Context Option** `shot` (`@shot`, `hou.setContextOption`) |
| VariableSwitch / VariableEnabledGroup | `zebu.SeqrShotSwitch` LOP: input 0 default, inputs 1-9 per-shot branches matched by shot patterns |
| Package lookup of camera / geo | `Shots/{seq}/{shot}/publish/master/lighting/{shot}_lighting.usda` (built by METAL) |
| Master Katana file + LiveGroup rigs | `_seq/lighting/work/houdini/{seq}_lighting_v###.hip` + published seq rig USD layer |
| `katana --batch` per shot | `hython` **export** per shot -> `husk` **render** per frame per pass |
| RenderFlow per-frame comp | Deadline frame-dependent Nuke job (phase 4) |
| ReviewTool | ShotGrid Version + Playlist -> RV plugin |

## 2. Boundaries — what a standalone tool may touch

SEQR **cannot import `metal`**. It uses:

- **`metal_api`** (read-only SDK, `metal-ops/sdk`, located via `METAL_API_PATH` /
  `DEV_METAL_API_PATH`) for the projects, sequences and shots, `cut_in`/`cut_out`,
  `show_resolution`, and `root_path()`.
- **Files METAL writes**: the lighting master, its contract JSON, and the stage layout. SEQR
  reads them and never writes them.
- **Its own files**: everything under `_seq/lighting/` and each shot's `lighting/.../seqr/`.

Consequences:

- **Path mirrors.** `seqr.core.paths` mirrors `usdManager.dept_master_path` /
  `dept_contract_path` / `stage_layout_path`. `tests/test_metal_contract.py` imports
  `usdManager` when a METAL checkout is present and fails if the two drift. Otherwise the
  test skips (it is the same guard pattern as METAL's SDK contract tests).
- **The master status here is an approximation.** `seqr.core.status` gives MISSING / UNKNOWN /
  BEHIND / CURRENT from the files alone. BEHIND means the master is older than the stage layout,
  the same mtime-to-mtime rule as `dept_status`. It cannot see cache pins or newer anim publishes.
  **USD Super stays the authority**, and rebuilding a master is done there, never in SEQR.
- **Houdini isolation.** The Houdini side reads only `seqr_manifest.json`, so it needs no
  `metal_api` and no `seqr` imports inside the DCC.

## 3. Files

```
Production/Shots/{seq}/_seq/lighting/
    work/houdini/{seq}_lighting_v###.hip       sequence hip (the artist's work)
    publish/seqrig/{seq}_seqrig_v###.usda      published sequence light rig (phase 5)
    publish/seqr/seqr_manifest.json            current manifest
    publish/seqr/manifests/seqr_manifest_v###.json   copy kept per submit

Production/Shots/{seq}/{shot}/lighting/
    publish/seqr/v###/{shot}_render_v###.usd   exported render stage
    publish/seqr/v###/{pass}/{shot}_{pass}_v###.####.exr
    work/seqr_preview/v###/...
```

Every shot versions on its own. A `batch_id` in the Deadline `BatchName` ties together one submit.

**Risk:** a METAL tool that builds a shot list by scanning `Shots/{seq}/*` would list
`_seq` as a shot. I found none (the shot tree comes from the project DB), but the rule has to hold
across the pipeline: **a folder with a leading `_` under `Shots/{seq}/` is never a shot.**

## 4. Manifest (`seqr_manifest.json`, schema 1)

```json
{
  "schema": 1, "show": "A6", "sequence": "EP001",
  "built_at": "2026-10-01T12:00:00",
  "renderer": "karma",
  "passes": ["beauty"],
  "shots": {
    "EP001_0010": {
      "cut_order": 0, "frame_range": [1001, 1096],
      "resolution": [2048, 858],
      "lighting_master": ".../EP001_0010_lighting.usda",
      "master_status": "current",
      "enabled": true
    }
  }
}
```

- The builder is a pure function: rows in, dict out. Only `write_manifest` touches disk, and it
  writes atomically (tmp file, then replace), so Houdini never reads a half-written file.
- `passes` are declared up front, so the farm graph is known at submit time. The export task
  **fails** if the stage has no `/Render/{pass}` for each declared pass.
- Paths are written with forward slashes.

## 5. Farm job graph (per shot)

```
export (hython, 1 task, limit houdini_core)
   -> render {pass} (husk, 1 frame per task, limit karma)  x passes
      -> comp (nuke, frame-dependent)           phase 4
         -> daily (mov + OCIO show LUT)         phase 4
            -> publish (SG Version/Playlist)    phase 4
```

- Karma renders one frame per task. Frames are long, and single-frame tasks survive the
  interruptions of an opportunistic farm and feed frame-dependent comp one frame at a time.
- husk: `husk --renderer BRAY_HdKarma --settings /Render/{pass} --frame <STARTFRAME>
  --frame-count 1 --output {out}.$F4.exr {shot}_render_v###.usd`.
- Pools and groups follow the farm doc: `p_lighting`, with `g_cpu_hi` for finals and `g_xpu_*`
  for previews.
- `seqr.core.jobgraph` builds plain dicts (job info + plugin info). `seqr.farm.deadline`
  submits them through `deadlinecommand` and maps each job key to its Deadline JobID so it can
  chain dependencies. The runner is injectable, so tests never spawn anything.

## 5b. Open in Houdini

`seqr.launch` cannot reuse METAL's `_build_houdini_env`. It passes the job variables METAL's
Houdini tools read (JOB_PATH, SHOW, SEQUENCE, SHOT, DEPARTMENT, JOB, PRODUCTION_PATH, ROOT_PATH,
OCIO) plus `SEQR_SHOT` / `SEQR_MANIFEST`. For the rest of the bootstrap (456.py, ZHDA, shelves)
it relies on the `Metal.json` package METAL installs in `houdini20.5/packages`, and it reads
METALTOOLS back from that file. **Drift risk:** `test_launch.py` pins the variable set. The
launch is not yet verified on a machine against a real hip.

## 5c. Licences (sesictrl, 2026-10-01)

| Licence | Total | Used by |
|---|---|---|
| Karma Renderer | 160 | husk render tasks: not a constraint |
| Renderer | 80 | |
| Houdini Core | 12 | **hython export tasks, shared with artists** |
| Houdini FX | 4 | artists |

There are no Houdini Batch or Engine licences. Every export task takes a Core licence from the
artist pool, so the Deadline `houdini_core` limit group must stay well under 12 and exports belong
in the off-hours window. One export per shot (not per frame) keeps this cheap. The thing to watch
is a hundred-shot submit at 9am.

## 6. Phases

| Phase | Deliverable |
|---|---|
| **0 Core** (this branch) | `paths`, `status`, `manifest`, `jobgraph`, Deadline submitter with injectable runner; tests |
| **1 Houdini** | ZHDA `zebu.SeqrShotInput` + `zebu.SeqrShotSwitch` (thin bridges to `seqr.houdini.bridge`), real `seqr/houdini/export.py`: **built** (see 7) |
| **2 UI + local** | PySide6 shot grid, manifest refresh/write, per-shot toggles, dry-run Plan, open Houdini at shot: **done**. Local preview waits on phase 1 |
| **3 Farm** | Submit / Submit stale only, job state polling in the grid. First renders out (PVZ SPG_4541, bpa bpa_1500) |
| **3b Publish QC** | `seqr.qc`: Storm grey `{dept}QC` daily on every shot-level dept publish (section 8). Goes before the Deadline integration plan, because QC jobs are its highest-volume job type |
| **4 Downstream** | Nuke template -> per-shot `.nk`, frame-dependent comp, daily mov, SG Version + Playlist, RV |
| **5 Polish** | Contact sheet, override diff, breakout shots via the published seq rig, TALOS notifications |

## 7. Phase 1 as built

- **Two HDAs, not three.** A `seqr_shot_override` HDA would have needed editable internals.
  The switch (input 0 default, inputs 1-9 per-shot branches) covers per-shot overrides with plain
  wiring and is the same node as Katana's VariableSwitch. The render-pass HDA is dropped because
  the studio already has render settings HDAs. SEQR's contract is only "a RenderSettings prim at
  `/Render/{pass}`", and the export checks it and lists what the stage does have.
- **The `shot` context option is the truth.** HDA parms only read it. The Shot menu, the `<` `>`
  buttons, `SEQR_SHOT` at launch, and the export are the only writers.
- **The farm export installs the lighting HDAs itself** (no 456.py runs under hython), sets
  METAL's job variables for the shot, uses `SEQR_OUT` or else /stage's display node, writes the
  USD with a USD ROP over the shot range, and writes `{out}.seqr.json` (switch decisions, HDA
  failures, Houdini version).
- **Verified by `tests/hython_itest.py`** in real Houdini 20.5. That covers the context-option
  re-cook dependency, which only Houdini can confirm.
- Preview and Submit stay disabled in the UI until a first real Deadline submit has been run (phase 3).

## 8. Publish QC — `{dept}QC` grey dailies (Storm)

> Decided 2026-10-01. Separate from the lighting render (sections 1-7): no hip, no Houdini,
> no licence.

### 8.1 What it is

**One QC grey render on every shot-level department publish.** It checks that the cache handed
downstream is sound, and it becomes the **daily** the downstream departments refer to. The publish
names it:

| Publish | QC | Renders this master | Who reviews it |
|---|---|---|---|
| anim | **animQC** | `publish/master/cfx/{shot}_cfx.usda` | CFX first, then FX, crowd and lighting (all compose anim until CFX publishes) |
| cfx | **cfxQC** | `publish/master/lighting/{shot}_lighting.usda` | lighting, FX, crowd |
| fx (lighting stream) | **fxQC** | `publish/master/lighting/{shot}_lighting.usda` | lighting (comp) |
| crowd | **crowdQC** | `publish/master/lighting/{shot}_lighting.usda` | lighting, FX |
| layout | **layoutQC** | `publish/master/lighting/{shot}_lighting.usda` | everyone (first full-shot check) |

**Why render the downstream master, and which one.** The QC must show what the next department
will actually open. That is not always the lighting master:

- **The cfx master composes anim geo unconditionally** (`DEPT_BUILD_RULES["cfx"]
  prefer_cfx_geo=False`). That makes it the only master in which a new anim publish is always
  visible.
- **The lighting, fx and crowd masters prefer cfx geo** (`prefer_cfx_geo=True`). On a shot that
  CFX has already published, an animQC rendered from the lighting master would show the old
  simulated geo and hide the very change being checked.
- **cfxQC uses the lighting master**, where cfx geo and groom always win.
- **fxQC uses the lighting master**, because only lighting composes FX packages
  (`general.publish_item` rebuilds just the lighting master on a lighting-stream FX publish). A
  comp-stream FX publish is never composed into any master, so it gets no QC.
- **Layout publish** builds every master. A `layoutQC` (lighting master) would be the shot's first
  full check (option, 8.6).

### 8.2 Why Storm

| | Storm (`usdrecord`) | Karma (`husk`) | Blender |
|---|---|---|---|
| Licence | **none** | Karma Renderer (160) | none |
| Fidelity to what downstream sees | **USD's reference renderer, exact composition** | same | re-imports USD, so it is not what Solaris or Maya sees |
| Speed | **seconds per frame (GPU)** | 15-45 s/frame CPU at 720p | import per shot, then render |
| Already in the pipeline | **yes: METAL `usdRender.run_usdrecord`** (asset turntables) | yes (SEQR renders) | no METAL integration |

QC needs fidelity, speed and volume, and does not need beauty. Storm wins on all three, and it
never touches the 12 shared Core licences.

### 8.3 The QC stage (pure `pxr`, no Houdini)

`seqr.qc.build_qc_stage(master, out)` writes a small layer next to the frames:

```
{shot}_{dept}QC_v###.usda
  subLayers = [ qc_overrides, <downstream master> ]       strongest first
  qc_overrides:
    grey UsdPreviewSurface (0.5 diffuse, 0.5 roughness), bound strongerThanDescendants
    on every gprim                                    <- same as METAL usdRender.make_grey_layer
    fixed QC light rig: dome (low) + distant key      <- show-wide, identical for every QC
```

- **Camera:** `bridge.pick_camera` logic over `/Shot/Cameras` (only camera, else the one naming the
  shot, else fail). It goes to `usdrecord --camera`.
- **Frames:** the manifest's `frame_range` (cut_in to cut_out). Full range: Storm is cheap.
- **Grey everywhere, deliberately.** QC judges silhouettes, motion, popping, intersections,
  missing assets and wrong cameras. Lookdev is not under review, and RenderMan shaders would not
  render in Storm anyway.

### 8.4 Where it runs, and the daily

**Today: on the publishing artist's desktop, with its GPU.** METAL's publish launches SEQR detached
(8.5), and SEQR renders locally:

```
seqr.qc.run.run_qc
   stage    grey QC layer over the downstream master          (pure pxr)
   record   usdrecord, Storm, full cut range, 1280 wide        (METAL's USD build, clean env)
   daily    mayadaily --job <JobContext> --task {dept}QC --frames A-B --burnin-fields {...}
            -> Q:/METAL/makeDaily/{show}/shots/{seq}/{shot}/{dept}/v###.{show}.{dept}QC....mov
```

- **No ShotGrid write.** The daily is the deliverable. makeDaily's `--job` mode names, versions
  and registers it, so SEQR copies none of that logic.
- **Output:** `{shot}/{publish dept}/qc/{shot}_{qc}_{item}_v###/` holding `qc.log`, `report.json`,
  `started.txt`, the QC layers and `frames/`. The item and version are what was published; anim is
  per asset (charMonster_rig v015).
- **Superseded = started later.** When another QC of the same shot and QC name started after
  this one, the daily is skipped. Versions are per asset and do not compare across assets.
- **Future farm (kept open):** the same three steps become a Deadline graph (Storm render, chunked
  -> daily). It needs a group of interactive-session GPU workers, because Storm needs OpenGL.
  `run_qc` already takes its `record` and `daily` steps as arguments, so a farm runner can
  replace them.

### 8.5 Trigger

`general.publish_item` already rebuilds the downstream masters after anim, cfx and lighting-stream
FX publishes (`utils/general.py` ~2050-2220). The QC fires **after** those rebuilds, so it renders
the master that now holds the new cache, through one call:

```
seqr qc submit --show A6 --sequence bpa --shot bpa_1500 --dept anim --publish-version 12
```

METAL cannot import SEQR (it is a different repo, and METAL is the writer). Two ways in, decided in 8.6:
**(a)** a fire-and-forget subprocess in `publish_item` (`PIPELINETOOLS_PATH` is already in METAL's
env), or **(b)** TALOS watching master rebuilds (decoupled, but its watcher is not yet
permanently deployed).

### 8.6 Decisions (2026-10-01)

| # | Question | Answer |
|---|---|---|
| 1 | animQC master | **cfx master** |
| 2 | crowdQC master | **lighting master** (a crowd publish rebuilds no master today, so this shows what lighting already composes) |
| 3 | layoutQC | **yes**, on the lighting master |
| 4 | inform or flag | **daily only** |
| 5 | trigger | **fire-and-forget subprocess from METAL** (`metal/utils/seqr_qc.py`) |
| 6 | ShotGrid | **none**; a daily via the makeDaily exe (`mayadaily --job`) |
| 7 | where | **the artist's desktop session with a GPU** for now; keep the farm path open (8.4) |

### 8.7 As built (2026-10-01)

- First real QC: A6 bpa_1500 animQC (charMonster_rig v015, cfx master), 154 frames rendered with
  Storm in 97 s, plus a registered daily. That is 1 m 49 s end to end with no Houdini licence.
- **usd-core poisons the child's DLL search.** Importing it sets `PXR_USD_WINDOWS_DLL_PATH` and
  prepends `site-packages/pxr` to PATH. `record.usd_env` strips both and pins this build, or
  usdrecord dies with "DLL load failed while importing _tf".
- METAL: `utils/seqr_qc.py` + `general._start_publish_qc` at the end of `publish_item`, with an
  autouse conftest fixture so tests never launch it. Full METAL suite: 1403 pass.

### 8.8 Cameras in QC (2026-10-01)

- **A retimed camera always wins.** `pick_camera` (QC and the Houdini bridge) prefers
  `*_retimed` cameras. METAL authors a retimed camera over the original's prim and orders it
  strongest in the masters (METAL `docs/dept-masters.md`), so normally there is only one
  camera. The preference covers a release that kept the `_retimed` name.
- **Every QC names its camera's source.** The burn-in shows `cam [layout]` or
  `cam [anim {variant} v###]`, and `report.json` records `camera_source` plus focal and
  translate at the first, middle and last frame.
- Found by bpa_1500: the animQC daily disagreed with the anim daily. Anim playblasted through
  the un-retimed original camera (keyed 1001-1105). Anim's retimed camera publish was a raw
  export at `/bpa_1500_lyt_cam_retimed` that METAL could not compose, so the masters fell back
  to the layout camera, which by chance already carried the retimed move (within 0.18 units).

### 8.9 Self-describing dailies (2026-10-01)

- **Empty frames and a parked camera are reported, never fatal.** After Storm renders,
  `seqr.qc.checks` counts frames with no drawn pixels (an unreadable frame counts as empty) and
  flags a camera at (0,0,0) on every sampled frame, which is METAL's grid-parked layout camera.
  `report.json` gets `empty_frames`, `empty_ranges` and `warnings`. Found by SPG_8260 layoutQC:
  102 black frames, no camera release in the layout publish.
- **Superseded by 8.10 (slate):** warnings rode in the camera burn-in field. makeDaily's template
  (`DAILY/metal_daily/burnin_config.py`) takes show, entity and dept from the job, so `des`
  (bottom left) and `cam` (bottom centre) are the only free slots. `cam` is centred, so
  `SPG_8260_cam [layout] | EMPTY 102/102 | CAM AT ORIGIN` fits. In `des` it ran into the
  camera label.
- **makeDaily overwrote an existing version once** (SPG_8260 v001, 2026-10-01). Later runs
  versioned up correctly, so it is intermittent and in the exe, not SEQR. SEQR snapshots the
  daily folder first and sets `daily_overwrote_existing` in report.json if it happens again.

### 8.10 QC details live on the slate (2026-10-01)

Every QC daily now has a slate (`mayadaily --slate_data`), built by `seqr.qc.slate`. The details
go in its three free-text rows; each row shows two lines (~100 characters) and values are
clipped to that:

| Slate row | Content |
|---|---|
| Shot Description | `animQC: animation publish charMonster_rig v015, grey Storm render of the cfx master` |
| VFX Scope Of Work | `Camera bpa_1589_cam_retimed (anim v001) \| 49.322 mm \| moving` |
| Submission Note | findings (`EMPTY 102/102 \| CAM AT ORIGIN (empty: ...)`) or `No issues found`, plus the frame range |

The burn-in is minimal again: `{entity}/{dept}/{task} | {item} v###` bottom left and the camera
name bottom centre. makeDaily fills show, department, sequence, shot, version and frames on the
slate from the job. `report.json` keeps the slate values too.
