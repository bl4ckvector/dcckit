"""
main_window.py — FXNamingManager main window.

Flow: pick a show -> author conventions -> Save to Database.

The window holds a working copy of the sheet (SheetTable) and only touches the
network share on Load and Save. Vocabulary edits are the exception — a token
must exist in the database before it can be selected, so those write through
immediately.
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from ..core import (
    FIELD_LABELS,
    NamingDatabase,
    NamingDBSchemaError,
    create_show_database,
    current_show,
    current_user,
    database_path,
    defaults_database_path,
    ensure_defaults,
    export_csv,
    has_errors,
    list_shows,
    validate_sheet,
)
from ..version import __version__
from .convention_builder import ConventionBuilder
from .sheet_table import SheetTable
from .token_dialog import AddTokenDialog, TokenVocabularyDialog

_UI_DIR = Path(__file__).resolve().parent
_STYLE_PATH = _UI_DIR / "style.qss"

#: config/icons/ relative to the tool root (…/FXNamingManager/fx_naming/ui -> up 2).
_ICON_DIR = _UI_DIR.parent.parent / "config" / "icons"
#: .ico first — it carries every size, so Windows picks the right one for the
#: taskbar, alt-tab and the title bar instead of scaling one bitmap.
_ICON_NAMES = ("fx_naming.ico", "fx_naming.png")


def load_stylesheet() -> str:
    try:
        return _STYLE_PATH.read_text(encoding="utf-8")
    except OSError:
        return ""


def app_icon() -> "QIcon":
    """The tool icon, or a null QIcon when it has not been generated.

    Regenerate with ``python config/icons/make_icon.py``. Returns null rather
    than raising: a missing icon must never stop the tool from opening.
    """
    from PySide6.QtGui import QIcon

    for name in _ICON_NAMES:
        path = _ICON_DIR / name
        if path.is_file():
            icon = QIcon(str(path))
            if not icon.isNull():
                return icon
    return QIcon()


class FXNamingManager(QMainWindow):
    """Authoring window for a show's FX naming convention sheet."""

    def __init__(self, show: str | None = None, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"FX Naming Manager  —  v{__version__}")
        self.setMinimumSize(1080, 720)
        self.resize(1240, 820)
        self.setStyleSheet(load_stylesheet())
        # Also on the window, not just the QApplication: a launch that embeds
        # this window (METAL plugin tab, or another app's process) never runs
        # app.py's setWindowIcon.
        icon = app_icon()
        if not icon.isNull():
            self.setWindowIcon(icon)

        self._db: NamingDatabase | None = None
        self._dirty = False

        self._build()
        self._populate_shows(preselect=show or current_show())

    # ---- construction ------------------------------------------------------

    def _build(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        layout.addWidget(self._build_header())

        body = QWidget()
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(12, 10, 12, 10)
        body_layout.setSpacing(8)

        splitter = QSplitter(Qt.Vertical)
        splitter.setChildrenCollapsible(False)

        self._builder = ConventionBuilder()
        self._builder.conventions_added.connect(self._on_conventions_added)
        self._builder.token_add_requested.connect(self._on_token_add_requested)
        builder_host = QWidget()
        builder_layout = QVBoxLayout(builder_host)
        builder_layout.setContentsMargins(0, 0, 0, 0)
        builder_layout.addWidget(self._builder)
        splitter.addWidget(builder_host)

        splitter.addWidget(self._build_sheet_panel())
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([330, 430])
        body_layout.addWidget(splitter, 1)

        layout.addWidget(body, 1)
        layout.addWidget(self._build_footer())

    def _build_header(self) -> QWidget:
        header = QWidget()
        header.setObjectName("header")
        layout = QVBoxLayout(header)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(4)

        top = QHBoxLayout()
        top.setSpacing(10)
        title = QLabel("FX Naming Manager")
        title.setObjectName("title_label")
        top.addWidget(title)

        top.addWidget(QLabel("Show"))
        self._show_combo = QComboBox()
        self._show_combo.setEditable(True)
        self._show_combo.setInsertPolicy(QComboBox.NoInsert)
        self._show_combo.setToolTip(
            "Pick a show, or type its name if it is not in the METAL project database"
        )
        self._show_combo.activated.connect(lambda _: self._load_show())
        self._show_combo.lineEdit().returnPressed.connect(self._load_show)
        top.addWidget(self._show_combo)

        self._open_button = QPushButton("Open")
        # Lambda, not a direct connect: clicked() passes a `checked` bool that
        # would land in create_if_missing and silently disable creation.
        self._open_button.clicked.connect(lambda: self._load_show())
        top.addWidget(self._open_button)

        top.addStretch(1)

        self._vocab_button = QPushButton("Token Vocabulary…")
        self._vocab_button.clicked.connect(self._open_vocabulary)
        top.addWidget(self._vocab_button)

        self._defaults_button = QPushButton("Studio Defaults…")
        self._defaults_button.setToolTip(
            "Edit the studio-wide fallback vocabulary used by shows that have no "
            "sheet yet, and used to seed new shows.\n"
            "This replaces the old Q:/METAL/data/naming_convention.json."
        )
        self._defaults_button.clicked.connect(self._open_studio_defaults)
        top.addWidget(self._defaults_button)
        layout.addLayout(top)

        self._db_path_label = QLabel("No show loaded")
        self._db_path_label.setObjectName("db_path_label")
        self._db_path_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(self._db_path_label)
        return header

    def _build_sheet_panel(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        heading_row = QHBoxLayout()
        self._sheet_label = QLabel("Sheet")
        self._sheet_label.setObjectName("section_label")
        heading_row.addWidget(self._sheet_label)
        heading_row.addStretch(1)

        self._duplicate_button = QPushButton("Duplicate to builder")
        self._duplicate_button.setToolTip(
            "Load the selected row's tokens into the builder as a starting point"
        )
        self._duplicate_button.clicked.connect(self._duplicate_selection)
        heading_row.addWidget(self._duplicate_button)

        self._remove_button = QPushButton("Remove")
        self._remove_button.setObjectName("danger_button")
        self._remove_button.clicked.connect(self._remove_selection)
        heading_row.addWidget(self._remove_button)

        self._export_button = QPushButton("Export CSV…")
        self._export_button.clicked.connect(self._export_csv)
        heading_row.addWidget(self._export_button)
        layout.addLayout(heading_row)

        self._table = SheetTable()
        self._table.sheet_changed.connect(self._on_sheet_changed)
        layout.addWidget(self._table, 1)
        return panel

    def _build_footer(self) -> QWidget:
        footer = QWidget()
        footer.setObjectName("header")
        layout = QHBoxLayout(footer)
        layout.setContentsMargins(12, 6, 12, 6)
        layout.setSpacing(8)

        divider = QFrame()
        divider.setObjectName("divider")
        divider.setFrameShape(QFrame.HLine)

        self._status_label = QLabel(f"Ready  —  signed in as {current_user()}")
        self._status_label.setObjectName("status_label")
        self._status_label.setWordWrap(True)
        layout.addWidget(self._status_label, 1)

        self._revert_button = QPushButton("Revert")
        self._revert_button.setToolTip("Discard unsaved changes and reload from the database")
        self._revert_button.clicked.connect(self._revert)
        layout.addWidget(self._revert_button)

        self._save_button = QPushButton("Save to Database")
        self._save_button.setObjectName("primary_button")
        self._save_button.clicked.connect(self._save)
        layout.addWidget(self._save_button)

        self._set_enabled(False)
        return footer

    # ---- show loading ------------------------------------------------------

    def _populate_shows(self, preselect: str | None = None) -> None:
        shows = list_shows()
        self._show_combo.clear()
        self._show_combo.addItems(shows)
        if preselect:
            index = self._show_combo.findText(preselect, Qt.MatchFixedString)
            if index >= 0:
                self._show_combo.setCurrentIndex(index)
            else:
                self._show_combo.setEditText(preselect)
            # create_if_missing=False: merely launching the tool must never
            # write a database to the production share. The preselected show
            # comes from the current METAL job, which the supe did not choose
            # here — creation needs an explicit Open.
            self._load_show(create_if_missing=False)
        elif not shows:
            self._set_status(
                "No shows found. Type a show name to author its naming sheet.", "error"
            )

    def _load_show(self, create_if_missing: bool = True) -> None:
        show = self._show_combo.currentText().strip()
        if not show:
            return
        if not self._confirm_discard():
            return

        try:
            path = database_path(show)
        except ValueError as exc:
            self._set_status(str(exc), "error")
            return

        db = NamingDatabase(path, show=show)
        existed = db.exists()

        if not existed and not create_if_missing:
            self._db = None
            self._set_enabled(False)
            self._table.set_conventions([])
            self._db_path_label.setText(f"No naming sheet yet:  {path}")
            self._db_path_label.setProperty("state", "missing")
            self._repolish(self._db_path_label)
            self._set_status(
                f"{show} has no FX naming sheet yet. Click Open to create one.", ""
            )
            return

        if not existed and not self._confirm_create(show, path):
            return

        seed_source = ""
        try:
            if existed:
                # Touch the schema check before showing any data so a
                # foreign/older DB fails loudly instead of rendering as empty.
                db.meta()
            else:
                # Seed from the studio defaults database rather than the
                # hardcoded constants, so a new show starts from the vocabulary
                # the studio actually uses.
                db, _, seed_source = create_show_database(show)
        except NamingDBSchemaError as exc:
            QMessageBox.critical(self, "Incompatible database", str(exc))
            self._set_status(str(exc), "error")
            return
        except OSError as exc:
            QMessageBox.critical(
                self, "Cannot reach the show Data folder",
                f"{path}\n\n{exc}\n\nCheck that the network share is mounted.",
            )
            self._set_status(f"Cannot reach {path}", "error")
            return

        self._db = db
        self._db_path_label.setText(f"Database:  {path}")
        self._db_path_label.setProperty("state", "ready")
        self._repolish(self._db_path_label)
        self._set_enabled(True)
        self._reload_from_db()

        if existed:
            self._set_status(f"Loaded {show} — {len(self._table.conventions())} convention(s).")
        else:
            self._set_status(
                f"Created a new database for {show} at {path}. Vocabulary seeded "
                f"from the {seed_source or 'built-in defaults'} — edit it in Token Vocabulary.",
                "saved",
            )

    def _reload_from_db(self) -> None:
        if self._db is None:
            return
        self._builder.set_vocabulary(self._db.tokens())
        self._table.set_conventions(self._db.conventions(include_retired=True))
        self._set_dirty(False)
        self._validate()

    # ---- builder -----------------------------------------------------------

    def _on_conventions_added(self, conventions: list) -> None:
        added, skipped = self._table.add_conventions(conventions)
        user = current_user()
        if added:
            # Stamp authorship on the working copy so the sheet shows who added
            # what before it is ever saved.
            self._table.set_conventions([
                c.with_meta(created_by=c.created_by or user)
                for c in self._table.conventions()
            ])
        self._validate()

        parts = []
        if added:
            parts.append(f"Added {added} convention(s) to the sheet")
        if skipped:
            preview = ", ".join(skipped[:3]) + ("…" if len(skipped) > 3 else "")
            parts.append(f"skipped {len(skipped)} already on the sheet ({preview})")
        if not parts:
            parts.append("Nothing added — every selected combination is already on the sheet")
        self._set_status("; ".join(parts) + ".", "dirty" if added else "")
        if added:
            self._builder.clear_selection()

    def _on_token_add_requested(self, field: str) -> None:
        if self._db is None:
            QMessageBox.information(
                self, "No show loaded",
                "Open a show before editing its token vocabulary.",
            )
            return
        dialog = AddTokenDialog(field, self._db.tokens(include_retired=True), self)
        if dialog.exec() != QDialog.Accepted:
            return
        field, value, label = dialog.result_token()
        try:
            self._db.add_token(field, value, label)
        except OSError as exc:
            QMessageBox.critical(self, "Write failed", f"Could not add the token:\n\n{exc}")
            return
        self._builder.set_vocabulary(self._db.tokens())
        self._builder.select_token(field, value)
        self._set_status(f"Added '{value}' to the {FIELD_LABELS[field]} vocabulary.", "saved")

    def _open_vocabulary(self) -> None:
        if self._db is None:
            QMessageBox.information(
                self, "No show loaded", "Open a show before editing its token vocabulary."
            )
            return
        dialog = TokenVocabularyDialog(self._db, self)
        dialog.vocabulary_changed.connect(self._on_vocabulary_changed)
        dialog.exec()

    def _open_studio_defaults(self) -> None:
        """Manage the studio-wide fallback vocabulary.

        Deliberately available with no show loaded: a TD setting up the studio
        defaults for the first time has no show sheet to open yet. Creating the
        defaults database writes to the share, so it is confirmed first.
        """
        path = defaults_database_path()
        db = NamingDatabase(path, show="")
        if not db.exists():
            confirm = QMessageBox.question(
                self, "Create studio defaults",
                f"No studio defaults database yet.\n\nCreate one at:\n{path}\n\n"
                f"It is the fallback vocabulary for shows with no sheet, and it "
                f"seeds new shows. Any existing naming_convention.json next to it "
                f"will be imported.",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes,
            )
            if confirm != QMessageBox.Yes:
                return
            try:
                db, _ = ensure_defaults()
            except (OSError, NamingDBSchemaError) as exc:
                QMessageBox.critical(self, "Could not create studio defaults", str(exc))
                return

        try:
            dialog = TokenVocabularyDialog(db, self)
        except (OSError, NamingDBSchemaError) as exc:
            QMessageBox.critical(self, "Studio defaults unusable", str(exc))
            return
        dialog.setWindowTitle("Studio Defaults — Token Vocabulary")
        # Only refresh the builder when a show is actually open; the defaults are
        # a separate database and do not change the loaded sheet.
        dialog.vocabulary_changed.connect(self._on_defaults_changed)
        dialog.exec()

    def _on_defaults_changed(self) -> None:
        self._set_status(
            f"Studio defaults updated ({defaults_database_path()}). "
            f"Shows with no sheet pick this up immediately; existing sheets are unchanged.",
            "saved",
        )

    def _on_vocabulary_changed(self) -> None:
        if self._db is None:
            return
        self._builder.set_vocabulary(self._db.tokens())
        self._validate()

    # ---- sheet -------------------------------------------------------------

    def _duplicate_selection(self) -> None:
        selected = self._table.selected_conventions()
        if not selected:
            self._set_status("Select a row on the sheet first.", "")
            return
        self._builder.clear_selection()
        for field, value in selected[0].tokens.items():
            self._builder.select_token(field, value)
        self._set_status(
            f"Loaded '{selected[0].full_name}' into the builder — change a token and add it."
        )

    def _remove_selection(self) -> None:
        removed = self._table.remove_selected()
        if not removed:
            self._set_status("Select one or more rows to remove.", "")
            return
        self._validate()
        self._set_status(
            f"Removed {len(removed)} row(s) from the sheet. Rows already in the "
            f"database will be retired (not deleted) on save.",
            "dirty",
        )

    def _on_sheet_changed(self) -> None:
        self._set_dirty(True)
        self._validate()

    def _validate(self) -> dict[int, list]:
        if self._db is None:
            return {}
        vocabulary = self._db.tokens()
        conventions = self._table.conventions()
        # Retired rows are excluded from strict vocabulary checks: they exist to
        # keep old cache names resolvable, and flagging them every session would
        # bury the findings that still matter.
        issues = validate_sheet(conventions, vocabulary, strict_vocabulary=True)
        issues = {
            row: found for row, found in issues.items()
            if conventions[row].active
        }
        self._table.set_issues(issues)

        error_rows = [row for row, found in issues.items() if has_errors(found)]
        active = sum(1 for c in conventions if c.active)
        retired = len(conventions) - active
        label = f"Sheet — {active} active"
        if retired:
            label += f", {retired} retired"
        if error_rows:
            label += f"  ·  {len(error_rows)} row(s) with errors"
        self._sheet_label.setText(label)
        self._save_button.setEnabled(not error_rows)
        return issues

    # ---- save / revert -----------------------------------------------------

    def _save(self) -> None:
        if self._db is None:
            return
        issues = self._validate()
        error_rows = [row for row, found in issues.items() if has_errors(found)]
        if error_rows:
            detail = "\n".join(
                f"  row {row + 1}: {issue}"
                for row in error_rows[:8]
                for issue in issues[row] if issue.is_error
            )
            QMessageBox.warning(
                self, "Sheet has errors",
                f"{len(error_rows)} row(s) must be fixed before saving:\n\n{detail}",
            )
            return

        conventions = self._table.conventions()
        try:
            counts = self._db.save_sheet(conventions, user=current_user())
        except NamingDBSchemaError as exc:
            QMessageBox.critical(self, "Incompatible database", str(exc))
            return
        except OSError as exc:
            QMessageBox.critical(
                self, "Save failed",
                f"Could not write {self._db.db_path}\n\n{exc}\n\n"
                f"Nothing was written — the whole sheet is saved in one "
                f"transaction. Check the share is mounted and retry.",
            )
            self._set_status("Save failed — nothing was written.", "error")
            return

        self._reload_from_db()
        self._set_status(
            f"Saved to {self._db.db_path}  —  "
            f"{counts['added']} added, {counts['updated']} updated, "
            f"{counts['retired']} retired.",
            "saved",
        )

    def _revert(self) -> None:
        if self._db is None:
            return
        if self._dirty:
            confirm = QMessageBox.question(
                self, "Discard changes",
                "Discard unsaved changes and reload the sheet from the database?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
            )
            if confirm != QMessageBox.Yes:
                return
        self._reload_from_db()
        self._set_status("Reloaded from the database.")

    def _export_csv(self) -> None:
        if self._db is None:
            return
        default = str(self._db.db_path.with_suffix(".csv"))
        path, _ = QFileDialog.getSaveFileName(
            self, "Export naming sheet", default, "CSV files (*.csv)"
        )
        if not path:
            return
        try:
            written = export_csv(self._table.conventions(), path)
        except OSError as exc:
            QMessageBox.critical(self, "Export failed", str(exc))
            return
        self._set_status(f"Exported {len(self._table.conventions())} row(s) to {written}", "saved")

    # ---- state -------------------------------------------------------------

    def _set_enabled(self, enabled: bool) -> None:
        for widget in (
            self._builder, self._table, self._save_button, self._revert_button,
            self._vocab_button, self._export_button, self._remove_button,
            self._duplicate_button,
        ):
            widget.setEnabled(enabled)

    def _set_dirty(self, dirty: bool) -> None:
        self._dirty = dirty
        title = f"FX Naming Manager  —  v{__version__}"
        if self._db is not None:
            title += f"  —  {self._db.show}"
        self.setWindowTitle(title + ("  *" if dirty else ""))

    def _set_status(self, message: str, state: str = "") -> None:
        self._status_label.setText(message)
        self._status_label.setProperty("state", state)
        self._repolish(self._status_label)
        if state == "dirty":
            self._set_dirty(True)

    @staticmethod
    def _repolish(widget: QWidget) -> None:
        widget.style().unpolish(widget)
        widget.style().polish(widget)

    def _confirm_create(self, show: str, path: Path) -> bool:
        """Confirm creating a new show database — it writes to the share."""
        confirm = QMessageBox.question(
            self, "Create naming sheet",
            f"{show} has no FX naming sheet yet.\n\nCreate one at:\n{path}\n\n"
            f"This creates the database with the default token vocabulary, "
            f"which you can then edit.",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes,
        )
        return confirm == QMessageBox.Yes

    def _confirm_discard(self) -> bool:
        if not self._dirty:
            return True
        confirm = QMessageBox.question(
            self, "Unsaved changes",
            "The current sheet has unsaved changes. Discard them?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        return confirm == QMessageBox.Yes

    def closeEvent(self, event) -> None:  # noqa: N802 (Qt naming)
        if self._confirm_discard():
            event.accept()
        else:
            event.ignore()
