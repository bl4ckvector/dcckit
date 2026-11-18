"""session.py — the operations behind the SEQR window, with no Qt in them.

The UI calls these on worker threads and only draws the results, so every
behaviour the grid shows is testable headlessly with a fake ``Source``.
"""
from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Protocol

from . import jobgraph, manifest as mf, paths
from .renders import RenderSummary, render_summary


class Source(Protocol):
    """Read-only pipeline data. ``MetalSource`` in production, a fake in tests."""
    def projects(self) -> list[str]: ...
    def sequences(self, show: str) -> list[str]: ...
    def shots(self, show: str, sequence: str) -> list[dict]: ...
    def show_resolution(self, show: str) -> tuple[int, int] | None: ...
    def get_env(self, key: str) -> str | None: ...
    def synced_at(self) -> str | None: ...


class MetalSource:
    """``metal_api`` behind the ``Source`` protocol.

    Written against the 0.2.0 surface deployed on Q:. Anything newer
    (``show_resolution`` arrived in 0.3.0) is looked up with getattr.
    """

    def __init__(self, api) -> None:
        self._api = api

    @classmethod
    def locate(cls) -> "MetalSource | None":
        api = paths.import_metal_api()
        return cls(api) if api is not None else None

    def projects(self) -> list[str]:
        return [p["name"] for p in self._api.get_projects()]

    def sequences(self, show: str) -> list[str]:
        return [s["name"] for s in self._api.get_sequences(show)]

    def shots(self, show: str, sequence: str) -> list[dict]:
        return self._api.get_shots(show, sequence)

    def show_resolution(self, show: str) -> tuple[int, int] | None:
        lookup = getattr(self._api, "show_resolution", None)
        return lookup(show) if lookup else None

    def get_env(self, key: str) -> str | None:
        try:
            return self._api.get_env(key)
        except KeyError:
            return None

    def synced_at(self) -> str | None:
        return self._api.synced_at()


@dataclass(frozen=True)
class SequenceView:
    """Everything the grid draws for one sequence."""
    show: str
    sequence: str
    manifest: dict
    manifest_path: Path
    manifest_on_disk: bool
    hip: Path | None
    renders: dict = field(default_factory=dict)   # shot -> RenderSummary

    def shot_names(self) -> list[str]:
        shots = self.manifest["shots"]
        return sorted(shots, key=lambda n: shots[n]["cut_order"])


@dataclass(frozen=True)
class PlannedShot:
    shot: str
    version: int
    jobs: list


class SequenceSession:
    def __init__(self, source: Source, root: Path | str | None = None) -> None:
        self.source = source
        self.root = root

    # ---- loading ------------------------------------------------------------

    def load(self, show: str, sequence: str, passes: list[str]) -> SequenceView:
        """Rebuild the manifest from the project DB, keeping the artist's toggles."""
        target = paths.manifest_path(show, sequence, self.root)
        try:
            previous = mf.load_manifest(target)
            on_disk = True
        except mf.ManifestError:
            previous, on_disk = None, False
        data = mf.build_manifest(
            show, sequence, self.source.shots(show, sequence),
            root=self.root, passes=passes,
            default_resolution=self.source.show_resolution(show),
            previous=previous,
        )
        renders = {
            name: render_summary(Path(entry["shot_path"]), data["passes"], entry["frame_range"])
            for name, entry in data["shots"].items()
        }
        return SequenceView(show, sequence, data, target, on_disk,
                            paths.latest_seq_hip(show, sequence, self.root), renders)

    # ---- edits (return new objects; never mutate the view) --------------------

    @staticmethod
    def set_enabled(view: SequenceView, shot: str, enabled: bool) -> SequenceView:
        entry = view.manifest["shots"][shot]
        if enabled and entry["problems"]:
            raise ValueError(f"{shot} cannot render: {', '.join(entry['problems'])}")
        data = copy.deepcopy(view.manifest)
        data["shots"][shot]["enabled"] = enabled
        return SequenceView(view.show, view.sequence, data, view.manifest_path,
                            view.manifest_on_disk, view.hip, view.renders)

    def write(self, view: SequenceView) -> SequenceView:
        mf.write_manifest(view.manifest, view.manifest_path)
        return SequenceView(view.show, view.sequence, view.manifest, view.manifest_path,
                            True, view.hip, view.renders)

    # ---- farm -----------------------------------------------------------------

    def plan(self, view: SequenceView, shots: list[str], hip: Path | None = None,
             farm: jobgraph.FarmSettings = jobgraph.FarmSettings(),
             manifest_file: Path | None = None) -> list[PlannedShot]:
        """Farm jobs for ``shots``. Raises JobGraphError / ValueError with the reason."""
        hip = hip or view.hip
        if hip is None:
            raise ValueError(
                f"No sequence hip in {paths.seq_hip_dir(view.show, view.sequence, self.root)} "
                f"(expected {view.sequence}_lighting_v###.hip)"
            )
        if not shots:
            raise ValueError("Select at least one shot")
        houdini = jobgraph.houdini_install(self.source.get_env("HOUDINI_PATH") or "")
        batch = f"{view.sequence} lighting {datetime.now():%Y%m%d-%H%M%S}"
        planned = []
        for shot in shots:
            shot_path = Path(view.manifest["shots"][shot]["shot_path"])
            version = paths.next_version(paths.shot_render_root(shot_path))
            jobs = jobgraph.build_shot_jobs(view.manifest, shot, version, hip,
                                            manifest_file or view.manifest_path, houdini, batch, farm)
            planned.append(PlannedShot(shot, version, jobs))
        return planned


    def snapshot_manifest(self, view: SequenceView) -> Path:
        """Freeze the manifest for one submit: manifests/seqr_manifest_v###.json.

        Jobs read the snapshot, so toggling shots in the grid after a submit can
        never change what queued jobs render.
        """
        folder = paths.manifest_archive_dir(view.show, view.sequence, self.root)
        version = paths.next_file_version(folder, "seqr_manifest_", ".json")
        return mf.write_manifest(view.manifest, folder / f"seqr_manifest_{paths.format_version(version)}.json")

    def submit(self, view: SequenceView, shots: list[str], hip: Path | None = None,
               farm: jobgraph.FarmSettings = jobgraph.FarmSettings(), runner=None) -> list[SubmittedShot]:
        """Snapshot the manifest, then submit each shot's graph. Stops at the first refusal."""
        from seqr.farm import deadline  # noqa: PLC0415 - keeps the core import-light

        self.plan(view, shots, hip, farm)  # validate every shot before writing anything
        snapshot = self.snapshot_manifest(view)
        planned = self.plan(view, shots, hip, farm, manifest_file=snapshot)
        results = []
        for item in planned:
            submitted = deadline.submit_graph(item.jobs, **({"runner": runner} if runner else {}))
            results.append(SubmittedShot(item.shot, item.version, snapshot, submitted))
        return results


@dataclass(frozen=True)
class SubmittedShot:
    shot: str
    version: int
    manifest_snapshot: Path
    jobs: list


def plan_text(planned: list[PlannedShot]) -> str:
    blocks = []
    for item in planned:
        blocks.append(f"# {item.shot}  ->  v{item.version:03d}  ({len(item.jobs)} jobs)")
        for job in item.jobs:
            blocks.append(json.dumps({
                "key": job.key,
                "depends_on": list(job.depends_on),
                "job_info": job.job_info,
                "plugin_info": job.plugin_info,
            }, indent=2))
    return "\n".join(blocks)


__all__ = ["MetalSource", "PlannedShot", "RenderSummary", "SequenceSession", "SequenceView", "Source", "SubmittedShot", "plan_text"]
