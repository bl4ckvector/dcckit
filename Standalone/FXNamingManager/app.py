"""
FXNamingManager entry point.

    python app.py                  # show picker starts on the current METAL job
    python app.py --show A-Lib     # open a specific show
    python app.py --list A-Lib     # print the show's sheet and exit (no Qt)

The --list mode exists so a publish check or a supe on a machine without
PySide6 can read the sheet without launching the UI.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="FXNamingManager",
        description="Author the FX discipline naming convention for a show.",
    )
    parser.add_argument("--show", help="Show to open on launch (defaults to the current METAL job)")
    parser.add_argument("--list", metavar="SHOW", help="Print a show's naming sheet and exit")
    parser.add_argument("--root", help="Override the production root (else env.json ROOT_PATH)")
    parser.add_argument(
        "--list-defaults", action="store_true",
        help="Print the studio-wide fallback vocabulary and exit",
    )
    parser.add_argument(
        "--migrate-defaults", action="store_true",
        help="Import the deprecated naming_convention.json into the studio "
             "defaults database, then exit (idempotent)",
    )
    parser.add_argument(
        "--resync-show", metavar="SHOW",
        help="Pull the studio defaults into an EXISTING show sheet. Needed for a "
             "show created before the studio defaults changed - a new sheet is "
             "already seeded from them.",
    )
    parser.add_argument(
        "--replace", action="store_true",
        help="With --resync-show: also retire show values that are not in the "
             "studio defaults, so the show matches the studio exactly. Default is "
             "a merge, which retires nothing.",
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="With --resync-show: report what would change and write nothing.",
    )
    return parser.parse_args(argv)


def _print_sheet(show: str, root: str | None) -> int:
    from fx_naming.api import open_show

    db = open_show(show, Path(root) if root else None)
    if not db.exists():
        print(f"No FX naming database for '{show}' at {db.db_path}", file=sys.stderr)
        return 1

    conventions = db.conventions()
    # ASCII only: this goes to a Windows console (cp1252), where an em-dash or
    # ellipsis raises UnicodeEncodeError.
    print(f"# {show} - FX naming sheet ({db.db_path})")
    print(f"# {len(conventions)} active convention(s)")
    for conv in conventions:
        suffix = f"   # {conv.notes}" if conv.notes else ""
        print(f"{conv.full_name}{suffix}")
    _warn_unusable(db.tokens())
    return 0


def _warn_unusable(tokens) -> None:
    """Report vocabulary entries that can no longer appear in a composed name.

    Existing values are validated only when edited, so an entry authored before
    the move to camelCase can sit unnoticed until someone tries to use it.
    """
    from fx_naming.core import unusable_tokens

    offenders = unusable_tokens(tokens)
    if not offenders:
        return
    print("")
    print("# WARNING: {} vocabulary value(s) cannot be used in a name:".format(len(offenders)))
    for token in offenders:
        print("#   {}={} - must be lowercase and start with a letter".format(
            token.field, token.value))
    print("# Rename them in Token Vocabulary; a capital reads as a token boundary.")


def _print_defaults(root: str | None) -> int:
    """Print the studio-wide fallback vocabulary and where it came from."""
    from fx_naming.core.defaults import SOURCE_BUILTIN, resolve_vocabulary
    from fx_naming.core.paths import defaults_database_path

    tokens, source = resolve_vocabulary(Path(root) if root else None)
    print(f"# studio fallback vocabulary - source: {source}")
    print(f"# database: {defaults_database_path(Path(root) if root else None)}")
    if source == SOURCE_BUILTIN:
        print("# (no studio defaults database yet - run --migrate-defaults to create one)")
    field = None
    for token in tokens:
        if token.field != field:
            field = token.field
            print(f"\n[{field}]")
        print(f"  {token.value}" + (f"   # {token.label}" if token.label else ""))
    _warn_unusable(tokens)
    return 0


def _migrate_defaults(root: str | None) -> int:
    """One-time import of the deprecated naming_convention.json."""
    from fx_naming.core.defaults import migrate_legacy_json

    report = migrate_legacy_json(Path(root) if root else None)
    print(f"source: {report['source']}")
    print(f"target: {report['target']}")
    if report.get("error"):
        print(f"ERROR: {report['error']}", file=sys.stderr)
        return 1
    print(
        "imported {} value(s): {} added, {} updated, {} retired".format(
            report["found"], report["added"], report["updated"], report["retired"]
        )
    )
    if report.get("missing_fields"):
        # Not fatal: the JSON simply never carried these. Shows fall back to the
        # built-in defaults for them, so say so rather than reporting a clean run.
        print("WARNING: no values for: " + ", ".join(report["missing_fields"]))
    print("naming_convention.json is now deprecated - nothing reads it at runtime.")
    return 0


def _resync_show(show: str, root: str | None, *, replace: bool, dry_run: bool) -> int:
    """Pull the studio defaults into an existing show sheet."""
    from fx_naming.core.defaults import MODE_MERGE, MODE_REPLACE, resync_show_vocabulary

    mode = MODE_REPLACE if replace else MODE_MERGE
    report = resync_show_vocabulary(
        show, Path(root) if root else None, mode=mode, dry_run=dry_run
    )
    print(f"show   : {report['show']}")
    print(f"sheet  : {report['path']}")
    print(f"mode   : {report['mode']}" + ("  (dry run - nothing written)" if dry_run else ""))
    if report.get("error"):
        print(f"ERROR: {report['error']}", file=sys.stderr)
        return 1
    print(f"source : {report['source']}")

    plan = report.get("plan", {})
    for label, key in (("add", "add"), ("refresh", "update"), ("retire", "retire")):
        items = plan.get(key, [])
        if items:
            print(f"  {label} ({len(items)}): " + ", ".join(f"{f}:{v}" for f, v in items))
    if not any(plan.get(k) for k in ("add", "update", "retire")):
        print("  nothing to change - already in sync")

    if plan.get("in_use"):
        # Loud on purpose: retiring a token that authored rows still use leaves
        # those rows failing validation, which would block publishing.
        print("WARNING: active conventions still use values that would be retired:")
        for token, count in sorted(plan["in_use"].items()):
            print(f"    {token} - {count} convention(s)")

    if not dry_run:
        print(
            "result : {} added, {} updated, {} retired".format(
                report["added"], report["updated"], report["retired"]
            )
        )
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv if argv is not None else sys.argv[1:])

    if args.root:
        os.environ["FX_NAMING_ROOT"] = args.root

    if args.migrate_defaults:
        return _migrate_defaults(args.root)

    if args.resync_show:
        return _resync_show(
            args.resync_show, args.root, replace=args.replace, dry_run=args.dry_run
        )

    if args.list_defaults:
        return _print_defaults(args.root)

    if args.list:
        return _print_sheet(args.list, args.root)

    from PySide6 import QtCore, QtGui, QtWidgets

    from fx_naming.ui import FXNamingManager, app_icon

    app = QtWidgets.QApplication(sys.argv)
    app.setStyle("Fusion")

    palette = QtGui.QPalette()
    palette.setColor(QtGui.QPalette.ColorRole.Window,     QtGui.QColor(18, 18, 18))
    palette.setColor(QtGui.QPalette.ColorRole.WindowText, QtCore.Qt.GlobalColor.white)
    app.setPalette(palette)

    icon = app_icon()
    if not icon.isNull():
        # On the app as well as the window: the app icon is what the taskbar and
        # any child dialog inherit.
        app.setWindowIcon(icon)

    window = FXNamingManager(show=args.show)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
