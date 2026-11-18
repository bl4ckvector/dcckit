"""
relocate.py
-----------
Relocatable package mode: copy selected assets — latest publish + release, plus
every file their USD layers depend on — into a package that keeps the METAL
folder structure, and make every USD path inside it relative so the package
works when dropped under any root on another server.

    {out}/{name}/                       <- stands in for Q:/METAL
        projects/{PROJECT}/Production/Assets/{asset}/
            publish/...                 <- newest v### per folder, masters, protos
            {dept}/release/...          <- newest v### per folder
        projects/...                    <- files of other assets the layers use
        _external/{drive}/...           <- dependencies that lived outside Q:/METAL
        package_manifest.json
        PACKAGE_README.txt

Unlike the vendor delivery (packager.py) nothing is flattened: every layer keeps
its place, so the masters compose exactly as they do on Q:.

What is rewritten
    Only USD layers. Absolute asset paths (sublayers, references, payloads,
    texture attributes) become paths relative to the layer that holds them;
    relative paths are kept, since the structure they rely on is preserved.

UDIM token case
    METAL publishes textures as ``..._<udim>.tex`` (lowercase) and makes them
    absolute, because a relative ``<udim>`` path renders missing in Karma. The
    cause is the case, not the relativity: USD only anchors the ``<UDIM>``
    token to its layer. Rendered in Houdini 20.5.522 Karma, run from an
    unrelated working directory:

        absolute <udim>   found      relative <udim>   MISSING
        absolute <UDIM>   found      relative <UDIM>   found (with or without ./)

    So every ``<udim>`` in a packaged layer is written as ``<UDIM>``. That
    also fixes the relative ``textures/..._<udim>`` paths in lookdev release
    layers, which render missing on Q: today.

    One case no relative path can fix: USD anchors a ``<UDIM>`` pattern only
    if one of its tiles is 1001-1100, so a map whose tiles all sit higher
    (charScorpion's eyes start at 1125) still renders missing. The package
    therefore ships ``localize_textures.bat`` (src/localize_textures.py):
    run once on the new server, it makes the UDIM paths absolute there, the
    same form METAL's lookdev publish uses on Q:.
    Maya .ma files only point at the OCIO config under Q:/METAL/softwares and
    the metadata/asset_manifest JSON paths are publish provenance, so both are
    copied untouched.

Layers USD cannot parse
    Some published layers are invalid USD (e.g. a "Build Rig" variant name — a
    space is not legal), so Sdf refuses to open them. Those .usda files are
    scanned and rewritten as text instead, and reported in the manifest.

Hardlinks
    Layers are always byte-copied, never hardlinked: a hardlinked layer shares
    its data with the source on Q:, so rewriting it would change the source.
"""

from __future__ import annotations

import datetime
import functools
import json
import os
import re
import shutil
import stat
import string
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pxr import Sdf, Tf, UsdUtils

from .packager import UDIM_TOKENS, _expand_tiles, _make_zip, _norm, _transfer_all
from .progress import Snapshot, TransferProgress, describe

LAYER_EXTS = {".usd", ".usda", ".usdc"}
VERSION_DIR = re.compile(r"^v\d{3}$")
SKIP_FILES = {"thumbs.db"}
# @path@ in a text layer: the fallback for layers Sdf cannot parse. Quotes are
# excluded so an "@" inside a doc/customData string cannot pair with a real path.
_USDA_ASSET_REF = re.compile(r"@([^@\n\"']+)@")
_DRIVE = re.compile(r"^[A-Za-z]:/")
# Any spelling of the UDIM token other than the one USD anchors.
_UNANCHORED_UDIM = re.compile(r"<udim>", re.IGNORECASE)
UDIM_TOKEN = "<UDIM>"

Log = Callable[[str], None]
Progress = Callable[[str, "Snapshot | None"], None]  # (phase, snapshot)


@dataclass(frozen=True)
class PackageFile:
    src: str     # absolute source path, forward slashes
    rel: str     # path inside the package, forward slashes
    reason: str  # "latest" (in a selected asset's scope) or "dependency"


@dataclass(frozen=True)
class MissingRef:
    layer: str   # source layer that authored the path
    ref: str     # the authored path


