# FXNamingManager

Authoring tool for the **FX discipline naming convention** of a show.

The FX supervisor pre-decides which elements FX will use, as five-token names.
Four of the tokens run together in **camelCase**; the variation follows after a
single underscore:

```
<assetType><Element><Lod><CacheType>_<variation>

charSmokeFgVolume_010
envWaterLargeVolume_010
```

Note the name order is not the sheet's column order: `cache_type` is the last
token of the camelCase head, while `variation` is the tail. Tokens in the head
must be lowercase and start with a letter — there, a capital is what marks a
token boundary.

The authored sheet is saved as a **SQLite database on the centralized show path**:

```
{ROOT_PATH}/projects/{SHOW}/Data/fx_naming.db      <- per-show sheet (what the supe authors)
{ROOT_PATH}/data/fx_naming_defaults.db             <- studio-wide fallback vocabulary
```

Downstream tools (Houdini FX publish, QC checks) read those databases to validate
artist cache names against what the supe approved.

Both files use the same schema — the defaults database simply carries vocabulary
and no conventions. `meta['kind']` (`show` / `defaults`) tells them apart.

### `naming_convention.json` is deprecated

`Q:/METAL/data/naming_convention.json` was the hand-maintained, studio-wide token
list the eFX publish HDA read. **Nothing reads it at runtime any more.** Import it
once into the studio defaults database:

```bash
python app.py --migrate-defaults    # idempotent; re-run after editing the JSON
python app.py --list-defaults       # show the fallback vocabulary and its source
```

After that the JSON can be deleted. Manage the defaults from the UI's
**Studio Defaults…** button instead of editing a file by hand.

### Vocabulary resolution

Everything that needs a token list — the UI, the HDA menus, QC checks — resolves
in this order:

| Order | Source | When |
|-------|--------|------|
| 1 | the show's own `fx_naming.db` | the show has a sheet |
| 2 | `fx_naming_defaults.db` | show has no sheet yet |
| 3 | `schema.DEFAULT_VOCABULARY` | no defaults database either |

Tier 3 exists only so a studio with nothing set up still gets working menus. A
**new show sheet is seeded from tier 1→2→3**, so shows start from the vocabulary
the studio actually uses rather than a constant in this repo. Seeding is a copy,
not a link: later edits to the studio defaults never mutate an authored show.

### Resyncing an existing show

Seeding happens **once, at creation**. `initialize()` never reseeds, deliberately:
reseeding on every launch would undo a supe's retirements. So a show created
before the studio defaults changed keeps its original vocabulary — if a show is
"still showing the old names", this is why.

Pull the defaults in explicitly:

```bash
python app.py --resync-show A-Lib --dry-run             # see the plan, write nothing
python app.py --resync-show A-Lib                       # merge: add missing, retire nothing
python app.py --resync-show A-Lib --replace             # also retire values not in the defaults
```

Or in the UI: **Token Vocabulary… → Sync from Studio Defaults…**, which shows the
same plan and asks Merge vs Replace.

| Mode | Effect |
|------|--------|
| **Merge** (default) | Adds values the show is missing, refreshes labels/order. Retires nothing, so show-specific values survive. |
| **Replace** | The same, plus retires show values absent from the defaults, making the show match the studio exactly. Use when a sheet was seeded from a vocabulary that was simply wrong. |

Nothing is ever deleted — Replace retires. Both modes warn when an **active
convention still uses a value that would be retired**, since those rows would
then fail validation and block publishing.

---

## Running

```bash
cd Standalone/FXNamingManager

python app.py                    # show picker; preselects the current METAL job's show
python app.py --show A-Lib       # open a specific show
python app.py --list A-Lib       # print the sheet and exit (no Qt needed)
python app.py --root D:/local    # override the production root
python app.py --list-defaults    # print the studio fallback vocabulary
python app.py --migrate-defaults # import the deprecated naming_convention.json
python app.py --resync-show A-Lib --dry-run   # pull defaults into an existing sheet
```

### From METAL

