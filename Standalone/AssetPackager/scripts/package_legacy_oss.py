"""
package_legacy_oss.py
---------------------
One-off delivery packager for OSS-era assets that predate the master-file
workflow. Run it INSTEAD of AssetPackager (the tool) for these assets.

Why the tool can't do it
========================
AssetPackager's ``resolve_master()`` opens ``publish/master/{asset}_{variant}_master.usda``
and flattens it. For OSS that master exists but is unusable:

1. It sublayers ONLY the lookdev chain -- there is no model sublayer, so the
   flattened result is materials bound to nothing. (The model reference lives in
   an orphan ``*_master_sub.usda`` that nothing composes.)
2. Every ``publish/`` layer in the chain is a stub that sublayers a hardcoded
   absolute ``Q:\\METAL\\...`` path. OSS now lives on ``Z:``, so the chain
   resolves to nothing on any current workstation.
3. The lookdev layer declares ``metersPerUnit = 1`` while the model declares
   ``0.01``. Lookdev is the stronger sublayer, so a naive compose delivers the
   asset at 100x scale.

What this script does instead
=============================
It skips ``publish/`` entirely and composes the two ``release/`` layers itself:

    root layer  (authored here: defaultPrim + stage metrics from the MODEL)
      [0] lookdev/release/AvA/vNNN/{asset}_lookdev.usda   <- overs + materials
      [1] model/release/AvA/vNNN/{asset}_model.usd        <- geometry

then flattens, localizes textures, and writes the same package layout the tool
produces (delivery USD + textures/ + setup_textures + README + manifest), so a
vendor cannot tell the difference.

Texture handling deviates from the tool in two deliberate ways
==============================================================
* ``--remap-root Q:=Z:`` rewrites drive roots at resolve time. The OSS lookdev
  layers bake absolute ``Q:`` texture paths (Tony) or relative ones (Ahuja);
  this normalizes both without touching a single production file.
* ``<UDIM>`` expands to ``[0-9][0-9][0-9][0-9]``, not ``*``. The tool's ``*``
  silently swallows neighbouring channels -- ``NORM_<UDIM>.exr`` globs up
  ``NORM_Dent_Ext_1001.exr``, ``NORM_BOMB_1001.exr``, ... -- which hides genuinely
  dangling channels and bloats the package. Strict globbing surfaces them.

Both OSS assets DO have dangling channels (see --dry-run). Nothing is
substituted for them unless you pass ``--tex-fallback``.

Usage
=====
    # See what would ship, copy nothing (do this first):
    python scripts/package_legacy_oss.py --dry-run

    # Package both assets:
    python scripts/package_legacy_oss.py --out Z:/METAL/deliveries

    # One asset, fill dangling channels from older texture publishes, zip it:
    python scripts/package_legacy_oss.py --asset vhclMIG21Tony \
        --out Z:/METAL/deliveries --tex-fallback --zip

Needs a USD-enabled Python (system python with usd-core, or hython).
"""

from __future__ import annotations

import argparse
import datetime
import glob
import json
import os
import re
import sys
from pathlib import Path

# Reuse the tool's primitives -- this script only replaces master resolution and
# texture path resolution. Everything downstream is the shipping code path.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.packager import (  # noqa: E402
    UDIM_TOKENS,
    _make_zip,
    _norm,
    _transfer_all,
    _write_setup,
    collect_texture_paths,
    rewrite_paths,
)

from pxr import Sdf, Usd, UsdGeom  # noqa: E402


# ── The two legacy assets ─────────────────────────────────────────────────────
#
# Versions are pinned, not auto-latest: these are archived shots being delivered,
# and "whatever is newest today" is not a reproducible delivery. The pins are the
# versions the (broken) publish chain pointed at, traced by hand:
#   publish/master/*_AvA_master.usda
#     -> publish/lookdev/master/*_AvA_lookdev_master.usda
#       -> publish/lookdev/AvA/v021/*_lookdev.usda
#         -> lookdev/release/AvA/vNNN/*_lookdev.usda   <- the real layer
#   publish/model/AvA/vNNN/*_model.usda
#     -> model/release/AvA/vNNN/*_model.usd            <- the real layer