@dataclass(frozen=True)
class Plan:
    files: tuple[PackageFile, ...]
    missing: tuple[MissingRef, ...]   # authored paths that do not exist on the source
    text_layers: tuple[str, ...]      # layers Sdf could not parse (handled as text)

    @property
    def layers(self) -> tuple[PackageFile, ...]:
        return tuple(f for f in self.files if is_layer(f.src))


# ── Paths ─────────────────────────────────────────────────────────────────────

def is_layer(path: str) -> bool:
    return Path(path).suffix.lower() in LAYER_EXTS


def _is_abs(p: str) -> bool:
    n = _norm(p)
    return bool(_DRIVE.match(n)) or n.startswith("/")


def _key(p: str) -> str:
    """Case-insensitive identity for Windows paths."""
    return os.path.normcase(os.path.normpath(p))


@functools.lru_cache(maxsize=1)
def _mapped_shares() -> tuple[tuple[str, str], ...]:
    """(``//server/share/``, ``Q:/``) for every mapped network drive.

    Asks Windows for each letter's connection (no network round trip), so a
    disconnected drive costs nothing. Empty off Windows.
    """
    if os.name != "nt":
        return ()
    import ctypes

    get_connection = ctypes.WinDLL("mpr").WNetGetConnectionW
    buf = ctypes.create_unicode_buffer(1024)
    shares = []
    for letter in string.ascii_uppercase:
        size = ctypes.c_ulong(len(buf))
        if get_connection(f"{letter}:", buf, ctypes.byref(size)) == 0:
            shares.append((_norm(buf.value).rstrip("/") + "/", f"{letter}:/"))
    return tuple(shares)


def canonical(path: str) -> str:
    """``path`` with a mapped share spelt as its drive letter.

    Layers author both ``Q:/METAL/...`` and ``//zasbgrstr006/zfxstorage/METAL/...``
    for one file; without this the UNC spelling would be packaged twice, the
    second time under ``_external/``.
    """
    p = _norm(path)
    if not p.startswith("//"):
        return p
    low = p.lower() if p.endswith("/") else p.lower() + "/"
    for share, drive in _mapped_shares():
        if low.startswith(share.lower()):
            return drive + p[len(share):]
    return p


def package_rel(src: str, metal_root: str) -> str:
    """Where a source file lives inside the package.

    Files under the METAL root keep their path below it; anything else goes
    under ``_external/{drive or server}/...`` so it still has a stable home.
    """
    s = _norm(os.path.normpath(src))
    root = _norm(os.path.normpath(metal_root)).rstrip("/") + "/"
    if s.lower().startswith(root.lower()):
        return s[len(root):]
    if _DRIVE.match(s):
        return f"_external/{s[0].upper()}/{s[3:]}"
    return "_external/" + s.lstrip("/")


def resolve_ref(ref: str, layer_path: str) -> str:
    """Absolute path an authored asset path points at, anchored to its layer.

    Kept as a string so UDIM tokens survive; expand with ``_expand_tiles``.
    """
    r = _norm(ref.strip())
    if not _is_abs(r):
        r = f"{_norm(os.path.dirname(layer_path))}/{r}"
    return canonical(os.path.normpath(r))


def relative_ref(target_rel: str, layer_rel: str) -> str:
    """Path from a packaged layer to a packaged target, both package-relative.

    Always starts with ``./`` or ``../``: USD treats a bare relative path as a
    search path, which only falls back to the layer's own directory.
    """
    rel = os.path.relpath(target_rel, os.path.dirname(layer_rel) or ".")
    rel = rel.replace("\\", "/")
    return rel if rel.startswith("../") else f"./{rel}"


# ── Scope: newest publish + release per asset ─────────────────────────────────

def scope_files(asset_root: Path) -> list[Path]:
    """Every file in ``publish/`` and ``{dept}/release/``, keeping only the
    newest ``v###`` folder wherever versions sit side by side.

    Unversioned folders (``master``, ``protos``, ``latest``) are kept whole;
    hidden folders (Maya's ``.mayaSwatches``) are skipped.
    """
    tops = [asset_root / "publish"]
    tops += sorted(d / "release" for d in asset_root.iterdir() if d.is_dir())
    out: list[Path] = []
    for top in tops:
        if not top.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(top):
            versions = sorted(d for d in dirnames if VERSION_DIR.match(d))
            stale = set(versions[:-1])
            dirnames[:] = [d for d in dirnames if d not in stale and not d.startswith(".")]
            out += [Path(dirpath) / f for f in filenames if f.lower() not in SKIP_FILES]
    return out


