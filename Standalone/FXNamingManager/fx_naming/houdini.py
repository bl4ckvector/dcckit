"""
houdini.py — bridge between a show's FX naming sheet and the eFX publish HDA.

The HDA (``metal.FxRelease::fxRelease::1`` in the ZHDA repo) carries only a thin
bootstrap in its ``PythonModule`` section; everything below is the real logic, so
updating FXNamingManager fixes every HDA instance without redeploying ZHDA.

Token field mapping — the HDA's parameter names predate this tool and are kept
as-is so existing scenes and the internal ``package_path`` references keep
working:

    HDA parm    fx_naming field
    --------    ---------------
    type    ->  asset_type
    element ->  element
    layer   ->  lod          (HDA label is "Layer")
    variant ->  variation
    kind    ->  cache_type

The HDA composes ``package_name`` in camelCase — ``type``, then ``element``,
``layer`` and ``kind`` capitalised and run together, then ``_`` and
``variant``:

    charSmokeFgVolume_010

which becomes a directory on disk (``{filepath}/{package_name}/v###``) — so an
unapproved name creates a rogue folder in the release tree. That is what the
publish gate below prevents. ``schema.compose_name`` is the authority on the
format and must stay identical to the HDA's parm expression.

``hou`` is imported lazily inside the functions that need it, so this module is
importable (and unit-testable) outside Houdini.
"""
from __future__ import annotations

import os
from pathlib import Path

from .core import (
    CAMEL_FIELDS,
    FIELDS,
    TAIL_FIELD,
    NamingConvention,
    NamingDatabase,
    NamingDBSchemaError,
    database_path,
    has_errors,
)

#: HDA parm name -> fx_naming field.
PARM_TO_FIELD: dict[str, str] = {
    "type":    "asset_type",
    "element": "element",
    "layer":   "lod",
    "variant": "variation",
    "kind":    "cache_type",
}

FIELD_TO_PARM: dict[str, str] = {v: k for k, v in PARM_TO_FIELD.items()}

#: HDA parm names in COMPOSED-NAME order (camelCase head, then the variation
#: tail) — which is not FIELDS order: `kind` precedes `variant` in the name
#: while `variation` precedes `cache_type` in the sheet columns.
PARM_ORDER: tuple[str, ...] = tuple(
    FIELD_TO_PARM[f] for f in (*CAMEL_FIELDS, TAIL_FIELD)
)

#: Resolution order for the tool root. Env vars are read at call time, not
#: import time, so a session that sets them late still resolves.
_TOOL_ROOT_ENV_VARS = ("FX_NAMING_PATH", "PIPELINETOOLS_PATH", "DEV_PIPELINETOOLS_PATH")
_TOOL_ROOT_FALLBACKS = (r"Q:\METAL\tools\PIPELINETOOLS", r"D:\ZBU_DEV\PIPELINETOOLS")

_SUBPATH = "Standalone/FXNamingManager"


# ---------------------------------------------------------------------------
# Tool location (used by the HDA's PythonModule bootstrap)
# ---------------------------------------------------------------------------

def tool_root() -> str | None:
    """Locate the FXNamingManager root so it can go on ``sys.path``.

    ``FX_NAMING_PATH`` may point either at the tool root itself or at a
    PIPELINETOOLS checkout; both are accepted so nobody has to remember which.
    """
    candidates = [os.environ.get(var) for var in _TOOL_ROOT_ENV_VARS]
    candidates.extend(_TOOL_ROOT_FALLBACKS)
    for candidate in candidates:
        if not candidate:
            continue
        base = Path(str(candidate).replace("\\", "/"))
        for path in (base, base / _SUBPATH):
            if (path / "fx_naming" / "__init__.py").is_file():
                return str(path)
    return None


# ---------------------------------------------------------------------------
# Show resolution
# ---------------------------------------------------------------------------

def current_show() -> str | None:
    """Show for the running Houdini session.

    METAL launches Houdini with ``JOB_PATH`` pointing at the shot/asset
    department folder, e.g.::

        Q:/METAL/projects/A-Lib/Production/Shots/TEST/TAFR_1175/efx

    ``metal_api.current_job()`` is preferred when importable; otherwise the show
    is the path component directly after ``projects``. Returns None rather than
    guessing when neither works.
    """
    from .core.paths import current_show as _api_show

    show = _api_show()
    if show:
        return show

    for var in ("JOB_PATH", "JOB_INFO", "HIP"):
        raw = os.environ.get(var)
        if not raw:
            continue
        parts = [p for p in str(raw).replace("\\", "/").split("/") if p]
        for index, part in enumerate(parts):
            if part.lower() == "projects" and index + 1 < len(parts):
                return parts[index + 1]
    return None


