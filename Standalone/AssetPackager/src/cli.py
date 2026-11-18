"""
cli.py
------
Command-line front-end for the ZebuFX Asset Delivery Packager.

Examples
--------
  # By project/asset/variant (resolves the variant master automatically)
  python -m src.cli --project A6 --asset charHumanoidWarCreature03 \
      --variant AvA --out D:/deliveries

  # By explicit master USD
  python -m src.cli --master "Q:/.../publish/master/Foo_AvA_master.usda" \
      --asset Foo --variant AvA --out D:/deliveries

  # Ship with absolute paths baked in (skip the vendor setup step)
  python -m src.cli ... --absolute

  # Relocatable package: latest publish + release of several assets, METAL
  # folder structure kept, every USD path relative (see src/relocate.py)
  python -m src.cli relocate --project A6 --assets charScorpion propJug \
      --out D:/packages
"""

from __future__ import annotations

import argparse
import sys

from . import packager


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="asset-packager",
        description="Package an asset+variant into a self-contained, relocatable "
                    "delivery folder for an outside RenderMan vendor.",
    )
    p.add_argument("--asset", required=True, help="Asset name, e.g. charHumanoidWarCreature03")
    p.add_argument("--variant", default="AvA", help="Variant code (default: AvA)")
    p.add_argument("--out", required=True, help="Output root; a {asset}_{variant}/ folder is created inside")

    src = p.add_argument_group("source (one of)")
    src.add_argument("--master", help="Explicit master USD path (overrides project/asset lookup)")
    src.add_argument("--project", help="Project code, e.g. A6 (used to resolve the master)")
    src.add_argument("--projects-root", default=r"Q:\METAL\projects",
                     help=r"Projects root (default: Q:\METAL\projects)")

    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--relative", dest="relative", action="store_true", default=True,
                      help="Author relative texture paths (default; portable)")
    mode.add_argument("--absolute", dest="relative", action="store_false",
                      help="Author absolute texture paths baked to the output location")

    p.add_argument("--copy-mode", choices=("auto", "hardlink", "copy"), default="auto",
                   help="Texture transfer: auto = hardlink on same volume else copy "
                        "(default); hardlink = require hardlinks; copy = always byte-copy")
    p.add_argument("--zip", dest="make_zip", action="store_true",
                   help="Also produce a single {asset}_{variant}.zip artifact for portals")

    p.add_argument("-q", "--quiet", action="store_true", help="Less logging")
    return p


def build_relocate_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="asset-packager relocate",
        description="Package assets (latest publish + release and every USD dependency) "
                    "with the METAL folder structure and relative paths, so the package "
                    "works under any root on another server.",
    )
    p.add_argument("--project", required=True, help="Project code, e.g. A6")
    p.add_argument("--assets", required=True, nargs="+", help="One or more asset names")
    p.add_argument("--out", required=True, help="Output root; a package folder is created inside")
    p.add_argument("--name", help="Package folder name (default: {project}_{asset}_{date})")
    p.add_argument("--projects-root", default=r"Q:\METAL\projects",
                   help=r"Projects root (default: Q:\METAL\projects)")
    p.add_argument("--copy-mode", choices=("auto", "hardlink", "copy"), default="auto",
                   help="Non-USD files: auto = hardlink on same volume else copy (default). "
                        "USD layers are always copied.")
    p.add_argument("--zip", dest="make_zip", action="store_true",
                   help="Also produce a single .zip next to the package folder")
    p.add_argument("--dry-run", action="store_true",
                   help="List what would be packaged and its size; copy nothing")
    p.add_argument("-q", "--quiet", action="store_true", help="Less logging")
    return p


def main_relocate(argv: list[str]) -> int:
    from . import relocate

    args = build_relocate_parser().parse_args(argv)
    try:
        summary = relocate.package_assets(
            projects_root=args.projects_root,
            project=args.project,
            assets=args.assets,
            out_root=args.out,
            name=args.name,
            copy_mode=args.copy_mode,
            make_zip=args.make_zip,
            dry_run=args.dry_run,
            verbose=not args.quiet,
        )
    except (FileNotFoundError, ValueError) as exc:
        print(f"[AssetPackager] ERROR: {exc}", file=sys.stderr)
        return 2
    except (OSError, RuntimeError) as exc:  # disk full, hardlink refused, save failed
        print(f"[AssetPackager] FAILED: {exc}", file=sys.stderr)
        return 1

    # Same contract as delivery mode: non-zero when anything did not resolve.
    if summary["problems"] or summary["missing_on_source"]:
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["relocate"]:
        return main_relocate(argv[1:])

    args = build_parser().parse_args(argv)

    if not args.master and not args.project:
        print("[AssetPackager] ERROR: provide either --master or --project.", file=sys.stderr)
        return 2

    try:
        master = packager.resolve_master(
            projects_root=args.projects_root,
            project=args.project or "",
            asset=args.asset,
            variant=args.variant,
            explicit_master=args.master,
        )
    except FileNotFoundError as exc:
        print(f"[AssetPackager] ERROR: {exc}", file=sys.stderr)
        return 2

    summary = packager.package_asset(
        master=master,
        out_root=args.out,
        asset=args.asset,
        variant=args.variant,
        relative=args.relative,
        copy_mode=args.copy_mode,
        make_zip=args.make_zip,
        verbose=not args.quiet,
    )

    # Non-zero exit if any texture failed to resolve, so callers/CI can catch it.
    if summary["unresolved_after_build"] or summary["missing_at_build"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
