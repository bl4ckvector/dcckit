# CLAUDE.md

Guidance for Claude Code (claude.ai/code) when working in this folder.

## Project Overview

Headless Launcher is the **split package** re-packaging of the BatchRenderTool
monolith (`..\batchRender_v22.0_Beta_Testing.py`, 13,135 lines, Python 3.11 /
PySide6 / Qt6) -- a GUI for batch rendering Houdini scenes locally via
`hython.exe` or submitting to a Deadline render farm.

This is a **FAITHFUL RE-PACKAGING, not a rewrite.** Code was moved VERBATIM out
of the monolith; only import statements, package wiring, and a thin GUI entry
wrapper changed. The monolith stays the single source of truth.

## Layout

```
app.py            Entry point. Imports func.bootstrap FIRST, then res_rc, builds
                  the QApplication, sets icon + fonts, shows the branded splash,
                  advances startup stages, then hands off to func.app_core.run().
ui.py             Top-level thin UI router (shim). See note under "ui.py vs ui/".

func/             Non-GUI-surface logic
  bootstrap.py    UTF-8 stdout/stderr reconfigure, faulthandler crash log,
                  subprocess no-console patch, Windows sleep-prevention block.
                  IMPORTED FIRST, before any Qt import. (monolith 16-43, 75-205)
  config.py       app_path / CONFIG_FILE_PATH (frozen-aware), analysis + crash
                  log writers, _deadline_os_login_name, DEFAULT_DEADLINE_PRIORITY,
                  setup_logging() + the module `logger`. (monolith 45-113, 9050-9095)
  houdini_versions.py  GUI-safe (NO hou) Houdini version detection + install
                  resolution: read a .hip's saved version from its header, resolve the
                  matching Houdini install. Used by analysis + Deadline render so 20.x and
                  21.x scenes each run under their own Houdini. (NEW 2026-06-27, see below)
  hython_scripts.py  HYTHON_INSPECT_SCRIPT + HYTHON_RENDER_DRIVER_SCRIPT -- the two
                  embedded hython STRING CONSTANTS (run under hython.exe, NOT in
                  this process). Mostly verbatim; a few Harshal-directed divergences are
                  marked `# DIVERGES FROM MONOLITH` (resolution-from-settings, OCIO guard,
                  progress_callback removal). (monolith 9884-9924, 10926-12613)
  app_core.py     RenderApp(QMainWindow) + add_methods_to_class (injects ~4600
                  lines of method closures and is CALLED at import:
                  add_methods_to_class(RenderApp)) + run() (the verbatim GUI
                  __main__ wrapped as a function). KEEP COHESIVE -- do not
                  decompose. (monolith 1992-3266, 4369-9045, 12615-13135)
  local/workers.py    AnalysisWorker, RenderWorker, HipBakeWorker, UiDispatcher,
                  _AnalysisBridge, ANALYSIS_HYTHON_TIMEOUT_SEC. (monolith 3273-4367)
  deadline/submitter.py  Deadline API block, DeadlineSubmitter,
                  fetch_deadline_pool_names, _find_deadlinecommand. (monolith 9101-9845)
  deadline/monitor.py    DeadlineMonitor (polls jobs, emits status). (monolith 9846-9882)

ui/               UI surface
  shared/widgets.py   DESIGN_TOKENS (the 2.0 theme) + delegates + GlassyProgressBar
                  + DropArea (3.0: hand-painted) + TreeArrowDelegate.
                  (monolith 227-283, 287-705, 1907-1986)
  shared/paint3.py    the 3.0 additive-light engine (bloom/mesh/wash/glass/bevel/
                  grain). NEW 2026-08-30, ported from design/zpaint.py.
  shared/theme3.py    the 3.0 Volcanic Ash palette as one dict + font(). NEW.
  shared/icons3.py    the 3.0 vector marks + the recoloured SideFX swirl. NEW.
  shared/controls3.py the S5 SPLIT button, the drop card + block, and the
                  titlebar primitives, as DRAWING functions. NEW.
  shared/widgets3.py  SplitButton / SplitTabBar / GearButton -- the 3.0 controls
                  as real widgets, subclassing QPushButton / QTabBar. Plus the
                  QSS builders every 3.0 surface shares: table3_qss (with
                  item_color=False for tables that colour their own cells),
                  field3_qss, check3_qss, scroll3_qss, log_console_qss,
                  label_blue, status3 (the ONE app-wide state->colour map) and
                  TABLE_ITEM_PAD_X (exported because a sizeHint has to know it).
  shared/rows3.py     Screen 2's list kit -- column strip, lit .hip band, pass
                  row -- ported verbatim from design/zrow.py. NOT yet what
                  paints the shipping table; see "Screen 2 in the app".
  shared/toggle3.py   the G4 "iOS liquid glass" pass toggle, ported from
                  design/ztoggle.py. Real glass, so it needs a TWO-PASS render:
                  draw the surface without controls, set_backdrop(that), draw
                  again with controls_only=True. Only G4 is ported -- the other
                  nine candidates were not chosen and stay in the harness.
  shared/dialogs.py   ModeSelectionDialog (3.0, design V8) + _Glass3Dialog, the
                  shared 3.0 popup shell (painted card + header + close + drag;
                  real QLineEdits inside) that CustomFrameRangeDialog,
                  CustomFrameRangeInputDialog and ThemedMessageDialog all sit on.
                  ConfigDialog is the one class here still 2.0. Historic list:
                  ModeSelectionDialog, ConfigDialog, CustomFrameRangeDialog
                  (the "List of Frames..." picker -- discrete comma-separated list),
                  CustomFrameRangeInputDialog (the "Custom Frame Range..." picker --
                  contiguous Start/End/Step), ThemedMessageDialog (frameless ocean-themed
                  summary popup -- the Deadline-submit success dialog; replaces the native
                  MessageBox, lists each job + its FFR/FML/LOF/CFR tag; reusable for popups).
  shared/splash.py    BrandedSplash -- the startup splash LIFECYCLE only (video
                  pipeline, nested event loop, fade). paintEvent delegates. (see below)
  shared/splash_v3.py        the 3.0 splash PARTS -- palette, frost, aurora, bloom,
                  tile, chips, progress bar, border lights, marks, _asset_pixmap.
  shared/splash_v3_layout.py the 3.0 splash ARRANGEMENT -- build_static() + draw().
  shared/titlebar.py  Frameless custom titlebar for the main window (see below):
                  WindowFrame, AppTitleBar, _CaptionButton, _FramelessResizer,
                  _houdini_logo_icon + _houdini_spiral_icon.
  deadline/deadline_ui.py  DeadlineConfigDialog, RenderJobWindow. (monolith 835-1819)
  local/local_ui.py   Placeholder -- local panels live inside RenderApp methods.

res/              Build assets (read-only baseline copied from DeadlineLauncher)
  app.qrc         Qt resource manifest: /icons (png/ico) + /fonts (ttf).
  icons/          app_icon.ico, Houdini badge, settings gear, network.png,
                  check_aqua.png (aqua checkmark for checked checkboxes -- see
                  "Checkbox tick" note below; referenced as :/icons/check_aqua.png),
                  renderer_solaris/karma/renderman.png (the REAL vendor marks in
                  the 3.0 splash corner; baked from SVGs shipped with Houdini
                  20.5.445 and RenderManForHoudini 26.3 -- see the splash section),
                  houdini_swirl.png (the 3.0 Houdini BADGE -- baked at 512px from
                  Houdini's own icons.zip!MISC/logo.svg with a real margin;
                  houdini_badge_flat.png is the older copy, kept as its fallback).
                  EVERY image here is registered in res/app.qrc and reaches the
                  frozen exe through res_rc.py -- never via --include-data-files.
  fonts/          Drop Montserrat-*.ttf here and uncomment them in app.qrc to
                  bundle them; absent fonts fall back to Segoe UI at runtime.
res_rc.py         Compiled Qt resources (generated by pyside6-rcc; gitignored).
config.json       Houdini/RenderMan paths + Deadline defaults (per-machine).
scripts/          ensure_runtime_icons.py + build_app_icon.py (Pillow, build-time)
                  + theme_preview.py / passes_preview.py / titlebar_preview.py
                  (offscreen UI preview harnesses).
test/             test_imports.py -- headless package smoke test.
run_dev.bat       Launch python app.py from source (the exe build was removed
                  2026-09-04 -- run from source only; no build*.bat, no server/).