**Tools > FX Naming Manager.** It opens in METAL's own process (both are PySide6,
so no second interpreter) as a window parented to the main window, and picks the
show up from env.json's `JOB_INFO`. Wiring lives in METAL at
`metal_actions.launch_fx_naming_manager()` / `metal_menu.show_tools_menu()`; tool
resolution honours `ENVIRONMENT=dev`, so a local checkout is used in dev mode.

If the entry is greyed out, METAL could not find this tool under
`PIPELINETOOLS_PATH` — the tooltip says so.

### Standalone

Or use the launcher: `launchers/FXNamingManager.bat` (resolves `Q:` first, then
the local `D:/ZBU_DEV` checkout, and prefers the embedded Metal python).

Dependencies: `pip install -r requirements.txt` — **PySide6 for the UI only**.
The core and read API are stdlib, so `--list` and every DCC-side check run with
no install.

---

## Authoring workflow

1. **Pick the show** in the header and click **Open**.
   A show with no sheet yet prompts before anything is written — launching the
   tool never creates a database on the share.
2. **Select tokens** in the five columns. Selecting more than one value in a
   column produces the cross-product, so a whole element family is one action:

   ```
   char  x  smoke, fire  x  fg, bg  x  010  x  volume   ->  4 conventions
   ```

   The preview shows exactly what will be added and how many.
3. **Add to sheet.** Combinations already on the sheet are skipped and reported.
4. **Save to Database.** The sheet in the UI becomes the database content, in a
   single transaction.

Notes and the Active checkbox are editable directly in the sheet. The five
tokens are not: they are a convention's identity, so changing one means
authoring a different convention.

### Token vocabulary

Every token comes from a per-show controlled vocabulary, so two artists cannot
spell the same element two ways. A new show is seeded with studio defaults
carried over from the studio-wide `naming_convention.json` the eFX publish HDA
used to read (`char`/`env`, `fg`/`mg`/`bg`/`large`/`default`,
`geo`/`points`/`volume`, …), which the supe then edits per show:

- **+ new value** under any column — add a value inline while authoring
- **Token Vocabulary…** — full management for **this show**: add, retire, re-activate
- **Studio Defaults…** — manage the studio-wide fallback (available with no show
  open, since a TD setting it up for the first time has no sheet yet)

Tokens are alphanumeric only. `_` is rejected because it separates the tokens —
a token containing one would make the name unparseable downstream.

### Retire, never delete

Removing a row from the sheet, or retiring a token, sets `active = 0`. Nothing
is deleted: a name that already shipped in a cache path must stay resolvable
after the supe drops it from the sheet. Retired rows are visible in the sheet in
grey, and are excluded from `conventions()` unless asked for.

---

## Reading the sheet from a DCC

`fx_naming.api` is stdlib-only and Qt-free — safe to import in Houdini, Maya, or
a headless publish check. (`fx_naming.ui` is the only part that imports Qt, and
a test enforces that split.)

```python
import sys
sys.path.append(r"Q:\METAL\tools\PIPELINETOOLS\Standalone\FXNamingManager")

import fx_naming.api as fxnames

fxnames.elements("A-Lib")
# ['charSmokeFgVolume_010', 'envWaterLargeVolume_010', ...]

fxnames.is_approved("A-Lib", "charSmokeFgVolume_010")   # True
fxnames.is_approved("A-Lib", "charSmokeMgVolume_010")   # False

for issue in fxnames.check("A-Lib", "charSmokeMgVolume_010"):
    print(issue)
# [ERROR] 'charSmokeMgVolume_010' is not an approved element for this show - ...
```

The **authored sheet is the authority**: a name whose individual tokens are all
legal is still rejected when the supe never put that combination on the sheet.
A show with an empty or fully-retired sheet approves nothing.

---

## Houdini: the eFX publish HDA

The sheet is wired into `metal.FxRelease::fxRelease::1` (ZHDA repo,
`hda/efx/zebuFxRelease.otl`), which composes its release folder name from exactly
these five tokens. Its parm names predate this tool and are kept as-is, so saved
scenes and the internal `package_path` references keep working:

| HDA parm | fx_naming field | HDA label |
|----------|-----------------|-----------|
| `type`    | `asset_type` | Naming Convention |
| `element` | `element`    | Element |
| `layer`   | `lod`        | Layer |
| `variant` | `variation`  | Variant |
| `kind`    | `cache_type` | Kind |

