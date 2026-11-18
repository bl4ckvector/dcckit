"""
ShotSource abstraction — decouples shot discovery from the data backend.

Phase 1: ShotGridSource  — reads from ShotGrid / bullet.py offline stub
Phase 2: FileSource      — reads from project_config.yaml (no ShotGrid)

Active source is selected by env.json key "FRAMERANGE_SOURCE": "shotgrid" | "file".
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol, TYPE_CHECKING, runtime_checkable

if TYPE_CHECKING:
    from framerange_manager.core.schema import ShotFrameRange


@dataclass
class ShotStub:
    """Minimal shot descriptor used for shot discovery and hint loading."""
    shot_id: str
    sequence_id: str
    project: str
    name: str = ""
    sg_id: int | None = None
    # Editorial cut points
    sg_cut_in: int | None = None
    sg_cut_out: int | None = None
    # Full range including handles (sg_head_in / sg_tail_out in ShotGrid)
    sg_head_in: int | None = None
    sg_tail_out: int | None = None
    sg_fps: float | None = None
    sg_cut_frame_range: str | None = None   # e.g. "1009-1040"
    sg_full_frame_range: str | None = None  # e.g. "993-1056"


@runtime_checkable
class ShotSource(Protocol):
    def list_projects(self) -> list[str]: ...
    def list_sequences(self, project: str) -> list[str]: ...
    def list_shots(self, project: str, sequence: str) -> list[ShotStub]: ...
    def get_frame_range_hint(
        self, stub: ShotStub, handle_default: int = 8
    ) -> "ShotFrameRange | None": ...


def natural_key(name: str) -> tuple:
    """Sort key that orders embedded numbers numerically, not lexically.

    Shot codes must sort by shot number: SPG_4200 before SPG_10000, and
    SPG_4200 between SPG_4190 and SPG_4430. ShotGrid returns shots in creation
    order, so without this a shot added later lands at the bottom of the tree
    instead of at its number — which reads as "the new shot never synced".
    """
    parts = re.split(r"(\d+)", name)
    return tuple(
        (1, int(p), "") if p.isdigit() else (0, 0, p.lower())
        for p in parts if p != ""
    )


def sort_stubs(stubs: list[ShotStub]) -> list[ShotStub]:
    """Shot stubs in shot-number order. Returns a new list."""
    return sorted(stubs, key=lambda s: natural_key(s.shot_id))


def _parse_frame_range_str(s: str | None) -> tuple[int, int] | None:
    """Parse a ShotGrid frame-range string like '993-1056' → (993, 1056)."""
    if not s:
        return None
    try:
        parts = s.strip().split("-")
        if len(parts) == 2:
            return (int(parts[0]), int(parts[1]))
    except (ValueError, AttributeError):
        pass
    return None


def _frame_range_from_fields(
    *, project: str, sequence: str, shot: str,
    cut_in: int | None, cut_out: int | None,
    head_in: int | None, tail_out: int | None,
    fps: float | None,
    cut_frame_range: str | None, full_frame_range: str | None,
) -> "ShotFrameRange | None":
    """Shared conversion: raw ShotGrid frame-range fields -> ShotFrameRange.

    Used by both get_frame_range_hint() (from an already-fetched ShotStub) and
    pull_frame_range() (from a live re-fetch) so the two stay in lockstep.
    """
    from framerange_manager.core.schema import ShotFrameRange

    fps = fps if fps else 24.0

    # Priority 1: full_frame_range text + cut_in / cut_out numerics.
    # Start/End come from the full range string; Cut In/Out from the numeric fields.
    # e.g. OSS: full="993-1056", cut_in=1001, cut_out=1048 → hi=8, ho=8
    full = _parse_frame_range_str(full_frame_range)
    if full and cut_in is not None and cut_out is not None:
        start, end = full
        return ShotFrameRange(
            project=project, sequence=sequence, shot=shot,
            start_frame=start, end_frame=end,
            handle_in=max(cut_in - start, 0), handle_out=max(end - cut_out, 0),
            fps=fps, cut_frame_range=cut_frame_range or "", full_frame_range=full_frame_range or "",
        )

    # Priority 2: head_in / tail_out numeric fields.
    # e.g. SUND: head_in=1001, tail_out=1250, cut_in=1009, cut_out=1243
    if cut_in is not None and cut_out is not None:
        if head_in is not None and tail_out is not None:
            hi = max(cut_in - head_in, 0)
            ho = max(tail_out - cut_out, 0)
            start = cut_in - hi
            end   = cut_out + ho
        else:
            start, end = cut_in, cut_out
            hi = ho = 0
        return ShotFrameRange(
            project=project, sequence=sequence, shot=shot,
            start_frame=start, end_frame=end,
            handle_in=hi, handle_out=ho,
            fps=fps, cut_frame_range=cut_frame_range or "", full_frame_range=full_frame_range or "",
        )

    return None


# ---------------------------------------------------------------------------
# Phase 1: ShotGrid source
# ---------------------------------------------------------------------------

class ShotGridSource:
    """Reads shot hierarchy via metal.utils.shotgun / bullet wrapper functions.

    Both modules expose:
        get_projects_from_shotgrid()                    → list[{name, id, ...}] | None
        get_sequences_from_shotgrid(project_id)         → list[{name, id, ...}] | None
        get_shots_from_shotgrid(project_id, sequence_id)→ list[{name, id, cut_in, cut_out, fps, ...}] | None

    All lookups use numeric IDs internally; name->id mappings are cached on first
    use and resolved lazily, so list_sequences()/list_shots() can be called
    without priming the caches via list_projects() first. Each call still
    re-queries ShotGrid — the caches hold only id lookups, never result sets, so
    a repeated call always reflects shots/sequences added since the last one.
    """

    def __init__(self, env: dict):
        self._env = env
        self._sg = self._connect(env)
        # name → numeric id caches populated lazily
        self._project_ids: dict[str, int] = {}
        self._sequence_ids: dict[str, int] = {}  # keyed by (project, seq_name)
        # Set whenever list_projects/list_sequences/list_shots comes back empty
        # because of an actual failure (exception, unresolved id) rather than
        # ShotGrid genuinely having nothing — callers use this to tell "SG
        # query failed, silently fell back to filesystem" apart from "this
        # project/sequence really is empty". Cleared to None on success.
        self.last_error: str | None = None

    @staticmethod
    def _connect(env: dict):
        if env.get("SHOTGUN"):
            from utils import shotgun as sg
            return sg
        else:
            from utils import bullet as sg
            return sg

    def list_projects(self) -> list[str]:
        try:
            projects = self._sg.get_projects_from_shotgrid() or []
            names = []
            for p in projects:
                name = p.get("name", "")
                if name:
                    self._project_ids[name] = p["id"]
                    names.append(name)
            self.last_error = None
            return names
        except Exception as exc:
            self.last_error = f"list_projects: {exc}"
            return []

    def list_sequences(self, project: str) -> list[str]:
        project_id = self._resolve_project_id(project)
        if project_id is None:
            self.last_error = f"list_sequences: project id not resolved for {project!r}"
            return []
        try:
            seqs = self._sg.get_sequences_from_shotgrid(project_id) or []
            names = []
            for s in seqs:
                name = s.get("name", "")
                if not name:
                    continue
                # The id cache is a name->id lookup, NOT an "already seen" filter.
                # Skipping already-cached names made every call after the first
                # return an empty list, which callers read as "ShotGrid has no
                # sequences" and quietly replaced with a filesystem scan —
                # hiding any shot that exists in ShotGrid but not yet on disk.
                self._sequence_ids[(project, name)] = s["id"]
                names.append(name)
            self.last_error = None
            return sorted(names, key=natural_key)
        except Exception as exc:
            self.last_error = f"list_sequences: {exc}"
            return []

    def _resolve_project_id(self, project: str) -> int | None:
        """Project id for *project*, populating the cache on first use.

        Resolved lazily so a freshly constructed source (e.g. the one inside
        sync_from_shotgrid) works without the caller having to remember to
        call list_projects() first.
        """
        if project not in self._project_ids:
            self.list_projects()
        return self._project_ids.get(project)

    def _resolve_sequence_id(self, project: str, sequence: str) -> int | None:
        """Sequence id for *project*/*sequence*, populating the cache on first use."""
        if (project, sequence) not in self._sequence_ids:
            self.list_sequences(project)
        return self._sequence_ids.get((project, sequence))

    def list_shots(self, project: str, sequence: str) -> list[ShotStub]:
        project_id  = self._resolve_project_id(project)
        sequence_id = self._resolve_sequence_id(project, sequence)
        if project_id is None or sequence_id is None:
            self.last_error = (
                f"list_shots: project/sequence id not resolved for "
                f"{project!r}/{sequence!r}"
            )
            return []
        try:
            # Use raw SG client to fetch the full frame range fields that the
            # wrapper function does not include (sg_head_in, sg_tail_out, sg_frame_rate).
            from utils import shotgun as _sg_mod
            raw = _sg_mod._get_sg().find(
                "Shot",
                [
                    ["project", "is", {"type": "Project", "id": project_id}],
                    ["sg_sequence", "is", {"type": "Sequence", "id": sequence_id}],
                ],
                ["code", "sg_cut_in", "sg_cut_out", "sg_head_in", "sg_tail_out",
                 "sg_frame_rate", "sg_status_list",
                 "sg_cut_frame_range", "sg_full_frame_range"],
            ) or []
            self.last_error = None
        except Exception as exc:
            self.last_error = f"list_shots: {exc}"
            return []

        def _int(v):
            return int(v) if v is not None else None

        def _float(v):
            return float(v) if v is not None else None

        # ShotGrid returns shots in creation order, so a shot added mid-show
        # arrives after every shot created before it. Sort by shot number here,
        # at the source, so the tree, the overview table, and the shot order
        # written into project_config.yaml all agree.
        return sort_stubs([
            ShotStub(
                shot_id             = s["code"],
                sequence_id         = sequence,
                project             = project,
                name                = s["code"],
                sg_id               = s.get("id"),
                sg_cut_in           = _int(s.get("sg_cut_in")),
                sg_cut_out          = _int(s.get("sg_cut_out")),
                sg_head_in          = _int(s.get("sg_head_in")),
                sg_tail_out         = _int(s.get("sg_tail_out")),
                sg_fps              = _float(s.get("sg_frame_rate")),
                sg_cut_frame_range  = s.get("sg_cut_frame_range") or "",
                sg_full_frame_range = s.get("sg_full_frame_range") or "",
            )
            for s in raw if s.get("code")
        ])

    def get_frame_range_hint(
        self, stub: ShotStub, handle_default: int = 8
    ) -> "ShotFrameRange | None":
        """Frame range implied by *stub*'s already-fetched ShotGrid fields
        (i.e. as of the last list_shots() call — no network round-trip here)."""
        return _frame_range_from_fields(
            project          = stub.project,
            sequence         = stub.sequence_id,
            shot             = stub.shot_id,
            cut_in           = stub.sg_cut_in,
            cut_out          = stub.sg_cut_out,
            head_in          = stub.sg_head_in,
            tail_out         = stub.sg_tail_out,
            fps              = stub.sg_fps,
            cut_frame_range  = stub.sg_cut_frame_range,
            full_frame_range = stub.sg_full_frame_range,
        )

    def pull_frame_range(
        self, sg_id: int, *, project: str, sequence: str, shot: str
    ) -> "ShotFrameRange | None":
        """Live equivalent of get_frame_range_hint(): re-fetches sg_id from
        ShotGrid right now rather than using a possibly-stale cached stub.
        Returns None if ShotGrid is unreachable or has no range data for it.
        """
        remote = self.get_remote_fields(sg_id)
        if remote is None:
            return None
        return _frame_range_from_fields(
            project=project, sequence=sequence, shot=shot,
            cut_in           = remote.get("sg_cut_in"),
            cut_out          = remote.get("sg_cut_out"),
            head_in          = remote.get("sg_head_in"),
            tail_out         = remote.get("sg_tail_out"),
            fps              = remote.get("sg_frame_rate"),
            cut_frame_range  = remote.get("sg_cut_frame_range"),
            full_frame_range = remote.get("sg_full_frame_range"),
        )

    def get_remote_fields(self, sg_id: int) -> dict | None:
        """Re-fetch the current frame-range fields for *sg_id* from ShotGrid.

        Used right before a push to detect edits made outside this tool (e.g. by
        editorial) since the shot was last listed. Returns None when the
        connection is unavailable (offline/bullet mode, missing credentials, or
        a network error).
        """
        get_sg = getattr(self._sg, "_get_sg", None)
        if get_sg is None:
            return None
        try:
            return get_sg().find_one("Shot", [["id", "is", sg_id]], _PUSH_FIELDS)
        except Exception:
            return None

    def push_frame_range(self, sg_id: int, payload: dict) -> None:
        """Write *payload* (from build_push_payload()) to the ShotGrid Shot record."""
        get_sg = getattr(self._sg, "_get_sg", None)
        if get_sg is None:
            raise RuntimeError("ShotGrid connection unavailable — cannot push frame range.")
        get_sg().update("Shot", sg_id, payload)


# ---------------------------------------------------------------------------
# Push-back: local edits → ShotGrid
# ---------------------------------------------------------------------------

_PUSH_FIELDS = [
    "sg_cut_in", "sg_cut_out", "sg_head_in", "sg_tail_out", "sg_cut_duration",
    "sg_frame_rate", "sg_cut_frame_range", "sg_full_frame_range",
]


@dataclass(frozen=True)
class ShotGridConflict:
    """A frame-range field that changed in ShotGrid since this tool last read it."""
    field: str
    last_synced: object
    current_remote: object
    about_to_write: object


def uses_full_range_convention(stub: ShotStub) -> bool:
    """True if this shot's ShotGrid record uses the sg_full_frame_range text
    convention (Priority 1 in get_frame_range_hint) rather than the
    sg_head_in / sg_tail_out numeric convention (Priority 2)."""
    return bool(stub.sg_full_frame_range)


def build_push_payload(fr: "ShotFrameRange", *, use_full_range_convention: bool) -> dict:
    """Frame-range fields to write back to ShotGrid.

    Mirrors the read priority in get_frame_range_hint() so that re-reading the
    shot after a push reproduces the same start/end/handle values.
    """
    payload = {
        "sg_cut_in":          fr.cut_in,
        "sg_cut_out":         fr.cut_out,
        "sg_cut_duration":    fr.cut_duration,
        "sg_frame_rate":      fr.fps,
        "sg_cut_frame_range": f"{fr.cut_in}-{fr.cut_out}",
    }
    if use_full_range_convention:
        payload["sg_full_frame_range"] = f"{fr.start_frame}-{fr.end_frame}"
    else:
        payload["sg_head_in"]  = fr.start_frame
        payload["sg_tail_out"] = fr.end_frame
    return payload


def find_push_conflicts(
    last_synced: ShotStub, remote_now: dict | None, payload: dict
) -> list[ShotGridConflict]:
    """Compare the ShotGrid values seen at last sync vs right now, for any field
    this push is about to overwrite. A mismatch means the field was changed in
    ShotGrid independently of this tool (e.g. by editorial) since then.
    """
    if remote_now is None:
        return []
    baseline = {
        "sg_cut_in":           last_synced.sg_cut_in,
        "sg_cut_out":          last_synced.sg_cut_out,
        "sg_head_in":          last_synced.sg_head_in,
        "sg_tail_out":         last_synced.sg_tail_out,
        "sg_frame_rate":       last_synced.sg_fps,
        "sg_cut_frame_range":  last_synced.sg_cut_frame_range or None,
        "sg_full_frame_range": last_synced.sg_full_frame_range or None,
    }
    conflicts = []
    for field, new_value in payload.items():
        old_value = baseline.get(field)
        remote_value = remote_now.get(field)
        if old_value is not None and remote_value is not None and old_value != remote_value:
            conflicts.append(ShotGridConflict(
                field=field, last_synced=old_value,
                current_remote=remote_value, about_to_write=new_value,
            ))
    return conflicts


# ---------------------------------------------------------------------------
# Phase 2: File source (no ShotGrid)
# ---------------------------------------------------------------------------

class FileSource:
    """Reads shot hierarchy from project_config.yaml — no ShotGrid dependency."""

    def __init__(self, config_root: Path):
        self._root = Path(config_root)
        self._cache: dict[str, object] = {}

    def _load(self, project: str):
        if project not in self._cache:
            from framerange_manager.project.project_config import load_config
            self._cache[project] = load_config(project, config_root=self._root)
        return self._cache[project]

    def invalidate(self, project: str | None = None) -> None:
        """Drop the cached project_config.yaml for *project* (all projects when
        None) so the next listing re-reads it from disk.

        Called after a sync rewrites the YAML — without it the UI keeps serving
        the config it loaded at startup and newly synced shots never appear.
        """
        if project is None:
            self._cache.clear()
        else:
            self._cache.pop(project, None)

    def list_projects(self) -> list[str]:
        configs = list(self._root.glob("*/meta/project_config.yaml"))
        return [c.parent.parent.name for c in configs]

    def list_sequences(self, project: str) -> list[str]:
        cfg = self._load(project)
        return sorted((s.id for s in cfg.sequences), key=natural_key)

    def list_shots(self, project: str, sequence: str) -> list[ShotStub]:
        cfg = self._load(project)
        seq = next((s for s in cfg.sequences if s.id == sequence), None)
        if seq is None:
            return []
        return sort_stubs([
            ShotStub(
                shot_id     = sh.id,
                sequence_id = sequence,
                project     = project,
                name        = sh.name,
                sg_id       = sh.sg_id,
            )
            for sh in seq.shots
        ])

    def get_frame_range_hint(
        self, stub: ShotStub, handle_default: int = 8
    ) -> "ShotFrameRange | None":
        """FileSource has no cut-in/cut-out hints; return None so the UI starts blank."""
        return None


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------

def make_source(env: dict, config_root: Path | None = None) -> ShotSource:
    """Return the active ShotSource based on FRAMERANGE_SOURCE in env.json."""
    source_type = env.get("FRAMERANGE_SOURCE", "shotgrid").lower()
    if source_type == "file":
        if config_root is None:
            raise ValueError("config_root must be provided when FRAMERANGE_SOURCE=file")
        return FileSource(config_root)
    return ShotGridSource(env)

