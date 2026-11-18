"""
project_config.py — Load, generate, and persist project_config.yaml.

The YAML is machine-written (never hand-authored).
On first use, sync_from_shotgrid() generates it from ShotGrid data.
After that it becomes the live record — shot edits update it in place.

File location:
    {ROOT_PATH}/projects/{PROJECT}/meta/project_config.yaml
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

try:
    import yaml
except ImportError:
    yaml = None  # type: ignore[assignment]


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------

@dataclass
class ShotEntry:
    id: str
    name: str = ""
    sg_id: int | None = None


@dataclass
class SequenceEntry:
    id: str
    name: str = ""
    shots: list[ShotEntry] = field(default_factory=list)


@dataclass
class ProjectConfig:
    project: str
    root: str
    fps_default: float = 24.0
    handle_default: int = 8
    source_version: str = "2.0.0"
    last_synced_from_shotgrid: str | None = None
    sequences: list[SequenceEntry] = field(default_factory=list)

    def get_sequence(self, seq_id: str) -> SequenceEntry | None:
        return next((s for s in self.sequences if s.id == seq_id), None)

    def get_shot(self, seq_id: str, shot_id: str) -> ShotEntry | None:
        seq = self.get_sequence(seq_id)
        return next((s for s in (seq.shots if seq else []) if s.id == shot_id), None)


# ---------------------------------------------------------------------------
# Path helpers
# ---------------------------------------------------------------------------

def config_path_for_project(project: str, config_root: Path) -> Path:
    return Path(config_root) / project / "meta" / "project_config.yaml"


# ---------------------------------------------------------------------------
# Load
# ---------------------------------------------------------------------------

def load_config(project: str, config_root: Path) -> ProjectConfig:
    """Load project_config.yaml for *project* from *config_root*.

    Raises FileNotFoundError if the config has not been created yet.
    Call sync_from_shotgrid() to generate it for the first time.
    """
    _require_yaml()
    path = config_path_for_project(project, config_root)
    if not path.exists():
        raise FileNotFoundError(
            f"project_config.yaml not found for '{project}' at {path}. "
            "Run sync_from_shotgrid() to generate it."
        )
    with open(path, "r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)
    return _parse_config(raw)


def _parse_config(raw: dict) -> ProjectConfig:
    sequences = []
    for seq_raw in raw.get("sequences", []):
        shots = [
            ShotEntry(
                id     = str(s["id"]),
                name   = s.get("name", ""),
                sg_id  = s.get("sg_id"),
            )
            for s in seq_raw.get("shots", [])
        ]
        sequences.append(SequenceEntry(
            id     = str(seq_raw["id"]),
            name   = seq_raw.get("name", ""),
            shots  = shots,
        ))
    return ProjectConfig(
        project                    = raw["project"],
        root                       = raw.get("root", ""),
        fps_default                = float(raw.get("fps_default", 24.0)),
        handle_default             = int(raw.get("handle_default", 8)),
        source_version             = raw.get("source_version", "2.0.0"),
        last_synced_from_shotgrid  = raw.get("last_synced_from_shotgrid"),
        sequences                  = sequences,
    )


# ---------------------------------------------------------------------------
# Save
# ---------------------------------------------------------------------------

def save_config(config: ProjectConfig, config_root: Path) -> Path:
    """Write *config* to disk as project_config.yaml. Returns the written path."""
    _require_yaml()
    path = config_path_for_project(config.project, config_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        yaml.dump(_serialize_config(config), fh, default_flow_style=False, allow_unicode=True, sort_keys=False)
    return path


def _serialize_config(config: ProjectConfig) -> dict:
    sequences = []
    for seq in config.sequences:
        sequences.append({
            "id":    seq.id,
            "name":  seq.name,
            "shots": [
                {k: v for k, v in {"id": sh.id, "name": sh.name, "sg_id": sh.sg_id}.items() if v is not None}
                for sh in seq.shots
            ],
        })
    result = {
        "project":                   config.project,
        "root":                      config.root,
        "fps_default":               config.fps_default,
        "handle_default":            config.handle_default,
        "source_version":            config.source_version,
        "sequences":                 sequences,
    }
    if config.last_synced_from_shotgrid is not None:
        result["last_synced_from_shotgrid"] = config.last_synced_from_shotgrid
    return result


# ---------------------------------------------------------------------------
# ShotGrid sync (Phase 1)
# ---------------------------------------------------------------------------

@dataclass
class SyncResult:
    """Outcome of a sync_from_shotgrid() run.

    The counts exist so the caller can say what actually changed instead of
    reporting a bare "sync complete" over a run that fetched nothing.
    """
    config: ProjectConfig
    new_sequences: list[str] = field(default_factory=list)
    new_shots: list[str] = field(default_factory=list)      # "SEQ/SHOT"
    errors: list[str] = field(default_factory=list)

    @property
    def added(self) -> int:
        return len(self.new_shots)


def sync_from_shotgrid(project: str, env: dict, config_root: Path) -> SyncResult:
    """Pull the shot list from ShotGrid/bullet and write project_config.yaml.

    Safe to call repeatedly — merges new shots in, never removes existing ones.
    Existing shot entries are preserved; a missing sg_id/name on an existing
    entry (e.g. one created by a filesystem fallback) is filled in from
    ShotGrid, but an entry that already has one is never overwritten.

    Raises RuntimeError when ShotGrid returned no sequences at all — that is a
    failed query, not an up-to-date project, and writing a config (and stamping
    last_synced_from_shotgrid) in that case would report success for a sync
    that fetched nothing.
    """
    from datetime import datetime, timezone
    from framerange_manager.project.source import ShotGridSource, natural_key

    src = ShotGridSource(env)
    sequences_raw, errors = _fetch_sequences(src, project)

    if not sequences_raw:
        detail = "; ".join(errors) if errors else "ShotGrid returned no sequences"
        raise RuntimeError(
            f"Sync aborted for '{project}' - nothing written: {detail}"
        )

    # Load existing config if present (to preserve manual edits / sg_ids)
    try:
        existing = load_config(project, config_root)
    except FileNotFoundError:
        root_path = _resolve_root(env)
        existing = ProjectConfig(
            project  = project,
            root     = str(root_path / "projects" / project),
            fps_default     = float(env.get("FPS_DEFAULT", 24.0)),
            handle_default  = int(env.get("HANDLE_DEFAULT", 8)),
        )

    seq_map = {s.id: s for s in existing.sequences}
    new_sequences: list[str] = []
    new_shots: list[str] = []

    for seq_id, shot_stubs in sequences_raw.items():
        if seq_id not in seq_map:
            seq_map[seq_id] = SequenceEntry(id=seq_id)
            new_sequences.append(seq_id)
        seq = seq_map[seq_id]
        shot_map = {sh.id: sh for sh in seq.shots}
        for stub in shot_stubs:
            entry = shot_map.get(stub.shot_id)
            if entry is None:
                shot_map[stub.shot_id] = ShotEntry(
                    id    = stub.shot_id,
                    name  = stub.name,
                    sg_id = stub.sg_id,
                )
                new_shots.append(f"{seq_id}/{stub.shot_id}")
            else:
                # Backfill only — an existing value is left alone.
                if entry.sg_id is None and stub.sg_id is not None:
                    entry.sg_id = stub.sg_id
                if not entry.name and stub.name:
                    entry.name = stub.name
        # Shot-number order, not merge order: a shot added mid-show would
        # otherwise be appended after every existing shot, both here and in the
        # UI tree, which reads as the shot not having synced at all.
        seq.shots = sorted(shot_map.values(), key=lambda sh: natural_key(sh.id))

    existing.sequences = sorted(seq_map.values(), key=lambda s: natural_key(s.id))
    existing.last_synced_from_shotgrid = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    save_config(existing, config_root)
    print(
        f"[framerange] project_config.yaml written for '{project}' - "
        f"{len(new_shots)} new shot(s), {len(new_sequences)} new sequence(s)"
    )
    for err in errors:
        print(f"[framerange] sync warning: {err}")
    return SyncResult(
        config        = existing,
        new_sequences = new_sequences,
        new_shots     = new_shots,
        errors        = errors,
    )


def _fetch_sequences(src, project: str) -> tuple[dict[str, list], list[str]]:
    """Return ({seq_id: [ShotStub, ...]}, errors) for all sequences in *project*.

    A sequence whose shot query failed is reported in *errors* rather than
    landing in the result as an empty list — an empty sequence and a failed
    query must not look the same to the caller.
    """
    sequences: dict[str, list] = {}
    errors: list[str] = []

    seq_ids = src.list_sequences(project)
    if not seq_ids:
        err = getattr(src, "last_error", None)
        if err:
            errors.append(err)
        return sequences, errors

    for seq_id in seq_ids:
        shots = src.list_shots(project, seq_id)
        err = getattr(src, "last_error", None)
        if not shots and err:
            errors.append(err)
            continue
        sequences[seq_id] = shots
    return sequences, errors


def _resolve_root(env: dict) -> Path:
    root = env.get("ROOT_PATH") or env.get("B_ROOT_PATH", "Q:/METAL")
    return Path(str(root).replace("\\", "/"))


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _require_yaml():
    if yaml is None:
        raise ImportError(
            "pyyaml is required for project_config operations. "
            "Install it with: pip install pyyaml"
        )