`package_name` composes as `type` + `Element` + `Layer` + `Kind` + `_` +
`variant` — e.g. `charSmokeFgVolume_010` — and becomes a directory:
`{filepath}/{package_name}/v###`. An unapproved name creates a rogue folder in
the release tree — which is what the gate exists to prevent.

The HDA's `package_name` parm expression and `schema.compose_name` are two
implementations of one format and must agree exactly; `tests/hython_itest.py`
drives the real HDA and is what catches them drifting apart.

### What the HDA gets

* **Menus from the naming databases.** The five token menus previously ran a
  copy-pasted inline script per parm against the hand-maintained studio-wide
  `Q:/METAL/data/naming_convention.json`. They now call
  `node.hdaModule().token_menu(node, '<parm>')`, which resolves
  show sheet → studio defaults → built-ins. So a show that has not adopted a
  sheet still gets the studio vocabulary, and the legacy JSON is never read.
  The status line names the source it used.
* **Live status.** A read-back `Naming Status` field plus a `Validate Naming`
  button; the five token parms refresh it on change.
* **A publish gate.** `Export/Version_create` — the root of the publish topnet —
  calls `assert_approved()` before creating the version folder, so a rejected
  name stops the release before it touches disk or the farm.

### Enforcement is graduated

| Situation | Outcome |
|-----------|---------|
| Sheet exists, name approved | publish |
| Sheet exists, name **not** on it | **blocked**, with the reason |
| Show has no sheet yet | warn, publish — tokens come from the studio defaults |
| Share unreachable / DB unusable | warn, publish |
| FXNamingManager not found on the machine | warn, publish |

The permissive cases are deliberate: this rolls out show by show, and neither a
network blip nor an unadopted show should stop FX from publishing.

### Why the menus do not cascade

Narrowing each menu by the tokens already chosen would be nicer, and it was
built that way first. Two hard constraints, both found by driving the built HDA
under `hython`, rule it out:

1. **Recursion.** Reading a sibling token parm from inside a menu script
   evaluates that parm, which builds *its* menu, which reads its siblings.
   Houdini guards a parm reading only itself, not a cycle through neighbours, so
   this hangs the session with `RecursionError`.
2. **Index-based ordinals.** These parms store a menu *index*, not the token.
   Anything that changes menu contents repoints already-saved scenes — narrowing
   by an upstream token would silently change what a downstream parm means.

So each menu is the show's vocabulary for its own field (append-only, so existing
indices stay stable), and the *combination* is enforced by validation and the
gate instead of by hiding entries. A cascading interface would need the parms
changed from ordinals to string-menus, which is a breaking change and would have
to ship as operator version `::2`.

### Requirements on an artist machine

`fx_naming` must be importable. The HDA's `PythonModule` resolves it via
`FX_NAMING_PATH` → `PIPELINETOOLS_PATH` → `DEV_PIPELINETOOLS_PATH` →
`Q:/METAL/tools/PIPELINETOOLS` → `D:/ZBU_DEV/PIPELINETOOLS`. Nothing to install
— the bridge is stdlib-only.

Because the HDA holds only a ~40-line bootstrap and all logic lives here, a
naming fix ships with a PIPELINETOOLS update and needs **no ZHDA re-deploy**.

### After changing either side

```bash
# rebuild the HDA from its on-disk sources (ZHDA repo)
hython D:/ZBU_DEV/ZHDA/hda/efx/zebuFxRelease.otl/update.py

# re-run the in-Houdini integration pass (this repo)
hython tests/hython_itest.py
```

---

## Layout

