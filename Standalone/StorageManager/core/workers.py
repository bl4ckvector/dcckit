import os
import re
import time
import datetime
import json
import subprocess
import shutil
from PySide6 import QtCore

from core.utils import _folder_bytes
from core.constants import _CATEGORY_MAP


class ScanWorker(QtCore.QThread):
    result_ready        = QtCore.Signal(list)
    unreal_ready        = QtCore.Signal(list)
    combined_ready      = QtCore.Signal(list)  # (name, total_gb, houdini_gb, unreal_gb, shot_path, unreal_path)
    shot_houdini_ready  = QtCore.Signal(str, list)
    shot_unreal_ready   = QtCore.Signal(str, list)
    progress            = QtCore.Signal(str)
    error               = QtCore.Signal(str)
    cancelled           = QtCore.Signal()
    publish_log_missing = QtCore.Signal()

    def __init__(self, scan_level: str, base_path: str,
                 cutoff_date: datetime.datetime | None,
                 shot_paths: list[tuple[str, str]] | None = None,
                 artist_filter: set[str] | None = None):
        super().__init__()
        self.scan_level    = scan_level
        self.base_path     = base_path
        self.cutoff_date   = cutoff_date
        self.shot_paths    = shot_paths
        self.artist_filter = artist_filter
        self._cancelled    = False

    def cancel(self):
        self._cancelled = True

    def run(self):
        if self.shot_paths:
            self._run_multi_shot()
            return
        try:
            if not os.path.exists(self.base_path):
                self.error.emit(f"Path not found: {self.base_path}")
                return

            with os.scandir(self.base_path) as it:
                entries = [e for e in it if e.is_dir()]

            if self.scan_level == "artist":
                # base_path = .../lighting/Houdini — derive shot_path two levels up
                lighting_path  = os.path.dirname(self.base_path)
                shot_path      = os.path.dirname(lighting_path)
                publish_events = self._load_publish_events(shot_path)

                if self.artist_filter:
                    lc_filter = {a.lower() for a in self.artist_filter}
                    entries = [e for e in entries if e.name.lower() in lc_filter]

                results = []
                for entry in entries:
                    if self._cancelled:
                        self.cancelled.emit()
                        return
                    self.progress.emit(f"Scanning {entry.name}…")
                    detail = self._artist_detail(entry.path, publish_events)
                    if detail and detail["total_gb"] > 0:
                        results.append((
                            entry.name, detail["total_gb"], entry.path,
                            detail["layers"], detail["categories"],
                        ))
                if not self._cancelled:
                    results.sort(key=lambda x: x[1], reverse=True)
                    self.result_ready.emit(results)
                if publish_events is None and not self._cancelled:
                    self.publish_log_missing.emit()
                if not self._cancelled:
                    unreal_path = os.path.join(lighting_path, "unreal", "renders")
                    self.progress.emit("Scanning Unreal renders…")
                    self.unreal_ready.emit(self._scan_unreal(unreal_path))

            elif self.scan_level == "shot":
                # One combined bar per shot showing Houdini + Unreal
                combined = []
                for entry in entries:
                    if self._cancelled:
                        self.cancelled.emit()
                        return
                    self.progress.emit(f"Scanning {entry.name}…")
                    row = self._combined_shot(entry)
                    if row:
                        combined.append(row)
                if not self._cancelled:
                    combined.sort(key=lambda x: x[1], reverse=True)
                    self.combined_ready.emit(combined)

            else:  # sequence — flatten to shots, one combined bar per shot
                shot_entries = []
                for seq_entry in entries:
                    if self._cancelled:
                        self.cancelled.emit()
                        return
                    try:
                        with os.scandir(seq_entry.path) as sit:
                            shot_entries.extend(e for e in sit if e.is_dir())
                    except PermissionError:
                        pass
                combined = []
                for entry in shot_entries:
                    if self._cancelled:
                        self.cancelled.emit()
                        return
                    self.progress.emit(f"Scanning {entry.name}…")
                    row = self._combined_shot(entry)
                    if row:
                        combined.append(row)
                if not self._cancelled:
                    combined.sort(key=lambda x: x[1], reverse=True)
                    self.combined_ready.emit(combined)

        except Exception as exc:
            self.error.emit(str(exc))

    # ── Detail scan (artist level) ────────────────────────────────────────────

    def _artist_detail(self, user_path: str, publish_events: list | None = None) -> dict | None:
        preview = os.path.join(user_path, "renders", "preview")
        if not os.path.exists(preview):
            return None
        # Build publish map for this specific artist from the shot's publishLog
        # publish_map: {pass_name: set(source_version_strings_lower)} or None
        publish_map: dict[str, set] | None = None
        if publish_events is not None:
            artist_name = os.path.basename(user_path)
            publish_map = {}
            for event in publish_events:
                for asset in event.get("assets", []):
                    pass_name      = asset.get("pass_name", "")
                    source_version = asset.get("source_version", "")
                    source_user    = asset.get("source_user", "")
                    source_path    = asset.get("source_path", "").replace("\\", "/")
                    if not pass_name or not source_version:
                        continue
                    # Legacy "houdini" source_user: resolve real username from source_path
                    if source_user.lower() == "houdini" and "/houdini/" in source_path:
                        parts    = source_path.split("/houdini/")
                        resolved = parts[1].split("/")[0] if len(parts) > 1 else ""
                    else:
                        resolved = source_user
                    if resolved.lower() != artist_name.lower():
                        continue
                    if pass_name not in publish_map:
                        publish_map[pass_name] = set()
                    publish_map[pass_name].add(source_version.lower())

        # Render-layer breakdown — subfolders of preview/
        # Each entry: (layer_name, gb, file_count, max_ver, pub_gb, pub_version_names)
        # pub_gb / pub_version_names are omitted (4-tuple) when no publish data available
        layers: list = []
        try:
            with os.scandir(preview) as it:
                for entry in it:
                    if self._cancelled:
                        return None
                    if entry.is_dir():
                        gb = _folder_bytes(entry.path) / (1024 ** 3)
                        if gb > 0:
                            fc  = self._count_files_recursive(entry.path)
                            ver = self._max_version_in(entry.path)
                            if publish_map is not None:
                                pub_versions = publish_map.get(entry.name, set())
                                pub_gb = 0.0
                                pub_version_gb: dict[str, float] = {}
                                for v_name in pub_versions:
                                    v_path = os.path.join(entry.path, v_name)
                                    if os.path.isdir(v_path):
                                        v_gb = _folder_bytes(v_path) / (1024 ** 3)
                                        pub_gb += v_gb
                                        pub_version_gb[v_name] = v_gb
                                layers.append((entry.name, gb, fc, ver, pub_gb, pub_versions, pub_version_gb))
                            else:
                                layers.append((entry.name, gb, fc, ver))
        except PermissionError:
            pass
        layers.sort(key=lambda x: x[1], reverse=True)

        total_gb = sum(t[1] for t in layers)
        if total_gb == 0:
            total_gb = _folder_bytes(preview) / (1024 ** 3)
        if total_gb == 0:
            return None

        # Category breakdown — top-level artist subfolders via _CATEGORY_MAP
        categories: dict[str, float] = {}
        try:
            with os.scandir(user_path) as it:
                for entry in it:
                    if entry.is_dir():
                        cat = _CATEGORY_MAP.get(entry.name.lower())
                        if cat:
                            gb = _folder_bytes(entry.path) / (1024 ** 3)
                            categories[cat] = categories.get(cat, 0.0) + gb
        except PermissionError:
            pass

        return {"total_gb": total_gb, "layers": layers, "categories": categories}

    def _scan_unreal(self, unreal_renders_path: str) -> list:
        if not os.path.exists(unreal_renders_path):
            return []
        results = []
        try:
            with os.scandir(unreal_renders_path) as it:
                for entry in it:
                    if self._cancelled:
                        return []
                    if entry.is_dir():
                        gb = _folder_bytes(entry.path) / (1024 ** 3)
                        if gb > 0:
                            max_ver = self._max_version_in(entry.path)
                            results.append((entry.name, gb, entry.path, max_ver))
        except PermissionError:
            pass
        results.sort(key=lambda x: x[1], reverse=True)
        return results

    def _scan_unreal_per_shot(self, shot_entries: list) -> list:
        """Return one (shot_name, total_gb, unreal_renders_path, max_ver) per shot."""
        results = []
        for entry in shot_entries:
            if self._cancelled:
                return []
            unreal_path = os.path.join(entry.path, "lighting", "unreal", "renders")
            subfolders  = self._scan_unreal(unreal_path)
            if subfolders:
                total_gb = sum(r[1] for r in subfolders)
                max_ver  = max((r[3] for r in subfolders if r[3]), default=None)
                results.append((entry.name, total_gb, unreal_path, max_ver))
        results.sort(key=lambda x: x[1], reverse=True)
        return results

    def _combined_shot(self, entry) -> tuple | None:
        """Return (name, total_gb, houdini_gb, unreal_gb, shot_path, unreal_path) or None."""
        if self._cancelled:
            return None
        unreal_path = os.path.join(entry.path, "lighting", "unreal", "renders")
        houdini_gb  = self._shot_size(entry.path)
        unreal_subs = self._scan_unreal(unreal_path)
        unreal_gb   = sum(r[1] for r in unreal_subs)
        total_gb    = houdini_gb + unreal_gb
        if total_gb <= 0:
            return None
        return (entry.name, total_gb, houdini_gb, unreal_gb, entry.path, unreal_path)

    def _run_multi_shot(self):
        for shot_name, houdini_path in self.shot_paths:
            if self._cancelled:
                self.cancelled.emit()
                return
            self.progress.emit(f"Scanning {shot_name}…")
            lighting_path  = os.path.dirname(houdini_path)
            shot_path      = os.path.dirname(lighting_path)
            publish_events = self._load_publish_events(shot_path)
            self.shot_houdini_ready.emit(
                shot_name, self._scan_houdini_dir(houdini_path, publish_events)
            )
            if self._cancelled:
                self.cancelled.emit()
                return
            unreal_path = os.path.join(lighting_path, "unreal", "renders")
            self.progress.emit(f"Scanning {shot_name} — Unreal…")
            self.shot_unreal_ready.emit(shot_name, self._scan_unreal(unreal_path))
        if not self._cancelled:
            self.result_ready.emit([])

    def _scan_houdini_dir(self, houdini_path: str,
                          publish_events: list | None = None) -> list:
        """Scan a lighting/Houdini/ directory and return per-artist results."""
        if not os.path.exists(houdini_path):
            return []
        try:
            with os.scandir(houdini_path) as it:
                entries = [e for e in it if e.is_dir()]
        except PermissionError:
            return []
        if self.artist_filter:
            lc_filter = {a.lower() for a in self.artist_filter}
            entries = [e for e in entries if e.name.lower() in lc_filter]
        results = []
        for entry in entries:
            if self._cancelled:
                return []
            detail = self._artist_detail(entry.path, publish_events)
            if detail and detail["total_gb"] > 0:
                results.append((
                    entry.name, detail["total_gb"], entry.path,
                    detail["layers"], detail["categories"],
                ))
        results.sort(key=lambda x: x[1], reverse=True)
        return results

    def _load_publish_events(self, shot_path: str) -> list | None:
        """Load publishLog.JSON for a shot. Returns raw event list or None if not found."""
        log_path = os.path.join(
            shot_path, "publish", "lighting", "renders", "publishLog.JSON"
        )
        if not os.path.isfile(log_path):
            return None
        try:
            with open(log_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, list) else None
        except (json.JSONDecodeError, OSError):
            return None

    # ── File / version helpers ────────────────────────────────────────────────

    def _count_files_recursive(self, path: str) -> int:
        total = 0
        try:
            for entry in os.scandir(path):
                if entry.is_file(follow_symlinks=False):
                    total += 1
                elif entry.is_dir(follow_symlinks=False):
                    total += self._count_files_recursive(entry.path)
        except PermissionError:
            pass
        return total

    def _max_version_in(self, path: str) -> str | None:
        """Return the highest vNNN subfolder found directly inside path, or None."""
        max_v: int | None = None
        try:
            with os.scandir(path) as it:
                for entry in it:
                    m = re.match(r'^v(\d+)$', entry.name, re.IGNORECASE)
                    if m:
                        v = int(m.group(1))
                        if max_v is None or v > max_v:
                            max_v = v
        except PermissionError:
            pass
        return f"v{max_v:03d}" if max_v is not None else None

    def _has_file_newer_than(self, path: str, cutoff: datetime.datetime) -> bool:
        """Return True if any file under path has mtime > cutoff (short-circuits)."""
        cutoff_ts = cutoff.timestamp()
        try:
            for entry in os.scandir(path):
                try:
                    if entry.stat(follow_symlinks=False).st_mtime > cutoff_ts:
                        return True
                    if entry.is_dir(follow_symlinks=False):
                        if self._has_file_newer_than(entry.path, cutoff):
                            return True
                except OSError:
                    pass
        except (PermissionError, FileNotFoundError):
            pass
        return False

    # ── Aggregation helpers (used by shot / sequence level) ───────────────────

    def _artist_size(self, user_path: str) -> float:
        preview = os.path.join(user_path, "renders", "preview")
        if not os.path.exists(preview):
            return 0.0
        return _folder_bytes(preview) / (1024 ** 3)

    def _shot_size(self, shot_path: str) -> float:
        houdini = os.path.join(shot_path, "lighting", "Houdini")
        if not os.path.exists(houdini):
            return 0.0
        total = 0.0
        try:
            with os.scandir(houdini) as it:
                for user in it:
                    if user.is_dir():
                        total += self._artist_size(user.path)
        except PermissionError:
            pass
        return total

    def _sequence_size(self, seq_path: str) -> float:
        total = 0.0
        try:
            with os.scandir(seq_path) as it:
                for shot in it:
                    if shot.is_dir():
                        total += self._shot_size(shot.path)
        except PermissionError:
            pass
        return total

    def _version_filtered_bytes(self, layer_path: str, cutoff: datetime.datetime) -> int:
        """Sum bytes of version subfolders (v001, v002, …) whose mtime <= cutoff.
        Newer version folders are skipped. Non-version entries counted unconditionally."""
        cutoff_ts = cutoff.timestamp()
        total = 0
        try:
            with os.scandir(layer_path) as it:
                for entry in it:
                    try:
                        if entry.is_file(follow_symlinks=False):
                            total += entry.stat(follow_symlinks=False).st_size
                        elif entry.is_dir(follow_symlinks=False):
                            if re.match(r'^v\d+$', entry.name, re.IGNORECASE):
                                if entry.stat(follow_symlinks=False).st_mtime <= cutoff_ts:
                                    total += _folder_bytes(entry.path)
                                # newer version — excluded from purgeable count
                            else:
                                total += _folder_bytes(entry.path)
                    except OSError:
                        pass
        except (PermissionError, FileNotFoundError):
            pass
        return total


