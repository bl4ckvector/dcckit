# Changelog

All notable changes to EnvX are documented here. Entries before 1.1.0 refer to
the tool by its former name, AssemblyX — that is what it was called at the time.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.1.0] - 2026-08-14

### Changed

- **Renamed AssemblyX to EnvX.** `Maya/AssemblyX/` is now `Maya/EnvX/`, the
  window reads **EnvX - Assembly Builder**, and the METAL menu item is
  **METAL > Tools > Assembly Builder** (was *Env Assembly Builder*). The console
  prefix is `[EnvX]`.

  The Python package stays `assembly_pipeline`, as do `assembly_window.py` and
  `show_assembly_window()`: PIPELINETOOLS names packages by discipline
  (`model_pipeline`, `anim_pipeline`, `rigging_pipeline`), never by brand, so
  they never carried the old name. METAL's import statements are unchanged as a
  result — only its two hardcoded `/AssemblyX/src` paths moved.

  **Deploy note:** METAL and PIPELINETOOLS must land together, since METAL now
  resolves `{maya_root}/EnvX/src`. Delete the old
  `Q:/METAL/tools/PIPELINETOOLS/MAYA/AssemblyX` after deploying, and restart
  Maya — a folder rename cannot be picked up by hot-reload, because `sys.path`
  still points at the old directory and `sys.modules` still holds the old
  modules, so the pre-rename window keeps opening.

  **Name collision, deliberate:** METAL has its own `metal/plugins/envx`. Two
  tools now share the name — this one builds the assembly in Maya, that one
  publishes the same format. In prose say "the EnvX Maya tool" and "METAL's
  envx plugin"; never "EnvX and EnvX".

- **Decluttered the window.** The `Type:` / `Variant:` / `Count:` labels are
  gone — the type filter's own first entry reads *All Types*, and that label had
  been squeezing the combo narrow enough to clip `prop` to `pro`. Variant, count
  and **Add to Stage** now share one row instead of two. The Assembly Contents
  hint is a single line and no longer repeats the release pointer that the
  footer already carries three lines below it. The status line reserves its
  height, so posting a message no longer shoves the panes upward and shifts
  every button under the cursor, and it keeps the full text on its tooltip for
  long validation errors.

- **Asset count moved into the pane title** (`Published Assets (6 of 9)`). The
  status line used to report every published asset in the show while the list
  below it showed only the filtered ones, which read as assets going missing.
  The type filter now keys off item *data* rather than matching the display
  string `"All"`.

### Fixed

- **"Could not create the USD stage: Maya command error" in any scene with no
  stage yet — nothing could be added to an assembly at all.** `createNode` names
  a shape's auto-created parent transform by stripping a trailing `Shape`, so
  the proxy shape arrived already parented under `{asset}_assembly_stage` — the
  exact name `_home_shape_under()` then looked up with `objExists()` and read as
  "taken by something else". It re-parented the shape under the parent it
  already had, which Maya does not treat as a no-op: it warns *"already a child
  of the parent"* and raises `Maya command error`, so `create_stage()` never
  returned a shape. The check now recognises a correctly named auto transform
  and leaves it alone. Only ever hit on the first Add to Stage in a scene —
  afterwards `find_stage_shape()` short-circuits before this path.

- **Banner gradient stopped mid-header.** The title `QLabel` was repainting the
  frame's gradient across its own width, drawing a second brighter sweep that
  ended where the text ended. `QLabel` now declares `background: transparent`,
  which `QLabel#icon` already did. Fixed in `common_utils/ui_banner.py`, so
  every tool's banner benefits.

- **An element's lookdev is now authored alongside its model variant**
  (`fix/env-asset-master`, 2026-08-13). Previously `write_assembly` authored only
  `modelVariant`. That selection is stronger than the referenced master's, but
  `lookdevVariant` had no local opinion and fell back to the master's default —
  typically `AvA`. An element placed at `BvA` therefore composed model B geometry
  with model A's look, whose bindings target prim paths that geometry does not
  have, and the prop arrived at the shot unbound. Only `AvA` placements were
  correct, and only by coincidence.
  - `AssemblyElement` gains `lookdev_variant`, authored by `write_assembly` and
    read back by `read_assembly` and `stage_builder.list_elements`, so a
    deliberate look survives an edit/re-release cycle.
  - `discovery.pair_lookdev_for_model` / `paired_lookdev_variant` implement the
    XvY rule (variant code `XvY` = model X, look Y): the look matching the model's
    letter, preferring the `A` look. With none published for that letter it
    authors nothing rather than guessing — the master's default is the only honest
    answer.
  - `publisher.pair_lookdev_variants` applies it in the release funnel, after
    `normalise_master_paths` (the codes are read out of the master, so its path
    must be spelled correctly first). Elements that already carry a look are left
    alone.
  - `stage_builder` also selects the paired look when placing an element or
    changing its variant, so the Maya viewport matches what release will publish.
  - **This rule is duplicated from METAL's `usdManager.paired_lookdev`** because
    EnvX runs inside Maya and cannot import `metal.utils`. Both copies are
    covered by tests asserting the same pairing table — change them together.
  - Assemblies released before this are repaired downstream by METAL's env asset
    master, which fills in the pairing for any element that lacks one. Reading such
    a file here still works and reports an empty `lookdev_variant`.

