"""
packager.py
-----------
Core logic for the ZebuFX Asset Delivery Packager.

Builds a self-contained, relocatable delivery package for an asset+variant so it
can be handed to an outside (RenderMan) vendor:

    {out}/{asset}_{variant}/
        {asset}_{variant}.usd     <- flattened master (geo + materials + bindings)
        textures/                 <- every texture tile, copied (UDIM expanded)
        setup_textures.py/.bat    <- vendor-side one-click absolute-path fixup
        DELIVERY_README.txt
        package_manifest.json

Why flatten?
    The published lookdev layer is `over`-only (no geometry) and the asset master
    composes model + lookdev (+ variant sets). Flattening the *variant master*
    collapses everything into one renderable layer whose only external
    dependencies are textures — which we then localize next to it.

Why manual UDIM collection?
    USD's UsdUtils dependency walker / usdz packager do NOT expand `<udim>` tile
    patterns (they report them "unresolved"), so they would silently drop every
    UDIM map. We glob the tiles ourselves, exactly like the release pipeline.

Why a setup script?
    USD does not anchor a relative asset path containing a `<udim>`/`<UDIM>`
    token, and RenderMan in our stack needs absolute UDIM paths to render. The
    delivered USD ships with portable *relative* `textures/...` paths; if the
    vendor's resolver can't anchor them, they run setup_textures.bat once and it
    rewrites the paths to absolute at wherever the package now lives.
"""

from __future__ import annotations

import datetime
import glob
import json
import os
import shutil
import sys
from pathlib import Path

try:
    from pxr import Usd, Sdf
except ImportError:  # pragma: no cover - guarded for non-USD pythons
    sys.exit(
        "[AssetPackager] FATAL: the 'pxr' (USD) module is not available.\n"
        "  Run this tool with a USD-enabled Python, e.g.:\n"
        "    Q:/METAL/softwares/ProgramFiles/python/python.exe -m src.cli ...\n"
        "  or Houdini's hython."
    )

# Texture file extensions we localize. .tex/.tx are RenderMan-baked maps.
IMAGE_EXTS = {
    ".tex", ".tx", ".exr", ".png", ".jpg", ".jpeg", ".tif", ".tiff",
    ".hdr", ".rat", ".ptex", ".bmp", ".tga",
}

# UDIM / frame tokens that mark a multi-tile texture pattern.
UDIM_TOKENS = ("<udim>", "<UDIM>", "%(UDIM)d", "<f>", "<F>", "<frame>")


# ── Path helpers ──────────────────────────────────────────────────────────────

def _norm(p: str) -> str:
    return str(p).replace("\\", "/")


def _is_udim(p: str) -> bool:
    return any(tok in p for tok in UDIM_TOKENS)


def _expand_tiles(abs_path: str) -> list[str]:
    """Return the concrete tile files for a (possibly UDIM) absolute path.

    A UDIM pattern is globbed; a plain path is returned if it exists.
    """
    p = _norm(abs_path)
    if _is_udim(p):
        gl = p
        for tok in UDIM_TOKENS:
            gl = gl.replace(tok, "*")
        return sorted(glob.glob(gl))
    return [p] if os.path.exists(p) else []


# ── Tile transfer (hardlink-first) ────────────────────────────────────────────