# ── Reading and rewriting asset paths in a layer ──────────────────────────────

def _open_layer(path: str) -> "Sdf.Layer | None":
    """Open a layer outside the registry, or None if USD cannot parse it."""
    try:
        return Sdf.Layer.OpenAsAnonymous(path)
    except Tf.ErrorException:
        return None


def is_text_layer(path: str) -> bool:
    """True for a USD text layer, whatever its extension (a .usd can be ASCII)."""
    with open(path, "rb") as fh:
        return fh.read(5) == b"#usda"


def _read_text(path: str) -> str:
    # surrogateescape + newline="" round-trip any byte and keep LF/CRLF as found.
    with open(path, encoding="utf-8", errors="surrogateescape", newline="") as fh:
        return fh.read()


def _write_text(path: str, text: str) -> None:
    """Write via temp + replace, so a hardlinked path never writes through."""
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8", errors="surrogateescape", newline="") as fh:
        fh.write(text)
    os.replace(tmp, path)


def layer_refs(path: str) -> tuple[list[str], bool]:
    """Authored asset paths in a layer, and whether Sdf could parse it.

    A layer Sdf cannot parse is scanned as text when it is text; an unparseable
    binary layer returns no paths, and verification reports it.
    """
    layer = _open_layer(path)
    if layer is None:
        if not is_text_layer(path):
            return [], False
        return _USDA_ASSET_REF.findall(_read_text(path)), False

    refs: list[str] = []

    def _record(p: str) -> str:
        refs.append(p)
        return p

    UsdUtils.ModifyAssetPaths(layer, _record)
    return refs, True


def rewrite_layer(path: str, remap: Callable[[str], str]) -> int:
    """Apply ``remap`` to every asset path in the layer at ``path`` and save it.

    Falls back to a text rewrite for a .usda Sdf cannot parse. The text path
    writes to a temp file and replaces, so it never writes through a hardlink.
    Returns the number of paths changed.
    """
    changed = 0

    def _count(p: str) -> str:
        nonlocal changed
        new = remap(p)
        if new != p:
            changed += 1
        return new

    try:
        layer = Sdf.Layer.FindOrOpen(path)
    except Tf.ErrorException:
        layer = None
    if layer is not None:
        # The registry may hold this path from an earlier run in the same
        # process (the UI); reload so we edit what was just copied to disk.
        layer.Reload(force=True)
        UsdUtils.ModifyAssetPaths(layer, _count)
        if changed and not layer.Save():
            raise RuntimeError(f"Could not save rewritten layer: {path}")
        return changed

    if not is_text_layer(path):
        return 0
    new_text = _USDA_ASSET_REF.sub(lambda m: f"@{_count(m.group(1))}@", _read_text(path))
    if changed:
        _write_text(path, new_text)
    return changed


# ── Planning ──────────────────────────────────────────────────────────────────

def _tile_regex(pattern: str) -> "re.Pattern[str] | None":
    """Regex for the file names a UDIM/frame pattern stands for (token -> digits)."""
    name = os.path.basename(pattern)
    tokens = [t for t in UDIM_TOKENS if t in name]
    if not tokens:
        return None
    rx = re.escape(name)
    for t in tokens:
        rx = rx.replace(re.escape(t), r"\d+")
    return re.compile(rx + "$", re.IGNORECASE)


def expand(target: str) -> list[str]:
    """Existing files a resolved path stands for: its tiles, or itself.

    Stricter than ``_expand_tiles``: the token must match digits (``COL_bak``
    is not a tile of ``COL_<UDIM>``), and directories never count.
    """
    rx = _tile_regex(target)
    return [h for h in _expand_tiles(target)
            if os.path.isfile(h) and (rx is None or rx.match(os.path.basename(h)))]


def _inside(path: str, root: str) -> bool:
    """``path`` is ``root`` or below it (a sibling sharing a prefix is not)."""
    p, r = _key(path), _key(root).rstrip("\\/")
    return p == r or p.startswith(r + os.sep)