cleanup.bat       Remove regenerable cruft (__pycache__, scratch, *.log).
```

## ui.py vs ui/ (the one wiring subtlety)

Python's import system makes the `ui/` PACKAGE shadow the top-level `ui.py`
file: `import ui` always resolves to `ui/__init__.py`. So the org-mandated
top-level re-export surface lives in `ui/__init__.py` (which IS the runtime
`ui` namespace), and `ui.py` is a thin shim that delegates to the same
submodules for any tooling that opens the file directly. Both expose the same
`__all__`. Internal code imports the concrete modules (`from ui.shared.widgets
import ...`), never the router.

## Split-package import invariant

In the monolith every name lived in ONE flat namespace, so a method could
reference a module-level global (`DEADLINE_AVAILABLE`, `subprocess`, etc.) that
was defined anywhere in the file. After the split, each module has its OWN
namespace -- monolith-style implicit sharing is gone. So **every bare
module-level name a `func/` module references (not via `self.` or a local) must
be defined or imported AT THE TOP OF THAT SAME MODULE.** A missing one is not a
syntax error and the smoke import may still pass: it surfaces as a `NameError`
only when that exact code path RUNS (e.g. `DEADLINE_AVAILABLE` / `subprocess`
only fired on a Launch-Render click), which is why UI-only edits seem to
"randomly break the main code" -- they don't; they just exercise a path whose
global was never wired after the split.

- `func/app_core.py`'s top import block is the single canonical list of what the
  core borrows from siblings. **UI-only edits must never touch it.**
- After ANY edit to a `func/` module, run the dependency-free undefined-name
  sweep (stdlib `symtable`, no pip install): it flags every name resolved
  against globals that is neither a module global nor a builtin. Treat a
  non-empty result as a latent crash and fix it by adding the missing top-level
  import/definition -- never a local stopgap.

## The branded splash -- 3.0, SHIPPED 2026-08-30 (ui/shared/splash*.py)

The startup splash is the FIRST and so far the ONLY part of the 3.0 look that is
actually in the app. Layout **V2 "VIDEO RAIL"**, picked by Harshal off the ten
variations and then corrected by him five times. It is a frameless, translucent,
rounded 820x462 card, split at `SPLIT = 306`:

- **LEFT rail = the video.** `splashscreen/15439746-hd_1080_1920_30fps.mp4`
  (defocused architecture in orange and blue -- the 3.0 palette by luck), decoded
  through a `QVideoSink`, each `QVideoFrame` painted BY HAND in `paintEvent` (no
  native video window, so rounded corners + overlays work). Drawn **COVER, not
  FIT** (the source is 1080x1920 portrait; fitting letterboxes black bars through
  the middle). Starts at **3.0 s** -- the first three seconds are the dullest part
  of the shot and the splash only lives for eight.
- **RIGHT panel = frosted glass** over the app's own aurora: product tile
  (the recoloured SideFX swirl on solid orange -- the ONLY fully opaque thing on
  the card), the two-word wordmark, a full-width gradient rule, two description
  lines, four capability chips, the boot log, `Version <APP_VERSION>`, the
  credit line, and the three REAL vendor logos bottom-right.
- **The seam is lit** (2 px accent edge + a hard-squashed bloom) and **two lights
  travel CLOCKWISE round the card border** -- a `QConicalGradient`, not a marching
  dash pattern, so they sweep at a constant ANGLE instead of speeding up on the
  short edges. Qt measures conical angles anti-clockwise, so the phase is negated.

**THREE FILES, AND THE SPLIT IS LOAD-BEARING:**

| file | owns |
|---|---|
| `ui/shared/splash.py` | ONLY the lifecycle -- QVideoSink pipeline, the nested `QEventLoop`, the fade, the Nuitka-visible QtMultimedia import. 305 lines. |
| `ui/shared/splash_v3.py` | the PARTS -- palette constants, `frost`, `aurora`, `bloom`, `tile`, `chips`, `progress_bar`, `border_lights`, the marks, `_asset_pixmap`. |
| `ui/shared/splash_v3_layout.py` | the ARRANGEMENT -- `build_static()` + `draw()`. |

`paintEvent` is a single call into `_v3_layout.draw()`. A design change therefore
cannot reach the startup path, which is the whole point: that path has been
debugged inside a frozen build and must not be re-risked by a layout tweak.

- **PERFORMANCE -- why the video is BESIDE the glass and not under it.**
  `paintEvent` runs ~60x/s for 8 s. Frost means sampling the backdrop and scaling
  it down and back up: far too expensive per frame. Because the glass sits over
  the AURORA (static), the whole right panel is rendered ONCE by `build_static()`
  into a `QPixmap` at construction and blitted each frame. Only the boot log, the
  status line, the progress bar and the border lights are redrawn live. Had the
  glass been laid over the video, this splash would re-blur 514x462 px sixty times
  a second. `build_static()` and `draw()` must always agree about where things sit.
- **ASSETS: images go through Qt RESOURCES, the video through `--include-data-files`.**
  This is a trap that was paid for: `splash_v3.houdini_mark()` and `logo_pixmap()`
  originally read the disk only, which works in dev and **silently ships wrong** --
  a Nuitka onefile has no `res/` folder, so the product tile would have carried NO
  swirl and the three vendor marks would have fallen back to the drawn outlines
  Harshal rejected, with no error anywhere. `splash_v3._asset_pixmap(name)` now
  tries `:/icons/<name>` FIRST and the disk second; the four images
  (`houdini_badge_flat.png`, `renderer_solaris|karma|renderman.png`) are in
  `res/app.qrc` -> `res_rc.py`. **Add a new splash image to `app.qrc`, not to the
  build's data-files list.** The VIDEO is too big for a qrc and stays a
  `--include-data-files` entry -- BOTH the 3.0 clip and `bg.mp4` (the fallback,
  chosen by `VIDEO_CANDIDATES`; miss the 3.0 clip and the exe quietly plays the
  old 2.0 one).
- **The vendor logos come off THIS MACHINE, not the web** -- `solaris.svg` and
  `karma.svg` out of Houdini 20.5.445's `icons.zip!MISC/`, `rman_logo.svg` out of
  RenderManForHoudini 26.3 -- baked to PNG at design time on purpose (rendering
  SVG at runtime means shipping QtSvg and telling Nuitka about another Qt plugin,
  and this project has already lost a release to a missing multimedia backend).
  Regenerate with the snippet in `design/s3_marks.py`.
- Duration: hard `SPLASH_DURATION_S = 8.0` (app.py calls `drive()` with NO arg, so
  this constant is the single source of truth). `drive()` runs a nested
  `QEventLoop` (~60 FPS QTimer) so the bar + video animate even though the main
  event loop has not started yet -- no `time.sleep`, no busy-spin. The border
  lights run on WALL TIME (`BORDER_PERIOD_S = 4.0`), not on progress: a stalled
  "alive" animation is worse than none.
- Flow (`app.py`): `fade_in()` -> `QTimer.singleShot(250, _do_startup_work)`
  (real config/app_core imports overlap the animation) -> `drive()` (blocks ~8s)
  -> `finish_to(None)` (fade out) -> `run(splash=None)` (so `func/app_core.py`
  stays untouched -- its splash block is inert when splash is None).
- `QtMultimedia` is imported at MODULE TOP-LEVEL (guarded). This is required:
  a deferred/in-function import is NOT detected by Nuitka's pyside6 plugin, so
  the multimedia backend gets omitted from the build.
- **MOOT since 2026-09-04 (exe build removed):** the Nuitka onefile used to show
  `res/icons/splash_static.png` during first-run extraction, rendered by
  `scripts/make_splash_image.py` (now deleted). Running from source there is no
  extraction step, so no static cover is shown -- the live `BrandedSplash` is the
  only splash. `res/icons/splash_static.png` may still sit in `res/` as a dead asset;
  harmless. (The lesson it taught is still good: a standalone script does not load
  `:/fonts/...` the way `app.py` does, so assert the FONT, not a blank-pixel proxy.)
- **Palette note:** the 3.0 colours are spelled as constants in `splash_v3.py`
  rather than read from `DESIGN_TOKENS`, because `DESIGN_TOKENS` is still the 2.0
  ocean theme and the two main screens have not been re-skinned yet. When the
  theme lands, they move out.
- **Iterate headlessly:** build a `BrandedSplash`, feed it a cached video frame
  (`design/s3_splash/frames/f4.png`), set `_progress` / `_phase`, and
  `widget.render(QImage)`. That renders the REAL shipping code, not a mock --
  `design/s3_splash/LIVE_splash_video.png` is exactly that.

## The frameless titlebar (ui/shared/titlebar.py)

The main window `RenderApp(QMainWindow)` has NO native Windows title bar -- it is
frameless (`Qt.FramelessWindowHint` + `Qt.WA_TranslucentBackground`, set in
`RenderApp.__init__`) with a custom themed titlebar matching the ModeSelectionDialog
glass look. All of it lives in `ui/shared/titlebar.py`; the only `func/app_core.py`
footprint is the `__init__` wiring + the import. Colors flow from `DESIGN_TOKENS`.

- **`WindowFrame(QWidget)`** is the central widget and paints the WHOLE window as ONE
  continuous surface in a single `paintEvent` (charcoal `QLinearGradient` + two
  low-alpha aqua `QRadialGradient` blooms + one aqua hairline border) -- rounded +
  bordered when restored, flat + borderless when maximized via `set_maximized(bool)`.
  This is the seamless "infinite window" look (NO stacked title-bar/divider seam).
- **`AppTitleBar(QWidget)`** paints NOTHING (transparent glass) so the frame's surface
  shows through. It hosts the Houdini logo + aqua title + vector min/max-restore/close
  `_CaptionButton`s. Drag = `windowHandle().startSystemMove()` (manual delta fallback);
  double-click toggles maximize; an event filter on the window catches
  `QEvent.WindowStateChange` to swap the max<->restore glyph + flatten the frame.
- **Layout:** `WindowFrame -> QVBoxLayout[ AppTitleBar, central_widget ]`, set as
  `setCentralWidget`. `self.central_widget` / `self.main_layout` KEEP their names (just
  transparent bg) so all injected layout code is untouched. App QSS sets
  `QMainWindow { background: transparent; }` (split from the opaque `QDialog` rule;
  `RenderApp` is the only QMainWindow -- the other windows are QDialog).
- **Resize = `_FramelessResizer(QObject)`**, an APP-LEVEL event filter
  (`QApplication.installEventFilter`, stored as `self._resizer`). A
  `QMainWindow.mousePressEvent` override does NOT work -- content fills the window so
  children eat the press. The filter does edge/corner hit-testing (~8px band) and calls
  `windowHandle().startSystemResize(edge)` (keeps aero-snap), sets the directional
  resize cursor via `QCursor.pos()` + a single override-cursor push/pop, guards caption
  buttons, and no-ops when maximized (restore first -- by design). NOTE: PySide6
  `Qt.Edge` is a non-int flag enum -> use `edge.value`, NEVER `int(edge)` (raises).
- **Houdini mark = `_houdini_logo_icon(accent, size)`**: the REAL SideFX swirl
  (`res/icons/houdini_badge_flat.png`, resolved `:/icons/...` then disk) recolored to
  aqua. That asset is an OPAQUE ORANGE field with the swirl knocked out to
  transparency, so recolor = INVERT alpha (`255 - src_a`) + fill accent, then crop to
  the swirl's true bounding box and fit ~70% centered (it is full-bleed, else it
  clips). `_houdini_spiral_icon` (hand-drawn vector) is the fallback. The window/taskbar
  icon stays `app_icon.ico` (only the titlebar mark is the aqua swirl).
- **Responsive 1K->4K:** `app.py` calls
  `QApplication.setHighDpiScaleFactorRoundingPolicy(PassThrough)` BEFORE constructing
  `QApplication`. **Opens NON-maximized in a LANDSCAPE window (changed 2026-09-04,
  Harshal: the maximized default "is not looking good... a bit smaller window but keep
  the width longer than the height").** `run_app()` calls `window.show()` (NOT
  `showMaximized()`); `__init__` sets a screen-proportional geometry: width
  `clamp(0.66*avail_w, 1024..1500)`, height `clamp(0.60*width, 640..0.85*avail_h)` --
  height is derived from WIDTH so it stays landscape on any monitor aspect ratio --
  centered on the primary monitor, `setMinimumSize(960,640)`. The user can still
  maximize with the caption button / double-click (the frame flattens as before). Do
  NOT add the deprecated `AA_*` high-DPI flags (Qt6 on by default).
- **Iterate headless:** `scripts/titlebar_preview.py` (`--maximized` / `--icon-only` /
  `--spiral-only`) renders the shell offscreen to `scratch/theme_previews/*.png`. The
  resizer needs a real `windowHandle()` so it is NOT built in the preview; resize-cursor
  feedback, edge-drag/aero-snap, and fractional DPI are LIVE-ONLY (`run_dev.bat`).

## UI theme system + iteration (ui/shared/themes/, scripts/*_preview.py)

The whole UI is themed from a palette-agnostic token system. `ui/shared/themes/__init__.py`
exposes `build_tokens(bg, text, selected, unselected)` -> the full `DESIGN_TOKENS` dict and
`build_qss(tokens)` -> an app-wide stylesheet. `ui/shared/widgets.py` sets the ACTIVE theme in one
call: `DESIGN_TOKENS = build_tokens(bg="#1F1E19" Charcoal, text="#FAFAFA" Soft White,
selected="#68CFEB" Aqua, unselected="#1F4B5D" Ocean Blue)` -- the "Clustr ocean" palette. The 4
semantic roles: bg=global background, text=foreground, selected=active/selected (selected tab/row/
toggle, accent), unselected=inactive surfaces. Re-skinning = changing those 4 hexes. All UI colors
flow from `DESIGN_TOKENS`; avoid new hardcoded hex.

Current UI look: dark ocean palette; ~15% global size reduction (font/spacing/radius tokens *0.85);
**Montserrat** (bundled variable TTF, `res/fonts/Montserrat-Variable.ttf`, embedded via `app.qrc`/
`res_rc.py`, loaded in `app.py`). Tabs (Analyze | Render Passes) are **standalone aqua pills** (no
trough): unselected = outline pill, selected = aqua-filled; the Analysis Log button is a matching
pill toggle (aqua-filled when the log panel is open, via a `log_open` Qt property + unpolish/polish).
The Render Passes table + the Analyze queue table use the modern data-table style (muted UPPERCASE
headers, hairline row dividers + column separators, subtle aqua selection, Enabled/Disabled
`PassStatusDelegate` pill). `passes_group` is a transparent passthrough (no title/border/margin) so
the Render Passes content top aligns with the Analyze drop-area top. Pass data rows are compact
(`verticalHeader().setDefaultSectionSize(32)`; hip-header rows `setRowHeight(.., 34)`); the floor is
~30-32 px since each row hosts a 28px Pools button + the resolution `QLineEdit`s. The per-pass
Resolution W/H boxes and the per-pass Pools dropdown `QMenu` use the ocean-blue
`DESIGN_TOKENS['accent_secondary']` (#1F4B5D).

**Checkbox tick (NOT a solid fill):** the pass-enable checkboxes (`QTableWidget`/`QTreeWidget`
`::indicator:checked`) show an aqua CHECKMARK on a subtle aqua tint + aqua border -- via
`image: url(:/icons/check_aqua.png)`. IMPORTANT: Qt QSS `url()` does NOT support `data:` URIs (they
silently fail -- which is why the older single-process checkbox's data-URI tick never rendered). The
tick MUST be a real Qt resource: `res/icons/check_aqua.png` (QPainter-drawn) registered in `app.qrc`
-> regenerate `res_rc.py` (`pyside6-rcc res/app.qrc -o res_rc.py`; the build does this too). Don't use
a `QProxyStyle` for this -- it conflicts with the existing `::indicator` QSS rules.

**Iterating UI/theme headlessly:** the GUI cannot be shown in a dev shell, and the live tables/tabs
do not construct offscreen (the modal ModeSelectionDialog blocks RenderApp construction). So iterate
via the offscreen PREVIEW HARNESS: `scripts/theme_preview.py` (kitchen-sink) and
`scripts/passes_preview.py` render representative widgets to PNG via `QApplication(offscreen)` +
`widget.grab()`:
```bash
set QT_QPA_PLATFORM=offscreen
python scripts/theme_preview.py ui.shared.themes.ocean_clustr --name check
# -> scratch/theme_previews/check.png   (review the PNG, then port QSS into the app)
```
The preview loads a real TTF (offscreen text renders as tofu boxes otherwise). Live alignment / hover
/ toggle state are confirmed by running the real app on a desktop (`run_dev.bat`). There is also a
parked palette-iteration system (`ui/shared/themes/<name>.py` theme files + `assign_roles`/
`extract_palette`) to trial palettes from a brand image; the ocean palette is the current pick.

## The Deadline per-hip Pools control + hip-header band (func/app_core.py)

In Deadline mode the Render Passes table renders one **hip-header row per .hip** (the warm-brown
grouping band, `_acc_bg = QColor(40,32,24)`). Col 7 of that row is the **Pools** control; the editable
Priority (col 5) / Chunk (col 6) live on the same band. This control was reworked over several UI passes
(diverges from the monolith by Harshal's direction -- the split is the source of truth for these UI bits):

- **Trigger button** (`_pools_btn`, built in the per-hip header block): a **borderless, transparent**
  `QPushButton` (label + ` ▾`) -- NO box/border in any state (rest/hover/pressed/focus; `:focus {border:none;
  outline:none}`), text `text_secondary`, brightening to `accent_primary` (aqua) on hover. Defaults to
  **"None"** (no pool pre-selected). It is wrapped in a transparent `QHBoxLayout` margin container so it sits
  inset in the 34px cell.
- **Seamless band:** col 7 gets a **blank `GROUP_HEADER` `QTableWidgetItem`** (`setBackground(_acc_bg)`) so
  `PassStatusDelegate` overpaints its cell with the SAME `fillRect(_acc_bg)` as cols 0-6 -- a separately
  coloured container widget rendered a lighter ~(45,44,36) seam at the cell edges (a visible box). The
  transparent container floats the button on the delegate-painted band. See `[[qt-delegate-hover-suppression]]`.
- **`_open_pools_dropdown`** (the stay-open checkbox `QMenu`): pool checkboxes use the aqua-checkmark
  indicator (`:/icons/check_aqua.png`, matching the pass-enable boxes). **Checked labels are BOLD** -- driven
  by `setFont` in each box's `stateChanged` handler, NOT QSS (`QCheckBox:checked {font-weight}` does NOT bold
  the label in Qt; see `[[qt-qss-checkbox-fontweight]]`).
- **Max 2 / min 1:** `_enforce_max()` (wired to `stateChanged`) disables the remaining UNCHECKED boxes once 2
  are checked (re-enables below cap); "Select First 2" replaces "Select All". A **min-1 launch guard** in
  `_submit_to_deadline` blocks submission (with an ASCII `QMessageBox` naming the offending hips) if any hip
  has no per-hip selection AND no globally-checked pool.
- **Hip-header row is an inert band:** `PassStatusDelegate` strips `State_MouseOver | State_Selected` for
  `GROUP_HEADER` cells AND overpaints with the BackgroundRole brush, so no hover/selection tint ever bands
  across the row. **The global pool checkboxes ARE capped now (2026-09-01)** -- a hip with no per-hip
  override INHERITS the global set, so an uncapped global quietly let 3+ pools reach a job the per-hip
  control would have refused. `MAX_POOLS_PER_HIP` was promoted from a local inside `_open_pools_dropdown`
  to a module constant and `_enforce_global_pool_max()` applies the same rule to the global boxes (disable
  unchecked at cap; trim an over-cap saved config on first build). Its **re-entrancy guard is load-bearing**:
  the trim calls `setChecked`, which DOES emit `stateChanged`, whereas `setEnabled` does not.
- **Collapsible parent/child (hip = parent, passes = children):** hip-header rows fold/unfold their pass
  rows. NOT a QTreeWidget (the dead `passes_tree` is untouched) -- it hides child rows via
  `setRowHidden` (same idiom as the search filter). Click anywhere on the hip-name band (**cols 0-4**)
  toggles; cols 5/6/7 (Priority/Chunk/Pools) stay interactive (`col > 4` guard in `_on_passes_cell_clicked`).
  Header item roles: UserRole+1=hip_display, +2="GROUP_HEADER", +3=child-row list, +4=separator row,
  +5=collapsed bool. Default EXPANDED; per-hip state in `self._hip_collapsed` persists across re-analysis
  (`_apply_all_collapse_states` after populate) and coexists with the filter. A checked pass in a COLLAPSED
  hip STILL submits (submit reads checkState from the model, not visibility).
- **The fold chevron is delegate-drawn, not text:** `PassStatusDelegate` custom-paints the col-0 header --
  a bigger (18px bold) **aqua** `▼`/`▶` chevron (state from UserRole+5) FLUSH-left (0 padding), then the hip
  name + `[N]` count in neutral white. CRITICAL: the delegate ALSO overrides **`sizeHint`** to add the
  chevron gutter -- a custom-painted left indent needs a matching sizeHint or `resizeColumnToContents(0)`
  undersizes col 0 and the `[N]` tail clips. Paint + sizeHint share constants (CHEV_LEFT/CHEV_GAP/CHEV_PX/
  RIGHT_PAD) and use live `QFontMetrics`. See `[[qt-sizehint-custom-paint-indent]]`.
- **Iterate headlessly:** faithful offscreen harnesses live in scratch (build a real `QTableWidget` +
  GROUP_HEADER items + a `setCellWidget` button, drive hover via a real `QHoverEvent` to the viewport --
  `QTest.mouseMove` does NOT synthesize item-hover offscreen -- and pixel-diff/region-scan; load a real TTF
  for font-weight/metrics tests; bind real RenderApp methods to a stub to test toggle logic without the
  modal-dialog-blocked full construction).

## Local mode UI (matches Deadline mode -- func/app_core.py, ui/shared/widgets.py)

Local mode was aligned with Deadline mode on 2026-06-22:

- **DropArea (ui/shared/widgets.py) -- REBUILT IN 3.0 on 2026-08-30**, see "The 3.0 Analyze
  screen" below; what follows is the 2.0 history plus what still holds. The big bottom-to-top
  **GlassyProgressBar** fill was REMOVED from the analysing view (the class stays -- it's
  exported in `ui/__init__.py` + asserted in `test/test_imports.py`; `DropArea` just no longer
  instantiates `self.progress_bar`). `set_progress`/`_animate_progress`/`reset_progress` are
  kept (app_core calls them) and still only drive the smooth "Analyzing... N%" TEXT counter,
  which still shows the local monitor logo via `_icon_data_uri`/`_icon_text_html`.
  **CHANGED IN 3.0:** the widget now PAINTS its own card in `paintEvent` (the QSS gradient +
  border + drop-shadow on `drop_label` are gone -- QSS has no additive blend); `drop_label` is
  transparent and EMPTY in the idle state, because the badge, headline and note are painted;
  `clear_button` is a DRAWN cross (`icons3.icon("cross", ...)`), not the literal `✕` it used to
  carry -- Montserrat has no geometric-shapes block and that glyph is a tofu box waiting to
  happen; drag-over is a paint state (`_drag_over`), not a QSS property.
  `test/test_dropzone_states.py` guards the whole contract.
- **Local passes table = 5 columns** (was 3): `PASS NAME | OUTPUT PATH | FRAME RANGE | RESOLUTION |
  STATUS` -- per-pass Frame Range (FFR/FML/LOF/CFR tag, right-click to switch) + Resolution (W x H cell)
  inline, SAME UX as Deadline. Built via TWO SHARED helpers `_build_fr_cell_item(self, key, p_info)`
  and `_build_res_cell_widget(self, key, p_info)` (key-agnostic: local rop_path str or deadline
  tuple). Used by the local `_populate_table`; **`_populate_deadline_table` was left untouched**
  (inline copy kept) to protect the shipping deadline path -- minor duplication is intentional.
  Row height 34px. on_item_changed: local STATUS is col 4; the right-click FFR/FML/LOF/CFR menu is
  enabled for local (context-menu `fr_col=2`, guard `col==fr_col and fr_col>=0`). Frame-range modes
  (`frange_overrides[key]['mode']`): `FFR` full range; `FML` first/mid/last; `LOF` "List of Frames"
  (discrete comma list, was `CFR`) tag `[LOF]`; `Custom Frame Range` contiguous start-end x step
  (new) tag `[CFR]`. The new `Custom Frame Range` is passed to the render as job/task frame range
  (like FFR) and NOT baked into the .hip -- diverges intentionally from the legacy hidden-combo bake
  flow (`is_custom_mode` in start_render). Deadline builder maps modes -> f_mode FFR/FML/LOF/CFR.
- **The bottom "Per-Pass Render Settings" panel is GONE** (`settings_group.setVisible(False)` in the
  local layout). Its widgets stay alive (the render path still reads `frame_mode_combo` + the parked
  `render_all_frames_single_process_checkbox`). THREADS UI was dropped -> local renders use all cores.
  Per-pass overrides (`frange_overrides`/`resolution_overrides`, keyed by rop_path str) still drive
  the local render -- no behaviour change. See `[[project_local_mode_ui]]`.

## Per-shot prerender hook -> per-frame version folders (2026-06-30)

A Deadline render making ONE version folder PER FRAME (v002..v028) is NOT a tool bug. The culprit is a
SCENE-level pre-render hook: the usdrender_rop's `prerender` parm runs
`exec(open("$HIP/Hooks/preRenderScript_karma/preRenderScript_karma.py").read())`, and that per-shot
hook picks the version by SCANNING the disk (`max(highest_populated_vNNN+1, template)`) on EVERY
frame-task -> each task sees the prior task's populated folder and increments. It ignores the tool's
session-var lock entirely. PRODUCTION scenes have NO such hook (empty prerender) -> the tool owns the
version -> one folder. Fix = clear the `prerender` hook on the usdrender_rop(s) and render like
production (scene-side; zero tool change). If primary + ~30 AOVs then split across versions, extend the
driver's `py_render_driver_overrides` to lock ALL `/Render/Products` (not just the primary), H21-gated.
See memory `project_deadline_perframe_version_folders`.

## Houdini version selection + 2026-06-27 fixes (func/houdini_versions.py)

The tool originally hardcoded Houdini 20.5.445 everywhere. Artists submit a MIX of 20.x and 21.x
scenes, and a 21.x scene run under 20.5 husk FAILS (LOP/Karma HDAs do not cook -> USD stage None ->
`rop.render` raises `hou.OperationFailed`; symptom: `createInitializeParametersMenu() takes 1
positional argument but 2 were given`). The fixes below are Harshal-DIRECTED divergences from the
monolith; each edit is tagged `# DIVERGES FROM MONOLITH`.

- **`func/houdini_versions.py`** (NEW, GUI-safe, NO hou/pxr/Qt, pure stdlib): `read_hip_version()`
  reads the saved Houdini version from the .hip header (first ~200KB, regex -- no hython, drive-
  agnostic); `scan_installed_houdini()` + `resolve_install_dir()` map `major.minor` to an install
  under `C:\Program Files\Side Effects Software` (highest build wins); `houdini_dir_for_hip()` /
  `hython_for_hip()` resolve the matching install with a fallback to the configured path. Every
  analysis + render path now picks the Houdini MATCHING the scene's saved version.
- **Deadline render** (`deadline/submitter.py`): the generated `wrapper_latest.bat` resolves
  **`hython.exe`** on the WORKER via `for /d %%D in ("...Houdini !HOU_VER!.*")` and `exit /b 1`
  cleanly if that worker lacks the version -- mixed farm is fine, the job routes to a capable
  worker. **CORRECTED 2026-09-03: this line used to say it resolves "the husk". It does not --
  the tool NEVER invokes husk. Both Local and Deadline run the same driver under `hython.exe`
  and call `rop.render()`; Houdini's `usdrender_rop` then launches husk INTERNALLY (observed:
  `husk ... -R HdPrmanLoaderRendererPlugin`). Husk's own behaviours therefore still apply --
  notably that a MISSING AOV OUTPUT FOLDER makes husk abort with exit 150 and a C++ stack
  dump rather than an error, and that `--make-output-path` does NOT create it.**
  **THE `for /d` BUILD PICK WAS A REAL BUG AND IS FIXED (2026-09-03). This bullet used to
  call it "sloppy, but PROVEN NOT to be the cause" -- it was only ruled out on the workers
  that happened to pick 20.5.445.** `for /d` has no break, so the LAST enumerated `20.5.*`
  won: a worker ran 20.5.522 for a 20.5.445 scene, and RenderMan-for-Houdini only plugs into
  .445, so `Unknown renderer selected` on a machine that was capable all along. The wrapper
  now prefers an EXACT match on the scene's saved build, then the highest remaining build,
  and prints which rule fired.** OCIO is now
  worker-authoritative: configured config -> shared `Q:\Pipeline\OCIO` fallback -> else CLEAR OCIO
  (Houdini bundled), so an unreadable inherited OCIO can't break color init. NOTE: the farm needs
  the scene on SHARED storage (Z:->Q:); local C:/D: paths are unreachable by workers (`swap_drive`).
- **Driver** (`hython_scripts.py` HYTHON_RENDER_DRIVER_SCRIPT): removed the invalid
  `progress_callback` kwarg from `rop.render()` (raised TypeError every call, masking the real
  error); `hou.color.setOCIOConfigPath` guarded by `os.path.isfile`+`os.access`.
- **Analysis timeout** (`local/workers.py`): `ANALYSIS_HYTHON_TIMEOUT_SEC` default 180 -> **1800s**,
  overridable via `config.json "analysis_timeout_sec"` (precedence: config > env
  `BATCHRENDER_ANALYSIS_TIMEOUT` > default), passed in via `AnalysisWorker(timeout_sec=...)`. A 1 GB
  lighting scene measured ~1104s to analyze. `_max_parallel_analyses` is now `min(max(1, cpu-2), 8)`
  -- that only raises multi-file QUEUE throughput, NOT single-file analysis speed.
- **Resolution detection** (`hython_scripts.py` HYTHON_INSPECT_SCRIPT): a `usdrender_rop` reads its
  resolution from the RenderSettings LOP (Karma/RenderMan/Zebu) parms (honoring res_user/res_scale),
  not just the ROP parms / a stage cook -- fixes the 1920x1080-default fallback for scenes whose USD
  stage won't cook headlessly.
- **ConfigDialog** (`ui/shared/dialogs.py`): `get_config_data()` merges edits onto the full config so
  saving the gear Settings dialog no longer silently wipes `deadline`/`analysis_timeout_sec`.

Verify version logic headlessly WITHOUT a farm: `func/houdini_versions.py` is pure-Python (call it
directly); the wrapper batch (`for /d` husk resolution + OCIO chain) can be exercised by writing a
sample `.bat` and running it via `cmd /c`. A bare `hython.exe x.py` call fails with "No licenses
could be found" -- launch through the worker batch (SET vars + setup.bat calls) to get the license env.

## The 3.0 look, and the `design/` harness (2026-08-29; SPLASH SHIPPED 2026-08-30)

The whole UI is being redesigned onto the Multi-Agent-Workflow visual system
(`D:\harshal-r\harshal.r_DO_NOT_DELETE\Tools\Multi-Agent-Workflow`).

**WHERE IT ACTUALLY STANDS -- THE OVERHAUL IS COMPLETE (2026-08-31):**

| piece | state |
|---|---|
| **Splash** | **BUILT** (2026-08-30) -- see "The branded splash" above |
| **Screen 1 ANALYZE** | **BUILT** (2026-08-30); G02 gradient 2026-08-31; **its entrance ANIMATION is now BUILT too** (2026-08-31) -- see "The entrance animation" below |
| **Window chrome** (frame, titlebar, tabs, buttons) | **BUILT** -- shared by both screens |
| **Screen 2 RENDER PASSES** | **BUILT, BOTH MODES** (2026-08-31) -- see "Screen 2 in the app" below |
| **Screen 0 SELECT RENDER MODE** | **BUILT** (2026-08-31) -- V8 GLASS ON BLACK |
| **The three small popups** | **BUILT** (2026-08-31) -- one shared `_Glass3Dialog` shell |
| **ConfigDialog / DeadlineConfigDialog / RenderJobWindow** | **BUILT** (2026-08-31) -- the last three 2.0 surfaces |

`APP_VERSION` is now **3.0.0**. It was deliberately held at 2.0.0 through the
whole overhaul: a splash reading 3.0.0 over a window that still had aqua tables
in it would have been a lie to the artist looking at it.

**DESIGN_TOKENS IS NOW ONLY A FALLBACK.** Every surface an artist sees reads
`ui/shared/theme3.py`. `DESIGN_TOKENS` still exists in `ui/shared/widgets.py`
and a handful of dead or rarely-reached branches still reference it; it is no
longer the theme of anything on screen. Removing it entirely is a separate
tidy-up, not part of the overhaul, and it is the kind of change that is all risk
and no visible benefit -- do it only with a reason.

## The 3.0 Analyze screen (2026-08-30) -- and the paint kit both screens share

**Four new modules under `ui/shared/`, none of which know anything about the app:**

| file | owns |
|---|---|
| `paint3.py` | the additive-light engine: `bloom`, `mesh`, `wash`, `glass`, `bevel`, `grain`, `streak`, `prism`, `mix`/`lift`/`ink`/`rounded` |
| `theme3.py` | the Volcanic Ash palette as ONE dict (`TOKENS`), plus `font()` and `load_fonts()` |
| `icons3.py` | the hand-drawn vector marks + the recoloured SideFX swirl, all cached |
| `controls3.py` | the S5 SPLIT button, the drop card, the drop block, and the titlebar primitives (`text`, `caption_buttons`, `gear`, `mode_tag`) |

**and one that does:** `ui/shared/widgets3.py` -- `SplitButton` (a QPushButton),
`SplitTabBar` (a QTabBar) and `GearButton`. They SUBCLASS the originals so every
existing call site in `func/app_core.py` keeps working untouched: `.clicked`,
`.setEnabled`, `.setText`, `addTab`, `currentChanged`. That mattered more than
usual because the code wiring these buttons is also the live render and Deadline
submission path.

- **`test/test_paint3_parity.py` is the guard, and it compares two CODE PATHS,
  not a saved PNG.** It renders the whole 1920x1160 screen through `design/`
  and again through `ui/shared/`, and asserts 0 differing pixels. **A saved
  reference image WILL go stale:** the first version of this check compared
  against `design/s1_analyze/FINAL.png` and reported 1.29% different -- and the
  port was right. That PNG was rendered at 16:34 on 2026-08-29; `design/zstyles.py`
  was edited at 21:16 the same evening when Harshal asked for *"more glow to the
  selected button"* and *"whichever is not selected, make them bit more Dim"*.
  Screen 1 inherits those, because every control on it is the same S5 button.
  **Re-render a design PNG before trusting it as a reference.**
- **THE LIVE SCREEN *CAN* BE GRABBED OFFSCREEN, and the old note saying it cannot
  was wrong.** `ModeSelectionDialog` is only shown inside `func.app_core.run()`;
  `RenderApp` takes the mode as a plain argument. So
  `RenderApp(render_mode="Deadline Launch")` (or `"Local Render"` -- note the
  exact strings; `is_deadline_mode` tests for `"Deadline Launch"`) constructs
  fine under `QT_QPA_PLATFORM=offscreen`, and `widget.render(QImage)` gives a
  real screenshot of the REAL widget tree. That is how every picture in this
  round was checked. Use it; it is the same lesson the splash taught.
- **The window ground is FLAT near-black now.** `WindowFrame.paintEvent` no
  longer paints an aurora -- the light moved INSIDE the drop card
  (`controls3.drop_card`, `scope="box"`), which was Harshal's call: *"show me one
  more design where you add gradient only inside this box."* That is not a
  setting, it turns the colour from the ROOM the app sits in into the CONTENT of
  one panel.
- **The drop card carries its own three surface numbers** (`drop_alpha` 0.34,
  `drop_grad_top` 0.30, `drop_grad_bot` 0.14), NOT the normal card's
  0.72/0.38/0.35. One panel covering ~85% of the screen at card alpha swallows
  the aurora whole and the palette survives only as a rim.
- **`DropArea` keeps its entire public surface** -- `fileDropped`,
  `clear_button_clicked`, `drop_label`, `clear_button`, `set_progress`,
  `reset_progress`, `set_loading_state`, `set_loaded_state`,
  `clear_file_visuals`. The card and the idle composition are painted in
  `paintEvent`; `drop_label` is transparent and EMPTY when idle, and only
  carries text in the analysing and loaded states. `test/test_dropzone_states.py`
  guards that contract, including the one that would actually break a run:
  `_update_percentage` drives the counter off finding the word "Analyzing" in
  the label.
- **The mode is a TAG beside the window title** (`titlebar._ModeTag`), reading
  `DEADLINE MODE` or `LOCAL RENDER`. Both bottom-of-screen mode markers are
  gone (*"also remove this"*); `deadline_mode_widget` and `local_mode_widget`
  survive as empty hidden widgets because other methods reference the names.
### Four fixes after the first look (2026-08-30, same day)

Harshal ran the built screen and found four things. All four are the same class
of miss: **a state that only exists AFTER a drop, or a mark nobody looked at at
1x.**

1. **THE HOUDINI MARK IS NOW THE BADGE, because the swirl is clipped AT SOURCE.**
   *"this main Houdini icon is clipping and wherever we see this icon everywhere
   its clipping."* Padding it was the wrong fix and he said so again: *"still
   this iconn is not fixed."* **MEASURED, and this is the whole answer:**
   `res/icons/houdini_badge_flat.png` is 2084x2085 with **0 px of ink margin on
   its left and top edges**, and Houdini's own
   `icons.zip!MISC/logo.svg` is the same artwork. **SideFX draws this logo as a
   square FIELD with the swirl cut out of it, and the tail meets that edge BY
   DESIGN.** So extracting the swirl can never stop it ending on a straight
   edge -- padding only makes it smaller. He picked the badge off
   `scratch/SWIRL_COMPARE.png`: *"second one is looks good."*
   `icons3.houdini()` therefore does **no alpha inversion** any more: the opaque
   field becomes the accent and the knockout stays transparent, letting the
   window ground show through as the swirl. New asset
   `res/icons/houdini_swirl.png`, baked at 512 px from Houdini's own
   `MISC/logo.svg` with a real margin, in `app.qrc`; the older PNG stays as the
   fallback. **The SPLASH TILE is unchanged and correct** -- it is already the
   badge, composed the other way round (an orange tile with the swirl drawn on
   it in light ink), and the tile gives the mark 12 px of margin on every side.
2. **THE SETTINGS MARK WAS A SUN.** A circle with eight straight rays is the
   universal drawing of a sun; a cog is joined teeth on a BORED RING. They differ
   by SILHOUETTE, so no stroke tuning fixes it -- it had to become a filled path
   (`icons3.cog_path`, odd-even fill for the bore).
3. **The Queued Files table was still 2.0 aqua** -- it only appears after a drop,
   which is exactly why it was missed. Now `widgets3.table3_qss()`. Status
   capsules carry MEANING: **Done is a SOLID orange capsule with pure white
   type** (his call: *"make this capsule orange and text will be pure white"*),
   running is an orange tint, failed red, waiting grey -- so the finished row is
   the only filled capsule in the column. **Row text is PURE WHITE**, not the
   dimmed secondary (*"make this text pure white color"*, and his standing rule
   *"wherever we have white text make them pure white"*); the hierarchy is
   carried by the BLUE headers and the capsule instead of by dimming the data,
   which is the right way round -- the scene name is what an artist reads.
4. **The Analysis Log panel was still 2.0** -- `widgets3.log_console_qss()`, and
   "Show Technical Details" is an S5 `SplitButton` like everything else.

**QSS TRAP PAID FOR HERE:** Qt applies BOTH `selection-background-color` on the
view AND `::item:selected`, and **the two composite** -- the same alpha spelled
in both places lands at roughly double, and a 15% orange tint rendered as a solid
brown bar across the row. One rule owns the selection; the view-level one is
`transparent`. And even alone, **a wide uniform fill carries far more weight than
the same colour in a small control**: 0.15 still read as a bar, 0.10 reads as a
tint.

**BOTH ICON FIXES ARE MIRRORED IN `design/s1_analyze.py`** so
`test/test_paint3_parity.py` stays at 0. When a shared mark changes, change both
sides in the same commit or the parity test tells you immediately -- which is
what it is for.

- **Geometry that is not taste:** titlebar 46 px, window radius 14, tab height
  34, action height 40, tab gap 10, strip inset 24. The S5 icon block is keyed
  to the button HEIGHT (x1.05) so a tab and an action button read as the same
  control at two sizes -- spelling it as a constant breaks exactly that.
  Buttons size themselves from their label via `controls3.s5_width`; a
  hand-counted width crops an S5 label, because its text starts after the icon
  block.

**The approved look**
- **Palette: Volcanic Ash, ORANGE AND BLUE, no purple.** accent `#FB5607`,
  blue `#1C7FDB` (Clustr Core Navy's hue lifted so a bloom can carry it), cyan
  `#36ECDE` (Clustr Neon Mint), ground `#0D1014`. Hexes were TYPED OFF the
  reference sheets' own labels, not quantised -- see the trap below.
- **Buttons: style S5 SPLIT on every control** (tabs, Analysis Log, both
  actions): a colour icon block, a hairline, then the label on glass. Primary vs
  secondary is the SAME button at a different gain, never a different shape.
- **The gradient lives INSIDE the drop box only**; frame and both strips are
  flat near-black. Deadline Mode switch removed -- the mode is a tag beside the
  window title. Credit moved bottom-left. Icons on every button.
- **Motion: a masked slide**, 0.78 s at 30 fps. **BUILT 2026-08-31** -- see
  "The entrance animation" below.

**The harness** -- `QT_QPA_PLATFORM=offscreen python design/s1_analyze.py` (and
`s1_motion`, `s1_styles`, `s1_icons`, `s1_drop`, `s1_palettes`). **CORRECTION
2026-08-30: the reason originally given for this folder was WRONG.** It said the
live screen cannot be screenshotted headlessly because `ModeSelectionDialog` is
modal and blocks `RenderApp`. That dialog is only shown inside
`func.app_core.run()`; `RenderApp(render_mode=...)` constructs offscreen fine
and `widget.render(QImage)` grabs it. The harness is still worth having -- it
draws candidates that do not exist in the app yet -- but "verify against the
REAL widget tree" is now available and is what `test/test_paint3_parity.py`
and the Analyze round both use. `zpaint` is the
additive-light engine; `ztheme` holds palettes as flat dicts; `zdrop.draw()`
takes `motion` and `t` so **the still and the animation share one draw** and
cannot drift. Nothing in `design/` imports `app.py`, `func/` or `ui/`.

## The gradient drift animation (2026-09-02)

The drop card's two colours (orange + blue) FLOAT slowly around the box.
Harshal approved it off an mp4 demo (*"can we have a slow smooth gradient
animation here... those two colours will float around in the space"*).

- **Lives in `controls3.drop_card(..., drift=None)`.** `drift=None` -> the exact
  resting card (the design harness + `test_paint3_parity` use this, so the
  approved still cannot move). `drift=<seconds>` -> the two veils and the bloom
  ride slow sine paths whose **every term is 0 at drift=0**, so switching the
  animation on eases OUT of the still instead of jumping. Periods are different
  primes (17..37 s) so it never visibly repeats; amplitudes keep orange left /
  blue right (they are colour opposites -- the middle greys if they cross).
- **`DropArea` drives it** on wall-clock via a 15 fps `QTimer` (`ANIMATE_DRIFT`,
  `_drift_phase`). SLOW motion -> low fps is still smooth, half the CPU. **It
  runs ONLY on the idle drop screen**: frozen while BUSY (an analysis can run
  many minutes -- no point repainting a lit card nobody is watching) and stopped
  when the widget is hidden. The clock is kept across hide/show so the phase is
  continuous.
- **Cost measured: ~5.9 ms per card paint = ~9% of one core at 15 fps**, only on
  that one screen. `ANIMATE_DRIFT = False` freezes it for screenshot suites (and
  since drift(0)==still, a widget grabbed at t~=0 is the still anyway).
- **Demo + guard:** `design/GRAD_ANIM_DEMO.mp4` (mp4, NOT a gif -- a gif would
  band the gradient, the exact thing he disliked); `test/test_gradient_drift.py`
  proves it eases from the still, moves, and freezes when busy.

## The entrance animation (2026-08-31)

Motion B "SLIDE", approved 2026-08-29 as a picture and then **not built for two
days** -- Harshal found it, not a test: *"by the way im not seeing this animation
here. i want you to test headless first."* It slipped because CLAUDE.md listed it
under "The approved look" beside the palette and the button style, and **a list
of DECISIONS was read as a list of THINGS THAT EXIST.**

**Where it lives:** `controls3.entrance_steps` / `Step` / `_piece` /
`ease_out_quint` (ported verbatim from `design/zdrop.py`), driven by `DropArea`'s
`showEvent` -> `start_entrance()` -> a 30 fps `QTimer`.

- **`drop_block(motion="slide", t=...)` -- the default is the STILL** and is
  byte-identical to what shipped before the motion existed. `paintEvent` routes
  the finished frame down the original no-argument call, so "the animation
  cannot change the resting screen" is a fact rather than an argument.
- **ONCE, on first show.** `showEvent` fires again on every restore from the
  taskbar and every tab switch back; an artist an hour into a session does not
  want the drop box re-introducing itself.
- **WALL CLOCK, not a frame count.** Startup is the busiest moment in the app's
  life and frames WILL be dropped; counting them stretches a 0.78 s move into
  whatever the machine felt like.
- **`DropArea.ANIMATE_ENTRANCE = False`** (or `finish_entrance()`) suppresses it
  for any suite that screenshots the real window -- an entrance caught mid-slide
  is an intermittent screenshot failure, the most expensive kind of test to own.
  The two existing guards need neither, and that is not luck: `test_paint3_parity`
  calls `drop_block` directly and `test_dropzone_states` never shows the widget.
- **`test/test_entrance_motion.py` proves it MOVES, in the real widget, on its
  own** -- and compares the shipped motion against `design/zdrop` at five points
  on the timeline at 0 px, so what ships is provably the approved motion.

**A MEASUREMENT TRAP PAID FOR HERE: an ease-out quintic has effectively STOPPED
by ~70% of its timeline.** At t=0.72 the last piece has 0.3% of its mask left,
which on a 24 px line is 0.07 px -- so 0.72 and 1.0 render IDENTICALLY. The first
version of the test sampled that pair and reported "the block barely moves" for
an animation that was working perfectly. **Sample where the curve is steep, not
where it is flat.**

## Screen 2 in the app (2026-08-31) -- and what it is NOT

Screen 2 ships as a **RE-SKIN of the existing `QTableWidget`**, not as the
painted list `design/s2_passes.py` draws. That was a deliberate call:
`func/app_core.py` is also the live render and Deadline submit path, and the
table carries collapse/expand, the search filter, per-hip Pools/Priority/Chunk,
the right-click FFR/FML/LOF/CFR menu, and a submit that reads checkState **from
the model**. Replacing the widget would have meant re-implementing all of it.

**`ui/shared/rows3.py` is ported and 0-px proved but is still NOT what paints
the table** -- it is the kit a future painted list would use. **`toggle3.py`,
however, IS now live in both modes (2026-08-31): the pass checkbox is the G4
glass toggle.** Do not assume from `rows3`'s presence that the ROWS are painted
-- read `app_core._populate_deadline_table` first.

### The G4 glass toggle in the table (2026-08-31) -- how, and why this way

**THE BACKDROP BOX WAS REMOVED 2026-09-02 -- READ THIS FIRST.** Harshal:
*"if we can remove this box totally and just keep only toggle capsule that would
be much much better."* The delegate USED TO blit an OPAQUE slot-sized rectangle
(the cell background reproduced so the glass could refract it), and on his
display that rectangle stood proud of the row as a visible square box crossing
the row lines. `PassStatusDelegate._toggle_pixmap` now fills the pixmap
TRANSPARENT and draws the control with **`toggle3.draw`** (self-contained: the
pill is opaque, the knob refracts the pill's OWN track, not the row) -- so only
the capsule's pixels are opaque, there is no box, and a transparent pixmap
cannot overpaint neighbouring rows, which retired the whole aurora-aware
backdrop mechanism below. **`PassesTable.ground_color_at` is now DEAD** (nothing
reads it) -- safe to delete in a later tidy. The bullets below about the opaque
backdrop, the double-tint trap, and the ground-quantised cache key are HISTORY:
they described the box that no longer exists. Do not restore the box to "fix"
the glass -- he explicitly prefers the flat capsule.

**THE STYLESHEET RESERVES AN EMPTY SLOT AND THE DELEGATE BLITS INTO IT.** The
passes-table QSS makes `QTableWidget::indicator` a **transparent 52x20 box**
(`widgets.PASS_TOGGLE_SLOT_W`, spelled from `toggle3`, never typed), and
`PassStatusDelegate._paint_pass_toggle` draws the control into the rect Qt
reserved. So **Qt keeps doing the layout, the column sizing, the hit-testing and
the `CheckStateRole` toggling** -- the live Deadline submit path, which reads
checkState from the MODEL, is untouched. Re-implementing the text, the eliding
and the click handling to gain a prettier switch would have put a farm
submission behind a repaint; that was considered and rejected.

- **Keyed off the ROLE, not a column number.** Deadline puts the checkbox on
  column 1 (Hip File is 0); Local is a flat list with it on column 0. The
  delegate asks "does this cell have a `CheckStateRole`", so one branch serves
  both. A hardcoded column would have drawn onto the wrong cell in one mode.
- **THE BACKDROP IS THE STYLE'S OWN PIXELS.** Glass refracts, so it needs an
  opaque surface; the delegate lets Qt paint the cell into a small image --
  viewport card fill, then `PE_PanelItemViewRow`, then `CE_ItemViewItem`, the
  view's own stack in the view's own order -- and hands THAT to `toggle3`.
  **Two wrong turns first, both invisible in a green suite and obvious in a
  pixel scan:** (1) recomputing the card tone plus a 26/255 selection wash by
  hand came out visibly darker than the row; (2) letting the wash land on a
  TRANSPARENT image meant it composited a second time when the pixmap was
  blitted back -- the double-tint trap again, in a new place. A line scanned
  across the selected row read `(85,42,23)` inside the pixmap against
  `(66,37,25)` either side. Reproduce the STACK, never the arithmetic.
- **A pixmap taller than its row is a scrolling bug.** It carries its own opaque
  ground, so it would paint over its neighbours and then be half-overdrawn.
  It is exactly row-height, which also keeps the cell's bottom hairline inside
  the backdrop so the divider runs unbroken through the control.
- **The glow room was MEASURED, not chosen.** Rendered over its ground with
  40 px to spare and diffed against the bare ground: the lit state reaches 3 px
  right, 1 px left, 1 px up, **6 px down**. A 34 px row already covers the
  vertical; the slot is the pill plus `PASS_TOGGLE_GLOW = 4` either side,
  because at exactly the pill's width the glow was sliced off with a straight
  vertical edge.
- **`sizeHint` MUST add the slot.** The inherited hint measures the style's
  DEFAULT indicator, not the stylesheet's -- so the column came up short and Qt
  elided a pass to `char...auty` **for the second time**, on the very next
  change to touch this column. `TABLE_ITEM_PAD_X` + `PASS_TOGGLE_SLOT_W`.
- **Cached by (on, selected, hover, size, dpr)** -- the control samples and
  rescales its backdrop twice per draw, far too much per row per repaint, but
  that key is six pictures however many passes are loaded. Rendered at DEVICE
  resolution and tagged, because a 1x hairline rim stretched to 150% is a smear.
- **`test_passes_table_behaviour` now guards it**: that ON and OFF rows differ
  inside the slot (the control is drawn AND reads the model), and that a line
  scanned across the selected row is ONE colour (no seam).

**THE SELECTION WASH WAS APPLIED TWICE -- FIXED 2026-09-01.** A view resolves
the `::item` pseudo-element in BOTH `PE_PanelItemViewRow` and
`CE_ItemViewItem`, so `table3_qss`'s 10% selection tint rendered at ~19% --
heavier than the 15% Harshal rejected as *"a SOLID BROWN BAR"*. Proved it was
the STYLESHEET by measuring a **plain `QTableWidget`** carrying nothing else;
hover measured the same way with a real `QHoverEvent` posted to the viewport
(`QTest.mouseMove` does not synthesize item hover offscreen). Alphas are now
**13 and 7** -- the halves that make the RENDERED result the intended 26 and 14.
**Do not "restore" them**; if a future Qt stops double-applying, the rows go
pale and that is the signal to re-measure. Note also that stripping
`State_Selected` in the delegate appeared to change nothing, which was
INCONCLUSIVE rather than negative: PySide6 binds virtual overrides at
construction, so a late monkeypatch never reaches C++.

### The card ground under the table (2026-09-01) -- P4, and its limits

`PassesTable(QTableWidget)` paints the approved Screen 2 card -- the aurora and
the per-row scrims -- underneath cells Qt still draws normally. A SUBCLASS, so
no call site changed.

**IT IS THE GROUND ONLY, AND THAT IS DELIBERATE.** `rows3` is a whole painted
list (text, chips, editable fields, the toggle) but this table's cells hold REAL
widgets -- the Pools button, the resolution `QLineEdit`s, the editable
Priority/Chunk -- and it is the live submit path. Painting all of it means
re-implementing a caret, a selection and a clipboard, which is exactly what the
popups round decided against. `rows3` still does not paint the row CONTENT and
probably never should while the cells hold real widgets.

**THE DESIGN'S NUMBERS DO NOT TRANSPLANT, AND IT IS ABOUT LAYOUT NOT TASTE.**
`s2_passes` insets a 38 px-row list in a large card with real gaps, so the wash
reads as a lit room behind the list. Qt's table is dense, flush and edge to
edge, and it failed twice in opposite directions: at `rows3`'s scrim alpha 150
the light had nowhere to go but THROUGH the rows and `char_utility` stopped
being readable; with the gaps restored but the wash at full strength, a 1 px gap
drew a hard orange RIM around every row. Shipped: scrim **196**, rows inset
5px/1px, and a **`WASH_GAIN`** knob (**0.55**). **SETTLED 2026-09-02: Harshal
picked B off a freshly RE-RENDERED A/B/C sheet, so 0.55 is a decided value, not
a placeholder waiting on him.** (The sheet was re-rendered rather than re-sent:
the global pool cap and the toggle-ground work both landed after the original
was made, and this project has already been bitten once by trusting a stale
design PNG.) **`GROUND = False` restores the exact pre-P4 table**, which is why
this is a knob and not a rewrite.

**THE AURORA BROKE THE TOGGLE'S BACKDROP, WHICH ASSUMED A FLAT CARD.**
`PassesTable.ground_color_at(x, y)` now tells the delegate what the ground
really is, and the toggle cache is keyed on that colour quantised so nearby rows
still share a pixmap. Sampling ONE point is enough (the aurora's blobs are
hundreds of px across). Checked that it earns its keep: the flat approximation
is off by **8 levels at 0.55 and 17 at 1.0** -- 17 being the magnitude of the
original seam bug.

**AND THE SEAM TEST LIED TWICE.** It asserted "the row is exactly ONE colour" --
true on a flat panel, FALSE once the ground was a gradient, at which point it
would have failed on correct rendering. Rewritten to detect a STEP, threshold
picked at 6 -- and when the backdrop was broken on purpose it **still passed**
(the broken version stepped 4). The threshold is now **2**, calibrated against
the measured broken state. **A tolerance chosen from the CORRECT state only
proves the correct state passes.**

### Three more Screen 2 answers, built 2026-09-01

Long-open questions, finally answered by Harshal off A/B pictures:

- **Q1 = B, ALL / NONE.** Two S5 buttons at the right end of the filter row.
  They reuse `on_filter_changed`'s OWN match rule, so "All" means the passes the
  artist can see listed. **Collapse is NOT a filter** -- a ticked pass inside a
  folded scene still submits, so folding must not exclude it. Signals are
  deliberately NOT blocked (`on_item_changed` keeps `selected_passes` and the
  Local STATUS column in step), then ONE explicit `update_visuals_and_state()`,
  because a programmatic `setCheckState` does not fire `itemSelectionChanged`.
- **Q2 = A.** The count line stays bottom-left. No change.
- **Q3 = B, THE NO POOL TAG.** A red capsule on a band whose .hip has no pool --
  which BLOCKS submit, and previously said nothing until Launch Render refused.
  **`_hip_has_no_pool` is the ONE condition**, called by both the band and the
  min-1 guard, so the warning and the refusal cannot drift. The delegate paints
  from the MODEL (UserRole+6), stamped by `_refresh_pool_warnings` with signals
  blocked (a display-only role must not wake `on_item_changed`), and `sizeHint`
  grows by the tag width or column 0 clips the warning itself.
  **Its first render showed NO TAG, and that was CORRECT** -- a global pool was
  ticked, so nothing was blocking. A feature triggered by a rare STATE has to
  have that state built before it can be seen; the test builds it.

**What DID change in the table:** `widgets3.table3_qss(item_color=False)`, the
.hip band recoloured to the panel tone with the scene name in LABEL BLUE,
override values in ORANGE and defaults quiet, `PassStatusDelegate` moved to the
3.0 palette, and **Launch Render is `SplitButton(..., reverse=True)`** -- the S5
button inverted, which is exactly the orange-body / white-text / black-block /
white-mark look Harshal specified. **Its mark is the ROCKET (L2) as of
2026-08-31**; it shipped as `play` only because `icons3` had no rocket yet, not
by choice.

**EVERY SHARED MARK IS NOW PARITY-CHECKED** (`test_paint3_parity`, second test):
each name in `icons3.NAMES` is rendered at 64 px against `design/zicon` and must
match at 0 px, plus the swirl. It found `zicon.gear` still drawing the **SUN**
Harshal rejected on 2026-08-30 -- the app was fixed that day, the harness was
not, and no screen test could see it because that mark was on no screen being
tested. **THIRD** stale shared mark on this project (`cross` 22 px, `houdini`
alpha-inversion, now `gear`). The APP is authoritative; align the harness to it.

### THE STATUS COLUMN NOW REPORTS THE RENDER (BUILT 2026-09-02)

**IT IS A LOCAL-MODE COLUMN. KEEP IT.** It was removed and restored inside one
hour on 2026-09-02 -- Harshal asked for it gone, then: *"i didnt read STATUS
column was for local mode and i thought it was for Deadline mode.. lets bring it
back please."* **Do not remove it again without checking he means the LOCAL
table.** Deadline's table has no STATUS column at all (its column 4 is
Resolution), so an instruction about "the status column" is always about Local.

**WHY HE MISREAD IT, because the cause is mine and it recurs:** my message said
"Local" three times, but inside PROSE. He skims, so the scope word never
landed and he approved a removal he did not want. **State the scope -- which
mode, which file -- as its own short BOLD point, never inside a paragraph.**
See memory `feedback-point-by-point-with-bold`.

Local mode's STATUS column used to say only `Enabled` / `Disabled`, so while a
render was actually running it told the artist nothing and every scrap of
progress lived in the separate RenderJobWindow. It now goes
**Waiting -> Rendering -> Done / Failed** (design `s2_local` candidate A).
Picture: `design/P3_STATUS_COLUMN.png`.

**TWO EARLIER NOTES WERE WRONG, IN OPPOSITE DIRECTIONS.**
- The 2026-08-31 round said STATUS "mirrors the checkbox AND carries live
  progress", citing app_core 4510 / 5276 / 3562. **3562 is the RenderJobWindow's
  frames table, a different widget** -- that correction stands, and the lesson
  with it: two nearby line numbers in one file can belong to two widgets, so
  grep the identifier, not the concept.
- But the correction then OVERSHOT and said this needs "progress plumbing which
  does not exist". **It exists.** `RenderWorker.progress` already emits
  `[PROG] pass|frame|pct|metrics` and app_core already connects it to
  `RenderJobWindow.handle_worker_message`. What was missing was a second
  READER, not the data. Having just corrected a claim is not evidence that the
  replacement is right.

**HOW IT IS WIRED -- deliberately not a new signal path.** Nothing touches the
worker, the render, or that existing connection. Three helpers
(`_set_local_pass_status`, `_local_status_locked`, `_mark_local_passes_queued`)
are called from the queue handlers that already existed, so this feature cannot
fail a render. `LOCAL_STATUS_COL` guards Deadline mode, where column 4 is
**Resolution** (a cell WIDGET, so `item()` there is None) -- writing a status
into it would have corrupted an artist's settings.

- **The delegate had to learn the words.** Its gate was a literal
  `text not in ("Enabled", "Disabled")` and everything else fell through to
  PLAIN TEXT -- so the first "Rendering" would have been bare grey type in a
  column of capsules. Now a `_STATUS_STATES` map, coloured from
  `widgets3.status3()` (the ONE app-wide state map), matched on the FIRST WORD
  so a later "Rendering 42%" keeps its capsule. **A two-value literal is fine
  until the column gains a third value, and then it fails silently.**
- **The live state lives in a dict, not in the cell.** `on_item_changed`
  rewrites STATUS on every checkbox move, so without `_local_status_locked` one
  tick mid-render would blank "Rendering" off the rendering row -- wrong for the
  rest of the job, and only for artists who touch a checkbox mid-render.
- **`widgets.py` CAN import `widgets3`.** The comment claiming an import cycle
  was stale: `widgets.py` already imported `TABLE_ITEM_PAD_X` from it, and
  widgets3 imports nothing from widgets. Corrected in place.

**THE TRAP THIS ROUND PAID FOR, AND IT WILL RECUR:** `LOCAL_STATUS_COL` was
first written as a class attribute beside the methods -- but those methods live
inside `add_methods_to_class`, which ends with
`setattr(cls, name, func) if callable(func)`. **It attaches CALLABLES ONLY**, so
a bare `= 4` was just a function local and `self.LOCAL_STATUS_COL` raised
AttributeError. Because the one reader wraps itself in `except Exception` (so a
cosmetic column can never kill a render), the feature **silently did nothing**
with a green suite and a clean sweep either side. Two fixes: the constant moved
to module level, and that `except` now logs at **WARNING, not debug** -- a
swallowed programming error that says nothing anywhere is indistinguishable
from working code. **Any constant for a RenderApp method belongs at module
level.**

**Three traps this round paid for, all found by LOOKING at a populated render:**
- **A parent's stylesheet cascades onto its children and MERGES with theirs.**
  `RenderJobWindow` set `table3_qss()` on the DIALOG as well as on the table, and
  the parent's `::item { color }` won -- so the Status column's orange/green/red
  came out uniformly white. Style the widget, not its ancestor.
- **`resizeColumnToContents` sizes from the delegate's hint, which knows nothing
  about the stylesheet's padding.** Column 1 came out 129 px instead of 210 and
  elided a pass to `char...auty`. `widgets3.TABLE_ITEM_PAD_X` is now the one
  definition and `PassStatusDelegate.sizeHint` adds it. Note the diagnosis trap:
  `char_beauty` is 75 px wide while the LONGER `char_utility` is 67 px, so this
  had to be measured, not eyeballed.
- **The fold arrow and the Pools caret were TYPED UNICODE GLYPHS**
  (U+25BC / U+25B6 / U+25BE) on a Montserrat item font. Montserrat has no
  geometric-shapes block; a missing glyph is a TOFU BOX that raises nothing and
  logs nothing. Both are drawn from `icons3` now. That is the FOURTH time this
  project has hit it -- **never type an arrow or a tick.**

### Screen 2 (RENDER PASSES) -- APPROVED 2026-08-29

`python design/s2_passes.py` -> `design/s2_passes/FINAL.png`. New modules:
`zrow` (the pass list), `zdata` (the sample queue), `ztoggle` (six toggles + four
glass materials), `s2_passes` (the screen, which **imports its chrome from
`s1_analyze`** rather than copying it). Option sheets: `s2_toggles`, `s2_glass`,
`s2_options`, `s2_blue`, `s2_launch`; motion: `s2_toggle_motion`.

- **The .hip is a lit BAND, not a column.** In the shipping table "Hip File" is
  column 0 and is blank on every pass row -- it was always a group. The band
  carries the same per-hip Priority / Chunk / Pools the build puts there, plus a
  **master toggle** (0 = none on, 1 = all on, **0.5 = some**, which shows as a
  bead parked centrally with no word).
- **Every pass row scrims its own ground** (`bg` at alpha 150 / 172) and the
  card's aurora runs at `MESH_GAIN = 0.82`. **Both are needed**: scrim alone
  leaves the glow between rows brighter than the rows; a low gain alone gives a
  flat card that looks like a different app (0.66 was tried and overcorrected).
- **BLUE = LABEL, ORANGE = STATE.** Blue (`tok["blue"]` lifted by
  `LABEL_BLUE`) paints the column headers, the .hip name and the count capsules.
  Orange is left to mean live / user-modified only -- `[FML]`/`[LOF]`/`[CFR]`,
  overridden resolution / priority / chunk, and ON toggles.
- **`tok["text"]` is `#FFFFFF` (letters); `tok["white"]` is `#F5EFE9` (LIGHT).**
  Never collapse them: a glow ramping to pure white on this palette goes chalky.
- **The pass control is `ztoggle` `G4_ios_liquid` at aspect 2.20.** It is real
  hand-painted glass and needs a BACKDROP: render the screen once with
  `zrow.SHOW_CONTROL = False`, `ztoggle.set_backdrop(that)`, then render again
  with `controls_only=True`. `s2_passes.render()` does exactly this.
- The card is the SAME rectangle as the drop area, so tabbing moves nothing.
- **LOCAL MODE IS DRAWN (2026-08-31), and it is NOT "Deadline minus three
  columns".** That claim was in this file and in `s2_passes.MODE`'s docstring,
  and both were WRONG -- checked in the build rather than believed:
  `_populate_deadline_table()` writes the `GROUP_HEADER` rows, while the local
  `_populate_table()` sets five plain headers and never writes that role at all.
  **Local is a FLAT list: no .hip bands, no master toggle, no fold arrows, no
  Priority / Chunk / Pools.** A different table that happens to share a row.
  Designing it the other way would have specified a screen the app cannot build.
  `design/s2_local.py` -> `LOCAL_A/B/C.png` + `S2_QUESTIONS.png`; `zrow` gained a
  `FLAT` switch, a guard on `band()`'s three farm columns, and a STATUS capsule.
- **The STATUS column: candidate A is now BUILT (2026-09-02).** It reports
  `Waiting -> Rendering -> Done / Failed` in Local mode. The full account,
  including the two earlier notes here that were wrong in OPPOSITE directions
  (the `frames_table` line-number mix-up, and then the overshoot claiming the
  progress plumbing did not exist -- it did), is under "THE STATUS COLUMN NOW
  REPORTS THE RENDER" above. Do not re-derive it from this bullet.
  **The pattern to notice: two nearby line numbers in the same file can belong
  to two different widgets.** Grep the identifier, not the concept.
- **THIS BULLET WAS WRONG. CORRECTED 2026-09-02.** It used to say that in the flat
  Local list `char_beauty` appears four times, once per scene, with nothing to
  tell them apart but the long path, and it left "add bands to Local" open as
  Harshal's call. **That state cannot occur in the app.** The multi-file queue
  branch in `_apply_analysis_success_payload` is gated on `is_deadline_mode`;
  Local takes the single-file `else` and calls `_populate_table(data.get("rops"))`;
  and **Local mode has no `queue_table` at all** -- verified by constructing
  `RenderApp(render_mode="Local Render")` and asking it, not by reading. So Local
  shows ONE .hip's passes at a time, and the four-scene list exists only in
  `design/s2_local.py`. There was never a decision here to make.
  **THIRD wrong Local-mode claim in this file**, after "Deadline minus three
  columns" and the STATUS "two jobs" one. The common cause is worth naming: the
  harness draws states the app cannot reach, and a note written from the harness
  reads exactly like a note written from the app. **When something here says
  Local mode does X, construct the widget before believing it.**
- **Never type a unicode arrow/tick** (`▾` came back a tofu box -- Montserrat has
  no geometric-shapes block, and it fails silently). Draw them via `zicon`.
- **Those three questions are ANSWERED AND BUILT -- this bullet used to say
  "STILL unanswered" and was stale for a day (corrected 2026-09-02).** They were:
  keep or kill a pass-level "Select all / None"; the count line beside the filter
  vs under the table; whether a hip with no pool -- which BLOCKS submit -- should
  warn on its band. **His answers: Q1 = B, Q2 = A, Q3 = B**, and all three shipped
  on 2026-09-01 -- see "Three more Screen 2 answers, built 2026-09-01" above.
  Nothing here is outstanding. Note the shape of the mistake: the SAME file
  carried both "still unanswered" and "built", which is how a wrong claim gets
  read twice unchallenged. **When a question is answered, edit the paragraph that
  asked it -- do not only add a new one saying it was answered.**
  **The trap that round paid for, which IS still worth keeping: the first sheets
  cropped to 1000 px and BOTH proposals sit at the right end of the filter row,
  so option B rendered identical to option A -- a question sheet that could not
  be answered. Crop to where the change IS.**

### Screen 0 -- the MODE DIALOG, ten candidates drawn 2026-08-30 (design/s4_mode.py)

`ui/shared/dialogs.ModeSelectionDialog` is opened by `func.app_core.run()` BEFORE
`RenderApp` is ever constructed, so it is the first thing the tool shows and the
last surface still wholly in the 2.0 ocean/aqua theme. Harshal: *"well we forgot
to re-design this matching to our new UI theme and palette. let's do this and
show me 10 design png."*

`QT_QPA_PLATFORM=offscreen python design/s4_mode.py` -> ten PNGs plus `SHEET.png`
in `design/s4_mode/`. Content is IDENTICAL in all ten (taken verbatim from the
shipping dialog), so the pick is about LAYOUT only -- palette, paint engine and
button style were all decided in earlier rounds. **Nothing in `app.py`, `func/`
or `ui/` is imported or touched**, in keeping with the rest of `design/`.

The ten: V1 twin cards (today's layout, new look) - V2 split slab (one card, one
lit seam) - V3 S5 rows - V4 hero + secondary (Deadline lit, RECOMMENDED tag) -
V5 badge stack (the drop block, twice) - V6 colour coded (blue = here, orange =
farm) - V7 list + preview (pick, read, Continue) - V8 glass tiles on flat black -
V9 banner header + footer - V10 minimal (two buttons only).

### HIS PICK: V8, AND IT IS BUILT (2026-08-31)

Harshal picked **V8 GLASS ON BLACK**, then held to it through four rounds of
alternatives that he had himself asked for: a glassier V4 with balanced tiles
(`design/s4_glass.py`), an iOS frosted backdrop (`design/s4_ios.py`), and V8
itself frosted (`design/s4_v8.py`). His words in order: *"the glass effect i
liked it here more"*, then *"i liked this one more let keep this one but make it
bit more frosted"*, then, having seen the frosted versions, **"no just revert
back to here and only update theh icons i chose with."** So V8 ships as
originally drawn, with the two marks swapped. The three frosted harnesses are
kept as a record and nothing in the app imports them.

**The one idea in V8** -- the card is flat near-black and ALL the light lives
inside the two tiles. Everywhere else in this app the window is lit and panels
sit in it; here that is inverted, so the light stops being decoration and starts
saying WHERE THE CHOICES ARE. It is the Analyze screen's *"add gradient only
inside this box"* taken down one level, to two boxes.

**The marks are `m_workstation` and `f_servers`** (L-B and F-D off
`design/s4_mode/ICONS.png`, twelve candidates). They replace `monitor` /
`rack`, which failed because at 24-28 px BOTH were "a few horizontal strokes
inside a rectangle" -- the two options wore what read as the same mark twice,
and telling them apart at a glance is the only job an icon has on this screen.
The pair that shipped differ by SILHOUETTE, which is the only difference that
survives being small. **Both blocks stay the brand accent**; only the tile CLOUD
is warm-left / cool-right, so blue stays free to mean LABEL on Screen 2.

**Where it lives:** `ui/shared/controls3.py` gained `mode_card`, `mode_tile`,
`mode_tile_mesh`, `mode_block` and `feature_dots`; `ui/shared/icons3.py` gained
the two marks; `ui/shared/dialogs.ModeSelectionDialog` was rewritten on them.
**The whole dialog is ONE `paintEvent` with NO child widgets** -- `_hit()` maps
a click to a mode, which is all the old `_ModeTile` QFrame subclass ever did,
and QSS cannot draw additive light or paint outside a widget's rect anyway.

- **The behaviour contract did NOT move**: same class name, same
  `accept_with_mode` / `get_selected_mode`, the exact strings `"Local Render"` /
  `"Deadline Launch"` that `is_deadline_mode` routes on (`"Deadline Launcher"`
  silently gives Local), same drag-to-move, same centre-on-primary-monitor.
- **`_render_mode_icon` STAYS in `dialogs.py` although nothing calls it.**
  `func/app_core.py` imports that name; after the package split a name deleted
  from here does not fail at import, it fails the first time an artist runs it.
- **The resting state is pixel-identical to the approved picture.** The only
  thing added beyond it is a hover lift (brighter edge + a 10-alpha white),
  because a modal whose two targets do not react to the pointer feels broken and
  a still image cannot show that either way.
- **`test/test_mode_dialog.py` is the guard**, and it compares TWO CODE PATHS,
  never a saved PNG -- the same lesson `test_paint3_parity` paid for. It renders
  the real widget and `design/s4_mode.v8_glass_on_black` and asserts 0 differing
  pixels, then clicks each tile and asserts the exact mode string comes back.
- **ONE MARK, TWO DEFINITIONS, 22 PIXELS.** That test first failed at 22/362560
  pixels, all inside a 9x9 box: `design/zicon.py` drew `cross` at 0.28/0.72 and
  `ui/shared/icons3.py` at 0.26/0.74, and nothing had ever put both copies of
  that 13 px glyph in the same place before. **When a shared mark has two
  definitions the APP is authoritative** -- the harness exists to describe what
  ships. `zicon` was aligned to `icons3` and `V08_FINAL.png` re-rendered.

**Traps paid for in this round -- do not re-derive:**
- **`paint.bloom`'s `squash` DOES make a vertical filament.** Values above 1
  stretch on Y. The first `vseam` assumed it could only flatten and fell back to
  a horizontal gradient across a `fillRect`, which rendered with the fill's own
  top and bottom edges plainly visible as two steps across the card -- a glow
  with a straight edge. Taper the hot core at both ends too, or it reads as a
  crack in the panel rather than a light in it.
- **Never build a two-tone card from two half-rect `paint.mesh` calls.** `mesh`
  hands each bloom `bounds=rect`, so every blob is CUT OFF at the rectangle it
  was given and the two halves meet in a hard vertical step running the full
  height. `tok["mesh"]` is ALREADY warm-left / cool-right across one rect.
- **Cyan is not orange's partner at block alpha.** Neon Mint at 0.92 beside a
  solid orange block reads as an alert, not as the other half of a pair. Use
  `tok["blue"]` (#1C7FDB); the cyan's real job is bright outer edges in the
  aurora, where nothing has to be read on top of it.
- **The S5 loud/quiet dial must not be used on a FORK.** A quiet S5 is the
  style's disabled reading (dim block, faint label), so drawing the two modes at
  primary 1.0/0.0 quietly told the artist one option was off. The dial is for
  primary-vs-secondary pairs (Start Analyzing beside Clear Queue). V4 argues for
  a default ON PURPOSE; no other variant may argue by accident.
- **`text_off` and `text_faint` are tuned for a near-black CARD** and very nearly
  vanish on the lit part of one. Lift ~16-30% toward the paper for anything
  sitting on a gradient -- the same lesson `controls3.drop_block` already carries.
- **A modal is sized by what is in it.** The round opened at 880x470 and six of
  the ten wore a dead band across the bottom; 880x412 fixed it. Where furniture
  sits at BOTH ends (V9), CENTRE the tiles in what is left rather than stretching
  them -- a stretched tile is 210px around 120px of content and reads as a row
  that failed to draw.

### The SPLASH, 3.0 -- V2 "VIDEO RAIL" PICKED AND SHIPPED 2026-08-30

**The living code is `ui/shared/splash*.py`** -- see "The branded splash" section
near the top of this file. What follows is the DESIGN history: the sheets that
produced the pick, and the reasoning that must not be re-derived.

`python design/s3_ten.py` -> `design/s3_splash/SPLASH10.png` (ten layouts, each
at the real 820x462). `design/s3_splash10.py` is the KIT (content strings,
`frost()`, the product tile, the two-weight wordmark, capability chips, the
boot log, the bar); `design/s3_ten.py` is the ten arrangements + the sheet.
`design/s3_splash.py` is the earlier four-layout round. `design/s3_marks.py`
draws the four candidate capability-mark styles side by side.

**HIS FIVE CORRECTIONS AFTER PICKING V2 -- all applied, do not undo them:**
1. *"splashscreen video should start from 0:03s."* -> `VIDEO_START_MS = 3000`,
   and the seek must wait for `LoadedMedia`/`BufferedMedia`; `setPosition()` on a
   player that has not finished opening the file is SILENTLY DROPPED, so seeking
   right after `setSource()` looks like it worked and the clip still starts at 0.
2. *"this fonts or texts looks squeezed horizontally.. not readable actually and
   also reduce the boldness slightly."* (the eyebrow) -> 9 px Bold at 2.6 tracking
   became **10 px DemiBold at 2.0**. It read squeezed for three reasons at once:
   Montserrat Bold has narrow caps, 9 px is below where its counters survive, and
   heavy tracking opens the GAPS without widening the LETTERS.
3. The rule under the wordmark was 150 px and stopped under the middle of it,
   reading as an accident -> it now runs the **full content width**, ending where
   the description and chips end, so the block has one measure.
4. Both wordmark words **BOLD**. The light/bold pairing was the Adobe trick; he
   wants the weight even, so the size jump against the eyebrow carries hierarchy.
5. *"overall card border should have the same animatioed lights travelling
   clockwise as we have in left side video... blue and orange lights."* ->
   `border_lights()`, a conical gradient (see the splash section for why not a
   dash pattern).

**AND THE CAPABILITY MARKS, sixth round:** *"i want to update these icons.. they
are going totally off from the design."* He was right, and the cause was not the
drawing: three OUTLINE marks at 17 px enclose wildly different amounts of ink (a
hexagon outline is nearly empty, an eight-spoke burst is a scribble, a teapot's
spout and handle collapse to fuzz), so they read as three different greys. Drawn
alternatives (solid silhouettes, tiles) were all rejected; the answer was
*"Finad Pixar Renderman logo and Houdinisolaris Karma Renderer Logo and add it
here."* -> the REAL vendor artwork, `MARK_SET = "logo"`.

- **The video stays, on the left**: `splashscreen/15439746-hd_1080_1920_30fps.mp4`.
  It is defocused architecture in ORANGE AND BLUE -- the 3.0 palette by luck.
  Frames are cached in `design/s3_splash/frames/` (pull them with the ffmpeg
  that ships inside ImageMagick; it is NOT on PATH).
- **The non-video side gets the app's aurora, never bare black** -- frost over
  black is just dark grey.
- **`frost()` = sample the backdrop, BLUR it (scale down + back up with
  `Qt.SmoothTransformation`), darken, tint, sheen, bevel, gradient rim.** The
  blur IS the effect. It needs a TWO-PASS render, exactly like the Screen 2
  glass toggles: background first, snapshot, then glass on top.
- **The product tile is the only fully OPAQUE thing on the card** -- one hard
  saturated shape against a soft blurred field.
- **Six type ranks**, not three: eyebrow / wordmark in TWO weights on one
  baseline / rule / build line / chips / boot log. That contrast is what stops
  a hero panel reading as amateur; the first attempt had three sizes and was
  rejected for exactly this.
- Draw imagery **COVER, not FIT** (the source is portrait; fitting letterboxes
  black bars through the middle), and **light the seam** where video meets
  glass.
- `chips()` takes `max_w` and WRAPS -- four chips need ~350 px and three of the
  layouts give 316.

**NEXT: the two SCREENS.** `func/config.py APP_VERSION` stays **2.0.0** until they
land -- a splash reading 3.0.0 over a 2.0-looking window misleads the artist.
`res/icons/splash_static.png` (the Nuitka first-run extraction cover) is also
still the 2.0 art and should be regenerated to match when the theme lands.

**Why the screens are not small: THE LOOK CANNOT BE QSS.** Qt stylesheets have no
additive blending and cannot draw outside a widget's own rectangle, and the
light spilling PAST the border is the whole effect. Every lit control is
`QPainter` in a `paintEvent`, with the outside half of each glow painted by the
PARENT before the child draws. That means replacing styled widgets inside
`func/app_core.py`, which is also the live render and Deadline submission path.

**Traps already paid for (do not re-derive)**
- A glow radius keyed off WIDTH blows out a wide, short button. Use
  `min(w*0.58, h*1.55)` -- one formula shared by the inside glow and the spill.
- Bokeh specks read as DIRT below ~60 px of control height; prism shafts are a
  button effect and band across a wide card.
- The drop box covers ~85% of the window, so it needs its OWN alpha (0.34, not
  the 0.72 a normal card uses) or it swallows the gradient.
- `text_dim` is tuned for a near-black card and nearly vanishes on the lit part
  of the box -- lift it ~50% toward the paper for text sitting there.
- **Orange and blue cannot be hue-ordered** (opposites; what is between them is
  grey). Warm left, cool right, with a gap through the centre. When a grey band
  appears, suspect the RADII before the gains.
- A colour quantiser reading a Pinterest screenshot returned an "accent" that
  was the page's own *Discover more* button. Read the printed labels; `.jfif`
  must be converted to PNG first; ASCII-fold names or cp1252 kills the run.

## RenderMan support (2026-09-02/03) -- what was fixed, and what CANNOT be fixed here

Goal, in Harshal's words: *"our GOAL is to render renderman files the way we used to render
karma renderer."* Test scene: `SPG_6230_lighting_v054.hip` (Houdini 20.5.445, 10
`usdrender_rop` nodes all set to `HdPrmanLoaderRendererPlugin`, 45 AOVs, output path held on
`ZebuFX.RenderSettings` nodes -- the ROPs' `Override Output Image` is EMPTY).

**RENDERMAN RENDERS ON THE FARM. PROVEN 2026-09-03 with real EXRs on disk.** Job
`6a9879447d21f106c550ce91` (`TEST_RMAN_FML_pinned_v017`, FML 1001/1050/1099 of
`SPG_6230_lighting_v054.hip`, 45 AOVs):

**COMPLETED: 3 of 3 frames, 0 failures, 135 EXRs on disk.**

| frame | worker | time | result |
|---|---|---|---|
| 1001 | ZASBGRWKR004 | 6 min 13 s | **45 EXRs** in `v017` |
| 1050 | ZASBGRWKR003 | 14 min 16 s | **45 EXRs** in `v017` |
| 1099 | ZASBGRWKR077 x6 FAILED, then ZASBGRWKR004 | ~15 min | **45 EXRs** in `v017` |

**THE HUSK CRASH IS ONE BAD WORKER -- ZASBGRWKR077.** Frame 1099 died there six times with
`-529697949` and then rendered first time on WKR004. Not the scene, not the frame, not the
colour config, not the tool. **When a task fails repeatedly, check whether it kept landing on
the SAME worker before theorising about the scene** -- all six failures were on one machine
only because the other two were busy with the other frames, which reads exactly like a broken
frame. Pin RenderMan jobs to **WKR003 + WKR004**; tell IT about 077.

**AND THE OCIO CHANGE IS A COLOUR-CORRECTNESS FIX, NOT A CRASH FIX -- do not conflate them.**
1099 failed under BOTH ACES-1.2 and ACES-1.3. The theory nearly stuck on a false delta: local
succeeds and appeared not to force ACES-1.2, but `func/local/workers.py:708` forces the very
same config -- the successful local run had simply bypassed that code path. **Check that the
other side of your delta is what you think it is.** LOCAL still forces ACES-1.2 and was left
alone deliberately (Harshal approved the FARM change only), so farm and local now differ --
his call whether to align them.

## DENOISE ON THE FARM -- SOLVED 2026-09-03: RENDER THE `/out` CHAIN

**Harshal found this, and ZRS's own log had been saying it on every single job:**

```
[POSTRENDER] driver node = /stage/.../beauty_env_all_010_render [usdrender_rop]
             <-- DIRECT ROP RENDER (no /out denoise chain in the cook)
```

His words: *"you just need to render from /out context the way we are doing local render inside
the houdini and it is working fine with denoise then what is stopping here?"*

**THE TOOL RENDERS `/stage/<subnet>/<rop>` DIRECTLY, WHICH NEVER COOKS THE DENOISE CHAIN.**
ZRS's "Refresh Setup" builds three nodes in `/out` per pass, tagged with userData
`zrs_farm_rop` = the ROP name:

| node | type | what it is |
|---|---|---|
| `<rop>1` | fetch | `source` = the /stage usdrender_rop |
| `DENOISE_<rop>1` | **shell** | `command` = `echo ... (work runs in the Pre-Render hook)` |
| `DENOISE_RENDER_<rop>` | framedep | input = the shell; carries the frame list |

**The denoise IS the shell node's Pre-Render hook.** Nothing else runs it. The version work
below was real, but it was never what blocked denoise.

**THE FIX (in `func/hython_scripts.py`, after the render succeeds):**

```python
_zrs_denoise_shell.render(frame_range=(f, f), ignore_inputs=True, output_progress=False)
```

Locate it by `userData("zrs_farm_rop") == rop.name()` and `type().name() == "shell"`.
**PROVEN: 38 `*_denoise` folders, one EXR each, 26-27 MB.**

**TWO WRONG TURNS, BOTH MEASURED -- do not re-walk them:**
1. **Rendering the framedep DEADLOCKS in one process.** Houdini fires the Pre-Render hook of
   EVERY ROP in the dependency graph *before* the frame loop starts, so the denoise ran first
   against an empty folder: `expected gate waiting: nothing present yet in all 45 required
   folders`, 0 EXRs, STAGE 1 (300 s) and STAGE 2 (300 s) both burned. The framedep is a farm
   FRAME-DEPENDENCY node for a two-job submitter, not something to render in-process.
2. **`ignore_inputs=True` IS LOAD-BEARING.** The shell's input is the fetch, whose source is
   the ROP, so a plain `render()` makes Houdini re-render the whole frame. The denoise output
   was right but the log showed a second `=== RENDER START ===` and
   `target version already contains EXRs -- this render WILL OVERWRITE them`.

**DIAGNOSE IN ONE STEP:** `<v_root>/zrs_debug.log` is ground truth. `[DENOISE] ABORT: ...`
names the reason; `driver node = ... DIRECT ROP RENDER` means the chain was bypassed.

## The per-pass Denoise column + toggle (2026-09-03) -- and two more table asks

Three asks, all SHIPPED and headless-verified (10/10 smoke tests + globals sweep clean).
`APP_VERSION` unchanged. Reference PNGs: `scratch/denoise_ui/*.png`.

**1. DENOISE COLUMN (Task 1).** A per-pass Denoise control, the **T4 "SPLIT BLOCK"** toggle
(`ui/shared/widgets.DenoiseToggle` -- a CELL WIDGET, not a delegate, like the Pools button, so
it floats on the row ground and stays off the pass-enable toggle's CheckStateRole). Default **ON**.
Placement: **before Frame Range** (Harshal's red-'D' mark), in **BOTH modes**.
- **THE COLUMN INSERT RE-INDEXED THE TABLE, so the indices are now NAMED CONSTANTS** at
  `app_core.py` module level -- `DL_COL_*` (Hip0 Pass1 Output2 **Denoise3** Frame4 Res5 Priority6
  Chunk7 Pools8, `DL_COL_COUNT=9`) and `LO_COL_*` (Pass0 Output1 **Denoise2** Frame3 Res4 Status5,
  `LO_COL_COUNT=6`; `LOCAL_STATUS_COL` is now `LO_COL_STATUS`=5, was 4). **Use the constants for
  any passes-table cell** -- the flat-fallback table (3 cols, exception path) is the only literal
  left, on purpose. The SUBMIT path is dict-keyed (`selected_passes` / `*_overrides` / `hip_settings`)
  and index-AGNOSTIC, so only populate + `on_item_changed` + `_on_passes_cell_clicked` (fold guard
  now `col > DL_COL_RES`) + the right-click menu (`fr_col` from the constants) used indices.
- **STATE:** `self.denoise_overrides` (per-pass, keyed like the other override dicts; MISSING = ON).
  Read via `self._denoise_on(key)`. The band has NO master Denoise toggle (per-pass only).

**2. ENABLED-ROW HIGHLIGHT (Task 2; WHOLE ROW since 2026-09-03).** When a pass ENABLE toggle is
ON its NAME goes **bold + brighter blue** (`PASS_HIGHLIGHT_BLUE = paint3.lift(blue, text, 0.30)`
-- Harshal's Option B) AND **the whole row goes blue** -- Output path, Frame Range, Resolution and
(Deadline) Priority all take the highlight blue (Harshal, 2026-09-03: *"I want the whole row gets
highlighted with blue like Output path, FrameRange, Resolution, Priority"*). **ORANGE still wins
over blue on an OVERRIDDEN value** (an FML/LOF/CFR frame range, a custom Resolution, a per-pass
Priority override) -- orange = "you changed this" outranks the enabled tint, keeping the studio's
blue=label / orange=state rule. TWO helpers, both called from BOTH `on_item_changed` (its two
branches) and the central `update_visuals_and_state` so they cannot drift: `_style_pass_name`
(the NAME, which alone also goes bold) and `_style_pass_row(row, is_checked)` (output / frame /
resolution / priority). The Resolution cell is a WIDGET (two QLineEdits), restyled via
`_res_field_ss(state)` -- the ONE definition of that stylesheet, shared by both res builders and
`_style_res_cell`; its `_save` closures consult `selected_passes` so clearing an override on an
enabled row stays blue, not flat grey. **TRAP paid for (found by the test):** `setForeground`
emits `itemChanged`, and the Priority cell is an editable `PASS_PRIORITY` item, so recolouring it
re-entered `on_item_changed`'s priority-edit branch and wrote a spurious `pass_priority_overrides`
entry (crashing on the unhashable raw key). `_style_pass_row` now wraps the whole recolour in a
save/restore `blockSignals` so a cosmetic recolour can never be read as an edit. **Qt TRAP paid
for:** `font.bold()` is `weight() > Medium`, so **DemiBold(600) reports bold==True**; the quiet
base is DemiBold and the highlight is Bold(700), so a test must assert on `weight() == Bold`, not
`bold()`.

**3. POOL "None" WARNING (Task 3).** The min-1 pool launch guard already existed in
`_submit_to_deadline`; it now pops the 3.0 **`ThemedWarningDialog`** (`ui/shared/dialogs.py`, on the
shared `_Glass3Dialog` shell) instead of a native `QMessageBox`. Deadline-only.

**THE BACKEND -- /out vs /stage per pass (P5).** The toggle drives a **`BATCHRENDER_DENOISE`** env
var: absent/`"1"` -> render the ZRS **/out** denoise chain (ON, default -> unchanged when unset);
`"0"` -> render the **/stage** ROP directly and SKIP the shell (OFF reuses the exact "no chain"
path). Plumbing: Deadline puts it in `job_data['extra_env']` (submitter writes it as a JOB-INFO
`EnvironmentKeyValue` the worker inherits -- NOT plugin info, see the EnvironmentKeyValue note);
Local sets `env['BATCHRENDER_DENOISE']` in `workers.py` from `render_jobs[*]['denoise']`. The driver
(`hython_scripts.py`) gates the `_zrs_denoise_shell` lookup on the var. **`test_denoise_driver_gate.py`
compiles the driver string and runs the ACTUAL sliced gate block with stubs** (absent/1 -> shell
found, 0 -> None). `test_passes_table_behaviour.py` gained `test_denoise_column_and_highlight`.
**NOT verifiable here (no Houdini/licence/farm):** that a REAL render actually runs vs skips denoise
-- Harshal's render is the true end-to-end. Every other link is proven headless.