def _transfer_all(pairs: list[tuple[str, str]], mode: str, log, on_done=None) -> str:
    """Transfer (src, dst) file pairs into the package.

    'auto'     : hardlink when src and dst share a volume (instant, no bytes
                 moved — the win for same-share Q:->Q: deliveries); fall back to
                 a threaded byte-copy across volumes.
    'hardlink' : require hardlinks; error if the destination is cross-volume.
    'copy'     : always byte-copy (threaded).

    ``on_done(src)``, if given, is called once per finished file — from the
    copy threads, so it must be thread-safe. Used for progress reporting.

    Returns the method actually used: 'hardlink', 'copy', or 'none'.
    """
    if not pairs:
        return "none"
    done_cb = on_done or (lambda _src: None)

    def _fresh(dst: str) -> None:
        # os.link refuses an existing dst; clearing it keeps re-runs idempotent.
        # Removing a hardlink never touches the source inode's data.
        if os.path.exists(dst):
            os.remove(dst)

    if mode in ("auto", "hardlink"):
        src0, dst0 = pairs[0]
        _fresh(dst0)
        try:
            os.link(src0, dst0)
        except OSError as exc:
            if mode == "hardlink":
                raise RuntimeError(
                    "--copy-mode hardlink requested but the destination is not on "
                    f"the same volume as the source ({exc}). Pick an --out on the "
                    "same drive as the textures, or use --copy-mode copy."
                )
            log(f"[transfer] hardlink unavailable ({exc}); using threaded copy")
        else:
            done_cb(src0)
            linked = 1
            for s, d in pairs[1:]:
                _fresh(d)
                try:
                    os.link(s, d)
                except OSError:
                    shutil.copy2(s, d)   # rare: a tile on a different volume
                done_cb(s)
                linked += 1
                if linked % 100 == 0:
                    log(f"  ... {linked} tiles linked")
            return "hardlink"

    # Byte copy, parallelised — the bottleneck is network throughput, not CPU.
    from concurrent.futures import ThreadPoolExecutor
    done = {"n": 0}

    def _cp(pair):
        _fresh(pair[1])
        shutil.copy2(pair[0], pair[1])
        done_cb(pair[0])
        done["n"] += 1
        if done["n"] % 25 == 0:
            log(f"  ... {done['n']} tiles copied")

    with ThreadPoolExecutor(max_workers=16) as ex:
        list(ex.map(_cp, pairs))
    return "copy"


def _make_zip(out_dir: Path, zip_path: Path, log) -> str:
    """Zip the package folder into a single archive (ZIP_STORED — .tex barely
    compress, so we skip CPU-heavy compression and just bundle). Reads each file
    once; zip64 handles multi-GB archives. Returns the zip path as a string."""
    import zipfile

    files = [p for p in out_dir.rglob("*") if p.is_file() and p.resolve() != zip_path.resolve()]
    log(f"[zip] bundling {len(files)} file(s) -> {zip_path.name}")
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_STORED, allowZip64=True) as zf:
        for i, p in enumerate(files, 1):
            zf.write(p, arcname=p.relative_to(out_dir).as_posix())
            if i % 100 == 0:
                log(f"  ... {i} files zipped")
    log(f"[zip] wrote {zip_path}")
    return str(zip_path)


# ── Sdf layer asset-attribute traversal ───────────────────────────────────────

def _iter_asset_attrs(layer: "Sdf.Layer"):
    """Yield every AttributeSpec in the layer holding Asset/AssetArray defaults."""
    stack = list(layer.pseudoRoot.nameChildren.values())
    while stack:
        ps = stack.pop()
        for prop in ps.properties.values():
            if isinstance(prop, Sdf.AttributeSpec) and prop.default is not None:
                if prop.typeName in (Sdf.ValueTypeNames.Asset,
                                     Sdf.ValueTypeNames.AssetArray):
                    yield prop
        stack.extend(ps.nameChildren.values())


def collect_texture_paths(layer: "Sdf.Layer") -> list[str]:
    """Ordered, de-duplicated list of authored texture asset paths in the layer."""
    out: list[str] = []
    seen: set[str] = set()
    for prop in _iter_asset_attrs(layer):
        if prop.typeName == Sdf.ValueTypeNames.AssetArray:
            items = list(prop.default)
        else:
            items = [prop.default]
        for ap in items:
            p = getattr(ap, "path", "") or ""
            if not p or p in seen:
                continue
            if Path(p).suffix.lower() in IMAGE_EXTS:
                seen.add(p)
                out.append(p)
    return out


def rewrite_paths(layer: "Sdf.Layer", remap: dict[str, str]) -> int:
    """Apply an old->new asset-path remap across the layer. Returns count changed."""
    n = 0
    with Sdf.ChangeBlock():
        for prop in _iter_asset_attrs(layer):
            if prop.typeName == Sdf.ValueTypeNames.Asset:
                new = remap.get(prop.default.path)
                if new:
                    prop.default = Sdf.AssetPath(new)
                    n += 1
            else:
                arr = []
                changed = False
                for ap in prop.default:
                    new = remap.get(ap.path)
                    if new:
                        arr.append(Sdf.AssetPath(new))
                        changed = True
                        n += 1
                    else:
                        arr.append(ap)
                if changed:
                    prop.default = arr
    return n