@dataclass
class _PlanBuilder:
    metal_root: str
    log: Log
    files: dict[str, PackageFile] = field(default_factory=dict)
    missing: list[MissingRef] = field(default_factory=list)
    text_layers: list[str] = field(default_factory=list)
    pending: list[str] = field(default_factory=list)

    def add(self, src: str, reason: str) -> None:
        k = _key(src)
        if k in self.files:
            return
        s = _norm(os.path.normpath(src))
        self.files[k] = PackageFile(s, package_rel(s, self.metal_root), reason)
        if is_layer(s):
            self.pending.append(s)

    def follow(self, layer: str) -> None:
        refs, parsed = layer_refs(layer)
        if not parsed:
            self.text_layers.append(layer)
            self.log(f"  [text] USD cannot parse {layer}; scanning as text")
        for ref in refs:
            if not ref.strip() or ref.startswith("anon:"):
                continue
            target = resolve_ref(ref, layer)
            hits = expand(target)
            if not hits:
                self.missing.append(MissingRef(layer, ref))
                continue
            for hit in hits:
                self.add(hit, "dependency")

    def build(self) -> Plan:
        while self.pending:
            self.follow(self.pending.pop())
        return Plan(tuple(self.files.values()), tuple(self.missing), tuple(self.text_layers))


def plan_package(asset_roots: Iterable[Path], metal_root: str, log: Log = print) -> Plan:
    """Scope every asset, then follow USD dependencies until nothing new appears."""
    builder = _PlanBuilder(metal_root, log)
    for root in asset_roots:
        found = scope_files(root)
        log(f"[plan] {root.name}: {len(found)} file(s) in latest publish + release")
        for f in found:
            builder.add(str(f), "latest")
    plan = builder.build()
    deps = sum(1 for f in plan.files if f.reason == "dependency")
    log(f"[plan] {len(plan.files)} file(s) total, {deps} pulled in as dependencies, "
        f"{len(plan.missing)} missing on source")
    return plan


# ── Transfer, rewrite, verify ─────────────────────────────────────────────────

def _make_writable(path: str) -> None:
    os.chmod(path, stat.S_IREAD | stat.S_IWRITE)


def _copy_layers(pairs: list[tuple[str, str]], on_done: Callable[[str], None]) -> None:
    """Byte-copy layers and make the copies writable: copy2 carries a source's
    read-only bit, which would stop the rewrite (and a re-run's delete)."""
    for src, dst in pairs:
        if os.path.exists(dst):
            _make_writable(dst)
            os.remove(dst)
        shutil.copy2(src, dst)
        _make_writable(dst)
        on_done(src)


def transfer(plan: Plan, package_root: Path, copy_mode: str, log: Log,
             sizes: dict[str, int], on_progress: Callable[[Snapshot], None]) -> str:
    """Copy the plan into the package. Layers are always byte-copied.

    ``on_progress`` receives byte-based snapshots with an ETA (see progress.py).
    """
    layer_pairs: list[tuple[str, str]] = []
    data_pairs: list[tuple[str, str]] = []
    for f in plan.files:
        dst = package_root / f.rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        (layer_pairs if is_layer(f.src) else data_pairs).append((f.src, str(dst)))

    tracker = TransferProgress(sum(sizes.values()), on_progress)
    tracker.add(0)  # report 0% (and the total) before the first file lands
    on_done = lambda src: tracker.add(sizes[src])  # noqa: E731 - copy-thread callback

    _copy_layers(layer_pairs, on_done)
    log(f"[transfer] {len(layer_pairs)} USD layer(s) copied")
    method = _transfer_all(data_pairs, copy_mode, log, on_done=on_done)
    log(f"[transfer] {len(data_pairs)} other file(s) via {method}")
    return method


def _logging_progress(log: Log, step: float = 0.05) -> Callable[[Snapshot], None]:
    """Progress for the CLI: one log line each time another ``step`` is done."""
    state = {"next": 0.0}

    def report(snap: Snapshot) -> None:
        if snap.fraction >= state["next"] or snap.done >= snap.total:
            log(f"[transfer] {describe(snap)}")
            state["next"] = (int(snap.fraction / step) + 1) * step

    return report