def open_show_db(show: str | None = None) -> tuple[NamingDatabase | None, str]:
    """Return ``(db, note)`` for the current show.

    ``db`` is None when there is no sheet to enforce; ``note`` always explains
    the state in one line, suitable for a status label or a console warning.
    Never raises — a publish must not fail because of this lookup.
    """
    show = show or current_show()
    if not show:
        return None, "No show context (JOB_PATH not set) - cannot find the FX naming sheet."

    try:
        path = database_path(show)
    except (ValueError, OSError) as exc:
        return None, "Could not resolve the naming sheet path for '{}': {}".format(show, exc)

    db = NamingDatabase(path, show=show)
    try:
        if not db.exists():
            return None, "No FX naming sheet for '{}' yet ({}).".format(show, path)
        db.meta()  # forces the schema check before any data is trusted
    except NamingDBSchemaError as exc:
        return None, "FX naming sheet for '{}' is unusable: {}".format(show, exc)
    except OSError as exc:
        return None, "Cannot reach the FX naming sheet for '{}': {}".format(show, exc)

    return db, "FX naming sheet for '{}' loaded.".format(show)


# ---------------------------------------------------------------------------
# Parm <-> convention
# ---------------------------------------------------------------------------

def read_tokens(node) -> dict[str, str]:
    """Read the five token parms off *node* as fx_naming fields.

    ``evalAsString()`` is required, not optional: the parms are index-based
    ordinals, so ``rawValue()`` returns the index ("0") rather than the token.

    NEVER call this from a menu script. Resolving an ordinal to its string
    builds that parm's menu, so a menu that called this would recurse through
    its siblings until the session hangs — see ``token_menu``. Callbacks, the
    gate, and validation are all outside menu-build context and are safe.
    """
    tokens: dict[str, str] = {}
    for parm_name, field in PARM_TO_FIELD.items():
        parm = node.parm(parm_name)
        tokens[field] = "" if parm is None else str(parm.evalAsString()).strip()
    return tokens


def convention_from_node(node) -> NamingConvention:
    return NamingConvention(**read_tokens(node))


def package_name(node) -> str:
    """The composed name, matching the HDA's own ``package_name`` expression."""
    return convention_from_node(node).full_name


# ---------------------------------------------------------------------------
# Cascading menus
# ---------------------------------------------------------------------------

def token_menu(node, parm_name: str) -> list[str]:
    """Flat ``[token, label, token, label, ...]`` menu list for *parm_name*.

    Each field's menu is the show's **vocabulary** for that field, independent
    of what the other four parms are set to. Two hard constraints force that,
    and both were found by building the HDA and driving it under hython:

    1. **No cross-parm reads.** Reading a sibling token parm from inside a menu
       script means evaluating that parm, which builds *its* menu, which reads
       its siblings... Houdini guards a parm reading only itself, not a cycle
       through neighbours, so a "cascading" menu that narrows by the tokens
       already chosen recurses until ``RecursionError`` and hangs the session.

    2. **These parms are index-based ordinals.** The stored value is a menu
       index, not the token. Anything that changes menu *contents* therefore
       changes what an already-saved scene resolves to — narrowing by an
       upstream token would silently repoint every downstream parm.

    So a vocabulary table is the menu source: it is append-only (new values get
    the next ``sort_order``), which keeps existing indices stable, and it is
    supe-controlled, which is the point of the exercise.

    Which table is resolved show sheet -> studio defaults -> built-in constants
    (``vocabulary()``), so a show that has not adopted a sheet still gets the
    studio vocabulary rather than empty menus. This is what replaced the
    hand-maintained ``Q:/METAL/data/naming_convention.json``.

    Approval of the *combination* is enforced by ``check`` / ``assert_approved``
    rather than by hiding menu entries — see the module docstring.
    """
    field = PARM_TO_FIELD.get(parm_name)
    if field is None:
        return []

    tokens, source = vocabulary(field)
    if not tokens:
        return ["", "<no '{}' values available ({}) - ask the FX supe>".format(field, source)]

    menu: list[str] = []
    for token in tokens:  # already ordered by sort_order
        label = "{}  -  {}".format(token.value, token.label) if token.label else token.value
        menu.extend([token.value, label])
    return menu


def vocabulary(field: str | None = None) -> tuple[list, str]:
    """``(tokens, source)`` to offer for this session's show.

    Falls back show sheet -> studio defaults -> built-in constants, so a show
    that has not adopted the sheet still gets the studio vocabulary in its menus
    rather than nothing. See ``fx_naming.core.defaults.vocabulary_for_show``.
    """
    from .core.defaults import resolve_vocabulary, vocabulary_for_show

    show = current_show()
    if not show:
        tokens, source = resolve_vocabulary()
    else:
        try:
            tokens, source = vocabulary_for_show(show, field)
        except (OSError, NamingDBSchemaError):
            tokens, source = resolve_vocabulary()
            if field:
                tokens = [t for t in tokens if t.field == field]
    if field:
        tokens = [t for t in tokens if t.field == field]
    return [t for t in tokens if t.active], source


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