PROJECT = "OSS"
PROJECTS_ROOT = r"Z:\METAL\projects"

ASSETS = {
    "vhclMIG21Ahuja": {
        "variant": "AvA",
        "lookdev_release": "v042",
        "model_release": "v010",
    },
    "vhclMIG21Tony": {
        "variant": "AvA",
        "lookdev_release": "v028",
        "model_release": "v013",
    },
}

# Drive-root rewrites applied to texture paths at resolve time. OSS moved Q: -> Z:
# after these layers were authored.
DEFAULT_REMAP = {"Q:/": "Z:/"}

# Strict UDIM tile pattern. Frame tokens are not used by OSS lookdev.
_UDIM_GLOB = "[0-9][0-9][0-9][0-9]"


# ── Path resolution ───────────────────────────────────────────────────────────

def asset_root(asset: str) -> Path:
    return Path(PROJECTS_ROOT) / PROJECT / "Production" / "Assets" / asset


def source_layers(asset: str, cfg: dict) -> tuple[Path, Path]:
    """Return (lookdev_layer, model_layer), both verified to exist."""
    root = asset_root(asset)
    lookdev = root / "lookdev" / "release" / cfg["variant"] / cfg["lookdev_release"] / f"{asset}_lookdev.usda"
    model = root / "model" / "release" / cfg["variant"] / cfg["model_release"] / f"{asset}_model.usd"
    for label, p in (("lookdev", lookdev), ("model", model)):
        if not p.exists():
            raise FileNotFoundError(f"{asset}: {label} release layer not found: {p}")
    return lookdev, model


def apply_remap(path: str, remap: dict[str, str]) -> str:
    """Normalize separators, then apply drive-root rewrites (case-insensitive)."""
    p = _norm(path)
    for old, new in remap.items():
        if p[: len(old)].lower() == old.lower():
            return new + p[len(old):]
    return p


def expand_tiles_strict(abs_path: str) -> list[str]:
    """Concrete tiles for a (possibly UDIM) absolute path, digits-only glob.

    Deliberately stricter than packager._expand_tiles -- see module docstring.
    """
    p = _norm(abs_path)
    if any(tok in p for tok in UDIM_TOKENS):
        g = p
        for tok in UDIM_TOKENS:
            g = g.replace(tok, _UDIM_GLOB)
        return sorted(glob.glob(g))
    return [p] if os.path.exists(p) else []


def fallback_tiles(pattern: str, asset: str, cfg: dict, log) -> tuple[list[str], str | None]:
    """Hunt a dangling channel in older texture publishes / the release folder.

    Two OSS-specific repairs, both logged:
      * the reference points at a texture version that no longer carries the
        channel -- walk sibling versions newest-first
      * the reference is missing the separator before the token
        (``Emission<UDIM>.exr`` on disk is ``Emission_<UDIM>.exr``)

    Returns (tiles, where_found, delivered_name) -- ([], None, None) when
    nothing matches. ``delivered_name`` is the basename pattern the tiles were
    actually found under; it differs from the authored one on a separator repair
    and MUST be what the delivery USD points at, or the repaired channel ships
    dangling.
    """
    base = os.path.basename(pattern)
    names = [base]
    m = re.match(r"^(.*?)(<[uU][dD][iI][mM]>)(.*)$", base)
    if m and not m.group(1).endswith("_"):
        names.append(f"{m.group(1)}_{m.group(2)}{m.group(3)}")

    root = asset_root(asset)
    search_dirs: list[Path] = []
    for stem in (root / "publish" / "texture" / cfg["variant"],
                 root / "texture" / "release" / cfg["variant"]):
        if stem.is_dir():
            # newest version first
            for ver in sorted((d for d in stem.iterdir() if d.is_dir()), reverse=True):
                search_dirs += [ver / "exr", ver]

    for d in search_dirs:
        for name in names:
            tiles = expand_tiles_strict(str(d / name))
            if tiles:
                note = f"{d} (as {name})" if name != base else str(d)
                log(f"  [FALLBACK] {base}  ->  {note}  [{len(tiles)} tile(s)]")
                return tiles, note, name
    return [], None, None