# ── Master resolution & variant selection ─────────────────────────────────────

def resolve_master(
    projects_root: str,
    project: str,
    asset: str,
    variant: str,
    explicit_master: str | None = None,
) -> Path:
    """Locate the variant master USD for an asset, or honour an explicit path."""
    if explicit_master:
        m = Path(explicit_master)
        if not m.exists():
            raise FileNotFoundError(f"--master not found: {m}")
        return m

    asset_root = Path(projects_root) / project / "Production" / "Assets" / asset
    master_dir = asset_root / "publish" / "master"
    candidates = [
        master_dir / f"{asset}_{variant}_master.usda",
        master_dir / f"{asset}_master.usda",
    ]
    for c in candidates:
        if c.exists():
            return c
    raise FileNotFoundError(
        f"No master USD found for {asset}/{variant}. Looked for:\n  "
        + "\n  ".join(str(c) for c in candidates)
    )


def _select_variant(stage: "Usd.Stage", variant: str) -> None:
    """Best-effort: pin any variant set that offers `variant` (e.g. lookdevVariant).

    The per-variant master is usually already pinned, so this is typically a
    no-op — but it makes the generic `{asset}_master.usda` input work too.
    """
    dp = stage.GetDefaultPrim()
    prims = [dp] if dp else list(stage.GetPseudoRoot().GetChildren())
    for prim in prims:
        if not prim:
            continue
        vsets = prim.GetVariantSets()
        for name in vsets.GetNames():
            vs = vsets.GetVariantSet(name)
            if variant in vs.GetVariantNames():
                vs.SetVariantSelection(variant)
                print(f"[package] variant set '{name}' -> '{variant}'")


# ── Generated package files ───────────────────────────────────────────────────

_SETUP_SCRIPT = '''\
"""
setup_textures.py  (generated by ZebuFX Asset Delivery Packager)
----------------------------------------------------------------
Rewrites this package's USD texture paths between RELATIVE (portable) and
ABSOLUTE (guaranteed to render). Run it with a USD-enabled Python — Houdini's
hython is easiest:

    hython setup_textures.py            # -> absolute (recommended before render)
    hython setup_textures.py --relative # -> relative (before moving the package)

USD does not anchor relative <udim> texture paths, so if textures appear missing
in your renderer, run this with no arguments to make them absolute in place.
"""
import os, sys
try:
    from pxr import Sdf
except ImportError:
    sys.exit("Run with a USD python (hython) — 'pxr' not found.")

HERE = os.path.dirname(os.path.abspath(__file__)).replace("\\\\", "/")
USD_FILE = os.path.join(HERE, "%(usd_name)s").replace("\\\\", "/")
TO_RELATIVE = "--relative" in sys.argv

layer = Sdf.Layer.FindOrOpen(USD_FILE)
if not layer:
    sys.exit("Could not open " + USD_FILE)

def convert(p):
    if not p:
        return None
    n = p.replace("\\\\", "/")
    if TO_RELATIVE:
        prefix = HERE + "/textures/"
        if n.startswith(prefix):
            return "textures/" + n[len(prefix):]
    else:
        if n.startswith("textures/"):
            return HERE + "/" + n
    return None

count = 0
stack = list(layer.pseudoRoot.nameChildren.values())
with Sdf.ChangeBlock():
    while stack:
        ps = stack.pop()
        for prop in ps.properties.values():
            if isinstance(prop, Sdf.AttributeSpec) and prop.default is not None:
                if prop.typeName == Sdf.ValueTypeNames.Asset:
                    new = convert(prop.default.path)
                    if new:
                        prop.default = Sdf.AssetPath(new); count += 1
                elif prop.typeName == Sdf.ValueTypeNames.AssetArray:
                    arr = []; ch = False
                    for ap in prop.default:
                        nw = convert(ap.path)
                        if nw:
                            arr.append(Sdf.AssetPath(nw)); ch = True; count += 1
                        else:
                            arr.append(ap)
                    if ch:
                        prop.default = arr
        stack.extend(ps.nameChildren.values())
layer.Save()
mode = "relative" if TO_RELATIVE else "absolute"
print("[setup_textures] rewrote %%d texture path(s) to %%s -> %%s" %% (count, mode, USD_FILE))
'''