class NamingStatus:
    """Outcome of checking a node's tokens against the show sheet.

    ``enforced`` is the important flag: it is False when there is no sheet to
    check against, which is what separates "this name is wrong" from "this show
    has not adopted the naming sheet yet".
    """

    __slots__ = ("name", "show", "approved", "enforced", "messages")

    def __init__(self, name: str, show: str | None, approved: bool, enforced: bool, messages: list[str]):
        self.name = name
        self.show = show
        self.approved = approved
        self.enforced = enforced
        self.messages = messages

    @property
    def ok(self) -> bool:
        """True when nothing should stop a publish."""
        return self.approved or not self.enforced

    def summary(self) -> str:
        if self.approved:
            return "OK - '{}' is approved for {}.".format(self.name, self.show)
        if not self.enforced:
            return "NOT ENFORCED - {}".format(" ".join(self.messages))
        return "REJECTED - {}".format(" ".join(self.messages))

    def __repr__(self) -> str:
        return "<NamingStatus {} approved={} enforced={}>".format(
            self.name, self.approved, self.enforced
        )


def check(node) -> NamingStatus:
    """Check *node*'s composed name against the show's authored sheet."""
    from .core import validate_name

    tokens = read_tokens(node)
    name = NamingConvention(**tokens).full_name
    db, note = open_show_db()

    if db is None:
        # Say where the menus came from too: without it "not enforced" reads as
        # "the tool is broken" rather than "this show has no sheet, so you are
        # picking from the studio defaults".
        _, source = vocabulary()
        return NamingStatus(
            name, None, approved=False, enforced=False,
            messages=[note, "Tokens are coming from the {}.".format(source)],
        )

    # An override on package_name wins on disk, so it is what must be checked —
    # the five parms are only the default way to compose it.
    effective = name
    parm = node.parm("package_name")
    if parm is not None:
        value = str(parm.evalAsString()).strip()
        if value:
            effective = value

    messages: list[str] = []
    if effective != name:
        messages.append(
            "package_name is overridden to '{}' (tokens compose '{}').".format(effective, name)
        )

    try:
        issues = validate_name(effective, db.tokens(), db.conventions())
    except (OSError, NamingDBSchemaError) as exc:
        return NamingStatus(
            effective, db.show, approved=False, enforced=False,
            messages=["Naming sheet became unreadable: {}".format(exc)],
        )

    if has_errors(issues):
        messages.extend(str(i) for i in issues)
        return NamingStatus(effective, db.show, approved=False, enforced=True, messages=messages)

    messages.extend(str(i) for i in issues)  # warnings, if any
    return NamingStatus(effective, db.show, approved=True, enforced=True, messages=messages)


def status_label(node) -> str:
    """One-line status for the HDA's read-only status parm."""
    return check(node).summary()


def assert_approved(node) -> NamingStatus:
    """Publish gate. Raises ``hou.NodeError`` when the name must not be published.

    Enforcement is deliberately graduated:

    * sheet exists and the name is on it  -> proceed
    * sheet exists and the name is not    -> raise, nothing gets written
    * no sheet / unreachable share        -> warn to the console and proceed

    The last case matters for rollout: FX must not be unable to publish on a
    show whose supe has not authored a sheet yet, and a network blip must not
    stop a release.
    """
    status = check(node)

    if status.approved:
        for message in status.messages:
            print("[fx_naming] WARNING: {}".format(message))
        print("[fx_naming] '{}' is an approved element for {}.".format(status.name, status.show))
        return status

    if not status.enforced:
        print("[fx_naming] WARNING: naming not enforced - {}".format(" ".join(status.messages)))
        print("[fx_naming] WARNING: publishing '{}' unchecked.".format(status.name))
        return status

    import hou

    raise hou.NodeError(
        "FX naming: '{}' is not an approved element for show '{}'.\n\n".format(status.name, status.show)
        + "\n".join("  " + m for m in status.messages)
        + "\n\nPick an approved combination in the Export tab, or ask the FX "
          "supervisor to add this element in FXNamingManager."
    )


# ---------------------------------------------------------------------------
# Parm callback
# ---------------------------------------------------------------------------

def on_token_changed(node) -> None:
    """Callback for the five token parms — refresh the status label.

    Downstream tokens are left alone on purpose. Silently rewriting the parms an
    artist did not touch would change the publish path behind their back; the
    status label reports the problem and lets them fix it.
    """
    parm = node.parm("naming_status")
    if parm is not None:
        parm.set(status_label(node))