def package_locations(plan: Plan) -> dict[str, str]:
    """Case-insensitive source path -> packaged path, for files and their folders.

    Rewrites must point where the file was actually copied: two layers can spell
    one file with different case, and only the first spelling is used on disk —
    which matters once the package sits on a case-sensitive server.
    """
    where: dict[str, str] = {}
    for f in plan.files:
        where.setdefault(_key(f.src), f.rel)
        where.setdefault(_key(os.path.dirname(f.src)), os.path.dirname(f.rel))
    return where


def relocate_ref(ref: str, layer_rel: str, metal_root: str,
                 where: dict[str, str] | None = None) -> str:
    """The packaged form of one authored path: relative, with an anchorable UDIM token."""
    if not ref.strip():
        return ref
    new = ref
    if _is_abs(ref):
        src = canonical(os.path.normpath(ref.strip()))
        where = where or {}
        target = where.get(_key(src))
        if target is None:  # a UDIM pattern is not a file: place it by its folder
            folder = where.get(_key(os.path.dirname(src)))
            target = f"{folder}/{os.path.basename(src)}" if folder else package_rel(src, metal_root)
        new = relative_ref(target, layer_rel)
    return _UNANCHORED_UDIM.sub(UDIM_TOKEN, new)


def relocate_layers(plan: Plan, package_root: Path, metal_root: str, log: Log) -> int:
    """Make every absolute asset path in the packaged layers relative."""
    where = package_locations(plan)
    total = 0
    for f in plan.layers:
        def remap(ref: str, layer_rel: str = f.rel) -> str:
            return relocate_ref(ref, layer_rel, metal_root, where)

        total += rewrite_layer(str(package_root / f.rel), remap)
    log(f"[relocate] {total} path(s) made relative / UDIM-anchorable in {len(plan.layers)} layer(s)")
    return total


def verify_package(plan: Plan, package_root: Path, metal_root: str) -> list[str]:
    """Problems that would stop the package working at another root.

    Every packaged file must match its source size, and every asset path in a
    packaged layer must be relative and resolve to a file inside the package.
    Paths already missing on the source are reported by the plan, not here.
    """
    problems: list[str] = []
    root = str(package_root)
    missing_at_source = {
        _key(str(package_root / package_rel(resolve_ref(m.ref, m.layer), metal_root)))
        for m in plan.missing
    }

    for f in plan.files:
        dst = package_root / f.rel
        if not dst.exists():
            problems.append(f"not copied: {f.rel}")
        elif not is_layer(f.src) and dst.stat().st_size != os.path.getsize(f.src):
            problems.append(f"size differs from source: {f.rel}")

    for f in plan.layers:
        layer = str(package_root / f.rel)
        refs, parsed = layer_refs(layer)
        if not parsed and not is_text_layer(layer):
            problems.append(f"not valid USD and not text, paths unchecked: {f.rel}")
            continue
        for ref in refs:
            if not ref.strip() or ref.startswith("anon:"):
                continue
            if _is_abs(ref):
                problems.append(f"absolute path left in {f.rel}: {ref}")
                continue
            if UDIM_TOKEN not in ref and _UNANCHORED_UDIM.search(ref):
                problems.append(f"UDIM token Karma cannot anchor in {f.rel}: {ref}")
            target = resolve_ref(ref, layer)
            hits = expand(target)
            if not hits:
                if _key(target) not in missing_at_source:
                    problems.append(f"does not resolve in {f.rel}: {ref}")
                continue
            if any(not _inside(h, root) for h in hits):
                problems.append(f"resolves outside the package from {f.rel}: {ref}")
    return problems


# ── Output files ──────────────────────────────────────────────────────────────

_LOCALIZE_SCRIPT = Path(__file__).with_name("localize_textures.py")

_LOCALIZE_BAT = """\
@echo off
REM Make this package's UDIM texture paths absolute at its current location.
REM   localize_textures.bat              -> absolute (run once after copying)
REM   localize_textures.bat --relative   -> relative (before moving it again)
setlocal
set HERE=%~dp0
if defined HFS if exist "%HFS%\\bin\\hython.exe" ("%HFS%\\bin\\hython.exe" "%HERE%localize_textures.py" %* & goto :done)
where hython >nul 2>nul && (hython "%HERE%localize_textures.py" %* & goto :done)
where python >nul 2>nul && (python "%HERE%localize_textures.py" %* & goto :done)
echo Could not find hython or python. Run localize_textures.py with a USD python.
:done
endlocal
pause
"""