class PurgeWorker(QtCore.QThread):
    progress    = QtCore.Signal(str, int, int)    # label, current, total
    purge_done  = QtCore.Signal(int, float, float) # file_count, gb, elapsed_secs
    purge_error = QtCore.Signal(str)

    def __init__(self, targets: list[tuple[str, float, set | None, dict]], empty_dir: str):
        super().__init__()
        self.targets   = targets
        self.empty_dir = empty_dir

    def run(self):
        start       = time.monotonic()
        total_files = 0
        errors      = []
        total       = len(self.targets)

        for i, (path, _, skip_versions, _vgm) in enumerate(self.targets):
            self.progress.emit(os.path.basename(path), i + 1, total)
            if skip_versions:
                fc, errs = self._delete_per_version(path, skip_versions)
                total_files += fc
                errors.extend(errs)
            else:
                total_files += self._count_files(path)
                result = subprocess.run(
                    ["robocopy", self.empty_dir, path, "/MIR",
                     "/NFL", "/NDL", "/NJH", "/NJS", "/NC", "/NS", "/NP"],
                    capture_output=True,
                )
                if result.returncode > 7:
                    errors.append(f"{path}  (exit {result.returncode})")
                else:
                    try:
                        os.rmdir(path)
                    except OSError:
                        pass

        try:
            os.rmdir(self.empty_dir)
        except OSError:
            pass

        elapsed  = time.monotonic() - start
        total_gb = sum(t[1] for t in self.targets)

        if errors:
            self.purge_error.emit("\n".join(errors))
        else:
            self.purge_done.emit(total_files, total_gb, elapsed)

    def _delete_per_version(self, layer_path: str, skip_versions: set) -> tuple[int, list[str]]:
        """Delete unpublished vNNN dirs under layer_path, skip any in skip_versions."""
        file_count = 0
        errors: list[str] = []
        try:
            with os.scandir(layer_path) as it:
                version_dirs = [
                    e for e in it
                    if e.is_dir() and re.match(r'^v\d+$', e.name, re.IGNORECASE)
                ]
        except (PermissionError, FileNotFoundError):
            return 0, []

        for ver_entry in version_dirs:
            if ver_entry.name.lower() in skip_versions:
                continue
            try:
                shutil.rmtree(ver_entry.path)
                file_count += 1  # approximate; exact count not needed for per-version
            except OSError as exc:
                errors.append(f"{ver_entry.path}  ({exc})")
        return file_count, errors

    def _count_files(self, path: str) -> int:
        total = 0
        try:
            for entry in os.scandir(path):
                if entry.is_file(follow_symlinks=False):
                    total += 1
                elif entry.is_dir(follow_symlinks=False):
                    total += self._count_files(entry.path)
        except (PermissionError, FileNotFoundError):
            pass
        return total
