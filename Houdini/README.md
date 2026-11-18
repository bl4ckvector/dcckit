# DCCKIT — Houdini

`{DCCKIT_ROOT}/Houdini` is handed to Houdini as a `HOUDINI_PATH` entry by the TARS
launch seam. Houdini then **auto-discovers** everything a standard HOUDINI_PATH entry
exposes — no dispatcher needed (unlike Nuke), because Houdini already searches the
conventional subdirs:

- `MainMenu*.xml`        → menus in the menu bar
- `toolbar/*.shelf`      → shelves
- `python3.11libs/`      → `pythonrc.py` at interpreter start
- `scripts/456.py`       → run on every scene load
- `packages/*.json`      → HDA / package definitions

Drop each Houdini tool in as its own folder (e.g. `CommonTools/`, `FXTools/`) laid
out the Houdini-standard way, so the files above sit where Houdini looks.

**Department gating** (the Maya `shelf_policy` equivalent) is read from
`TARS_DEPARTMENT` by a tool's own startup script when it needs to scope what loads.
The context the session launched in arrives on the `TARS_*` environment the launcher
set (`TARS_SHOW`, `TARS_DEPARTMENT`, `TARS_JOB`, …).