def _write_localizer(package_root: Path) -> None:
    shutil.copy2(_LOCALIZE_SCRIPT, package_root / "localize_textures.py")
    (package_root / "localize_textures.bat").write_text(_LOCALIZE_BAT, encoding="utf-8")


def _write_readme(package_root: Path, project: str, assets: list[str], plan: Plan) -> None:
    lines = [
        f"ZebuFX relocatable package - {project}: {', '.join(assets)}",
        "=" * 60,
        "",
        "This folder stands in for Q:\\METAL. Copy it anywhere; every USD path",
        "inside is relative, so the masters open as they are:",
        "",
    ]
    lines += [f"    projects/{project}/Production/Assets/{a}/publish/master/" for a in assets]
    lines += [
        "",
        "BEFORE RENDERING: run localize_textures.bat once on the new server.",
        "  USD only anchors a relative UDIM texture whose tiles include 1001-1100;",
        "  maps that start higher (e.g. eyes at 1125) render missing until their",
        "  paths are absolute. The script makes them absolute at this location,",
        "  the same form METAL publishes on Q:. Needs hython or a USD python.",
        "  To move the package again afterwards: localize_textures.bat --relative",
        "",
        "CONTENTS",
        "  Latest publish and release versions of each asset, plus every file",
        "  their USD layers use (textures, layers of other assets).",
        "  _external/  dependencies that lived outside Q:\\METAL on the source.",
        "  package_manifest.json  every file, its source path and why it is here.",
        "",
        "NOTES",
        "  Maya .ma files still point at the studio OCIO config; Maya falls back",
        "  to its own colour config when that path does not exist.",
        "  metadata.json / asset_manifest.json keep their original Q: paths as a",
        "  record of where each version was published.",
    ]
    if plan.missing:
        lines += ["", f"  WARNING: {len(plan.missing)} path(s) were already missing on the"
                  " source and are not in the package (see package_manifest.json)."]
    (package_root / "PACKAGE_README.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


WIN_MAX_PATH = 259  # MAX_PATH (260) minus the terminating NUL


def _long_paths_enabled() -> bool:
    if os.name != "nt":
        return True
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                            r"SYSTEM\CurrentControlSet\Control\FileSystem") as key:
            return bool(winreg.QueryValueEx(key, "LongPathsEnabled")[0])
    except OSError:
        return False


def check_path_lengths(plan: Plan, package_root: Path, limit: int = WIN_MAX_PATH) -> None:
    """Fail before copying if the deepest packaged file would pass MAX_PATH.

    The package keeps METAL's deep structure, so a long output root pushes
    texture tiles past Windows' limit hours into a copy otherwise.
    """
    if not plan.files or _long_paths_enabled():
        return
    longest = max(plan.files, key=lambda f: len(f.rel))
    need = len(str(package_root)) + 1 + len(longest.rel)
    if need > limit:
        room = limit - len(longest.rel) - 1
        raise ValueError(
            f"Paths would be {need} characters, over the Windows limit of {limit}. "
            f"Use an output folder + package name of at most {room} characters "
            f"(now {len(str(package_root))}: {package_root}). Longest file: {longest.rel}"
        )


def zip_path_for(package_root: Path) -> Path:
    """``{name}.zip`` beside the package; with_suffix would cut a dotted name."""
    return package_root.parent / f"{package_root.name}.zip"


def default_name(project: str, assets: list[str]) -> str:
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M")
    who = assets[0] if len(assets) == 1 else f"{len(assets)}assets"
    return f"{project}_{who}_{stamp}"


def _report_source_issues(plan: Plan, say: Log) -> None:
    """Log what is already broken on the source: missing paths, invalid USD."""
    for m in plan.missing:
        say(f"  MISSING on source: {m.ref}  (in {m.layer})")
    for layer in plan.text_layers:
        say(f"  NOT VALID USD on source (rewritten as text): {layer}")