# ── Master composition ────────────────────────────────────────────────────────

def build_master(asset: str, cfg: dict, out_dir: Path, log) -> tuple[Usd.Stage, Path]:
    """Compose lookdev-over-model into a root layer written next to the package.

    The root layer is saved (not anonymous) so the delivery is reproducible and
    auditable: it records exactly which two release layers were composed.
    """
    lookdev, model = source_layers(asset, cfg)

    # Stage metrics come from the MODEL layer. The lookdev layer claims
    # metersPerUnit=1 and outranks the model as the stronger sublayer, which
    # would deliver the asset at 100x. Authoring the metrics on the root layer
    # beats every sublayer opinion -- this is what the old master did too.
    model_stage = Usd.Stage.Open(str(model))
    mpu = UsdGeom.GetStageMetersPerUnit(model_stage)
    up = UsdGeom.GetStageUpAxis(model_stage)
    log(f"[master] stage metrics from model: metersPerUnit={mpu} upAxis={up}")

    master_path = out_dir / f"_composed_master_{asset}.usda"
    root = Sdf.Layer.CreateNew(str(master_path))
    root.subLayerPaths = [_norm(lookdev), _norm(model)]   # [0] = strongest
    root.defaultPrim = asset
    root.documentation = (
        f"Composed by package_legacy_oss.py on {datetime.datetime.now():%Y-%m-%d %H:%M:%S}. "
        f"OSS predates the master-file workflow; publish/master/ is unusable "
        f"(lookdev-only chain over dead Q: paths). Sublayers are release layers."
    )
    root.Save()

    stage = Usd.Stage.Open(root)
    UsdGeom.SetStageMetersPerUnit(stage, mpu)
    UsdGeom.SetStageUpAxis(stage, up)
    root.Save()

    log(f"[master] lookdev : {lookdev}")
    log(f"[master] model   : {model}")
    log(f"[master] wrote   : {master_path}")
    return stage, master_path


def sanity_check(stage: Usd.Stage, log) -> dict:
    """Confirm the compose actually bound materials to geometry."""
    from pxr import UsdShade
    meshes = bound = 0
    mats: set[str] = set()
    for prim in stage.Traverse():
        if prim.GetTypeName() == "Mesh":
            meshes += 1
            mat = UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial()[0]
            if mat:
                bound += 1
                mats.add(mat.GetPath().pathString)
    log(f"[check] {meshes} mesh(es), {bound} bound to {len(mats)} material(s)")
    if meshes == 0:
        raise RuntimeError("composed stage has no meshes -- model layer did not compose")
    if bound == 0:
        raise RuntimeError("composed stage has no material bindings -- lookdev did not compose")
    return {"meshes": meshes, "meshes_bound": bound, "materials": len(mats)}


# ── Packaging ─────────────────────────────────────────────────────────────────

