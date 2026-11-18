"""Deploy DCCKIT to the workstation (Phase-A interim: a plain copy / zip to C:\\).

    python bin/deploy.py                      # copy -> C:\\tars\\dcckit
    python bin/deploy.py --target D:/x/dcckit # copy -> a chosen root
    python bin/deploy.py --zip dcckit.zip     # build a deployable zip instead
    python bin/deploy.py --dry-run            # list what would be delivered

The TARS launcher then points ``TARS_DCCKIT_ROOT`` at the delivered root and the DCC
bootstrap seam adds ``{root}/{Maya,Houdini,Nuke}`` to each DCC's discovery path. This
is the bridge until the rez track delivers DCCKIT as per-show frozen packages.
"""
from __future__ import annotations

import argparse
import os
import shutil
import sys
import zipfile
from pathlib import Path
from typing import Iterator

#: Repo root (bin/ -> ..).
REPO_ROOT = Path(__file__).resolve().parents[1]

#: Default workstation install root (mirrors C:\\tars\\plugins etc.).
DEFAULT_TARGET = r"C:\tars\dcckit"

#: Dirs never shipped to a workstation -- source control, test/dev scaffolding,
#: caches, and build output (so a zip written in-tree never sweeps itself in).
_EXCLUDE_DIRS = {".git", "__pycache__", "tests", "bin", "rez",
                 ".pytest_cache", ".ruff_cache", ".mypy_cache", ".github",
                 "_out", "_reztest", "build", "dist"}
_EXCLUDE_SUFFIXES = (".pyc", ".pyo", ".zip")


def iter_files(src: Path) -> Iterator[Path]:
    """Every shippable file under ``src`` (absolute), excluded dirs/suffixes pruned."""
    for dirpath, dirnames, filenames in os.walk(src):
        dirnames[:] = [d for d in dirnames if d not in _EXCLUDE_DIRS]
        for name in filenames:
            if name.endswith(_EXCLUDE_SUFFIXES):
                continue
            yield Path(dirpath) / name


def deploy(src: Path, target: Path, dry_run: bool = False) -> int:
    """Copy the shippable tree from ``src`` to ``target``. Returns the file count."""
    count = 0
    for path in iter_files(src):
        rel = path.relative_to(src)
        dest = target / rel
        if not dry_run:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, dest)
        count += 1
    return count


def make_zip(src: Path, zip_path: Path, dry_run: bool = False) -> int:
    """Pack the shippable tree into ``zip_path`` (rel paths). Returns the file count."""
    count = 0
    if not dry_run:
        zip_path.parent.mkdir(parents=True, exist_ok=True)
        zf = zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED)
    try:
        for path in iter_files(src):
            if not dry_run:
                zf.write(path, path.relative_to(src).as_posix())
            count += 1
    finally:
        if not dry_run:
            zf.close()
    return count


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Deploy DCCKIT to a workstation.")
    ap.add_argument("--target", default=DEFAULT_TARGET,
                    help="install root to copy into (default: %s)" % DEFAULT_TARGET)
    ap.add_argument("--zip", metavar="PATH", help="build a zip at PATH instead of copying")
    ap.add_argument("--dry-run", action="store_true", help="list the work, deliver nothing")
    args = ap.parse_args(argv)

    if args.zip:
        dest = Path(args.zip)
        n = make_zip(REPO_ROOT, dest, args.dry_run)
        print("%s %d files -> %s" % ("Would pack" if args.dry_run else "Packed", n, dest))
    else:
        dest = Path(args.target)
        n = deploy(REPO_ROOT, dest, args.dry_run)
        print("%s %d files -> %s" % ("Would copy" if args.dry_run else "Copied", n, dest))
    return 0


if __name__ == "__main__":
    sys.exit(main())