def package_assets(
    projects_root: str | Path,
    project: str,
    assets: list[str],
    out_root: str | Path,
    name: str | None = None,
    copy_mode: str = "auto",
    make_zip: bool = False,
    dry_run: bool = False,
    verbose: bool = True,
    log: Log | None = None,
    progress: Progress | None = None,
) -> dict:
    """Build a relocatable package of ``assets``. Returns the manifest summary.

    Messages go to ``log`` (the UI passes its signal; default ``print``), so
    nothing swaps the process-wide stdout. ``progress(phase, snapshot)`` is
    told each phase as it starts ("plan", "transfer", "relocate", "verify",
    "zip", "done"); during "transfer" it also gets byte snapshots with an ETA, and
    elsewhere the snapshot is None (no meaningful measure). Without it, the
    transfer logs a progress line every 5%.
    """
    sink = log or print

    def say(msg: str) -> None:
        if verbose:
            sink(msg)

    def phase(name: str) -> None:
        if progress:
            progress(name, None)

    projects_root = Path(canonical(str(projects_root)))
    metal_root = str(projects_root.parent)
    asset_roots = [projects_root / project / "Production" / "Assets" / a for a in assets]
    for root in asset_roots:
        if not root.is_dir():
            raise FileNotFoundError(f"Asset folder not found: {root}")

    package_root = Path(out_root) / (name or default_name(project, assets))
    if any(_inside(str(package_root), str(r)) for r in asset_roots):
        raise ValueError(f"Output {package_root} is inside a source asset folder.")

    say(f"[package] {project}: {', '.join(assets)}")
    say(f"[package] output : {package_root}")
    phase("plan")
    plan = plan_package(asset_roots, metal_root, say)
    check_path_lengths(plan, package_root)
    external = [f for f in plan.files if f.rel.startswith("_external/")]
    if external:
        say(f"[package] WARNING: {len(external)} file(s) live outside {metal_root} and go "
            f"under _external/ (e.g. {external[0].src}).")
    sizes = {f.src: os.path.getsize(f.src) for f in plan.files}
    total_bytes = sum(sizes.values())
    say(f"[package] {total_bytes / 1e9:.2f} GB to transfer")

    summary: dict[str, Any] = {
        "mode": "relocatable",
        "project": project,
        "assets": assets,
        "package_root": str(package_root),
        "source_root": metal_root,
        "file_count": len(plan.files),
        "total_bytes": total_bytes,
        "dependencies_pulled_in": sum(1 for f in plan.files if f.reason == "dependency"),
        "external_files": len(external),
        "missing_on_source": [{"layer": m.layer, "ref": m.ref} for m in plan.missing],
        "unparseable_layers": list(plan.text_layers),
        "dry_run": dry_run,
        "transfer_method": None,
        "paths_relocated": 0,
        "problems": [],
        "zip": None,
        "built_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "built_by": os.getenv("USERNAME") or os.getenv("USER") or "unknown",
    }
    if dry_run:
        for f in plan.files:
            say(f"  {f.reason:10s} {f.rel}")
        say("")
        say("[package] DRY RUN - nothing copied")
        _report_source_issues(plan, say)
        phase("done")
        return summary

    package_root.mkdir(parents=True, exist_ok=True)
    phase("transfer")
    on_snapshot = ((lambda snap: progress("transfer", snap)) if progress
                   else _logging_progress(say))
    summary["transfer_method"] = transfer(plan, package_root, copy_mode, say, sizes, on_snapshot)
    phase("relocate")
    summary["paths_relocated"] = relocate_layers(plan, package_root, metal_root, say)
    phase("verify")
    summary["problems"] = verify_package(plan, package_root, metal_root)

    _write_readme(package_root, project, assets, plan)
    _write_localizer(package_root)
    manifest = dict(summary, files=[f.__dict__ for f in plan.files])
    (package_root / "package_manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    if make_zip:
        phase("zip")
        summary["zip"] = _make_zip(package_root, zip_path_for(package_root), say)
    phase("done")

    say("")
    say("[package] DONE")
    _report_source_issues(plan, say)
    for p in summary["problems"]:
        say(f"  PROBLEM: {p}")
    if not summary["problems"]:
        say("  verification : every USD path is relative and resolves inside the package  OK")
    return summary
