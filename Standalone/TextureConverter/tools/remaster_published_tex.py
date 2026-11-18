"""
remaster_published_tex.py
-------------------------
Rewrite already-published .tex maps as mipmapped, compressed textures.

Why
---
Maps published before the ``-pattern single`` fix carry
``tiles (type tiledesc): single level`` and ``compression: none``. Without a mip
pyramid RenderMan reads full-resolution texels at every shading sample no matter
how small the object is on screen, and PxrTexture's max-resolution controls (the
Max Texture Resolution parms on the ZebuFX render-settings HDA) do nothing.
Fixing the converter only helps the *next* publish -- everything already on the
share needs this pass.

Pixel values are never altered. The OCIO transform is deliberately NOT re-run:
the published map has already been through it, so a second pass would
double-transform every non-COL map. Only the container changes.

Displacement and bump are the exception
---------------------------------------
ZDISP/DISP/BUMP encode high-frequency geometric detail as a narrow band around a
neutral midpoint, and mip filtering averages that detail back toward the midpoint
-- which reads as displacement silently switching off. They are written
single-level (still compressed); see GEOMETRIC_MAP_TOKENS in func/converter.py.

Because an earlier run of this tool mipmapped everything indiscriminately, a
geometric map found *with* a pyramid is converted back rather than skipped. That
repair is lossless: mip 0 survives untouched and ZIP is lossless, so the rebuilt
single-level file is bit-identical to what the original was.

Hardlinks -- read this before running
-------------------------------------
The texture pipeline dedups aggressively with hardlinks. One physical file
typically backs six or more paths::

    publish/lookdev/{variant}/v001/textures/{map}.tex   <- historical publish
    publish/lookdev/{variant}/v002/textures/{map}.tex   <- what renders now
    publish/texture/{variant}/v005/{map}.tex
    publish/texture/{variant}/latest/{map}.tex
    texture/release/{variant}/v005/{map}.tex
    texture/release/{variant}/latest/{map}.tex

Two consequences drive this script's design:

1. Never write in place. Opening a shared file and writing into it mutates every
   one of those paths at once, silently rewriting historical published versions.
   This script always writes a sibling temp file and atomically replaces.
2. Replacing at one path only fixes that path -- os.replace breaks the link and
   the other five keep the old inode. So each inode is converted once and the
   result is re-linked across every path that shared it, preserving the dedup.

Note that ``st_nlink`` reads as 1 over SMB and cannot be trusted; grouping is
done on ``(st_dev, st_ino)``, which is reliable.

Manifests are left alone
------------------------
``texture_manifest.json`` records the SHA-256 of the artist's *local* source at
release time, and delta detection compares local-vs-manifest. Rewriting those
hashes would make the next release think every map changed and re-copy the lot.
The manifests therefore go untouched and a ``remaster_log.json`` is written
beside each converted version folder instead.

Usage
-----
    # survey only, nothing written (default)
    python remaster_published_tex.py --root Q:/METAL/projects/Pipeline/Production charScorpion

    # convert for real
    python remaster_published_tex.py --root ... charScorpion --apply

    # everything in the show, 8 at a time
    python remaster_published_tex.py --root ... --all --apply --jobs 8
"""
from __future__ import annotations

import argparse
import json
import os
import stat
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Iterable, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402
import OpenImageIO as oiio  # noqa: E402

from func import converter  # noqa: E402

LOG_FILENAME = "remaster_log.json"


# ── Discovery ─────────────────────────────────────────────────────────────────

def asset_tex_dirs(production_root: Path, asset: str) -> list[Path]:
    """
    Canonical directories holding published .tex for one asset.

    Derived from the known layout rather than a recursive scan of the share:
    only the variant and version levels are listed, and only under these three
    roots.
    """
    base = production_root / "Assets" / asset
    roots = [
        base / "publish" / "lookdev",   # {variant}/{version}/textures
        base / "publish" / "texture",   # {variant}/{version}
        base / "texture" / "release",   # {variant}/{version}
    ]

    dirs: list[Path] = []
    for root in roots:
        if not root.is_dir():
            continue
        is_lookdev = root.name == "lookdev"
        for variant in root.iterdir():
            if not variant.is_dir() or variant.name == "master":
                continue
            for version in variant.iterdir():
                if not version.is_dir():
                    continue
                target = version / "textures" if is_lookdev else version
                if target.is_dir():
                    dirs.append(target)
    return dirs


def list_assets(production_root: Path) -> list[str]:
    assets = production_root / "Assets"
    if not assets.is_dir():
        return []
    return sorted(d.name for d in assets.iterdir() if d.is_dir())


# ── Grouping by inode ─────────────────────────────────────────────────────────

def group_by_inode(dirs: Iterable[Path]) -> dict[tuple, list[Path]]:
    """Map (st_dev, st_ino) -> every checked path backed by that physical file."""
    groups: dict[tuple, list[Path]] = {}
    for d in dirs:
        for entry in sorted(d.glob("*.tex")):
            try:
                st = entry.stat()
            except OSError as exc:
                print(f"  [skip] cannot stat {entry}: {exc}")
                continue
            groups.setdefault((st.st_dev, st.st_ino), []).append(entry)
    return groups


