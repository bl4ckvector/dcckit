# Asset Delivery Packager

Two modes:

- **Vendor Delivery** (below) — a *flattened* asset + variant for an outside
  **RenderMan** vendor.
- **Relocatable Package** — selected assets moved to *another server* with the
  METAL folder structure intact. See [Relocatable package](#relocatable-package).

## What it produces

```
{out}/{asset}_{variant}/
  {asset}_{variant}.usd     # flattened master: geometry + RenderMan materials + bindings
  textures/                 # every texture tile (.tex), UDIM-expanded, de-duplicated
  setup_textures.py / .bat  # vendor-side one-click texture-path fixup
  DELIVERY_README.txt       # instructions for the vendor
  package_manifest.json     # what was packaged + verification result
```

## Usage

The tool needs a USD-enabled Python. `run.bat` uses the embedded Metal Python by
default (override with the `ZEBU_USD_PY` env var, e.g. to point at `hython`).

```bat
:: By project / asset / variant (resolves the variant master automatically)
run.bat --project A6 --asset charHumanoidWarCreature03 --variant AvA --out D:\deliveries

:: By explicit master USD
run.bat --master "Q:\METAL\...\publish\master\Foo_AvA_master.usda" --asset Foo --variant AvA --out D:\deliveries

:: Bake absolute texture paths (skip the vendor setup step)
run.bat --project A6 --asset charHumanoidWarCreature03 --variant AvA --out D:\deliveries --absolute

:: Also emit a single .zip for portals that want one file
run.bat --project A6 --asset charHumanoidWarCreature03 --variant AvA ^
    --out Q:\METAL\projects\A6\Editorial\OUTBOX\... --zip
```

Exit code is non-zero if any texture failed to resolve, so it can gate a delivery pipeline.

## UI

The same packager is also available as a PySide6 window. The **Project** and
**Asset** drop-downs are populated from the canonical METAL pipeline cache
(`Q:/METAL/data/project_data.db`) — pick a project and its assets load; pick an
asset, set the variant, choose an output root, texture-path mode, transfer mode
(defaults to `hardlink`), and an optional `.zip`. A live log streams progress.

Both the DB reads and the packaging run happen on background threads, so neither
an SMB open nor a multi-GB copy blocks the window. Override the DB location with
the `METAL_DATA_DB` environment variable. The master USD is resolved from the
selected project/asset/variant under `Q:\METAL\projects`; for an explicit master
path or other overrides, use the CLI (`run.bat`).

### Standalone launcher

```bat
:: From the tool folder (uses the embedded Metal Python, same as run.bat):
run_ui.bat
```

For studio-wide access, copy `launchers/AssetPackager.bat` into
`Q:\METAL\softwares\Launchers\`. That folder is on every artist's `PATH`, so they
can just type `AssetPackager` in a cmd prompt and the UI opens. The launcher
delegates to the deployed tool at `Q:\METAL\tools\PIPELINETOOLS\Standalone\AssetPackager`;
override the location for a dev checkout with `set ASSETPACKAGER_PATH=...`.

### Embedding in METAL

METAL runs PySide6, so it can pop the tool directly against its running
`QApplication` (add the tool's folder to `sys.path` first, e.g. via
`common_utils.path_resolver`):

```python
from src.ui import launch              # returns a shown, non-blocking window (both tabs)
panel = launch(parent=metal_main_window)

# or embed one mode's bare widget in a tab/dock:
from src.ui import AssetPackagerWidget, RelocateWidget
tab.addTab(AssetPackagerWidget(), "Packager")
tab.addTab(RelocateWidget(), "Relocate")
```

The widget inherits METAL's palette when embedded; the dark theme is only applied
by the standalone launcher.

## Large texture sets — hardlink vs copy (`--copy-mode`)

A character can carry 500+ `.tex` maps (tens of GB). Full-copying those from one
place on `Q:` to another is slow and doubles disk use. When the output is on the
**same volume** as the source (e.g. `Q:\…\Production` → `Q:\…\Editorial\OUTBOX`),
the packager **hardlinks** the tiles instead — instant, zero bytes moved (a 74 GB,
554-tile asset stages in ~16 s instead of minutes).

| `--copy-mode` | Behaviour |
|---------------|-----------|
| `auto` (default) | Hardlink when src/dst share a volume; threaded byte-copy across volumes. |
| `hardlink` | Require hardlinks; error if the destination is cross-volume. |
| `copy` | Always byte-copy (16-thread), for a physically independent duplicate. |

**Hardlinks are safe for delivery:** they share the inode with the production map
(so no extra disk and instant staging), but any reader — your portal upload client,
or `--zip` — reads the **real bytes** through the link, so the vendor still receives
genuine files. The link only exists on the `Q:` filesystem; the bytes are copied
exactly once, by the upload (or the zip). Textures are immutable in the pipeline and
`setup_textures.py` only edits the `.usd`, so the shared inode is never mutated. If a
truly independent copy on `Q:` is required, use `--copy-mode copy`.

## Why it works the way it does

- **Flatten the variant master**, not the lookdev layer. The published lookdev is
  `over`-only (no geometry); the master composes model + lookdev. Flattening gives
  one renderable layer whose only external dependencies are textures.
- **Manual UDIM tile collection.** USD's `UsdUtils` dependency walker / usdz packager
  do **not** expand `<udim>` patterns — they report them unresolved and would ship a
  package with zero UDIM maps. The packager globs every tile itself.
- **Relative paths + a setup script.** USD will not anchor a relative `<udim>` path,
  and RenderMan in our stack needs absolute UDIM paths to render. The package ships
  with portable *relative* paths; if the vendor's resolver can't anchor them, they run
  `setup_textures.bat` once to make them absolute in place (and `--relative` to undo).

## Vendor instructions (also written into each package)

1. Unzip anywhere.
2. Open `{asset}_{variant}.usd` in Houdini/Solaris, Katana, or usdview.
3. Render with RenderMan. If textures look missing, run `setup_textures.bat`.

## Notes

- Renderer assumed: **RenderMan** (textures are pre-baked `.tex`; no conversion). For a
  non-RenderMan vendor you would additionally need `UsdPreviewSurface` materials and
  source images (EXR) — out of scope for this tool.
- Texture set size is not optimized; all referenced tiles are copied in full.

## Relocatable package

Copies selected assets so they work on **another server under a different root**:
the latest publish + release of each asset, every file their USD layers use, and
the METAL folder structure, with every USD path made relative.

```
{out}/{name}/                          <- stands in for Q:\METAL
  projects/{PROJECT}/Production/Assets/{asset}/
    publish/...                        <- newest v### per folder; master, protos, latest kept whole
    {dept}/release/...                 <- newest v### per folder
  projects/...                         <- files of other assets the layers use
  _external/{drive}/...                <- dependencies that lived outside Q:\METAL
  localize_textures.bat / .py          <- run once on the new server (see below)
  PACKAGE_README.txt
  package_manifest.json                <- every file, its source, and why it is included
```

```bat
run.bat relocate --project A6 --assets charScorpion propJug --out D:\pkg
run.bat relocate --project A6 --assets charScorpion --out D:\pkg --dry-run   :: list + size, copy nothing
```

Or use the **Relocatable Package** tab in the UI: tick any number of assets, then
*Dry Run* or *Build Package*. The originals on Q: are only read.

**Progress.** The copy shows a progress bar with bytes done, speed and time left
(`42% 148.2 GB / 353.6 GB  85.0 MB/s  ETA 40m 12s`); the CLI logs the same line
every 5%. It counts bytes, not files (a package mixes 1 KB layers with 1.8 GB
scenes), and takes the speed over the last 30 s, so the estimate follows the
network as it speeds up or slows down; it shows "estimating" for the first
two seconds. Planning, path rewriting and verification show a busy bar — they
have no byte count — and copying is by far the longest phase.

**What is included.** Everything in `publish/` and `{dept}/release/`, except
that wherever `v###` folders sit side by side only the newest is kept. Then every
USD dependency is followed (sublayers, references, payloads, texture tiles), so
versions a master pins — often older than the newest folder — and other assets'
layers come along too. Artist work folders are never included. A path spelt
through the server (`\\zasbgrstr006\zfxstorage\METAL\...`) is the same file as
its mapped drive (`Q:\METAL\...`): the tool asks Windows which drives are mapped
and treats both spellings as one, so only files really outside METAL go under
`_external/`. Expect the
texture department to dominate: on A6 charScorpion, 9 GB of model/rig/masters
sit next to ~340 GB of texture copies (`texture/release`, `publish/texture`,
their `latest` folders and lookdev's own `textures/`).

**What is rewritten.** Only USD layers: absolute paths become relative to the
layer holding them, and `<udim>` becomes `<UDIM>` (see below). Layers USD cannot
parse — e.g. a master with a `"Build Rig"` variant, which is invalid USD — are
rewritten as text. `.ma` files (only an OCIO config path) and the
`metadata.json` / `asset_manifest.json` provenance paths are copied untouched.
USD layers are always byte-copied, never hardlinked, so a rewrite cannot reach Q:.
Other files follow `--copy-mode`: with an output on the Q: volume, `auto` and
`hardlink` link them to the originals — instant, but editing such a file in the
package edits Q:. Use `copy` (or an output on another drive) for a fully
independent package; it is copied as real bytes once it leaves the volume anyway.

**Verification.** After copying, every packaged layer is re-read: any absolute
path left, any path that does not resolve inside the package, or any copied file
whose size differs from its source fails the run (exit code 1).

**Windows path length.** The package keeps METAL's deep structure, and without
`LongPathsEnabled` Windows stops at 259 characters. The run checks this before
copying and says how long the output folder + package name may be.

### UDIM textures — why `localize_textures.bat` exists

Rendered in Houdini 20.5.522 with both Karma and RenderMan 26.3 (same result in
each), from a working directory unrelated to the scene:

| path form                              | tiles from 1001 | tiles from 1125 (eyes) |
|----------------------------------------|:---:|:---:|
| absolute, `<udim>` — what METAL publishes | found | found |
| relative, `<udim>`                      | **missing** | **missing** |
| relative, `<UDIM>` — the package as copied | found | **missing** |
| absolute, `<UDIM>` — after `localize_textures` | found | found |

USD only anchors a relative UDIM path to its layer when the token is uppercase
**and** one of its tiles is 1001–1100. So the package writes `<UDIM>` (fixing
most maps, and also the relative `textures/` paths in lookdev *release* layers,
which render missing on Q: today), and ships `localize_textures.bat`: run it once
on the new server and it makes UDIM paths absolute at the package's location —
the same form METAL's lookdev publish uses on Q:. It needs hython (it finds
`%HFS%`, then `hython` / `python` on PATH). Before moving the package again:
`localize_textures.bat --relative`.

### Tests

```bash
"Q:/METAL/softwares/ProgramFiles/python/python.exe" -m pytest tests -q -p no:cacheprovider
```

Builds a miniature METAL root (pinned versions, absolute UDIM paths, another
asset, an external file, an unparseable master, a missing path), packages it,
moves it, deletes the source and checks it still composes.
