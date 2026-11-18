"""
api.py — read-only surface for downstream tools (Houdini FX publish, QC checks).

Stdlib only, no Qt: safe to import inside any DCC Python.

    import fx_naming.api as fxnames

    fxnames.elements("A-Lib")                       # -> ["chrSmokeHiVdb_A", ...]
    fxnames.is_approved("A-Lib", "chrSmokeHiVdb_A")
    fxnames.check("A-Lib", "chrSmokeHiVdb_A")       # -> [] when valid

The authored sheet is the authority: a name whose individual tokens are all
legal is still rejected when the supe never put that combination on the sheet.
"""
from __future__ import annotations

from pathlib import Path

from .core import (
    Issue,
    NamingConvention,
    NamingDatabase,
    database_path,
    has_errors,
    validate_name,
)


def open_show(show: str, root: Path | str | None = None) -> NamingDatabase:
    """Return a NamingDatabase handle for *show*. Does not create anything."""
    return NamingDatabase(database_path(show, root), show=show)


def conventions(
    show: str,
    root: Path | str | None = None,
    *,
    include_retired: bool = False,
) -> list[NamingConvention]:
    """Every authored convention for *show*.

    Returns an empty list when the show has no database yet — callers that
    must distinguish "no sheet authored" from "empty sheet" should check
    ``open_show(show).exists()``.
    """
    return open_show(show, root).conventions(include_retired=include_retired)


def elements(show: str, root: Path | str | None = None) -> list[str]:
    """Approved element names for *show*, as composed strings."""
    return [c.full_name for c in conventions(show, root)]


def check(show: str, name: str, root: Path | str | None = None) -> list[Issue]:
    """Validate *name* against the show sheet. Empty list means valid."""
    db = open_show(show, root)
    if not db.exists():
        return [Issue(
            "ERROR", "",
            f"No FX naming database for show '{show}' at {db.db_path}. "
            f"Ask the FX supervisor to author the naming sheet in FXNamingManager.",
        )]
    return validate_name(name, db.tokens(), db.conventions())


def is_approved(show: str, name: str, root: Path | str | None = None) -> bool:
    """True when *name* is an approved element for *show*."""
    return not has_errors(check(show, name, root))


def vocabulary(show: str, field: str | None = None, root: Path | str | None = None):
    """The show's controlled token vocabulary, optionally for one field only."""
    return open_show(show, root).tokens(field)