# ── Verification ──────────────────────────────────────────────────────────────

def _read_level0(path: Path) -> Optional[np.ndarray]:
    inp = oiio.ImageInput.open(str(path))
    if inp is None:
        return None
    try:
        inp.seek_subimage(0, 0)
        spec = inp.spec()
        px = np.array(inp.read_image(format=oiio.FLOAT))
        return px.reshape(spec.height, spec.width, spec.nchannels)
    finally:
        inp.close()


def verify_identical(src: Path, dst: Path, want_mips: bool) -> tuple[bool, str]:
    """
    Confirm the output is pixel-identical to the source at mip 0 and ended up in
    the intended mip state -- a pyramid for filtered maps, a single level for
    displacement and bump.
    """
    levels = converter.tex_mip_levels(str(dst))
    if want_mips and levels < 2:
        return False, f"output has {levels} mip level(s), expected a pyramid"
    if not want_mips and levels != 1:
        return False, f"output has {levels} mip level(s), expected single level"
    a, b = _read_level0(src), _read_level0(dst)
    if a is None or b is None:
        return False, "could not read pixels back for comparison"
    if a.shape != b.shape:
        return False, f"shape changed {a.shape} -> {b.shape}"
    delta = float(np.abs(a - b).max())
    if delta != 0.0:
        return False, f"pixel values changed (max abs diff {delta})"
    return True, "identical"


# ── Safe replacement ──────────────────────────────────────────────────────────

def _clear_readonly(path: Path) -> None:
    try:
        mode = path.stat().st_mode
        if not mode & stat.S_IWRITE:
            path.chmod(mode | stat.S_IWRITE)
    except OSError:
        pass


def _replace_with_retry(tmp: Path, dst: Path, retries: int = 5, delay: float = 0.4) -> None:
    """os.replace, tolerating read-only flags and transient DCC locks."""
    for attempt in range(retries):
        try:
            _clear_readonly(dst)
            os.replace(tmp, dst)
            return
        except PermissionError:
            if attempt == retries - 1:
                raise
            time.sleep(delay)


def _relink(source_of_truth: Path, target: Path) -> str:
    """
    Point target at the same physical file as source_of_truth.

    Links to a temp name first, then replaces, so target is never briefly
    missing if this dies partway.
    """
    tmp = target.with_suffix(target.suffix + ".relink")
    if tmp.exists():
        _clear_readonly(tmp)
        tmp.unlink()
    try:
        os.link(source_of_truth, tmp)
        method = "hardlink"
    except OSError:
        import shutil
        shutil.copy2(source_of_truth, tmp)
        method = "copy"
    _replace_with_retry(tmp, target)
    return method


# ── Per-group work ────────────────────────────────────────────────────────────

def process_group(
    paths: list[Path],
    compression: str,
    apply_changes: bool,
    verify: bool,
) -> dict:
    """Convert one physical file and re-link it across every path sharing it."""
    primary = paths[0]
    before = primary.stat().st_size
    result = {
        "primary": str(primary),
        "linked_paths": [str(p) for p in paths],
        "size_before": before,
        "size_after": None,
        "status": "pending",
        "detail": "",
    }

    profile = converter.read_tex_profile(str(primary))
    if profile is None:
        result["status"] = "failed"
        result["detail"] = "could not open to read profile"
        return result

    # Displacement and bump must end up single-level; everything else mipmapped.
    # A geometric map that was mipmapped by an earlier run of this tool is
    # converted back -- that is the repair path, not a no-op.
    geometric = converter.is_geometric_map(primary.name)
    want_mips = not geometric
    has_mips = profile["mip_levels"] >= 2
    compressed = profile["compression"] not in ("none", "")
    result["kind"] = "geometric" if geometric else "filtered"

    if has_mips == want_mips and compressed:
        result["status"] = "skipped"
        result["detail"] = (
            f"already correct ({profile['mip_levels']} level(s), "
            f"{profile['compression']})"
        )
        result["size_after"] = before
        return result

    if has_mips and not want_mips:
        action = "de-mip (repair)"
    elif want_mips and not has_mips:
        action = "add mips"
    else:
        action = "recompress"
    result["action"] = action

    if not apply_changes:
        result["status"] = "would-convert"
        result["detail"] = f"{action}; {len(paths)} linked path(s)"
        return result

    tmp = primary.with_suffix(primary.suffix + ".remaster")
    try:
        if tmp.exists():
            _clear_readonly(tmp)
            tmp.unlink()

        if not converter.remaster_tex(str(primary), str(tmp), compression=compression):
            result["status"] = "failed"
            result["detail"] = "txmake failed"
            return result

        if verify:
            ok, why = verify_identical(primary, tmp, want_mips)
            if not ok:
                result["status"] = "failed"
                result["detail"] = f"verification failed: {why}"
                _clear_readonly(tmp)
                tmp.unlink(missing_ok=True)
                return result

        result["size_after"] = tmp.stat().st_size

        # Replace at the primary path, then re-point every other path at the
        # new inode so the dedup that existed before is preserved.
        _replace_with_retry(tmp, primary)
        methods = set()
        for other in paths[1:]:
            methods.add(_relink(primary, other))

        result["status"] = "converted"
        result["detail"] = (
            f"{action}; relinked {len(paths) - 1} path(s) "
            f"via {'/'.join(sorted(methods)) or 'n/a'}"
        )
        return result

    except Exception as exc:  # noqa: BLE001 - one bad map must not kill the batch
        result["status"] = "failed"
        result["detail"] = f"{type(exc).__name__}: {exc}"
        if tmp.exists():
            try:
                _clear_readonly(tmp)
                tmp.unlink()
            except OSError:
                pass
        return result