## [1.0.0] - 2026-08-06

### Added

- **Env assembly builder** launched from `METAL > Tools > Env Assembly Builder`.
  Job in to an environment asset (e.g. `envColosseum`) and the tool publishes to
  that asset's `env/release/{variant}/v###/` folder.
- **Published asset browser** (`core.discovery`) — lists every asset in the show
  that has a `publish/master/{asset}_master.usda`, with type filter (defaults to
  `prop`), name search, release thumbnails, and the `modelVariant` /
  `lookdevVariant` names read off the master layer.
- **Live Maya USD stage workflow** (`tools.stage_builder`) — picked assets become
  `instanceable` referenced Xforms under `/{env}/geo`. The artist places them
  with Maya's normal manipulators; Release reads the placements back off the
  stage. The stage uses a new anonymous layer, so laying out an assembly leaves
  no stray work-area `.usda` behind.
- **Add multiple instances** of one asset at once, with EnvX-compatible prim
  numbering (`propJug`, `propJug1`, `propJug2`, …).
- **EnvX-compatible file format** (`core.assembly`) — writes the same
  `{asset}_env.usda` + `{asset}_env.json` pair that METAL's EnvX plugin
  authors, so the two tools are interchangeable readers and writers of one
  format. References are written relative (`../../../../../`) so a show survives
  being mirrored locally.
- **Load Existing** — rebuild the stage from any previously released assembly
  (either tool's output) for editing.
- **Release API** in `tools/publisher.py` — versioned publish plus validation
  (refuses an empty assembly, a missing master USD, an unselected `modelVariant`,
  or a zero scale, reporting every problem at once). Deliberately not exposed in
  the AssemblyX UI: releasing is done from `METAL > Release > Env`, whose
  `functions.release_env()` calls `release_from_stage()` here. Validation runs
  before a version folder is allocated, so a rejected assembly leaves nothing
  behind.
- Test suite covering discovery, path/versioning rules, and the file format,
  including a golden test that parses an assembly authored by EnvX.

### Fixed

- **Layout lost after save/reopen (stage node present, nothing under it).** The
  assembly stage used to be created with mayaUsd's "stage with new layer", whose
  root layer is *anonymous* — in-memory, not a file. mayaUsd's save options
  include "Save the Maya scene file only (**USD edits will not be saved**)",
  under which that layer's contents are discarded. Reopening then gave a proxy
  shape with an empty stage, and toggling Load Payload could not recover it
  because there were no prims to load, only unloaded ones. (Load Payload was a
  red herring regardless: nothing in the published-asset chain uses payloads —
  it is `references` → `references` → `subLayers` throughout — so that toggle
  can never hide an assembly. Introducing deferred loading properly is planned
  in `METAL/docs/usd_payload_deferred_loading_plan.md`.)

  The stage is now backed by a real `.usda` in the artist's work area, saved
  after every tool-driven edit, plus a **Save Layout** button for placements made
  with Maya's manipulators. Releasing saves it too. Stages built by the previous
  version still open, and `save_stage()` warns clearly if it finds an anonymous
  root layer it cannot persist.

- **Release failed with "path is on mount '\\\\zasbgrstr006\\zfxstorage', start
  on mount 'Q:'".** Master paths read back off the live Maya stage can arrive
  UNC-spelled while `PRODUCTION_PATH` is the `Q:` mapped drive. They name the
  same file, but Windows treats them as different mounts and `os.path.relpath`
  refuses to relate them — and the assembly is the only thing in the pipeline
  that authors *relative* references, which is why no other release hits this.
  `publisher.normalise_master_paths()` now re-roots every stage-derived master
  onto the canonical `Assets/` directory before publishing, and
  `paths.usd_relpath()` degrades to an absolute reference instead of raising if
  two paths genuinely cannot be related.

### Notes

- Version folders use max+1 rather than first-free numbering: if a version folder
  is ever deleted, first-free would hand back a number sorting *below*
  already-published work.
- The sidecar JSON keys `data` by asset rather than by instance, and puts the
  element name in `variant` and the model variant in `version`. Both are quirks
  of EnvX's schema, preserved deliberately — the USD layer is the authority on
  instances.
- `publisher.publish_assembly()` writes `env/release/` only. Promotion to
  `publish/env/` remains a separate pipeline step.
- **METAL change (in the METAL repo, not here):** `functions.release_env()` was
  rewritten to publish the assembly stage via `tools.publisher`. Its previous
  behaviour — `mayaUSDExport` of the viewport selection to `{variant}_env.usd`,
  treating each env variant as a named element — is deprecated. The release also
  writes `metadata.json`, `thumbnail.jpg`, and `{asset}_env.ma` into the version
  folder to match METAL's other releases; those are additive and ignored by
  anything reading the assembly.
- No `latest/` redirect is written. EnvX does not write one and the released
  `envHouse` assembly on the share has none, so the assembly is referenced by
  explicit version. The deprecated element publish *did* write `latest/` — if
  anything downstream depends on that for env, it needs revisiting.