def package(asset: str, cfg: dict, out_root: Path, remap: dict[str, str],
            relative: bool, copy_mode: str, make_zip: bool,
            tex_fallback: bool, dry_run: bool, log) -> dict:
    variant = cfg["variant"]
    out_dir = out_root / f"{asset}_{variant}"
    tex_dir = out_dir / "textures"
    if not dry_run:
        tex_dir.mkdir(parents=True, exist_ok=True)
    else:
        out_dir.mkdir(parents=True, exist_ok=True)   # only the composed master lands here

    log("")
    log("=" * 74)
    log(f"  {asset} / {variant}")
    log("=" * 74)

    stage, master_path = build_master(asset, cfg, out_dir, log)
    stats = sanity_check(stage, log)

    log("[package] flattening composed stage ...")
    flat = stage.Flatten()

    patterns = collect_texture_paths(flat)
    log(f"[package] {len(patterns)} texture channel(s) referenced")

    remapped = 0
    resolved: dict[str, list[str]] = {}
    delivered_name: dict[str, str] = {}   # pattern -> basename used inside textures/
    missing: list[str] = []
    substitutions: dict[str, str] = {}

    for pat in patterns:
        ap = apply_remap(pat, remap)
        if ap != _norm(pat):
            remapped += 1
        tiles = expand_tiles_strict(ap)
        delivered_name[pat] = os.path.basename(ap)
        if not tiles and tex_fallback:
            tiles, where, name = fallback_tiles(ap, asset, cfg, log)
            if where:
                substitutions[pat] = where
                delivered_name[pat] = name
        if tiles:
            resolved[pat] = tiles
        else:
            missing.append(pat)
            log(f"  [MISSING] {os.path.basename(pat)}")

    if remapped:
        log(f"[package] {remapped} path(s) drive-remapped ({', '.join(f'{k}->{v}' for k, v in remap.items())})")

    # Queue transfers (dedup by basename) and build the old->new remap. Missing
    # channels are ALSO repointed into textures/ so no Q:/Z: studio path leaks
    # into the delivered USD -- they simply resolve to nothing, as they already do.
    seen: set[str] = set()
    pairs: list[tuple[str, str]] = []
    path_remap: dict[str, str] = {}
    total_bytes = 0
    for pat in patterns:
        for t in resolved.get(pat, []):
            bn = os.path.basename(t)
            if bn not in seen:
                seen.add(bn)
                pairs.append((t, str(tex_dir / bn)))
                total_bytes += os.path.getsize(t)
        base = delivered_name[pat]
        path_remap[pat] = f"textures/{base}" if relative else _norm(tex_dir / base)

    log(f"[package] {len(pairs)} tile(s), {total_bytes / 2**30:.2f} GiB")

    if dry_run:
        log("[package] DRY RUN -- no tiles copied, no delivery USD written")
        _report_missing(missing, log)
        return {
            "asset": asset, "variant": variant, "dry_run": True,
            "texture_channels": len(patterns), "tiles": len(pairs),
            "bytes": total_bytes, "missing": missing, **stats,
        }

    transfer_method = _transfer_all(pairs, copy_mode, log)
    log(f"[package] {len(pairs)} tile(s) into textures/ via {transfer_method}")

    changed = rewrite_paths(flat, path_remap)
    out_usd = out_dir / f"{asset}_{variant}.usd"
    flat.Export(str(out_usd))
    log(f"[package] wrote {out_usd}  ({changed} path(s) repointed, "
        f"{'relative' if relative else 'absolute'})")

    _write_setup(out_dir, out_usd.name)
    _write_readme(out_dir, asset, cfg, master_path, len(patterns), len(pairs),
                  missing, substitutions, stats)

    unresolved = _verify_strict(out_usd, out_dir)

    summary = {
        "asset": asset,
        "variant": variant,
        "project": PROJECT,
        "legacy_compose": True,
        "source_lookdev": str(source_layers(asset, cfg)[0]),
        "source_model": str(source_layers(asset, cfg)[1]),
        "composed_master": str(master_path),
        "delivery_usd": str(out_usd),
        "stage_metrics_from": "model release layer",
        "drive_remap": remap,
        "udim_glob": _UDIM_GLOB,
        "texture_channels": len(patterns),
        "tiles_copied": len(pairs),
        "bytes_copied": total_bytes,
        "transfer_method": transfer_method,
        "paths_repointed": changed,
        "path_mode": "relative" if relative else "absolute",
        "missing_at_build": missing,
        "texture_substitutions": substitutions,
        "unresolved_after_build": unresolved,
        "zip": None,
        "built_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "built_by": os.getenv("USERNAME") or os.getenv("USER") or "unknown",
        **stats,
    }
    (out_dir / "package_manifest.json").write_text(json.dumps(summary, indent=4), encoding="utf-8")

    if make_zip:
        summary["zip"] = _make_zip(out_dir, out_root / f"{asset}_{variant}.zip", log)

    log("")
    log(f"[package] DONE  {asset}_{variant}")
    log(f"  textures : {len(pairs)} tile(s), {total_bytes / 2**30:.2f} GiB via {transfer_method}")
    _report_missing(missing, log)
    if unresolved:
        log(f"  UNRESOLVED after build : {len(unresolved)}")
    elif not missing:
        log("  verification : all textures resolve inside the package  OK")
    return summary