_SETUP_BAT = '''\
@echo off
REM Make this package's textures resolve. Tries hython, then python.
setlocal
set HERE=%~dp0
where hython >nul 2>nul && (hython "%HERE%setup_textures.py" %* & goto :done)
where python >nul 2>nul && (python "%HERE%setup_textures.py" %* & goto :done)
echo Could not find hython or python on PATH. Run setup_textures.py with a USD python.
:done
endlocal
pause
'''


def _write_setup(out_dir: Path, usd_name: str) -> None:
    (out_dir / "setup_textures.py").write_text(
        _SETUP_SCRIPT % {"usd_name": usd_name}, encoding="utf-8"
    )
    (out_dir / "setup_textures.bat").write_text(_SETUP_BAT, encoding="utf-8")


def _write_readme(out_dir: Path, asset: str, variant: str, master: Path,
                  tex_patterns: int, tiles: int, missing: list[str]) -> None:
    lines = [
        f"ZebuFX delivery package — {asset} / {variant}",
        "=" * 60,
        "",
        "CONTENTS",
        f"  {asset}_{variant}.usd   Flattened asset (geometry + RenderMan materials).",
        "  textures/               All texture tiles (.tex), UDIM-expanded.",
        "  setup_textures.bat      One-click texture path fixup (see below).",
        "",
        "HOW TO USE",
        f"  1. Unzip anywhere.",
        f"  2. Open {asset}_{variant}.usd in your DCC (Houdini/Solaris, Katana, usdview).",
        "  3. Render with RenderMan. Materials are PxrSurface; textures are .tex.",
        "",
        "IF TEXTURES APPEAR MISSING",
        "  USD cannot anchor relative <udim> paths in some resolvers. Just run:",
        "      setup_textures.bat",
        "  It rewrites the texture paths to absolute at this folder's location.",
        "  To move the package afterwards, run:  setup_textures.bat --relative",
        "",
        "NOTES",
        "  - Renderer: RenderMan (textures are pre-baked .tex; no conversion needed).",
        f"  - Texture channels: {tex_patterns}   Tiles copied: {tiles}",
    ]
    if missing:
        lines += ["", f"  WARNING: {len(missing)} texture pattern(s) could not be"
                  " resolved at packaging time and were NOT included:"]
        lines += [f"    - {m}" for m in missing]
    lines += ["", f"  Built from: {master}",
              f"  Built on:   {datetime.datetime.now():%Y-%m-%d %H:%M:%S}", ""]
    (out_dir / "DELIVERY_README.txt").write_text("\n".join(lines), encoding="utf-8")


# ── Main entry ────────────────────────────────────────────────────────────────

