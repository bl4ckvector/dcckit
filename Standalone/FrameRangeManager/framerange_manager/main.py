"""
Frame Range Manager — METAL plugin entry point.

Launched from the METAL Plugins menu. Adds as a tab in the main tabWidget.
Standalone launch (for development): run this file directly.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication, QComboBox, QHBoxLayout, QLabel, QMainWindow,
    QMessageBox, QPushButton, QSizePolicy, QSplitter,
    QVBoxLayout, QWidget,
)

_PLUGIN_DIR = Path(__file__).resolve().parent
_STYLE_PATH = _PLUGIN_DIR / "ui" / "style.qss"


def _describe_pull_diff(current, incoming) -> str:
    lines = [f"Pull from ShotGrid for {incoming.shot}:", ""]
    fields = [
        ("Start Frame",        current.start_frame, incoming.start_frame),
        ("End Frame",          current.end_frame,   incoming.end_frame),
        ("Handle In",          current.handle_in,   incoming.handle_in),
        ("Handle Out",         current.handle_out,  incoming.handle_out),
        ("Cut In [computed]",  current.cut_in,       incoming.cut_in),
        ("Cut Out [computed]", current.cut_out,      incoming.cut_out),
        ("FPS",                current.fps,          incoming.fps),
    ]
    changed = False
    for label, old, new in fields:
        if old != new:
            lines.append(f"  {label:<22} {old!r}  ->  {new!r}")
            changed = True
        else:
            lines.append(f"  {label:<22} {old!r}  (unchanged)")
    if not changed:
        lines.append("  No changes — form already matches ShotGrid.")
    lines += [
        "",
        "This replaces the values in the form only. Nothing is written to",
        "shot_meta.usda or ShotGrid until you click Save.",
    ]
    return "\n".join(lines)


def _describe_push(payload: dict, conflicts: list) -> str:
    lines = ["ShotGrid — will update:"]
    for field, value in payload.items():
        lines.append(f"  {field:<20} {value!r}")
    if conflicts:
        lines.append("")
        lines.append("WARNING — changed in ShotGrid since this shot was last synced:")
        for c in conflicts:
            lines.append(
                f"  {c.field}: last seen {c.last_synced!r}, now {c.current_remote!r} in ShotGrid"
                f" — this save will overwrite it with {c.about_to_write!r}"
            )
    return "\n".join(lines)


# ── Env helpers ───────────────────────────────────────────────

_ENV_KEYS = ("ROOT_PATH", "B_ROOT_PATH", "SHOTGUN", "FRAMERANGE_SOURCE", "FPS_DEFAULT", "HANDLE_DEFAULT")


def _metal_general():
    """Return metal.utils.general if importable — i.e. this is running live
    inside METAL's own process (metal/plugins/framerange_manager/main.py),
    not a standalone dev launch. None otherwise."""
    try:
        from metal.utils import general
        return general
    except ImportError:
        return None


def _env_path() -> Path:
    """Fallback env.json location for standalone dev launches only. Never
    used when running as a live METAL plugin — see _load_env()."""
    metal_root = Path(os.environ.get("METAL_ROOT", r"Q:\METAL\metal"))
    return metal_root / "env.json"


def _load_env() -> dict:
    """Prefer METAL's own already-resolved env.json (metal.utils.general.get_env)
    when running as a live METAL plugin — METAL has already correctly figured
    out dev vs. production for its own process, so piggybacking on that avoids
    re-guessing the same thing independently and getting it wrong. Falls back
    to reading env.json directly only for a standalone dev launch
    (python -m framerange_manager.main with no METAL process involved).
    """
    general = _metal_general()
    if general is not None:
        env = {}
        for key in _ENV_KEYS:
            try:
                env[key] = general.get_env(key)
            except KeyError:
                pass
        return env

    env_path = _env_path()
    if not env_path.exists():
        return {}
    with open(env_path, encoding="utf-8") as fh:
        return json.load(fh)


def _resolve_root(env: dict) -> Path:
    raw = env.get("ROOT_PATH") or env.get("B_ROOT_PATH", "Q:/METAL")
    return Path(str(raw).replace("\\", "/"))


def _config_root(root: Path) -> Path:
    return root / "projects"


def _shot_path(root: Path, project: str, sequence: str, shot: str) -> Path:
    return root / "projects" / project / "Production" / "Shots" / sequence / shot


# ── Main widget ───────────────────────────────────────────────

class FrameRangeManagerWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("FrameRangeManager")

        self._env    = _load_env()
        self._root   = _resolve_root(self._env)
        self._source = None

        self._current_project  = ""
        self._current_sequence = ""
        self._current_shot     = ""

        # {sequence_id: [ShotStub, ...]} — cached so save/push can look up sg_id
        # and the last-known ShotGrid field values without a re-fetch.
        self._shots_by_seq: dict = {}
        self._sg_pusher = None

        self._build_ui()
        self._apply_stylesheet()
        self._warn_if_env_missing()
        self._init_source()
        self._load_projects()

    # ── UI construction ───────────────────────────────────────

    def _build_ui(self):
        from framerange_manager.ui.sequence_panel import SequencePanel
        from framerange_manager.ui.shot_editor import ShotEditor

        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # Toolbar
        toolbar = self._build_toolbar()
        root_layout.addWidget(toolbar)

        # Splitter: left tree | right editor
        splitter = QSplitter(Qt.Horizontal)
        splitter.setHandleWidth(1)

        self._seq_panel = SequencePanel()
        self._seq_panel.shot_selected.connect(self._on_shot_selected)
        splitter.addWidget(self._seq_panel)

        self._shot_editor = ShotEditor()
        self._shot_editor.save_requested.connect(self._on_save_requested)
        self._shot_editor.diff_requested.connect(self._on_diff_requested)
        self._shot_editor.pull_requested.connect(self._on_pull_requested)
        splitter.addWidget(self._shot_editor)

        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([240, 620])

        root_layout.addWidget(splitter)

        # Status bar
        self._status = QLabel("")
        self._status.setStyleSheet(
            "color: #555555; font-size: 11px; padding: 3px 8px;"
            "border-top: 1px solid #2c2c2c;"
        )
        root_layout.addWidget(self._status)

    def _build_toolbar(self) -> QWidget:
        bar = QWidget()
        bar.setObjectName("toolbar")
        bar.setFixedHeight(38)
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(8, 0, 8, 0)
        layout.setSpacing(6)

        layout.addWidget(QLabel("Project:"))

        self._project_combo = QComboBox()
        self._project_combo.setMinimumWidth(160)
        self._project_combo.currentTextChanged.connect(self._on_project_changed)
        layout.addWidget(self._project_combo)

        self._sync_btn = QPushButton("Sync")
        self._sync_btn.setObjectName("btn_sync")
        self._sync_btn.setToolTip("Sync shot list from ShotGrid and regenerate project_config.yaml")
        self._sync_btn.clicked.connect(self._on_sync)
        layout.addWidget(self._sync_btn)

        layout.addStretch()

        self._overview_btn = QPushButton("Overview")
        self._overview_btn.setToolTip("Show all shots in the current sequence")
        self._overview_btn.clicked.connect(self._on_overview)
        layout.addWidget(self._overview_btn)

        return bar

    def _apply_stylesheet(self):
        if _STYLE_PATH.exists():
            self.setStyleSheet(_STYLE_PATH.read_text(encoding="utf-8"))

    def _warn_if_env_missing(self):
        """Surface a missing env.json loudly instead of silently running with
        an empty config — an empty env disables ShotGrid sync/push/pull with
        no other visible symptom besides shots quietly falling back to
        filesystem scanning. Only applies to the standalone dev-launch path;
        running as a live METAL plugin uses METAL's own already-resolved env
        (see _load_env()), so there's nothing to independently verify here."""
        if _metal_general() is not None:
            return
        env_path = _env_path()
        if env_path.exists():
            return
        QMessageBox.warning(
            self, "env.json not found",
            f"Could not find env.json at:\n{env_path}\n\n"
            "Running with no configuration. ShotGrid sync, push, and pull will be "
            "unavailable, and project/sequence/shot lists will fall back to scanning "
            "the filesystem.\n\n"
            "Set the METAL_ROOT environment variable to your METAL install directory "
            "before launching this tool standalone (e.g. Q:\\METAL\\tools\\METAL_DEV\\metal), "
            "or launch it from METAL's Plugins menu instead, which sets this up for you.",
        )

    # ── Source initialisation ─────────────────────────────────

    def _init_source(self):
        from framerange_manager.project.source import make_source
        try:
            self._source = make_source(self._env, config_root=_config_root(self._root))
        except Exception as exc:
            self._set_status(f"Could not initialise shot source: {exc}", error=True)

    # ── Project / sequence / shot loading ─────────────────────

    def _load_projects(self):
        if not self._source:
            return
        try:
            projects = self._source.list_projects()
        except Exception as exc:
            self._set_status(f"Could not list projects: {exc}", error=True)
            projects = []

        # Filter blanks; fall back to filesystem scan if source returned nothing
        projects = [p for p in (projects or []) if p]
        project_warning = None
        if not projects:
            project_warning = getattr(self._source, "last_error", None)
            projects = self._projects_from_filesystem()

        self._project_combo.blockSignals(True)
        self._project_combo.clear()
        self._project_combo.addItems(projects)
        self._project_combo.blockSignals(False)

        if projects:
            # Passed through rather than set here directly: _on_project_changed
            # ends by setting its own status text, which would otherwise
            # silently clobber this one — the root cause behind every
            # downstream "id not resolved" cascade needs to stay visible.
            self._on_project_changed(projects[0], extra_warning=project_warning)

    def _projects_from_filesystem(self) -> list[str]:
        projects_dir = self._root / "projects"
        if not projects_dir.is_dir():
            return []
        return sorted(
            p.name for p in projects_dir.iterdir()
            if p.is_dir() and not p.name.startswith(".")
        )

    def _on_project_changed(self, project: str, extra_warning: str | None = None):
        if not project or not self._source:
            return
        self._current_project = project
        self._set_status(f"Loading {project}…")

        # Falling back to a filesystem scan produces ShotStubs with no sg_id,
        # which silently disables Pull/Push for every shot in that fallback —
        # so track *why* a fallback happened instead of just doing it quietly.
        # extra_warning (from _load_projects(), if the project list itself came
        # from a fallback) is carried in here rather than shown separately,
        # since this method's own status update at the end would otherwise
        # silently overwrite it.
        warnings: list[str] = [f"projects: {extra_warning}"] if extra_warning else []

        try:
            sequences = self._source.list_sequences(project)
        except Exception as exc:
            sequences = []
            warnings.append(str(exc))

        if not sequences:
            sequences = self._sequences_from_filesystem(project)
            # Report the fallback even when the source set no last_error: an
            # empty list with no error is exactly what a silently broken query
            # looks like, and staying quiet about it is what let a sync appear
            # to succeed while the tree was really showing a disk scan.
            warnings.append(
                getattr(self._source, "last_error", None)
                or f"{project}: source returned no sequences"
            )

        shots_by_seq: dict[str, list] = {}
        for seq_id in sequences:
            try:
                shots = self._source.list_shots(project, seq_id)
            except Exception as exc:
                shots = []
                warnings.append(f"{seq_id}: {exc}")
            if not shots:
                shots = self._shots_from_filesystem(project, seq_id)
                err = getattr(self._source, "last_error", None)
                if err:
                    warnings.append(err)
            shots_by_seq[seq_id] = shots

        self._shots_by_seq = shots_by_seq
        self._seq_panel.load(project, self._root, sequences, shots_by_seq)

        if warnings:
            shown = "; ".join(warnings[:2]) + ("; ..." if len(warnings) > 2 else "")
            self._set_status(
                f"{project}  —  {len(sequences)} sequences  ·  ShotGrid query failed for some "
                f"data, showing filesystem fallback without sg_id ({shown})",
                error=True,
            )
        else:
            self._set_status(f"{project}  —  {len(sequences)} sequences")

    def _sequences_from_filesystem(self, project: str) -> list[str]:
        from framerange_manager.project.source import natural_key
        shots_root = self._root / "projects" / project / "Production" / "Shots"
        if not shots_root.is_dir():
            return []
        return sorted((s.name for s in shots_root.iterdir() if s.is_dir()), key=natural_key)

    def _shots_from_filesystem(self, project: str, sequence: str) -> list:
        from framerange_manager.project.source import ShotStub, sort_stubs
        seq_dir = self._root / "projects" / project / "Production" / "Shots" / sequence
        if not seq_dir.is_dir():
            return []
        return sort_stubs([
            ShotStub(shot_id=s.name, sequence_id=sequence, project=project)
            for s in seq_dir.iterdir() if s.is_dir()
        ])

    # ── Shot selection ────────────────────────────────────────

    def _on_shot_selected(self, project: str, sequence: str, shot_id: str):
        self._current_project  = project
        self._current_sequence = sequence
        self._current_shot     = shot_id

        shot_path = _shot_path(self._root, project, sequence, shot_id)
        stub = self._current_stub()

        from framerange_manager.core.usd_reader import read_from_master
        fr = None
        try:
            fr = read_from_master(shot_path)
        except Exception as exc:
            self._set_status(f"Could not read frame range: {exc}", error=True)

        # No local data yet (new shot) — seed the form from ShotGrid's cut in/out
        # instead of the editor's hardcoded blank defaults, when available.
        from_shotgrid = False
        if fr is None and stub is not None and self._source is not None:
            try:
                fr = self._source.get_frame_range_hint(stub)
                from_shotgrid = fr is not None
            except Exception:
                pass

        pusher = self._get_sg_pusher()
        can_pull = bool(stub and stub.sg_id and pusher)
        self._shot_editor.load(fr, project, sequence, shot_id, can_pull=can_pull)

        status = f"{shot_id}"
        if fr and fr.updated_at:
            status += f"  ·  last saved {fr.updated_at[:10]}"
        elif from_shotgrid:
            status += "  ·  loaded from ShotGrid (not yet saved)"
        self._set_status(status)

    # ── Save flow ─────────────────────────────────────────────

    def _on_diff_requested(self, fr):
        from framerange_manager.core.usd_writer import get_usd_diff
        from framerange_manager.ui.diff_dialog import DiffDialog

        meta_path = self._current_meta_path()
        if meta_path is None:
            return

        diff = get_usd_diff(fr, meta_path)
        DiffDialog(diff, parent=self).exec()

    def _on_pull_requested(self):
        """Fetch the live ShotGrid cut in/out into the form. Does not touch
        shot_meta.usda or ShotGrid — only Save commits anything to disk."""
        from framerange_manager.ui.diff_dialog import DiffDialog

        stub = self._current_stub()
        pusher = self._get_sg_pusher()
        if not stub or not stub.sg_id or not pusher:
            self._set_status("ShotGrid pull unavailable for this shot", error=True)
            return

        try:
            incoming = pusher.pull_frame_range(
                stub.sg_id, project=self._current_project,
                sequence=self._current_sequence, shot=self._current_shot,
            )
        except Exception as exc:
            self._set_status(f"Could not pull from ShotGrid: {exc}", error=True)
            return

        if incoming is None:
            self._set_status("No frame range data found on ShotGrid for this shot", error=True)
            return

        current = self._shot_editor.get_frame_range()
        if not DiffDialog.confirm(_describe_pull_diff(current, incoming), parent=self):
            return

        self._shot_editor.load(
            incoming, self._current_project, self._current_sequence, self._current_shot,
            can_pull=True,
        )
        self._set_status(
            f"Pulled {self._current_shot} from ShotGrid  ·  "
            f"{incoming.start_frame}–{incoming.end_frame}  (not yet saved)"
        )

    def _on_save_requested(self, fr):
        from framerange_manager.core.usd_writer import get_usd_diff, write_shot_meta
        from framerange_manager.core.validator import validate
        from framerange_manager.project.source import (
            build_push_payload, find_push_conflicts, uses_full_range_convention,
        )
        from framerange_manager.ui.diff_dialog import DiffDialog

        meta_path = self._current_meta_path()
        if meta_path is None:
            self._set_status("No shot selected", error=True)
            return

        # Validate first
        errors = validate(fr)
        if errors:
            QMessageBox.warning(
                self, "Validation Error",
                "Cannot save — please fix the following:\n\n" + "\n".join(f"• {e}" for e in errors),
            )
            return

        diff = get_usd_diff(fr, meta_path)

        # If this shot is backed by a ShotGrid Shot record and ShotGrid is enabled,
        # fold the pending push into the same diff/confirm step.
        stub = self._current_stub()
        pusher = self._get_sg_pusher()
        push_payload = None
        if stub and stub.sg_id and pusher:
            push_payload = build_push_payload(
                fr, use_full_range_convention=uses_full_range_convention(stub)
            )
            remote_now = pusher.get_remote_fields(stub.sg_id)
            conflicts = find_push_conflicts(stub, remote_now, push_payload)
            diff += "\n\n" + _describe_push(push_payload, conflicts)

        if not DiffDialog.confirm(diff, parent=self):
            return

        try:
            write_shot_meta(fr, meta_path)
        except Exception as exc:
            QMessageBox.critical(self, "Save Failed", str(exc))
            self._set_status(f"Save failed: {exc}", error=True)
            return

        self._shot_editor.mark_saved(fr)
        self._seq_panel.refresh_shot(self._current_sequence, self._current_shot)

        if push_payload is None:
            self._set_status(f"Saved {self._current_shot}  ·  {fr.start_frame}–{fr.end_frame}")
            return

        try:
            pusher.push_frame_range(stub.sg_id, push_payload)
        except Exception as exc:
            self._set_status(
                f"Saved locally, but ShotGrid push failed for {self._current_shot}: {exc}",
                error=True,
            )
            return

        self._update_stub_after_push(stub, push_payload)
        self._set_status(f"Saved {self._current_shot}  ·  {fr.start_frame}–{fr.end_frame}  ·  pushed to ShotGrid")

    def _current_meta_path(self) -> Path | None:
        if not self._current_shot:
            return None
        return (
            _shot_path(self._root, self._current_project, self._current_sequence, self._current_shot)
            / "data" / "shot_meta.usda"
        )

    def _current_stub(self):
        """Return the cached ShotStub for the currently selected shot, if any."""
        for stub in self._shots_by_seq.get(self._current_sequence, []):
            if stub.shot_id == self._current_shot:
                return stub
        return None

    def _get_sg_pusher(self):
        """Return a ShotGridSource for pushing, independent of the active list
        source (project_config.yaml can list shots while still tracking sg_id).
        Returns None when ShotGrid is disabled via env.json."""
        if not self._env.get("SHOTGUN"):
            return None
        if self._sg_pusher is None:
            from framerange_manager.project.source import ShotGridSource
            try:
                self._sg_pusher = ShotGridSource(self._env)
            except Exception:
                return None
        return self._sg_pusher

    def _update_stub_after_push(self, stub, payload: dict) -> None:
        """Refresh the cached stub with what was just written so a later save
        in the same session doesn't flag a false conflict against stale data."""
        from dataclasses import replace
        updated = replace(
            stub,
            sg_cut_in           = payload.get("sg_cut_in", stub.sg_cut_in),
            sg_cut_out          = payload.get("sg_cut_out", stub.sg_cut_out),
            sg_head_in          = payload.get("sg_head_in", stub.sg_head_in),
            sg_tail_out         = payload.get("sg_tail_out", stub.sg_tail_out),
            sg_fps              = payload.get("sg_frame_rate", stub.sg_fps),
            sg_cut_frame_range  = payload.get("sg_cut_frame_range", stub.sg_cut_frame_range),
            sg_full_frame_range = payload.get("sg_full_frame_range", stub.sg_full_frame_range),
        )
        shots = self._shots_by_seq.get(self._current_sequence, [])
        for i, s in enumerate(shots):
            if s.shot_id == stub.shot_id:
                shots[i] = updated
                break

    # ── Sync ─────────────────────────────────────────────────

    def _on_sync(self):
        project = self._project_combo.currentText()
        if not project:
            return
        self._set_status(f"Syncing {project} from ShotGrid…")
        QApplication.processEvents()
        try:
            from framerange_manager.project.project_config import sync_from_shotgrid
            result = sync_from_shotgrid(project, self._env, _config_root(self._root))
        except Exception as exc:
            self._set_status(f"Sync failed: {exc}", error=True)
            return

        # A FileSource caches the config it read at startup; without dropping
        # that cache the refresh below re-renders the pre-sync shot list and
        # shots just added in ShotGrid stay invisible.
        invalidate = getattr(self._source, "invalidate", None)
        if callable(invalidate):
            invalidate(project)

        self._on_project_changed(project)

        summary = f"Sync complete — {project}: {result.added} new shot(s)"
        if result.new_sequences:
            summary += f", {len(result.new_sequences)} new sequence(s)"
        if result.new_shots:
            shown = ", ".join(result.new_shots[:5])
            if len(result.new_shots) > 5:
                shown += f", +{len(result.new_shots) - 5} more"
            summary += f"  ·  {shown}"
        if result.errors:
            summary += f"  ·  {len(result.errors)} sequence(s) failed: {result.errors[0]}"
        self._set_status(summary, error=bool(result.errors))

    # ── Overview ──────────────────────────────────────────────

    def _on_overview(self):
        if not self._current_project or not self._current_sequence:
            self._set_status("Select a sequence first")
            return

        from framerange_manager.core.usd_reader import read_from_master
        from framerange_manager.core.validator import validate
        from framerange_manager.ui.overview_table import OverviewTable

        try:
            shots = self._source.list_shots(self._current_project, self._current_sequence)
        except Exception as exc:
            self._set_status(f"Could not load shots: {exc}", error=True)
            return

        rows = []
        for stub in shots:
            shot_path = _shot_path(
                self._root, self._current_project, self._current_sequence, stub.shot_id
            )
            fr = None
            try:
                fr = read_from_master(shot_path)
            except Exception:
                pass
            errors = validate(fr) if fr else []
            rows.append((fr, errors))

        dlg = OverviewTable(self._current_sequence, rows, parent=self)
        dlg.exec()

    # ── Status ────────────────────────────────────────────────

    def _set_status(self, msg: str, error: bool = False):
        colour = "#ff2b56" if error else "#555555"
        self._status.setStyleSheet(
            f"color: {colour}; font-size: 11px; padding: 3px 8px;"
            "border-top: 1px solid #2c2c2c;"
        )
        self._status.setText(msg)


# ── Plugin entry point ────────────────────────────────────────

def launch_plugin(main_window=None):
    """Called by metal_menu.show_plugins_menu(). Adds plugin as a tab."""
    widget = FrameRangeManagerWidget(parent=main_window)

    if main_window and hasattr(main_window, "ui") and hasattr(main_window.ui, "tabWidget"):
        tab_name = "Frame Range"
        tw = main_window.ui.tabWidget
        for i in range(tw.count()):
            if tw.tabText(i) == tab_name:
                tw.removeTab(i)
                break
        idx = tw.addTab(widget, tab_name)
        tw.setCurrentIndex(idx)
    else:
        # Standalone / development mode
        win = QMainWindow()
        win.setWindowTitle("Frame Range Manager")
        win.setCentralWidget(widget)
        win.resize(900, 580)
        win.show()
        # Keep reference to prevent GC
        if QApplication.instance():
            QApplication.instance()._frm_win = win
        return win


# ── Dev launch ────────────────────────────────────────────────

if __name__ == "__main__":
    import sys
    app = QApplication.instance() or QApplication(sys.argv)
    win = launch_plugin()
    sys.exit(app.exec())