# ── Reporting ─────────────────────────────────────────────────────────────────

def human(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024:
            return f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} PB"


def write_log(production_root: Path, asset: str, results: list[dict]) -> Path:
    log_dir = production_root / "Assets" / asset / "publish"
    log_dir.mkdir(parents=True, exist_ok=True)
    path = log_dir / LOG_FILENAME
    payload = {
        "asset": asset,
        "remastered_at": datetime.now().strftime("%d-%m-%Y %H:%M:%S"),
        "remastered_by": os.getenv("USERNAME") or os.getenv("USER") or "unknown",
        "mip_pattern": converter.MIP_PATTERN,
        "note": "Container-only rewrite: mip pyramid + compression added, pixel "
                "values unchanged, OCIO not re-applied. texture_manifest.json "
                "hashes intentionally left as-is (they describe the local source).",
        "entries": results,
    }
    with open(path, "w") as fh:
        json.dump(payload, fh, indent=4)
    return path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("assets", nargs="*", help="asset names; omit with --all")
    ap.add_argument("--root", required=True,
                    help=r"production root, e.g. Q:/METAL/projects/Pipeline/Production")
    ap.add_argument("--all", action="store_true", help="every asset under Assets/")
    ap.add_argument("--apply", action="store_true",
                    help="actually write; without this the run is a survey only")
    ap.add_argument("--compression", default=converter.DEFAULT_TEX_COMPRESSION,
                    help=f"txmake compression (default: {converter.DEFAULT_TEX_COMPRESSION})")
    ap.add_argument("--jobs", type=int, default=4, help="parallel conversions (default: 4)")
    ap.add_argument("--no-verify", action="store_true",
                    help="skip the pixel-identity check (faster, not recommended)")
    args = ap.parse_args(argv)

    production_root = Path(args.root)
    if not production_root.is_dir():
        print(f"Error: --root does not exist: {production_root}")
        return 2

    assets = list_assets(production_root) if args.all else args.assets
    if not assets:
        print("Error: name at least one asset, or pass --all.")
        return 2

    if not args.apply:
        print(">>> DRY RUN - nothing will be written. Add --apply to convert.\n")

    grand_before = grand_after = 0
    grand_counts = {"converted": 0, "skipped": 0, "failed": 0, "would-convert": 0}

    for asset in assets:
        dirs = asset_tex_dirs(production_root, asset)
        if not dirs:
            print(f"[{asset}] no published texture directories found - skipping")
            continue

        groups = group_by_inode(dirs)
        if not groups:
            print(f"[{asset}] no .tex files found - skipping")
            continue

        print(f"[{asset}] {len(groups)} unique file(s) across {len(dirs)} directory(ies)")

        with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
            results = list(pool.map(
                lambda paths: process_group(paths, args.compression,
                                            args.apply, not args.no_verify),
                groups.values(),
            ))

        before = sum(r["size_before"] for r in results)
        after = sum(r["size_after"] or r["size_before"] for r in results)
        counts: dict[str, int] = {}
        for r in results:
            counts[r["status"]] = counts.get(r["status"], 0) + 1
            grand_counts[r["status"]] = grand_counts.get(r["status"], 0) + 1

        for r in results:
            if r["status"] == "failed":
                print(f"    FAILED  {Path(r['primary']).name}: {r['detail']}")

        summary = ", ".join(f"{k}={v}" for k, v in sorted(counts.items()))
        if args.apply:
            saved = before - after
            pct = (saved / before * 100) if before else 0
            print(f"    {summary} | {human(before)} -> {human(after)} "
                  f"(saved {human(saved)}, {pct:.1f}%)")
            log = write_log(production_root, asset, results)
            print(f"    log: {log}")
        else:
            print(f"    {summary} | {human(before)} currently on disk")

        grand_before += before
        grand_after += after

    print("\n" + "=" * 70)
    print("TOTAL  " + ", ".join(f"{k}={v}" for k, v in sorted(grand_counts.items()) if v))
    if args.apply:
        saved = grand_before - grand_after
        pct = (saved / grand_before * 100) if grand_before else 0
        print(f"       {human(grand_before)} -> {human(grand_after)} "
              f"(saved {human(saved)}, {pct:.1f}%)")
    else:
        print(f"       {human(grand_before)} of .tex inspected")
        print("       re-run with --apply to convert")
    return 0 if not grand_counts.get("failed") else 1


if __name__ == "__main__":
    sys.exit(main())