def package_asset(
    master: str | Path,
    out_root: str | Path,
    asset: str,
    variant: str,
    relative: bool = True,
    copy_mode: str = "auto",
    make_zip: bool = False,
    verbose: bool = True,
) -> dict:
    """Build the delivery package. Returns a summary dict (also written as manifest)."""
    master = Path(master)
    out_dir = Path(out_root) / f"{asset}_{variant}"
    tex_dir = out_dir / "textures"
    out_dir.mkdir(parents=True, exist_ok=True)
    tex_dir.mkdir(exist_ok=True)

    def log(msg):
        if verbose:
            print(msg)

    log(f"[package] master : {master}")
    log(f"[package] output : {out_dir}")

    # 1) open, pin variant, flatten to a single self-contained layer
    stage = Usd.Stage.Open(str(master))
    if not stage:
        raise RuntimeError(f"Could not open stage: {master}")
    _select_variant(stage, variant)
    log("[package] flattening composed stage ...")
    flat = stage.Flatten()

    # 2) collect texture patterns from the flattened layer
    patterns = collect_texture_paths(flat)
    log(f"[package] {len(patterns)} texture channel(s) referenced")
    master_dir = _norm(master.parent)

    remap: dict[str, str] = {}
    seen: set[str] = set()                  # basenames queued (dedup)
    pairs: list[tuple[str, str]] = []       # (src, dst)
    missing: list[str] = []

    # 3) resolve every tile (UDIM-aware), queue the transfer, build the remap
    for pat in patterns:
        ap = _norm(pat)
        if not os.path.isabs(ap):
            ap = f"{master_dir}/{ap}"
        tiles = _expand_tiles(ap)
        if not tiles:
            missing.append(pat)
            log(f"  [MISSING] {pat}")
            continue
        for t in tiles:
            bn = os.path.basename(t)
            if bn not in seen:
                seen.add(bn)
                pairs.append((t, str(tex_dir / bn)))
        base = os.path.basename(pat)
        remap[pat] = f"textures/{base}" if relative else _norm(tex_dir / base)

    # 4) transfer tiles: hardlink on the same volume (instant), else threaded copy
    transfer_method = _transfer_all(pairs, copy_mode, log)
    tiles_total = len(pairs)
    log(f"[package] {tiles_total} tile(s) into textures/ via {transfer_method}")

    # 4) rewrite paths in the flattened layer and export the delivery USD
    changed = rewrite_paths(flat, remap)
    out_usd = out_dir / f"{asset}_{variant}.usd"
    flat.Export(str(out_usd))
    log(f"[package] wrote {out_usd}  ({changed} path(s) repointed, "
        f"{'relative' if relative else 'absolute'})")

    # 5) generated helper files
    _write_setup(out_dir, out_usd.name)
    _write_readme(out_dir, asset, variant, master, len(patterns), tiles_total, missing)

    # 6) verify every texture resolves from inside the package
    unresolved = verify_package(out_usd, out_dir)

    summary = {
        "asset": asset,
        "variant": variant,
        "source_master": str(master),
        "delivery_usd": str(out_usd),
        "texture_channels": len(patterns),
        "tiles_copied": tiles_total,
        "transfer_method": transfer_method,
        "paths_repointed": changed,
        "path_mode": "relative" if relative else "absolute",
        "missing_at_build": missing,
        "unresolved_after_build": unresolved,
        "zip": None,
        "built_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "built_by": os.getenv("USERNAME") or os.getenv("USER") or "unknown",
    }
    (out_dir / "package_manifest.json").write_text(
        json.dumps(summary, indent=4), encoding="utf-8"
    )

    # 7) optional single-archive artifact for portals that want one .zip.
    #    Reads each map once (through hardlinks if used → real bytes), zip64.
    if make_zip:
        zip_path = Path(out_root) / f"{asset}_{variant}.zip"
        summary["zip"] = _make_zip(out_dir, zip_path, log)

    log("")
    log("[package] DONE")
    log(f"  textures : {tiles_total} tile(s) via {transfer_method}")
    if summary["zip"]:
        log(f"  zip      : {summary['zip']}")
    if missing:
        log(f"  MISSING at build : {len(missing)} (see DELIVERY_README.txt)")
    if unresolved:
        log(f"  UNRESOLVED after build : {len(unresolved)}  <-- investigate")
    else:
        log("  verification : all textures resolve inside the package  OK")
    return summary


def verify_package(out_usd: str | Path, out_dir: str | Path) -> list[str]:
    """Re-open the delivered USD and confirm every texture pattern resolves
    within the package. Returns the list of patterns that do NOT resolve."""
    layer = Sdf.Layer.FindOrOpen(str(out_usd))
    if not layer:
        return ["<could not open delivered USD>"]
    out_dir = _norm(out_dir)
    bad = []
    for pat in collect_texture_paths(layer):
        ap = pat if os.path.isabs(pat) else f"{out_dir}/{_norm(pat)}"
        if not _expand_tiles(ap):
            bad.append(pat)
    return bad