```
FXNamingManager/
├── app.py                        # entry point (GUI + CLI)
├── run_dev.bat
├── launchers/FXNamingManager.bat
├── config/icons/
│   ├── make_icon.py              # generates the .ico/.png (Pillow)
│   ├── fx_naming.ico             # multi-size, 16-256px
│   └── fx_naming.png             # 256px
├── fx_naming/
│   ├── api.py                    # read-only surface for DCC tools (Qt-free)
│   ├── houdini.py                # eFX publish HDA bridge: menus, status, gate
│   ├── version.py
│   ├── core/                     # Qt-free
│   │   ├── schema.py             # FIELDS, NamingConvention, TokenEntry, built-ins
│   │   ├── paths.py              # show Data folder, studio data folder, root chain
│   │   ├── defaults.py           # studio defaults DB + legacy-JSON import + resolution
│   │   ├── validator.py          # charset, vocabulary, uniqueness
│   │   └── database.py           # SQLite persistence + audit log + CSV export
│   └── ui/                       # PySide6
│       ├── main_window.py
│       ├── convention_builder.py # five token columns, cross-product, preview
│       ├── sheet_table.py        # working copy of the sheet
│       ├── token_dialog.py       # vocabulary management
│       └── style.qss
└── tests/
```

### Path resolution

| Order | Source |
|-------|--------|
| 1 | `FX_NAMING_DB` — full path to a show `.db`, bypasses show resolution |
| 2 | `FX_NAMING_ROOT` — production root override |
| 3 | `metal_api.root_path()` — METAL's `ROOT_PATH` -> `B_ROOT_PATH` fallback |
| 4 | `ROOT_PATH` environment variable |
| 5 | `Q:/METAL` (canonical share) |

`metal_api` is optional; without it the show picker scans
`{ROOT_PATH}/projects` instead of the METAL project database.

Two more overrides exist for the studio-level files:
`FX_NAMING_DEFAULTS_DB` (full path to the defaults `.db`) and
`FX_NAMING_LEGACY_JSON` (full path to the JSON to import).

---

## Database schema

`schema_version = 1`, marked in the `meta` table. A file without that marker, or
with a different version, raises rather than rendering as an empty sheet.

| Table | Purpose |
|-------|---------|
| `meta` | `schema_version`, `show`, `tool`, `created_at`, `created_by` |
| `tokens` | controlled vocabulary — `(field, value)` unique, `active` flag |
| `naming_conventions` | the sheet — five tokens unique together, `full_name` stored for direct lookup, `notes`, `created_by`, timestamps, `active` |

`meta['kind']` is `show` or `defaults`. The studio defaults database uses this
same schema with the `naming_conventions` table left empty.
| `audit_log` | who added / updated / retired what, and when |

SMB connection rules follow `metal/utils/pipeline_data/schema.py` — read-only
URI for readers, `busy_timeout` always set, and `journal_mode=DELETE` (WAL does
not work over SMB). Do not change these without reading that file's notes.

Writes open a short-lived connection per transaction rather than holding one
open: an idle handle from an app left running all day would block other saves.

---

## Icon

An orange name tag on a dark tile — a tag because every other standalone tool's
icon is bars on a dark tile, and at 16px in a taskbar those are hard to tell
apart. Above 32px the tag carries three token marks over an underscore rule; at
24px and below only the tag and its punch hole are drawn, since the marks would
be sub-pixel.

```bash
python config/icons/make_icon.py     # rewrites fx_naming.ico + fx_naming.png
```

Both files are committed, so Pillow is only needed to regenerate them. Each size
is drawn independently rather than downscaled, and the generator is deterministic
(a test asserts re-running produces identical bytes, so builds do not show the
icon as modified). The tag colour is checked against `style.qss` by a test so the
two cannot drift.

For a desktop shortcut, point it at `config/icons/fx_naming.ico`.

---

## Tests

```bash
cd Standalone/FXNamingManager
python -m pytest tests -q
python -m pytest tests -q --cov=fx_naming --cov-report=term-missing
```

327 tests, 94% coverage. UI tests drive the real window offscreen
(`QT_QPA_PLATFORM=offscreen`) — no pytest-qt needed.

`tests/hython_itest.py` is **not** collected by pytest (it needs `hou`). It drives
the real eFX publish HDA end to end — menus, status parm, and the publish gate
blocking an unapproved name:

```bash
hython tests/hython_itest.py
```

`tests/test_encoding.py` enforces that every runtime message survives a cp1252
Windows console: DCC publish checks print `Issue.message` straight to a console
where an em-dash raises `UnicodeEncodeError`. Qt label text is exempt.