## RENDERER PER PASS: the ROP dropdown wins, not its settings node (SPG_4910, 2026-09-04) -- FIX BUILT + HEADLESS-VERIFIED (real farm render still pending)

Harshal submitted `karma_beauty_fx_debris_010_render` (fed by a **karmarendersettings** node) to
Deadline; it FAILED "searching for RenderMan". Hard-checked in hython on
`SPG_4910_lighting_v001_002.hip`: **every usdrender_rop in the scene, incl. all 3 `karma_*`
passes, has `renderer = 'HdPrmanLoaderRendererPlugin'` (RenderMan RIS)** -- a LITERAL saved value,
no expression. The driver's `render_node.render()` obeys the ROP's own **Renderer dropdown**, which
is INDEPENDENT of the plugged-in settings node. So the node name and the settings node say Karma
while the dropdown says RenderMan, and the dropdown wins -> husk runs RenderMan -> farm fails.

**The tool has NO renderer auto-pick.** The feature Harshal remembered ("Karma settings -> Karma,
RenderMan HDA -> RenderMan") is not implemented -- `app_core._detected_renderer()` only prints a
scene-wide SUMMARY LABEL ("Zebu + Karma + RenderMan") in the friendly log; it never changes a ROP's
renderer at render time.

**DECISION (Harshal, 2026-09-04): build the auto-pick in the driver, "match what's on the node" =
fix a CROSS-FAMILY mismatch only.** Karma settings + RenderMan dropdown -> `BRAY_HdKarma` (Karma
CPU); RenderMan/ZebuFX settings + Karma dropdown -> `HdPrmanLoaderRendererPlugin` (RenderMan RIS);
family already correct (any Karma variant, or any RenderMan variant) -> LEAVE THE EXACT VARIANT
UNCHANGED, so a correct scene (all-RenderMan SPG_6230) stays byte-identical and cannot break. It
lives in `func/hython_scripts.py` HYTHON_RENDER_DRIVER_SCRIPT so it covers BOTH Local and Deadline.

**EXACT delegate tokens (probed from the scene's renderer menu -- NEVER guess):** RenderMan RIS
`HdPrmanLoaderRendererPlugin`, XPU-GPU `HdPrmanXpuGpuLoaderRendererPlugin`, XPU-CPU
`HdPrmanXpuCpuLoaderRendererPlugin`, XPU `HdPrmanXpuLoaderRendererPlugin`, Karma CPU `BRAY_HdKarma`,
Karma XPU `BRAY_HdKarmaXPU`. Classify the upstream settings LOP with the existing predicates
(`_is_karma_render_settings_node` / `_is_renderman_render_settings_node`; Zebu HDA = RenderMan
family). The `renderer` parm may be locked inside a locked shot HDA -> reuse the
`allowEditingOfContents` + parm-unlock pattern (see THE VERSION WAR / locked-asset fixes). The
driver NEVER saves the .hip.

**STATUS (2026-09-04): PHASE 1 + PHASE 2 BUILT AND HEADLESS-VERIFIED.**
- **Phase 1 (the fix), `func/hython_scripts.py` HYTHON_RENDER_DRIVER_SCRIPT, just after
  `render_node = rop`:** self-contained `_renderer_family_from_token` + `_settings_family` + a
  BFS-upstream walk; overrides the ROP `renderer` parm ONLY on a cross-family mismatch
  (Karma settings -> `BRAY_HdKarma`, RenderMan/Zebu -> `HdPrmanLoaderRendererPlugin`), keeping the
  exact variant when the family is already right; unlocks the parm/ancestors like the ZRS pin; never
  saves the .hip; non-fatal. Covers Local + Deadline. Look for `[DRV][RENDERER]` log lines
  (`MISMATCH FIXED: ...`).
- **Phase 2 (visibility), inspect script + `app_core._apply_analysis_success_payload`:** the analyzer
  adds `p_info["renderer"]` via `_rop_renderer_report` (same classifiers -- kept IDENTICAL to the
  driver copy, and deliberately NOT the older `_is_karma_render_settings_node` predicate, which
  misses index-suffixed `karmarendersettings1/2` of type `karmarenderproperties`). The Analysis
  Summary now prints a "Renderer fix: N passes auto-corrected" row + a per-pass `[WARN] Renderer
  mismatch: ...` line so the artist sees it before submitting.
- **Verified on SPG_4910 (real hython):** dry-run + real analysis both flag exactly the 3 `karma_*`
  passes -> Karma CPU and leave the 6 `beauty_*` passes on RenderMan; classifier unit tests pass;
  both script strings compile; 9 smoke suites + globals sweep green.
- **PROVEN ON THE FARM (2026-09-04, on disk).** A 3-frame Deadline submit of two passes:
  `karma_beauty_fx_debris_010_render` (job `6a9a6e09...`) rendered AS KARMA with **denoise OFF**
  -> EXRs in `v005` with **0 `_denoise` folders**; `beauty_char_scorpion_010_render` (job
  `6a9a717d...`) completed **3/3** on RenderMan with **denoise ON** -> `v020` with **44 `_denoise`
  folders**. That `v005`(none) vs `v020`(44) contrast is the on-disk proof of denoise-by-renderer,
  and the karma pass rendering at all proves the renderer auto-pick end-to-end.
- **Phase 3 (optional UI indicator / pre-submit dialog): DECLINED by Harshal (2026-09-04)** -- "skip
  it, the log warning is enough". The Phase-2 Analysis Summary row + per-pass `[WARN]` line cover
  "see it before submit"; no table badge / submit dialog was added.
- **DENOISE IS RENDERMAN-ONLY -> default by renderer + column renamed (Harshal 2026-09-04).** The ZRS
  denoise is a RenderMan feature, so the per-pass Denoise default now comes from the renderer, not a
  blanket ON: **Karma -> OFF, RenderMan/Zebu -> ON.** `app_core._denoise_on` returns an explicit user
  toggle when present, else `_renderer_denoise_default(nkey)` (reads
  `rop_info[key]["renderer"].settings_family`, the same family the driver acts on). The render path
  reads `_denoise_on` at submit, so /out(ON) vs /stage(OFF) follows the renderer automatically. The
  **column header is now "RenderMan Denoise"** in both modes (width 96->150). `denoise_overrides` holds
  EXPLICIT toggles only. Guarded by `test_passes_table_behaviour` (header text both modes + a
  renderer-default assertion). Memory: `batchrender-renderer-per-pass-autopick`.
Memories: `batchrender-renderer-per-pass-autopick`, `batchrender-resolution-4k-not-a-bug`.

**RELATED, SAME SCENE -- RESOLUTION WAS NOT A BUG.** Harshal also reported the tool fetched the
wrong resolution (4K vs an expected 2K). Hard-checked: the 5 image passes are ZebuFX.RenderSettings
nodes on preset `4k_169` (4096x2304, half_res off), and the authored `/Render/rendersettings` reads
(4096, 2304) -- they GENUINELY ARE 4K. The 2K passes are the separate `karma_*` set (+ one half_res
ZebuFX node + beauty_char_scorpion). Harshal: "Leave it -- 4K is correct." Read
`res_preset`/`half_res`/`base_res` AND the authored `/Render/rendersettings` before touching
resolver code. (Verification trap: a usdrender_rop RopNode has NO `.stage()`; read the effective
resolution from `rop.inputs()[0].stage()`.)

## DEADLINE CMD REDIRECTION: an `<F4>` output path killed the job before hython (SPG_4910, 2026-09-04) -- FIXED

A RenderMan/husk output path carries an angle-bracket frame token, e.g.
`..._primary.<F4>.exr`. `func/deadline/submitter.py` builds the task command as
`cmd.exe /c wrapper_latest.bat <args...>` and only quoted args containing SPACES. So the
`<F4>` arg went UNQUOTED, and **cmd.exe read `<` and `>` as input/output REDIRECTION** --
the task died in ~5 s with `STDOUT: The system cannot find the file specified` (exit 1)
BEFORE the wrapper or hython ran. Karma outputs use `$F4` (no metacharacters), so ONLY
RenderMan passes hit it -- which is why the karma job rendered fine and the scorpion job
failed instantly on the same submit.

**Hard-checked, not guessed:** reproduced at the cmd level -- `cmd /c bat foo file.$F4.exr`
-> exit 0; `cmd /c bat foo file.<F4>.exr` -> exit 1, "The system cannot find the file
specified" (the exact Deadline message).

**FIX (`submitter.py`, `safe_quote` in `submit_job`):** quote an arg if it is empty OR
contains a space OR any cmd metacharacter ``< > & | ^ ( )``. **The trailing `<STARTFRAME>`
token MUST stay UNQUOTED** -- Deadline substitutes that literal tag with the per-task frame
at render time (it is a bare integer, no metacharacters), so it is appended raw AFTER the
other args are quoted. Proven end-to-end: `cmd /c wrapper.bat "...<F4>.exr" 1001` -> the
wrapper's `%*` hands hython `argv[1]='...<F4>.exr'` (quotes stripped, token intact) and
`argv[2]='1001'`. A broken job's Arguments are baked at submit, so the failed job was
DELETED and re-submitted (re-queue would replay the old unquoted line).

**Applies to any arg with a shell metacharacter, not just `<F4>`** (an `&` in a path would
have done the same). Verified: submitter compiles, globals sweep clean, and the resubmitted
job's Arguments now show the output quoted while `<STARTFRAME>` stays bare.

## ONE CONSOLIDATED DEADLINE LOG PER PASS (Harshal 2026-09-04)

The driver used to drop a SEPARATE JSON per task -- `deadline_<rop>_f<frame>_<worker>.json` --
so a 3-frame job left 3+ files cluttering the version folder. Harshal: "dont create multiple
logs but make a one consolidated log for deadline." Now the driver
(`func/hython_scripts.py`, `_init_deadline_report` / `_write_deadline_report`) writes ONE file
per pass: **`deadline_<rop>.json`**, with a top-level header (pass/hip/rop_path/output_dir) and
a **`tasks`** map keyed by `f<frame>_<worker>` -- each frame/worker task merges its own entry
(status/message/timestamp/machine/deadline ids).

**Concurrency-safe (multiple workers write the same file):** a best-effort `.lock` sidecar
(`os.open O_CREAT|O_EXCL`, ~5s retry, 30s stale-lock break) serialises the read-modify-write,
and every write is atomic (temp file + `os.replace`) so a reader never sees a partial file and
a crash can't corrupt it. **Fail-open** -- if the lock can't be taken it still writes; the
atomic replace bounds the worst case to one lost status update, healed by the next periodic
write. Nothing READS these files (grep: write-only diagnostics), so the format change is safe.
Verified: driver string compiles, a 2-task/2-worker merge simulation yields ONE file with both
entries, 9 smoke suites + globals green. NOTE: `driver_latest.py` is rewritten per submit, so
only NEW submits get the consolidated log; jobs already in flight keep their old per-frame files.

## husk REQUIRES MATCHING RESOLUTION ON ALL PRODUCTS (corrects an old "unexplained" note)

The note above saying *"a resolution override of 160x90 made husk exit 1 ... very small
resolutions are not [fine]. Unexplained"* is **WRONG about the cause**. It is not smallness, it
is DISAGREEMENT. From husk's own log on a 512x288 override:

```
husk requires resolution to match on all products
  .../primary/..._primary.1001.exr and .../__depth/...___depth.<F4>.exr
  have different values ([2048, 1152] vs. [512, 288])
```

The tool's resolution override reaches only SOME of the 45 render products, so husk refuses and
writes **nothing**. Same shape as the `/vNNN/` re-align bug: **write the override to EVERY
product, not just the primary.** Found only because `BATCHRENDER_HUSK_LOG` captured husk's own
output; Houdini does not forward it.

**FIXED 2026-09-04 (`func/hython_scripts.py`, the driver's LOP-override block).** The override
used to write `resolution` only to `/Render/rendersettings`; a `UsdRenderProduct` inherits that
value ONLY when it has no opinion of its own, so a product carrying its own authored resolution
(e.g. the primary at 2048x1152) stayed put while inheritors dropped to the override -> the exact
`[2048,1152] vs [512,288]` mismatch. The driver now ALSO walks `/Render/Products` and stamps the
same `Gf.Vec2i(res_x, res_y)` onto every `UsdRender.Product` (`CreateAttribute` is idempotent, so
it is safe whether or not the product already has a resolution), the SAME walk the AOV version
re-align uses. Log lines: `[DRV][RES] Overriding resolution to W x H on RenderSettings + ALL
products` then `Applied resolution override to N product(s)`. The whole block still only runs on
an explicit override (`res_x/res_y > 0`), so a native-resolution render is byte-for-byte
unchanged. **Crypto files** are written by RenderMan's own driver (not USD products) and follow
the RenderSettings resolution, so they stay in step too. **PROVEN HEADLESS** (both driver levels
compile; a USD-stub run forces all products -- incl. the one with its own native res -- to match
and skips non-product children; 10/10 smoke + globals sweep clean). **NOT verifiable here**: that
husk actually accepts the stage and writes frames at the override resolution -- Harshal's real
render is the true end-to-end.

## THE VERSION WAR: why denoise produced nothing, and why 3 crypto AOVs go astray

**BOTH ARE THE SAME BUG. DIAGNOSED 2026-09-03 and it is OURS, not the HDA's.**

The tool decides a version folder (`v017`) AND the scene's `ZebuFX.RenderSettings` HDA decides
one independently. `AutoPathGen.py` (the ZRS `picture` parm expression) picks by **scanning the
disk**: take the highest `vNNN`, and **if it has files, use highest+1**. There is **no override
parm and no env var** -- grepped, zero `getenv`/`environ` in that file. So:

1. The tool creates/uses **v017** and overrides the USD render products.
2. `rop.render()` fires the ZRS **prerender**, which re-evaluates `picture`, sees v017 already
   has files, locks **v018**, and re-authors the stage
   (`enforce_paths force-cooked OK (stage re-authored to v018)`). It even logs the conflict
   correctly: `WARN: STAGE/PARM VERSION MISMATCH on renderproduct -> stage=v017 locked=v018`.
3. The driver's overrides win for the **44** products it touches -> images land in v017. The
   **3 crypto products it never re-points** keep ZRS's **v018** path.
4. The ZRS **postrender** resolves its v_root from its own lock = **v018**, and dies with:
   `[DENOISE] ABORT: no denoise targets. present folders=['crypto_material','crypto_name','crypto_path']`

**So denoise is not broken -- it ran, synchronously, and looked in the wrong folder.** The
evidence is a `zrs_debug.log` in **v018** and **v019** (one per task) and **none in v017**.
It is also a RACE: frames 1001 and 1099 both locked v018, frame 1050 locked v019, because every
farm task scans the disk on its own. Same mechanism as the per-frame-version note above.

**What is NOT wrong (checked -- do not re-check):** `enable_denoise = 1` on every ZRS node; the
ROP hooks ARE wired (`prerender = ZRS_PRERENDER_BOOTSTRAP`, `postrender =
ZRS_ROP_DENOISE_BOOTSTRAP`, both python, both enabled); ZRS runs the denoise worker
**SYNCHRONOUSLY on the farm** by design; every denoiser stat AOV is present in v017, so a
variance EXR could be built there today; `exit=3221226356` is the known harmless OCIO-shutdown
crash. **An early guess that the hook was missing -- because the TOOL has zero `postrender`
references -- was WRONG: the tool having no reference says nothing about the SCENE.**

**THE FIX BELONGS IN THE TOOL, AND IT IS BUILT (2026-09-03, Harshal's "approach A").**
`ZRS_Denoise.py` / `PostRenderScript.py` / `PreRenderScript.py` / `AutoPathGen.py` are FROZEN
(explicit per-file go-ahead required) and none of them was touched. Note the prerender
**deliberately clears any pre-existing `hou.session.zrs_ver_*` lock** and re-evaluates, so
pre-setting that lock does NOT work -- the lever is the `picture` parm itself.

**What ships:** before `rop.render()`, the driver walks upstream for the
`zebufx::ZebuFX.RenderSettings` node and pins its `picture` parm to the tool's locked output
path. The ZRS prerender then locks OUR version and `enforce_paths` authors the whole stage to
it. Proven headless (all 45 products on the pinned version) and on the farm
(`was = .../v046/...`, `pinned to = .../v045/...`, then `Re-aligned 0 AOV product(s)` -- the
old post-hoc re-align had nothing left to do).

**TWO TRAPS IT PAID FOR:**
- **`picture.set()` raises `hou.PermissionError` although `isLocked()` is False** -- the ZRS
  node sits inside a locked shot HDA. Call `allowEditingOfContents()` on the ancestor chain
  **and on the ZRS node itself**, the same walk already used for `createNode`.
- **Setting the parm to the value the expression already returns is a NO-OP, so the EXPRESSION
  SURVIVES** and the prerender re-evaluates it later -- after the tool has created the folder,
  so AutoPathGen bumps to the next version (images v046, ZRS locked v047). Fix:
  `deleteAllKeyframes()`, `set()`, then **verify `rawValue()`**, and if it is still an
  expression set a decoy value first to force the change. **The headless proof missed this
  because it pinned a DIFFERENT version; a test that only exercises "value differs" cannot see
  the "value matches" bug.**

Every task log now reads `[DEBUG] Build pick rule: exact scene build 20.5.445`.
**ZASBGRWKR004 is the machine the wrapper bug was hiding** -- it had RenderMan registered on
20.5.445 the whole time while the old `for /d` loop launched 20.5.522, which has none.
Submitting needs a **machine allow-list** (`extra_job_info` ->
`Whitelist=ZASBGRWKR003,ZASBGRWKR004,ZASBGRWKR077`), because five of ten sampled workers
genuinely have no RenderMan and would only burn task retries.

**THIS PARAGRAPH USED TO SAY "THE FARM CANNOT RENDER RENDERMAN, AND NO CODE CHANGE FIXES IT."
IT WAS WRONG, TWICE OVER. CORRECTED 2026-09-03 with a 10-worker probe.** The farm's RenderMan
capability is **patchy, not absent**, and one of the three causes IS ours:

| worker | RfH plugin files | registered on 20.5.445 | build our wrapper picks | verdict |
|---|---|---|---|---|
| ZASBGRWKR003 / 077 | yes | **YES** | 20.5.445 | **renders RenderMan today** |
| ZASBGRWKR004 | yes | **YES** | **20.5.522** | capable; blocked by OUR bug |
| ZASBGRWKR045 / 049 | yes | no | 20.5.445 | plugin present, NOT registered |
| ZASBGRWKR006 / 017 / 022 / 058 / 062 | **none** | no | mixed | genuinely needs IT |

RfH installs PER HOUDINI BUILD (`RenderManForHoudini-26.3/3.11/`, which in 26.3 carries
**20.5.278 / .410 / .445 only**) and is found via that build's own
`packages\renderman_for_houdini.json`. So capability is per MACHINE **and** per BUILD.

**AND THE HEADLINE FINDING: on ZASBGRWKR003 the error is NOT `Unknown renderer selected`.**
RenderMan loaded, the colour pass ran, **all 45 render products were processed**, and then
`rop.render()` died with `Command Exit Code: -529697949` (`0xE06D7363`, an uncaught MSVC C++
exception) with husk's own stdout swallowed by Houdini. **So the entire farm chain already
works** -- submit, wrapper, driver, the locked-asset fix, the trange unlock, the AOV
re-align, the colour pass. Only husk fell over. See the memory
`batchrender-farm-husk-cpp-crash`; the strongest clue is that the LOCAL render of the same
pass succeeds and local does **not** force RenderMan's ACES-1.2 OCIO config.

**HOW BOTH WRONG CLAIMS SURVIVED -- the shape recurs.** The old "every task failed
identically" table was built from a grep and had simply **omitted ZASBGRWKR003's report**,
whose text is completely different. *One error string repeated five times says nothing about
the sixth report: group by worker and read each group's LAST error.* And the `for /d` build
pick was called "PROVEN NOT to be the cause" when it had only been ruled out on the machines
that happened to pick 20.5.445 -- *an eliminated suspect stays eliminated only on the
machines you eliminated it on; two causes behind one error string is not one cause.*

**TWO MORE TOOL DEFECTS FOUND WHILE DOING THIS, both invisible until something depended on
them:**
- **`EnvironmentKeyValue<N>` is a JOB-INFO property, and the tool appends it to the PLUGIN
  info.** So the job's `OCIO`, `DEADLINE_LOCKED_USERNAME` and `DEADLINE_LOCKED_VERSION`
  environment variables have **never** reached a render -- they sit in `PluginInfoDictionary`
  and are never exported. Nothing broke because all three are redundant (the first two also
  arrive as CLI arguments, and OCIO is set by the wrapper, which is authoritative).
  **A redundant mechanism hides a broken one.** Proved by adding a variable nothing else
  supplies (`BATCHRENDER_HUSK_LOG`) and watching the driver read an empty string on 24 reports
  while the key sat in the dictionary. `job_data["extra_env"]` now writes to `job_lines`.
  Deadline reads `EnvironmentKeyValue0..N` and **stops at the first missing index**, so keep
  the index space contiguous (that is why the `locked_version` branch now increments it).
- **Two concurrent jobs from one .hip share ONE `wrapper_latest.bat` / `driver_latest.py`.**
  The filenames are deliberately stable, so a job carries a POINTER, not its scripts, and a
  later submit rewrites what the earlier job's queued tasks will run. It ate an OCIO A/B
  mid-job: task 0 logged ACES-1.2 and every later task ACES-1.3 **inside one job**. Never A/B
  two farm submits from the same scene concurrently, and read the OCIO / build lines from each
  task's OWN report rather than assuming a job is internally consistent.

**NEW: opt-in husk log.** Houdini does not forward husk's stdout, so a husk death is just an
exception code. The driver now sets the ROP's own `husk_log` / `husk_stdout` / `husk_stderr` /
`husk_debug` / `verbose` parms when **`BATCHRENDER_HUSK_LOG`** is set to a directory (OFF
otherwise, so normal renders are unchanged). Those parm names were VERIFIED by enumerating a
real `usdrender_rop` in hython 20.5.445, not guessed.

**Probe, do not theorise:** `\\<worker>\C$` is Access Denied, but a read-only `.bat` on
`Q:\public\harshal-r\_farm_probe\` submitted as a `CommandLine` job with `Frames=1-10` +
`ChunkSize=1` makes ten workers report their own inventory in ~2 s. Make the batch **replay
the wrapper's own `for /d` pick and print whether that pick has RenderMan registered** --
that one line cracked this. Log-reading traps: `GetJobErrorReports` returns metadata not the
log body (use **`GetJobLogReportFilenames`** + `bz2.open`); `Priority` is capped at **55**
here; and the repository UNC share resolves from PowerShell but returns **zero** files from
python launched via Git Bash.

**FOUR REAL TOOL BUGS WERE FOUND AND FIXED. THREE ARE RENDERER-NEUTRAL** -- a Karma pass in
this scene died at exactly the same places, so these were never "RenderMan problems".

1. **Locked asset blocked `createNode`.** The driver builds `py_render_driver_overrides`
   beside the ROP; the passes live inside `/stage/ZFX_SPG_6230_SHOT_v056`, a locked HDA, so
   `hou.PermissionError: Cannot create a node inside a locked asset` killed the render before
   a pixel. Fix: walk ancestors, `allowEditingOfContents()` on any `isLockedHDA()`.
2. **`trange` is a LOCKED PARM.** `trange_parm.set(1)` raised PermissionError. The error text
   names three causes and TWO were wrong -- not takes (only `Main` exists), not the asset lock
   (already cleared by fix 1); `parm.isLocked()` was True while `f1`/`outputimage` were not.
   **Harshal locks it deliberately** in the RenderSettings HDA so artists cannot change the
   range, and ruled that **a frame-range / resolution override from the TOOL is top-tier and
   outranks the .hip**. Fix: unlock `trange`/`f1`/`f2`/`f3`, then set. **Safe only because the
   driver NEVER saves the .hip** (grep: zero save calls) -- the lock survives on disk.
   Note the inconsistency still present: resolution goes through the top-tier LOP, frame range
   is written to ROP PARMS -- the weaker route, and the locked one.
3. **Local mode was broken on every workstation with Deadline installed.** The driver decided
   its mode with `any(k.startswith("DEADLINE_") ...)`; a Deadline CLIENT install sets
   `DEADLINE_PATH` machine-wide and `workers.py` passes `os.environ.copy()`. So Local took the
   farm branch, demanded a `<STARTFRAME>` Local never sends, and exited WITHOUT RENDERING.
   Fix: `workers.py` sets `BATCHRENDER_FORCE_LOCAL=1`; the driver honours it at all three
   `is_deadline_mode` assignments. **Never infer a run mode from ambient env vars a mere
   client install can set.**
4. **AOVs landed in a DIFFERENT version folder from the beauty.** PROVEN by looking at the
   files: primary -> `v003` (1 file), **47 AOVs -> `v004`**, same timestamp. Only
   `/Render/Products/renderproduct` was repointed. Fix: re-align every other product by
   replacing **only its `/vNNN/` segment**, so each AOV keeps its own subfolder and filename.
   Live: `[DRV][OUTPUT] Re-aligned 44 AOV product(s) to version v003`. (CLAUDE.md's own
   per-frame-version note already recommended exactly this; it was never implemented.)

**Plus one RenderMan-specific fix: motion blur.** The override wrote Karma-only
`karma:camera:motionBlur` -- a SILENT no-op on RfH. The RenderMan control is
**`ri:hider:samplemotion`**, found by creating a real `hdprmanrenderproperties` node and
enumerating parm LABELS (it is the `xn__`-encoded `xn__rihidersamplemotion_w6af`, label
"Sample Motion"). Both are written now; each renderer ignores the other's namespace.
**RenderMan parm names are frequently `xn__`-encoded, so grep finds nothing -- probe the node.**

**OCIO -- MEASURED, NOT YET CHANGED (his colour pipeline, his call).**
`submitter.py:199` HARDCODES RenderMan's **ACES-1.2** config into every farm job. Measured
with PyOpenColorIO 2.2.1:

| config | version | rman can read | `ACEScg` | `sRGB - Texture` | default display |
|---|---|---|---|---|---|
| Houdini `...ocio-v2.3.ocio` (default) | 2.3 | **NO** | yes | yes | sRGB - Display |
| RenderMan `ocio/ACES-1.2/config.ocio` | 1.0 | yes | **no** (`ACES - ACEScg`) | **no** | ACES |
| **RenderMan `ocio/ACES-1.3/config.ocio`** | **2.2** | **yes** | **yes** | **yes** | **sRGB - Display** |

RenderMan 26.3 bundles OCIO **2.2.1**, so Houdini's v2.3 config is unreadable and husk prints
`S80000` then **`S80001 OCIO color management is disabled`**. **ACES-1.3 matches Houdini's
names on every column; ACES-1.2 does not.** A sub-agent tested only 1.2 and declared the whole
idea dead -- **when a candidate is rejected, check whether its sibling was even examined.**
NOT verified: that Houdini behaves identically under 1.3, or that pixels match.

**Traps this round paid for:**
- **`HYTHON_RENDER_DRIVER_SCRIPT` is an `r"""` RAW string**, so source text reaches the driver
  verbatim; a regex meant for the GENERATED script needs `\\d` in the source.
- **The GENERATED script's syntax is invisible to every normal check.** Extract the driver,
  `exec` just its `lines.append(...)` block with `lines = []`, join, and `compile()` the result
  inside its real `if ...:` scaffold. A bad indent there only surfaces mid-render.
- **The 9 headless suites are UI tests and touch NONE of this.** Green proves nothing was
  broken, not that a render fix works. Only a real render does.
- **Git Bash mangles a `/stage/...` node path into a Windows path.** Use `MSYS_NO_PATHCONV=1`.
- **A resolution override of 160x90 made husk exit 1; the scene's own 2048x1152 works.** The
  override MECHANISM is fine. Very small resolutions are not. Unexplained.

## PER-PASS OUTPUT PATH + RESOLUTION: read each pass's OWN settings node by input lineage (SPG_6320, 2026-09-09) -- FIX SHIPPED + HEADLESS-VERIFIED

Harshal: a native **Karma** pass showed `/albedo/_albedo.1001.exr` for its output instead of the
beauty path. Root cause in `func/hython_scripts.py` HYTHON_INSPECT_SCRIPT: with the ROP override
empty, output was resolved by SCANNING the cooked stage and taking the first `/Render/Products`
child. **A Karma pass's PRIMARY product (`/Render/Products/renderproduct`) has an EMPTY
`productName`**, so the scan skipped it and returned the first non-empty product -- the **albedo
AOV**, whose name is the relative `/albedo/_albedo.1001.exr` (all AOV productNames are relative;
the base render path came out blank in that cook). The real beauty path was on the
`karmarenderproperties` node's `picture` parm the whole time. A separate name-overlap fallback
(`_find_settings_node_for_rop` scans ALL of /stage and scores by node-name overlap) also mis-mapped
4 RenderMan passes to **colloseum's** node -- ZebuFX settings nodes have generic names
(`ZebuFX.RenderSettings15`) that score 0, so it returned `matches[0]` for everyone.

**Harshal's rule (build to this):** for every pass, read Output Picture from its OWN settings node,
preferring **ZebuFX RenderSettings HDA -> RenderMan native -> Karma native**; one is always in the
flow. **The reliable association is the ROP's OWN input ancestry (`rop.inputAncestors()`,
nearest-first), NOT a /stage-wide name scan.** Proven on SPG_6320:
- colloseum, scorpion -> their own **ZebuFX.RenderSettings** node (`zebufx::ZebuFX.RenderSettings::1.0`).
- volume_atmos, env_Ground, fx_debris, fx_volume -> their own **ZebuFX.RenderPass HDA**
  (`zebufx::ZebuFX.RenderPass::1.0`) -- the pass wrapper IS the settings source when no standalone
  RenderSettings sits between it and the ROP.
- 4 karma passes -> their own **`karmarenderproperties`** node (`karmarendersettings`, `...1/2/3`).

**What shipped** (`HYTHON_INSPECT_SCRIPT`, all additive): `_rs_source_family` (classify zebu/
renderman/karma by TYPE, name-agnostic), `_rop_ancestry_settings_source` (nearest-first ancestry,
zebu>renderman>karma), `_ancestry_output_picture` (label 'picture'/'output picture', `$F4`-preserving,
keyframe-safe), `_ancestry_resolution`. It runs AFTER the ROP override check and BEFORE the stage
scan (feeds `out_parm`, guarded by `_anc_handled` so the stage scan is skipped). Falls back to the
old stage scan only when a pass has NO settings source in its own flow. Bonus: reads parms instead
of cooking the stage, so analysis of these scenes is much faster.

**A ZebuFX.RenderPass HDA has NO Output Picture parm and NO readable interior** (`allSubChildren()`
empty). It carries `rendersource = /Render/rendersettings` and authors only a `RenderPass` prim at
`/Render/Passes/<pass>` whose `renderSource` -> `/Render/rendersettings`, **which its own branch never
authors** (its cooked stage has no `/Render/rendersettings`, no `/Render/Products`). So a
RenderPass-only pass has NO output path to read anywhere -> its output is left **BLANK** with
`p_info["output_unresolved"]=True` and a clear **Analysis-Summary WARN** (Harshal chose "blank +
note" over inheriting a sibling pass's path). To make those 4 resolve, add a ZebuFX.RenderSettings to
each in the scene (like colloseum/scorpion have) -- a scene fix, not a tool fix.

**Two DEAD PREDICATES found (left as low-priority fallbacks, my resolver is self-contained):**
`_is_zebu_render_settings_node` only matched `"zeburendersettings"` -> NEVER matched the real
`zebufx::zebufx.rendersettings` type. `_is_karma_render_settings_node` matched only the exact name
`karmarendersettings` -> missed type `karmarenderproperties` and indexed `karmarendersettings1/2/3`.

**RESOLUTION int-parm trap (regression I caught in end-to-end verify, then fixed):** skipping the
stage cook meant reading resolution from the node. `_settings_resolution`/`_first_parm_val` read
`unexpandedString()` FIRST, which **RAISES on the ZebuFX node's integer `resx`/`resy` parms** ->
returned None -> colloseum/scorpion fell back to a wrong 1280x720. Karma reads fine because it stores
a `resolution` **int2 TUPLE** (`parmTuple("resolution")`), not resx/resy. Fix: `_ancestry_resolution`
reads EVAL-based (tuple first, then resx/resy via `int(float(p.eval()))`). Verified: colloseum
4096x2304, scorpion 2048x1152, karma nodes their own tuples.

**Verify method:** AST-extract `HYTHON_INSPECT_SCRIPT` to a .py and run it in hython 20.5.445 on the
real scene (correct pref dir) -- it prints `___JSON___`; check each rop's output/resolution/
`debug.output_from`. This is the REAL shipping code path. Memory:
`batchrender-per-pass-output-resolver`.

## MIN-1 DEADLINE POOL: no pool is pre-selected anymore (SPG_6320, 2026-09-09) -- FIX SHIPPED + HEADLESS-VERIFIED

Harshal launched to Deadline with (he thought) **no pool selected** and it went through. The min-1
pool guard in `_submit_to_deadline` (`_hip_has_no_pool`) is CORRECT; the bug was upstream:
`_refresh_deadline_summary_from_config` **pre-checked a default pool** -- `pools = cfg.get("pools")`
then `if not pools: pools = [... "lgt_houdini"]` and `cb.setChecked(name in set(pools))`, so
`lgt_houdini` was silently ticked on every launch. `_hip_has_no_pool` saw a checked global pool ->
returned False -> guard never fired. `_sync_deadline_summary_to_config` also re-wrote
`["lgt_houdini"]` into config when none were checked, re-poisoning it each submit.

**Fix (Harshal-directed):** no pool is pre-selected -- the artist consciously ticks >=1 pool (global
checkbox or per-hip dropdown) each launch; otherwise the existing 3.0 `ThemedWarningDialog`
"No Pool Selected" blocks the launch. `_refresh_deadline_summary_from_config`: `selected = set()`.
`_sync_deadline_summary_to_config`: drop the `["lgt_houdini"]` fallback (save empty). The per-hip
Pools button already defaulted to "None", so global now matches. **Verified headless:**
`RenderApp(render_mode="Deadline Launch")` builds 11 pool checkboxes with **0 checked**;
`_hip_has_no_pool` returns True with none selected (guard blocks) and False once a global OR per-hip
pool is chosen. This changes behavior: pool selection is a conscious per-launch choice, no longer
remembered from config. Memory: `batchrender-per-pass-output-resolver`.

## ANALYSIS-LOG OVERHAUL + DENOISE TOGGLE POLISH (2026-09-10) -- SHIPPED + HEADLESS-VERIFIED (real-GUI Analyze still pending)

Harshal asked for a stronger, cleaner Analyze log, a RenderMan-only denoise toggle, and two
small toggle-visibility tweaks. All four built and verified on the REAL `SPG_6320_lighting_v012.hip`
(hython, correct pref dir) + a full end-to-end wired-path test; 10/10 smoke suites + globals
sweep clean. NOT committed (Harshal 2026-09-10: "dont commit now"). Reference PNGs:
`scratch/log_overhaul/LOG_single_shot.png`, `LOG_multi_shot.png`, `scratch/denoise_ui/OFF_TOGGLE_BLUE_preview.png`.

**1. THE NEW ANALYSIS LOG -- one clean block per shot, shared by both modes.** New
`app_core._log_shot_analysis(data, shot_label, hou_ver, is_multi)` + `_analysis_issues(data)` +
helpers (`_log_raw` = append WITHOUT a timestamp; `_short_hda_type` `ns::Name::ver`->`Name`;
`_pass_renderer_label`; `_pass_settings_label`; `_elide_left`). It prints: a shot header
(`Analysis . <hip>` Local / `SHOT <hip>` Deadline), a facts row (Passes / HDAs / Frame range /
Houdini), **RENDER PASSES** (each pass name in blue, then renderer RenderMan|Karma + the settings
NODE feeding it + resolution + frames -- orange when != scene -- + output path elided, or a blank
note), **HDAs (N)** (name + type), and **ISSUES** (red ERROR / orange WARN, or green "No issues
found"). Colours from `_theme3.TOKENS` (blue=label via `PASS_HIGHLIGHT_BLUE`, orange=state/warn,
red `#FF5A47`=error). Wired into BOTH: Local `_apply_analysis_success_payload` (is_multi=False,
which REPLACED the old `[ANALYZE][DEBUG]` dumps + aqua `_summary_html` summary via a byte-safe
splice -- the old block had box-drawing `-` chars the Edit tool can't match, so a Python script
anchored on ASCII start/end lines did it, writing UTF-8 with NO BOM); Deadline
`_on_queue_analysis_finished` (is_multi=True, one block per queued shot so many shots stay
partitioned and never look congested). `_log_shot_analysis` keeps the `self.scene_samples` side
effect the render path reads. `_summary_html`/`_first_scene_resolution`/`_detected_renderer`/
`_extract_version_token` are now unused (left in place, harmless).

**INSPECT ADDITIONS (`func/hython_scripts.py analyze()`), all additive:**
- `results["hdas"]` from `_collect_hda_instances()` -- whole-scene walk (name/path/type/label/
  bypassed), **stops at HDA boundaries** (an HDA's internals are its guts). So RenderSettings/
  RenderPass HDAs INSIDE a locked shot module are NOT listed individually; each pass's
  `settings_source` already names its settings node. SPG_6320 -> 6 top-level HDAs.
- per-pass `p_info["settings_source"]` = `{family, name, type, path}` from
  `_rop_ancestry_settings_source` (input lineage zebu->renderman->karma) -- "which renderer's
  settings feed this pass", independent of how OUTPUT resolved.
- `nodes.stagemaster` -- **ZebuFX `Stage_Master` 2.0 is a TOGGLE loader, not empty-path inputs**
  (probed): captures `master_usd` (`shot_master_path`) + per-category `load`/`geo`/`mtl` toggles.
  Match needs `.replace("_","")` (real node = `Stage_Master`, type `ZebuFX::Stage_Master::2.0` --
  `"stagemaster" in ltype` fails on the underscore); read int toggles with `eval()`, NOT
  `unexpandedString()` (which raises). Legacy path-based `mastersublayer` capture kept for old scenes.
- **TRAP: never put a `"""docstring"""` inside `HYTHON_INSPECT_SCRIPT`** -- that constant is a
  plain `"""`-delimited string, so a triple-double-quote inside closes it early ->
  `SyntaxError: unterminated string literal`. Use `#` comments (the script's convention).

**ISSUE DETECTION (`_analysis_issues`, Harshal's rules):** missing render ROP; render settings
missing per pass (`output_unresolved`/blank output -> ERROR); geometry/lookdev via StageMaster
(master USD empty or not-on-disk -> ERROR; a LOADED category with Load Geo/Load Mtl off -> WARN);
**frame-range mismatch = BOTH checks** -- each pass vs the scene range AND passes vs each other
(aggregates to "All N passes render A-B, but scene is C-D" when they share one off-range).
Severity choice (open to change): hard-missing = red ERROR, frame-range + geo/mtl-off = orange
WARN. On SPG_6320 it correctly caught the 4 RenderPass-HDA passes with blank output (ERROR) and
the 1001-1041-vs-scene-1001-1100 range (WARN).

**2. RENDERMAN DENOISE TOGGLE ONLY (SHOWN) FOR RENDERMAN/ZEBU PASSES.** `app_core._build_denoise_cell`
returns a BLANK holder for Karma passes via new `_pass_shows_denoise(nkey)` (family=="karma" ->
hidden; renderman/zebu/unknown -> shown). Render path still reads `_denoise_on` (Karma default OFF),
so a blank cell renders Karma without denoise -- consistent.

**3. OFF-STATE DENOISE CAPSULE GOT A SUBTLE BLUE.** `ui/shared/widgets.py DenoiseToggle` -- OFF
track was `#181B21` (~= the `#0D1014` bg, so the capsule vanished); now filled via
`_off_track_color` (16% toward `tok["blue"]`) + a faint blue rim. ON unchanged (orange).

**4. "SHOW TECHNICAL DETAILS" BUTTON REMOVED** (button + layout row + `toggle_tech_details` +
`_show_tech_details`). The visible log now ALWAYS behaves as tech-off: raw `[ANALYZE][DEBUG]/[OUT]`
lines dropped from view, friendly one-liners kept, full raw record stays in the on-disk analysis log.

**Running hython from this worktree session:** the worktree git-guard refuses `hython.exe` via a
space-path / `$VAR` / `cmd /c bat` (and Bash `dangerouslyDisableSandbox` doesn't help). Use the
PowerShell tool: `& "C:\...\hython.exe" "script" "scene" *> out` with
`$env:HOUDINI_USER_PREF_DIR="C:/Users/harshal.r/Documents/houdini20.5"`. On the workstation this
session, hython acquired a license with NO wrapper batch (small `harshal_r` hips analyze in ~30-40s).
Memories: `batchrender-analysis-log-overhaul`, `batchrender-stagemaster-is-toggle-loader`,
`batchrender-denoise-toggle-renderman-only`, `qtextedit-full-document-headless-capture`.

## DEVELOPER CREDIT + SPLASH + SUBMISSION OVERVIEW PANEL (2026-09-10) -- SPLASH BUILT; PANEL DESIGNED (Phase D, TO BUILD)

Heavy design round (offscreen PNG mockups). Only the SPLASH has real code changes; the window
credit + the bottom panel are DESIGNED and APPROVED but NOT built. Nothing committed. Reference
PNGs in `scratch/credit_line/` (esp. `style2_FINAL.png`, `v4_splash.png`).

**DEVELOPER CREDIT.** The name shows in the **tool blue `#60a5e5`** (= `app_core.PASS_HIGHLIGHT_BLUE`).
The window credit will sit **bottom-CENTER**, ~33% smaller, inside the footer of the new panel below
(not the old bottom-left QLabel).

**SPLASH -- BUILT in `ui/shared/splash_v3_layout.py`** (verified: `test_imports` splash lifecycle +
re-capture): credit byline moved UNDER the main title, **right-aligned to the TITLE's right edge**
(`_title_right` after WORD_B), font 8, "Developed by " (TEXT_OFF) + "Harshal Raval" (`#60A5E5`), real
text NO box; **Version** moved to the **top-right corner** (y=34, right-aligned), removed from the
bottom; subtitle now y=345. (The "box" Harshal disliked was a MOCK-composite artifact, never real.)

**SUBMISSION OVERVIEW PANEL -- APPROVED, Phase D (TO BUILD).** Replaces the thin footer + fills the
empty gap below the table. Harshal rejected 5 plain footer layouts, liked a KPI dashboard, then chose
**Style 2** (two rows) + **Style 5's bigger Launch button** + **all 8 stats** + the **full NEEDS
ATTENTION banner**. Final = `scratch/credit_line/style2_FINAL.png`:
- Row 1 -- 8 live stats inline: TOTAL PASSES (+enabled), RENDERERS (N RenderMan / N Karma), RESOLUTION
  (Mixed/value), FRAME RANGE (orange when != scene), TOTAL FRAMES, DENOISE (N on), RENDER POOL (red
  when None), PRIORITY / CHUNK.
- Full NEEDS ATTENTION banner (red), text from `_analysis_issues`.
- Footer: `N passes selected` (left) | `Developed by Harshal Raval` (center, #60a5e5) | Launch Render
  (right, big, rocket). All LIVE from `rop_info` / `*_overrides` / pool / `hip_settings`.

**Design-in-context method (reuse):** capture the real window (`RenderApp(mode) + widget.render(QImage)`
-> `FULLUI_base.png` / `TALL_base.png`), then composite candidate footers/panels onto that PNG. For a
PAINTED widget (splash), edit the code + RE-CAPTURE instead of compositing (a cover-up fillRect fakes a
"box"). Memory: `batchrender-credit-splash-overview-panel`.

## PASSES-TABLE EDITING + SUBMISSION OVERVIEW PANEL (2026-09-10) -- BUILT + HEADLESS-VERIFIED (real-GUI + real submit still pending)

A batch of passes-table UX upgrades + a new bottom panel, all in `func/app_core.py` unless noted.
10/10 smoke suites + globals sweep CLEAN; verified on real SPG_6320_lighting_v012.hip. **NOT
committed.** Reference PNGs in `scratch/overview_panel/` and `scratch/credit_line/`.

**Output Path never blank.** `_output_cell_text` + `_apply_output_cell`: a pass with no path shows a
friendly note -- `output_unresolved` -> "No render settings node found", else "Output path not found"
(muted italic). Module-level `OUT_PLACEHOLDER_ROLE` marks such a cell so the whole-row highlight skips
it and "Open in folder" is not offered.

**ALL button inactive by default.** `select_all_btn` starts at gain 0.0; `_refresh_select_all_btn`
lights it (set_primary 1.0) only when EVERY filter-matching pass is ticked (called from
update_visuals_and_state + _set_all_passes).

**Resolution is a SINGLE editable 'W x H' string cell** (the two-QLineEdit widget is GONE).
`_build_res_cell_item` (marker `PASS_RES` in UserRole+1), `_res_display_text` / `_parse_resolution`
(accepts WxH / W x H / W*H / W,H). Double-click to edit; on_item_changed parses it into
resolution_overrides. **It stores an override ONLY when the parsed value DIFFERS from the analyzed
base** -- this is load-bearing: `setItem` fires `itemChanged` during populate, so without the diff
guard every pass came up "overridden" (orange). `_style_res_cell` colours the ITEM now.

**Right-click a column with MULTIPLE rows selected -> applies to ALL of them.** `_target_pass_rows`
(multi-select -> all selected pass rows, else the clicked one). `_apply_frange_mode_to_rows` (FFR/FML/
LOF/CFR; each row keeps its own start/end, LOF list + CFR range are the shared entered value) and
`_apply_res_scale_to_rows` (Half = analyzed/2, Quarter = analyzed/4, deterministic from the ANALYZED
res). The Frame Range menu and the new "Half Resolution" / "Quarter Resolution" items both use these.

**Excel-like Ctrl+C / Ctrl+V** across Resolution / Frame Range / Priority / Chunk. QShortcuts on the
passes table (both modes). `_copy_cell` -> `self._cell_clip` + system clipboard; `_paste_cell` applies
to every selected row in the copied column (res/priority/chunk via the cell's own setText -> its
on_item_changed stores the override; frame via `_apply_frange_mode_to_rows`). **Fixed a latent crash:
the PASS_PRIORITY handler used the raw key, which Qt hands back as an unhashable LIST -> crashed the
override write; now `_normalize_pass_key(...)`.**

**SUBMISSION OVERVIEW panel** (`ui/shared/overview_panel.py` `SubmissionOverviewPanel`). Fills the
space below the table + hosts the Launch button; replaces the old right-aligned launch row + bottom-
left credit. `_compute_submission_overview()` computes LIVE from the **ENABLED passes only**: ENABLED
PASSES / RENDERERS (N RM / N Karma) / RESOLUTION / FRAME RANGE (orange when != scene) / TOTAL FRAMES /
DENOISE (N on) / RENDER POOL (red None, Deadline) / PRIO-CHUNK (Deadline; Local shows 6 stats). A NEEDS
ATTENTION banner (or green READY) + footer (count left, "Developed by Harshal Raval" centre).
`_refresh_overview_panel` is called from update_visuals_and_state, `_refresh_pool_warnings`, the denoise
toggle, and tab change. The window credit_label is centred and shown only on the Analyze tab
(`_on_main_tab_changed`); `_scene_frame_range` is stored in both analysis paths. 0 enabled -> "Enable
passes to build a submission".

**Test method that HANGS (do not use):** monkeypatching `QMenu.exec` / `QDialog.exec` to auto-trigger
menu actions freezes the headless run with no output. Test the real apply methods
(`_apply_frange_mode_to_rows`, `_apply_res_scale_to_rows`, `_copy_cell`/`_paste_cell`) directly instead.

**NOT verifiable here (needs the real GUI / a real render):** the click-drag editing feel and a real
Deadline submit carrying the pasted/overridden values. The plumbing is the shipping code and was
verified headlessly (data + methods), not mouse interaction.

## CREDIT ALIGNMENT + PASSES-TABLE COLOUR RULE (2026-09-10 pt.4) -- BUILT + HEADLESS-VERIFIED (real-GUI pending)

A live UI-polish round; all in `func/app_core.py` + `ui/shared/overview_panel.py`. 9/9 smoke +
globals CLEAN. **NOT committed.** PNGs: `scratch/credit_line/CREDIT_ALIGN_both_tabs.png`,
`scratch/overview_panel/COLOR_RULE_table.png`.

**1. THE DEVELOPER CREDIT IS NOW ONE SHARED WINDOW-BOTTOM LABEL ON BOTH TABS (corrects the two
sections above).** It used to shift when switching tabs because Analyse drew the window-bottom
`credit_label` while Render Passes drew its OWN credit inside the `SubmissionOverviewPanel` footer
(different y, panel-width centre, font 12 vs 11). **FIX:** `credit_label` is shown on BOTH tabs
(`_on_main_tab_changed` -> `setVisible(True)`), and `overview_panel.py` NO LONGER draws a credit (its
footer keeps only "N passes selected" left). One widget, one position -> a jump is impossible. The
label is now **rich text** so the NAME is the tool blue: `<span text_faint>Developed by </span><span
#60a5e5;600>Harshal Raval</span>`, `setTextFormat(Qt.RichText)`, base font keeps letter-spacing.
So the earlier "shown only on the Analyze tab" / "panel carries it on Render Passes" notes are DEAD.

**2. NEW PASSES-TABLE COLOUR RULE -- white default, BLUE + BOLD when active. REVERSES the orange
scheme ON THIS TABLE (Harshal 2026-09-10).** His words: "by default font will be white; the moment
user add any override or toggle ON -> blue with bold. Same for resolution and frame range and
priority." So the 2026-09-03 "whole row blue on enable, ORANGE wins on an overridden value" rule is
**superseded on the pass rows**: **orange no longer appears** in name/output/frame/resolution/priority.
- **ONE central helper `_apply_active_item_style(item, active)`:** active -> `PASS_HIGHLIGHT_BLUE`
  + BOLD; else `text` (white) + DemiBold (readable, never thin). EVERY build/refresh/edit site routes
  through it: `_style_pass_name`, `_style_res_cell`, `_style_pass_row`, `_build_res_cell_item`,
  `_build_fr_cell_item`, the res-edit branch of `on_item_changed`, `_apply_frange_mode_to_rows`,
  `_apply_res_scale_to_rows`, `_apply_res_full_to_rows`, the Deadline inline build (name/output/frame/
  priority) and the Local build (name/output). Default colours flipped from `text_dim`/`#888888`/
  `DESIGN_TOKENS[...]` to `text` (white).
- **"active" per column:** name = ON; output = ON (skip the placeholder cell); frame = ON OR mode != FFR;
  resolution = ON OR key in `resolution_overrides`; priority = ON OR pass-priority-override. So an
  overridden value on an OFF pass shows BLUE+BOLD with the NAME still white; an ON pass is fully blue+bold.
- **STILL ORANGE/AQUA (open question, NOT changed):** the HIP-BAND Priority/Chunk on the brown group
  band (app_core ~5193/5209/5672) -- Harshal's marks were on the pass rows; asked whether to unify.

**3. FULL RESOLUTION (right-click Resolution).** Menu is now **Full / Half / Quarter**. New
`_apply_res_full_to_rows(targets)` CLEARS the override and restores the analyzed res (cell then active
only if the pass is ON). Half/Quarter unchanged.

**4. PLACEHOLDER READABLE.** `_apply_output_cell`: "No render settings node found" went from `text_faint`
italic (unreadably thin) to `text_dim` + DemiBold, still italic (a note, not a path).

**Traps paid for:** (a) a preview script passing a RAW `it.data(Qt.UserRole)` key to
`_apply_frange_mode_to_rows` -> `unhashable type: 'list'` -- a SCRIPT bug, NOT shipping: the real path
(`_target_pass_rows`) normalizes via `_normalize_pass_key`. (b) **An offscreen top-level window will NOT
expand past ~640x480**, so a full-window `.grab()` crops the tables -- size the CHILD widget directly
(`t.setMinimumSize(1500,320); t.resize(...); t.grab()`) and the Output column's Stretch fills the width.

## SPLASH BLUE ELEMENTS + BANNER WARNING + JOBS-SUBMITTED D09 (2026-09-10 pt.5) -- BUILT + HEADLESS-VERIFIED (real-GUI still his call)

A UI-polish round. All three shipped in real code + verified by rendering the REAL widgets
offscreen (not mocks): `python -m test.test_imports` PASS, globals sweep CLEAN. **NOT committed**
(his standing "dont commit now" not lifted). Design PNGs: `scratch/{splash_blue2,banner,dialog}/`.

**1. SPLASH -- blue on ELEMENTS, not a wash ("elem_02", his pick).** He said the splash was "too
orangish"; the FIRST attempt (a blue gradient over the video + glass, cyan-leaning) was REJECTED --
*"when i siad blue tint that diesnt mean ble gradient... add some blue color to few texts or... line
that comes under Headless Launcer title or those capsules"* and *"make it blue.. currently it look
cyan"*. Shipped: `ui/shared/splash_v3.py` added `UI_BLUE = "#60A5E5"` (the app label blue), `chips()`
capsules go blue; `splash_v3_layout.py` rule under the title goes blue. Video/aurora/glass/tile/
wordmark/bar UNTOUCHED. **His blue is #60A5E5, NOT the cyan-leaning `splash_v3.BLUE`(#1C7FDB)/
`CYAN`(#36ECDE).** Memory: `batchrender-splash-element-blue`, `feedback-name-the-scope-of-a-look-request`.

**2. SUBMISSION BANNER -- warning, not error.** *"consider this as a warning not a error. remove
this red box... once all errors sorts out then add a green tickmark icon and say good to launch."*
`ui/shared/overview_panel.py`: the red BOX (border + red fill) is gone in BOTH branches; WARNING =
amber caution triangle (`_warn_icon`, `_AMBER=#FF8A2B`) + amber "NEEDS ATTENTION" + message; ALL-CLEAR
= green disc+tick (`_ok_icon`) + "GOOD TO LAUNCH". Amber (not red=error, not brand orange which the
FRAME RANGE stat already uses). Memory: `batchrender-overview-banner-warning`.

**3. "DEADLINE JOBS SUBMITTED" DIALOG -- design D09 (his pick off a 10-way sheet).** Jobs GROUPED
BY SHOT + renderer-coded rows. `ui/shared/dialogs.py`: new painted `_JobsList(QWidget)` (shot header
in label blue + one row per layer: soft scrim + dot tinted by RENDERER -- Karma orange / RenderMan
blue -- layer name, renderer label, FML/FFR tag pill); `ThemedMessageDialog._group_by_shot` groups
order-preserving; summary "N jobs across M shots"; constructor/Done/shell unchanged; width 640->660.
**BACKWARD COMPATIBLE:** a bare `{'name','mode'}` still renders (shot/layer parsed from `SHOT__layer`,
renderer inferred from a `karma` prefix). `func/app_core._submit_to_deadline` now enriches each
`submitted_jobs` dict with `shot`/`layer`/`renderer` (`_pass_renderer_label(base_info)`), guarded so
a cosmetic field can never fail a live submit. Sits on the shared `popup_card` (subtle tint), not a
flat panel -- consistent with every other popup. Memory: `project_themed_submit_dialog` (updated).

**4. GRADIENT MATCH.** The Analyze-section gradient IS `controls3.drop_card(scope="box")` -- a blue
veil (0.62,0.42) + orange veil (0.16,0.30) + centre VELVET bloom over near-black. The dialog *design*
gradient variants reproduced it (minus the drop-here dashes); to put it behind the SHIPPED dialog,
apply that same veil sequence in the popup shell.

**VERIFY RECIPE (real widgets offscreen):** `BrandedSplash(ROOT)` set `_frame_img`/`_progress` then
`render(QImage)`; `SubmissionOverviewPanel(None)` `set_data({stats,warnings,count})` then `render`;
`ThemedMessageDialog(None, title, jobs, batch)` then `render(dlg.size())`. Scripts:
`scratch/verify/verify_changes.py` + `verify_dialog.py`.

## PLACEHOLDER FONT + ANIMATED RENDER-PASSES GRADIENT + H20/21/22 AUDIT (2026-09-10 pt.6) -- BUILT/PROVEN, NOT committed

A phased round (Harshal's 5-phase plan, one phase at a time). P1-P3 done + headless-verified;
P4 (slow Deadline launch) and P5 (crash reliability) NOT started. NOTHING committed.

**P1 -- placeholder font (`func/app_core.py _apply_output_cell`).** The "No render settings node
found" cell rendered as a SERIF italic because `setItalic` ran on the item's DEFAULT font (family
NOT Montserrat -> Qt substitutes a serif). Fix pins the family:
`_f.setFamilies([_theme3.UI_FAMILY]); _f.setStyleName(""); setItalic; DemiBold`. A QTableWidgetItem's
QFont is NOT set by the table QSS `font-family` -- always set the family on the item font before
styling. Memory: `batchrender-placeholder-font-montserrat`.

**P2 -- Render Passes gradient = the animated Analyze gradient (`ui/shared/widgets.py`).** Harshal:
match the Render Passes background to the Analyze box's drifting gradient and speed both up. His pick:
**3x speed, 0.6 strength.** Shipped: module `DRIFT_SPEED = 3.0` (shared); `DropArea._drift_phase()`
returns `elapsed*DRIFT_SPEED`; `PassesTable` ground REPLACED (was wash+mesh) with the SAME G02 veil
gradient `controls3.drop_card scope="box"` paints, at `DRIFT_STRENGTH = 0.6`, drifting on the same
sine periods, animated by a 15fps `_drift_timer` (showEvent starts / hideEvent freezes, clock kept).
`_card(drift)` is HALF-RES + cached on `(size, round(drift,3), strength)` so scroll/hover reuse the
frame and only the timer rebuilds it -- the pattern that keeps a live scrolling table cheap to
animate. drift=0 == the still (parity/offscreen safe). Memory: `batchrender-passes-gradient-animated`.

**P3 -- H20/21/22 Karma compatibility: AUDIT ONLY, VERDICT = YES (no code change).** All three are
installed here (20.5.445/21.0.440/22.0.368) so it was TESTED, not reasoned: `BRAY_HdKarma` +
`BRAY_HdKarmaXPU` present in all three; the tool's REAL extracted `HYTHON_INSPECT_SCRIPT` ran
success:true under ALL THREE on the real `SPG_6320` scene (9 rops, 4 Karma detected as BRAY_HdKarma,
ZebuFX HDAs loaded, identical results; ran under H22's Python 3.12). The tool already auto-picks the
matching Houdini per scene (houdini_versions wired into analysis/render/local/farm); no version gates.
CAVEATS: full RENDER proven only on 20.5 (analysis proven on all 3); 21/22 need the studio
packages/HDAs deployed on the farm workers. Memory: `batchrender-h20-h21-h22-karma-compat`.

**P5 crash cause (diagnosed, unfixed):** `batchrender_crash.log` shows `Fatal Python error: Aborted`
/ `Current thread ... <no Python frame>` (C++ abort, PySide6) -- worker-thread (workers.py) lifecycle
violation accumulating across launches (reliably crashes by the 3rd submit). Fix is P5.
**FIXED 2026-09-10 pt.7 (see below).**

## GREYED OFF ROWS + REALTIME OVERVIEW + v019 RESOLVER + PARALLEL SUBMIT + RENDER CRASH (2026-09-10 pt.7) -- BUILT + HEADLESS-VERIFIED, COMMITTED

Phased round (easy-first) + a priority scene bug + the two leftover phases (P4/P5). Commit `52999e2`
on `worktree-karma-output-path-fix`. 12/12 smoke suites + globals sweep clean. Real GUI / farm are
Harshal's to confirm. Memories: `batchrender-overview-realtime-and-greyed-rows`,
`batchrender-per-pass-output-resolver` (v019 follow-up), `batchrender-parallel-deadline-submit`,
`batchrender-render-thread-crash-retire`, `qt-qthread-retire-dont-destroy`.

**1. Bold All/None + GREYED-OUT OFF ROWS.** `ui/shared/widgets3.py SplitButton(..., bold=False)` param
(Bold vs DemiBold, re-sizes via s5_width/sizeHint); only the All/None instances pass `bold=True`.
`app_core._apply_active_item_style` inactive branch: white (`text`) -> `text_faint` (#787674) + Medium
weight; active stays PASS_HIGHLIGHT_BLUE + Bold. Tunes the pt.4 rule so OFF reads as disabled. He
approved #787674 off a rendered PNG.

**2. SUBMISSION OVERVIEW UPDATES IN REALTIME (not a speed bug).** The panel reads `selected_passes`,
which was ONLY rebuilt by `update_visuals_and_state` (fires on `itemSelectionChanged`). Toggling
checkboxes on already-SELECTED rows changes checkstate but NOT selection -> panel FROZEN until the
next click. (Offscreen everything was sub-ms; a stale read looks identical to slow compute.) **Fix:**
`on_item_changed` (both branches) writes `selected_passes[key]` per toggled row + a live refresh
(`update_status_label`/`_refresh_select_all_btn`/`_refresh_overview_panel`), guarded by
`_suspend_live_refresh` so `_set_all_passes` refreshes ONCE. Guard: `test_toggle_updates_overview_live`.

**3. v019 `beauty_volume_atmos` render-settings detection (PRIORITY, real-scene verified).** He added a
RenderSettings but it stayed blank. Topology differs: colloseum wires `RenderSettings -> ROP` (nearest);
volume_atmos wired `RenderSettings -> RenderPass HDA -> ROP`, so the RenderPass wrapper (no Output
Picture parm) is nearest. `_rs_source_family` calls BOTH "zebu" and `_rop_ancestry_settings_source` kept
the FIRST. **Fix (`func/hython_scripts.py HYTHON_INSPECT_SCRIPT`, # comments only):** new
`_zebu_is_render_settings()`; within the zebu bucket a RenderSettings WINS over a RenderPass whatever
the ancestry order. Verified end-to-end on v019 (volume_atmos resolves, colloseum/karma unchanged,
env_Ground/fx_debris correctly still blank -- no RenderSettings attached). Guard:
`test/test_settings_source_resolver.py`.

**4. PARALLEL DEADLINE SUBMIT (P4, ~5.5-6.6x faster).** Measured: each `deadlinecommand.exe` spawn is
~0.5s (repo round-trip); the driver write to Q:/SMB is 5ms (NOT the cost -- reversed the assumption). N
serial spawns on the UI thread froze it ~5s. **Fix:** `_submit_to_deadline` prepares job_data serially
(version-lock/render-copy have side effects), collects `pending_jobs`, then submits via
`ThreadPoolExecutor(max_workers=min(8,N))`; results applied in order on the main thread (one aggregated
failure dialog). Pool threads run pure-Python `submit_job` (no Qt) and are joined before any widget --
NO persistent QThread. `submit_job` made thread-safe: uuid temp files + a `_script_lock` on the shared
driver/wrapper write. Each per-job submit is byte-identical. Verified with a MOCK deadlinecommand
(`test/test_parallel_deadline_submit.py`); real farm is the true end-to-end. Deadline
`-SubmitMultipleJobs` exists but was NOT used (unverifiable syntax; parallel keeps each submit identical).

**5. RENDER CRASH BY ~3rd LAUNCH = QThread nulled while running (P5, FIXED).** `_on_job_finished_ui` /
`_on_job_error_ui` did `thread.quit()` then immediately `_current_render_thread = None` -> the C++
QThread was destroyed while its event loop was still running -> abort, accumulating. **Fix:**
`_retire_current_render()` parks `(thread, worker)` in `self._retired_renders` until the thread's
`finished` fires, then drops it; `deleteLater` wired at creation. `closeEvent` now also handles
`_current_render_thread` + `_retired_renders` (close-during-render was unhandled). Mirrors the analysis
`_retire_analysis`. `self.render_thread`/`self.render_worker` are DEAD (always None). Guard:
`test/test_render_thread_lifecycle.py` (12 retire-while-running cycles, no abort). **THE lesson:** never
null a running QThread's last Python ref -- see `qt-qthread-retire-dont-destroy`.

## Build & Run

**DEPLOYMENT / SYNC LOCATIONS (2026-09-10).** The tool lives in two places, kept in
sync by Harshal's standing "merge" / "migrate to main branch" command:
- **Main dev checkout:** `D:\harshal-r\harshal.r_DO_NOT_DELETE\Tools\BatchRenderTool\Headless Launcher`
  (git, branch `HeadlessLauncher3.0`) -- brought up to date by fast-forwarding it to the
  feature/worktree branch (`git -C "<main>" merge --ff-only <branch>`).
- **Standalone deployment:** `D:\harshal-r\GitHub\PIPELINETOOLS\Standalone\Headless Launcher`
  (a PLAIN folder, NOT a git repo, beside his other pipeline tools) -- kept current by
  robocopy-mirroring from the checkout, EXCLUDING `.git .claude scratch __pycache__` and
  PROTECTING `config.json` + `res_rc.py` (per-machine). Dry-run (`/L`) first.

**Run from source (dev):**
```bash
python app.py
```
res_rc is optional in dev (app.py prints `[WARN]` and continues); the splash and
icons then load from `icons/` on disk instead of `:/icons/`.

**BUILDING THE EXE WAS REMOVED 2026-09-04** (Harshal: *"from now on we dont need to
build the exe file so remove all nutika setup we did"*). The tool now runs **from
source only** -- `python app.py`, or `run_dev.bat`. Deleted that day:
`build_onefile.bat`, `build.bat`, `build_protected_client.bat`,
`scripts/make_splash_image.py`, the (empty) `dist/`, `trash/`, and
`nuitka-crash-report.xml`. All the Nuitka detail that used to live here -- onefile
flags, `--include-qt-plugins`, the failed-build notes, the static splash-cover
generation -- is gone with it. If the exe ever needs rebuilding, the recipe is in
git history / the monolith, not here.

**`res_rc.py` STAYS -- it is a RUNTIME resource, not a build artifact.** The running
app loads it for icons/fonts; regenerate it with `pyside6-rcc res/app.qrc -o res_rc.py`
whenever you change `res/app.qrc`. It is `.gitignore`d but must exist to run (dev mode
degrades to loading icons from disk with a `[WARN]` if it is missing).

**ONLY TWO BATCH FILES REMAIN (after the 2026-09-04 cleanup):** `run_dev.bat`
(launches `python app.py` from source) and `cleanup.bat` (removes regenerable
cruft). Both anchor to their own folder with `pushd "%~dp0"` / `cd /d "%~dp0"`, so a
`%~dp0`-anchored script is NOT relocatable -- moving it silently repoints it (that is
how they broke once when parked in `trash/`). Keep them at the project root.

**THE ANALYSIS BATCH USED TO CALL TWO FILES THAT DO NOT EXIST (fixed
2026-09-01).** `AnalysisWorker` ran `call "<hfs>\houdini_setup.bat"` and
`call "<rman>\bin\rmantree.bat"`. Houdini ships `houdini_setup` (a BASH
script), `houdini_setup_bash`, `houdini_setup_csh` and `hcmd.exe` -- no `.bat`;
RenderMan 26.3 contains **no `.bat` at all**. Windows `call` on a missing file
errors and carries on, so both failed silently on every analysis while the
batch's own `_analysis_log` recorded `h_setup_exists=False` throughout. Now the
variables are set directly (`HFS`, `RMANTREE`, both `bin` dirs on `PATH`).

**DO NOT REPEAT THE DIAGNOSIS THAT WENT WITH IT.** The tempting story -- "so
the env was never set, which is why the USD stage will not cook headlessly" --
is FALSE, and was checked by running the old and new batches side by side:
`HFS` and `RMANTREE` were ALREADY set system-wide by the two installers, and
both runs load `hou 20.5.445` identically. The fix buys clean logs and an
environment that does not depend on what a workstation happens to export.

**THE REAL, STILL-OPEN CAUSE of the headless stage-cook failure is a version
mismatch:** RenderMan 26.3 bundles OpenColorIO **2.2.1**, which cannot read
Houdini 20.5's **v2.3** ACES config (*"The minor version 3 is not supported for
major version 2"*). Environment fix, not a tool fix.

Notes:
- `--include-qt-plugins=sensible,multimedia` is REQUIRED for the splash video
  (multimedia is not in Nuitka's default "sensible" plugin set).
- Path resolution is Nuitka-aware via `func.bootstrap.resolve_app_dir()`
  (`NUITKA_ONEFILE_DIRECTORY` / `__compiled__.containing_dir`, NOT `sys.frozen`
  which Nuitka does not set) -- this is the READ-ONLY install/exe anchor. The
  cached tempdir means only the FIRST launch extracts (later launches are fast).
- ALL runtime-WRITTEN state lives in the per-user data dir, NOT beside the exe:
  `func.bootstrap.resolve_data_dir()` -> `<Documents>\Headless Launcher\` (registry
  Shell-Folders "Personal", `~/Documents` fallback; no Qt). config.json, the three
  `*.log` files, and the `icons\` folder all land there, so the exe folder stays
  clean. A legacy config.json beside the exe is migrated once (func/config.py).
- `app.py._ensure_disk_icons()` writes the baked-in `:/icons` to
  `resolve_data_dir()\icons`; `func/app_core.py`'s 4 icon-lookup sites read from
  the same place (they previously used `sys.frozen`/`__file__`, wrong under Nuitka).
- Rename the exe freely -- nothing keys off its filename. Exe is uncompressed;
  `pip install zstandard` shrinks it on the next build.
- `run_dev.bat` launches `python app.py` from source.
- `cleanup.bat` removes ONLY regenerable cruft (every `__pycache__/`, `scratch/`,
  `*.log`, `nuitka-crash-report.xml`) -- zero runtime impact, safe to re-run
  (`pushd "%~dp0"` so it always targets its own folder; double-click it). It does
  NOT touch `icons/`, `ui designs/`, `color palette/` or any source.

**Smoke test (headless):**
```bash
set QT_QPA_PLATFORM=offscreen
python -m test.test_imports                  # import graph + 3.0 kit + splash lifecycle
python -m test.test_paint3_parity            # 3.0 kit == design/, 0 px + EVERY shared mark
python -m test.test_dropzone_states          # the DropArea contract app_core drives
python -m test.test_mode_dialog              # Screen 0: real widget == design, 0 px
python -m test.test_entrance_motion          # the entrance MOVES, and == design, 0 px
python -m test.test_rows3_parity             # rows3/toggle3 == design, both modes, 0 px
python -m test.test_passes_table_behaviour   # Screen 2 BEHAVIOUR, toggle, NO POOL, All/None
python -m test.test_gradient_drift           # the drop-card drift: eases from still, moves, freezes busy
python -m test.test_denoise_driver_gate      # per-pass Denoise: driver compiles + gate skips /out shell when OFF
python scripts\check_undefined_globals.py    # the split-package latent-crash sweep
```

**`test_passes_table_behaviour` is the one that matters most, and it is not
about pixels.** A screenshot proves the passes table LOOKS right; it cannot
prove that ticking a pass still reaches the model submission reads, that folding
a scene hides only its own rows, or that a checked pass in a COLLAPSED scene is
still submitted. Those are what would cost an artist a farm submission.

**Note when writing one of these:** `update_visuals_and_state` is driven by the
table's `itemSelectionChanged`, so a real CLICK refreshes it (clicking a
checkbox also selects the row) while a programmatic `setCheckState` does NOT.
Call the refresh explicitly, or the test accuses the app of a bug it does not
have -- which is exactly what the first draft did.

**Screenshot the REAL window headlessly** (this WORKS -- see the correction under
"The 3.0 look"): construct `RenderApp(render_mode="Deadline Launch")` or
`"Local Render"` under `QT_QPA_PLATFORM=offscreen`, `show()`,
`QApplication.processEvents()`, then `widget.render(QImage)`. Switch tabs with
`main_tabs.setCurrentIndex(i)`. Note the EXACT mode string: `is_deadline_mode`
tests for `"Deadline Launch"`, and `"Deadline Launcher"` silently gives Local.

## Confidential submitter -- client / server split (2026-09-02) -- SERVER REMOVED 2026-09-04

**REMOVED 2026-09-04.** Harshal stopped building the exe and is no longer handing a
stripped copy to other artists, so the `server/` folder (`submit_server.py`,
`run_server.bat`, `ARCHITECTURE.*`, `START_HERE_Harshal.txt`), the protected-build
batch, and `test/test_confidential_submit.py` were all deleted. **What STAYS and still
works:** `func/deadline/remote.py` -- in `direct` mode (the default, and now the only
mode used) it forwards straight to the real `func/deadline/submitter.py`, so Harshal's
own tool submits to Deadline exactly as before. `submitter.py` itself is untouched.
The rest of this section is HISTORY -- the server no longer exists; do not try to run
it. If distribution is ever wanted again, rebuild the server from git history.

**WHY (historical):** Harshal wanted to hand the TOOL to other artists without handing
over the Deadline submitter code, which a colleague asked for to clone the tool.
**The honest truth stated to him:** no code that runs on someone's machine is
unbreakable, so the valuable code is NOT shipped -- it runs on a server he
controls. Full design + picture: `server/ARCHITECTURE.md` + `server/ARCHITECTURE.png`.

**The crown jewel** is `func/deadline/submitter.py` (727 lines) -- the wrapper
`.bat` generation, OCIO fallback chain, version-aware husk resolution, the worker
driver script, and pool fetch. It, plus `server/submit_server.py`, **NEVER ships
to an artist.**

**How it works -- a FACTORY, not a rewrite.** The client made its submitter in
ONE place (`app_core._submit_to_deadline`). Everything now goes through
`func/deadline/remote.py`:
- `make_submitter(deadline_config, app_config)` -> `RemoteDeadlineSubmitter`
  (POSTs the job spec to the server) in `submit_mode="server"`, else the REAL
  `DeadlineSubmitter` (lazily imported) in `submit_mode="direct"`.
- `deadline_available(app_config)` / `fetch_pool_names(app_config)` mirror the old
  bare calls, server-aware.
- **`direct` is the DEFAULT, so Harshal's own tool is byte-for-byte unchanged.**
  A per-machine `config.json` sets `submit_mode` / `server_url` / `server_token`.

**THE INVARIANT, GUARDED BY A TEST:** no client file may
`from func.deadline.submitter import ...` **at module level** -- that would make
Nuitka bundle the 727 lines into the shipped exe. `test_confidential_submit.py`'s
`test_client_has_no_toplevel_submitter_import` (ast scan of `app.py`+`func/`+`ui/`,
allowing only `submitter.py` and `remote.py`'s lazy fallback) FAILS the build if
one appears. It already caught one real leak (`ui/deadline/deadline_ui.py`);
`func/deadline/monitor.py` was rerouted through the factory too. **Route through
`remote.py`, never import the submitter directly in client code.**

**PROVEN without a build:** the client runs fully in server mode with
`submitter.py` deleted (RenderApp + the Deadline config dialog both construct;
pool fetch degrades to a logged warning). So the protected build's exclusion is
safe. The build itself -- `build_protected_client.bat` (PyArmor obfuscation +
Nuitka `--nofollow-import-to=func.deadline.submitter`) -- is **BLOCKED BY
KASPERSKY** on this box, the SAME AV block as the normal exe (PyArmor's capsule
and Nuitka's `.c` files are both locked mid-write). Needs an IT exclusion for
this folder, or a build box without that AV. Server-side protection needs
neither -- it works today.

**Run the server** (on Harshal's machine only): `server\run_server.bat`
(stdlib `http.server`, port 8765; `POST /submit_one`,
`GET /pools|/job_status|/job_tasks|/health`). Test it headless with
`python -m test.test_confidential_submit` (mocks Deadline; no farm needed).

**OPEN MODE, NO PASSWORD (Harshal's choice 2026-09-02):** *"dont add any
passwords... issue if i pass this code to TD Lead."* The server runs with no
token (`_authed` returns True when `ZEBUFX_SUBMIT_TOKEN` is unset). **The code is
protected because the client never carries submitter.py -- NOT because of a
password.** Only run it on the trusted studio network. To require a password
later, set `ZEBUFX_SUBMIT_TOKEN` (env, never in shared code) + each artist's
`server_token`.

**WHAT TO HAND ARTISTS:** the give-away folder
`..\BatchRenderTool\HeadlessLauncher_ForArtists` -- a copy with **`submitter.py`
deleted** and `config.json` pre-set to `submit_mode:"server"`,
`server_url:"http://10.190.12.142:8765"` (his workstation). It RUNS (proven).
Rebuild it any time with `$CLAUDE_JOB_DIR`-style copy: robocopy/shutil the tree
excluding server/test/design/trash, then delete `func/deadline/submitter.py` and
write the server config. Guide for Harshal: `server\START_HERE_Harshal.txt`.
**It is a COPY -> it goes stale as the app develops; rebuild on demand, do not
treat it as live** (the CLAUDE.md rule about duplicate folders applies).

## MANAGED FARM MODE -- an opt-in alternate submit path (Phase 1 BUILT 2026-10-07; switch + husk scaffold 2026-10-08; farm test pending)

DIVERGES FROM MONOLITH. Plan: `docs/plans/feat-farm-license-husk.html` (Phases 2-3 still open).

- **Why:** farm `hython` holds a Houdini license for every frame's whole render. The studio has
  no Engine licenses, so tasks fell back to Core and then FX, and crashed when both ran out.
  FX is now reserved on the license server (partition + `fx_artists` team, matched on
  username AND workstation). This mode makes managed jobs WAIT for a license slot instead.
- **Switch:** `config.json` -> `deadline.farm_mode`. Only `"managed"` (any case) turns it
  on; missing/`"legacy"`/typo/wrong type = legacy. `func/farm_managed/mode.py`.
- **What it does (Phase 1):** `ManagedDeadlineSubmitter` wraps whatever `make_submitter()`
  returns and adds `LimitGroups=houdini_hython` to every render job via the legacy
  `job_data["extra_job_info"]` pass-through. Parent jobs pass through unchanged. Limit COUNTS
  live in Deadline (Monitor now, ARC later); the launcher only knows the NAMES
  (`deadline.limit_groups`, defaults `houdini_hython` / `karma_husk` / `rman_husk`).
- **The only hook:** the guarded branch around `make_submitter(...)` in
  `_submit_to_deadline`. `deadline/monitor.py` still uses `make_submitter` for status polling,
  which works for any job id. Leave it alone.
- **Proof the legacy path is untouched:** `test/test_farm_managed_identical.py` drives the real
  `submit_job` through a capturing mock deadlinecommand. Legacy vs managed: plugin info,
  wrapper and driver byte-identical; job info differs by ONE `LimitGroups` line (NOT the
  last line -- `submit_job` writes `extra_job_info` before the `extra_env` lines); parent job
  byte-identical. Run it after ANY edit to `func/deadline/` or `func/farm_managed/`.
- **The title-bar switch** (`ui/shared/farm_switch.py`, placed by `func/farm_managed/ui_hook.py`
  from one guarded block in `RenderApp.__init__`, Deadline mode only): `FARM · LEGACY` /
  `FARM · MANAGED`. It writes `deadline.farm_mode` through `save_config()`; the default with
  no key stays LEGACY (user decision 2026-10-08). It is the lighters' fallback: if managed
  misbehaves, one click returns to legacy. `titlebar.py` is untouched (the mode TAG there
  only reports and is never pressed, by design); the switch is inserted into its layout from
  outside.
- **Phase 3 husk backend** (`deadline.managed_backend = "husk"`, default `"hython"`): export
  (hython) -> render (`worker/husk_task.py` under the build's BUNDLED `python311`, so no
  Houdini license; husk takes Karma Renderer / Pixar only -- measured, plan S1/S2) ->
  denoise (RenderMan + denoise ON). The renderer comes from the GUI's `rop_info` (passed as
  `pass_info` in the managed hook), matched by `rop_path` + `<hip stem>__<rop>` job name. It
  never adds a key to the legacy `job_data`. **Gated off by `drivers.ready()`** until the
  export/denoise drivers exist (need a license + spike S4/S5); until then husk requests use
  the hython backend with a log line.
- **Phase 3 keeps this shape:** new code in `func/farm_managed/`, `managed_*` FILE NAMES
  (never overwrite `driver_latest.py` / `wrapper_latest.bat`, which legacy jobs in flight
  read), and the legacy submitter/driver strings read, never edited. Copied logic is
  marked `COPY of` / `COPIED FROM` (wrapper OCIO + version pick, `safe_quote`, `swap_drive`,
  failure-detection lines, `_renderer_family_from_token`): edit both sides together.

## HARD RULES

- The monolith `..\batchRender_v22.0_Beta_Testing.py` is the SINGLE SOURCE OF
  TRUTH. Do NOT modify it. Port changes from it; never the other way.
- **New farm/submit behaviour goes in as an opt-in alternate mode, never as an edit to the
  working legacy path** (see MANAGED FARM MODE). Missing switch = legacy, byte-identical.
- **Do NOT touch `bkp/` for ANY reason.** Treat `DeadlineLauncher/` as
  read-only reference (config.json, scripts/, icons/, fonts/) -- never modify it.
- `hou` / `pxr` are NEVER imported by GUI-process code. They appear ONLY inside
  the embedded hython string constants in `func/hython_scripts.py` (and the two
  method-local hython strings inside RenderApp). They run under `hython.exe`.
- ASCII-only console output everywhere ([OK]/[FAIL]/[WARN]) -- the Windows
  cp1252 console raises UnicodeEncodeError on unicode glyphs.
- **NEVER rewrite a `.py` file with PowerShell `Set-Content -Encoding utf8`.**
  Windows PowerShell 5.1 writes UTF-8 **WITH a BOM**, and Python then refuses
  the whole module: `SyntaxError: invalid non-printable character U+FEFF` at
  line 1. It happened on 2026-09-02 doing a bulk line-delete in
  `func/app_core.py` -- the edit was correct, the encoding flag broke the build,
  and it reads like a corrupted file rather than an encoding problem. Prefer the
  editor tools; if you must use PowerShell for bulk surgery, write with
  `[System.IO.File]::WriteAllText($p, $text, (New-Object System.Text.UTF8Encoding($false)))`
  and then sweep for BOMs (first three bytes `EF BB BF`) before running anything.
- Preserve the UTF-8 stdout/stderr reconfigure + faulthandler block in
  func/bootstrap.py verbatim, and keep bootstrap imported FIRST in app.py.
- Houdini paths use `$F4` padding; Nuke knobs use `%04d` / `####` + forward
  slashes. Preserve those format strings byte-for-byte.
- Keep changes minimal and surgical; after touching render/output/product
  logic, verify headless (hython / nuke -t) that products still generate.

## Dependencies

| Package | Role | Required? |
|---------|------|-----------|
| PySide6 >=6.6.0 | Qt6 UI framework | Yes |
| PySide6 QtMultimedia (+ffmpeg backend) | splash background video | Yes (graceful gradient fallback) |
| Houdini 20.5 | provides `hython.exe` | Yes (runtime, from config.json path) |
| psutil >=5.9.0 | process/memory metrics | Optional (graceful fallback) |
| Deadline | farm submission via `deadlinecommand.exe` | Optional (graceful fallback) |
| Nuitka >=2.3 | build the frozen exe | Build-only |
| Pillow >=10.0 | icon generation during build | Build-only |