def _report_missing(missing: list[str], log) -> None:
    if not missing:
        return
    log(f"  MISSING channels : {len(missing)}  (delivered as dangling refs)")
    for m in missing:
        log(f"    - {os.path.basename(m)}")
    log("  -> re-run with --tex-fallback to source these from older texture publishes")


def _verify_strict(out_usd: Path, out_dir: Path) -> list[str]:
    layer = Sdf.Layer.FindOrOpen(str(out_usd))
    if not layer:
        return ["<could not open delivered USD>"]
    bad = []
    for pat in collect_texture_paths(layer):
        ap = pat if os.path.isabs(pat) else f"{_norm(out_dir)}/{_norm(pat)}"
        if not expand_tiles_strict(ap):
            bad.append(pat)
    return bad


def _write_readme(out_dir: Path, asset: str, cfg: dict, master: Path, channels: int,
                  tiles: int, missing: list[str], subs: dict[str, str], stats: dict) -> None:
    variant = cfg["variant"]
    lookdev, model = source_layers(asset, cfg)
    lines = [
        f"ZebuFX delivery package - {asset} / {variant}   (project {PROJECT})",
        "=" * 70,
        "",
        "CONTENTS",
        f"  {asset}_{variant}.usd   Flattened asset (geometry + MaterialX/Karma materials).",
        "  textures/               All texture tiles (.exr), UDIM-expanded.",
        "  setup_textures.bat      One-click texture path fixup (see below).",
        "",
        "HOW TO USE",
        "  1. Unzip anywhere.",
        f"  2. Open {asset}_{variant}.usd in your DCC (Houdini/Solaris, usdview).",
        "  3. Materials are MaterialX (ND_standard_surface) authored for Karma;",
        "     textures are linear .exr, UDIM-tiled.",
        "",
        "IF TEXTURES APPEAR MISSING",
        "  USD cannot anchor relative <UDIM> paths in some resolvers. Run:",
        "      setup_textures.bat",
        "  To move the package afterwards:  setup_textures.bat --relative",
        "",
        "CONTENT",
        f"  Meshes            : {stats['meshes']}  ({stats['meshes_bound']} with a bound material)",
        f"  Materials         : {stats['materials']}",
        f"  Texture channels  : {channels}",
        f"  Tiles included    : {tiles}",
        "",
        "PROVENANCE (legacy compose)",
        "  This asset predates the studio master-file workflow, so the delivery was",
        "  composed directly from the two published release layers:",
        f"    lookdev : {lookdev}",
        f"    model   : {model}",
        f"    master  : {master.name} (written alongside this package)",
        "  Stage metrics (metersPerUnit / upAxis) were taken from the model layer.",
    ]
    if subs:
        lines += ["", f"  TEXTURE SUBSTITUTIONS ({len(subs)}) - channel was missing at the",
                  "  referenced version and was sourced from an older publish:"]
        lines += [f"    - {os.path.basename(k)}  <-  {v}" for k, v in subs.items()]
    if missing:
        lines += ["", f"  WARNING: {len(missing)} texture channel(s) do not exist anywhere",
                  "  in the asset and are NOT included. They will render as missing:"]
        lines += [f"    - {os.path.basename(m)}" for m in missing]
    lines += ["", f"  Built on: {datetime.datetime.now():%Y-%m-%d %H:%M:%S}", ""]
    (out_dir / "DELIVERY_README.txt").write_text("\n".join(lines), encoding="utf-8")


# ── CLI ───────────────────────────────────────────────────────────────────────

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="package-legacy-oss",
        description="Package pre-master-workflow OSS assets for vendor delivery.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("--asset", action="append", choices=sorted(ASSETS),
                   help="Asset to package (repeatable; default: both)")
    p.add_argument("--out", help="Output root; a {asset}_{variant}/ folder is created inside. "
                                 "Required unless --dry-run.")
    p.add_argument("--dry-run", action="store_true",
                   help="Compose, verify and count textures; copy nothing")
    p.add_argument("--tex-fallback", action="store_true",
                   help="Source dangling texture channels from older texture publishes "
                        "(every substitution is logged and recorded in the manifest)")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--relative", dest="relative", action="store_true", default=True,
                      help="Author relative texture paths (default; portable)")
    mode.add_argument("--absolute", dest="relative", action="store_false",
                      help="Author absolute texture paths baked to the output location")
    p.add_argument("--copy-mode", choices=("auto", "hardlink", "copy"), default="auto",
                   help="auto = hardlink on same volume else copy (default)")
    p.add_argument("--remap-root", action="append", metavar="OLD=NEW",
                   help="Drive-root rewrite for texture paths (default: Q:/=Z:/)")
    p.add_argument("--zip", dest="make_zip", action="store_true",
                   help="Also produce a single {asset}_{variant}.zip")
    p.add_argument("-q", "--quiet", action="store_true")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if not args.dry_run and not args.out:
        print("[legacy] ERROR: --out is required (or pass --dry-run).", file=sys.stderr)
        return 2

    remap = DEFAULT_REMAP
    if args.remap_root:
        remap = {}
        for item in args.remap_root:
            if "=" not in item:
                print(f"[legacy] ERROR: --remap-root expects OLD=NEW, got {item!r}", file=sys.stderr)
                return 2
            old, new = item.split("=", 1)
            remap[_norm(old).rstrip("/") + "/"] = _norm(new).rstrip("/") + "/"

    out_root = Path(args.out) if args.out else Path(
        os.getenv("TEMP", ".")) / "oss_legacy_dryrun"
    out_root.mkdir(parents=True, exist_ok=True)

    def log(msg):
        if not args.quiet:
            print(msg, flush=True)

    targets = args.asset or sorted(ASSETS)
    summaries = []
    failed = False
    for asset in targets:
        try:
            summaries.append(package(
                asset, ASSETS[asset], out_root, remap,
                relative=args.relative, copy_mode=args.copy_mode,
                make_zip=args.make_zip, tex_fallback=args.tex_fallback,
                dry_run=args.dry_run, log=log,
            ))
        except Exception as exc:  # noqa: BLE001 - one bad asset must not stop the other
            failed = True
            log(f"[legacy] FAILED {asset}: {exc}")
            import traceback
            log(traceback.format_exc())

    log("")
    log("=" * 74)
    for s in summaries:
        tag = "DRY RUN" if s.get("dry_run") else s.get("transfer_method", "")
        log(f"  {s['asset']}_{s['variant']}: {s.get('tiles', s.get('tiles_copied', 0))} tile(s), "
            f"{s.get('bytes', s.get('bytes_copied', 0)) / 2**30:.2f} GiB, "
            f"{len(s.get('missing', s.get('missing_at_build', [])))} missing channel(s)  [{tag}]")

    if failed:
        return 2
    if any(s.get("missing", s.get("missing_at_build")) for s in summaries):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
