"""UI integration tests — drive the real window offscreen, end to end.

No pytest-qt: a session-scoped QApplication on the ``offscreen`` platform is
enough, and it keeps the tool's test deps to pytest + PySide6.

Modal dialogs are patched per test. Anything that would block is patched to a
fixed answer so a regression that adds an unexpected prompt fails loudly
instead of hanging the suite.
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PySide6", reason="PySide6 is required for the UI tests")

from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from fx_naming.core import FIELDS  # noqa: E402
from fx_naming.core.database import NamingDatabase  # noqa: E402
from fx_naming.core.schema import NamingConvention  # noqa: E402
from fx_naming.ui.main_window import FXNamingManager  # noqa: E402

SHOW = "A-Lib"
TOKENS = {
    "asset_type": "char",
    "element": "smoke",
    "lod": "fg",
    "variation": "010",
    "cache_type": "volume",
}
FULL_NAME = "charSmokeFgVolume_010"


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


@pytest.fixture
def no_dialogs(monkeypatch):
    """Fail rather than block: every modal answers immediately."""
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.Yes)
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: QMessageBox.Ok)
    monkeypatch.setattr(QMessageBox, "critical", lambda *a, **k: QMessageBox.Ok)
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: QMessageBox.Ok)


@pytest.fixture
def window(qapp, tmp_path, monkeypatch, no_dialogs):
    """A window with a freshly created database for SHOW under tmp_path."""
    monkeypatch.delenv("FX_NAMING_DB", raising=False)
    monkeypatch.setenv("FX_NAMING_ROOT", str(tmp_path))
    win = FXNamingManager()
    win._show_combo.setEditText(SHOW)
    win._load_show()
    yield win
    win.close()
    win.deleteLater()


def select(win: FXNamingManager, **tokens: str) -> None:
    """Select the given token values in the builder columns."""
    for field, value in tokens.items():
        win._builder.select_token(field, value)


def add(win: FXNamingManager, **tokens: str) -> None:
    win._builder.clear_selection()
    select(win, **tokens)
    win._builder._emit_conventions()


def sheet_names(win: FXNamingManager) -> set[str]:
    return {c.full_name for c in win._table.conventions()}


class TestLaunch:
    def test_launches_with_no_show(self, qapp, tmp_path, monkeypatch, no_dialogs):
        monkeypatch.delenv("FX_NAMING_DB", raising=False)
        monkeypatch.setenv("FX_NAMING_ROOT", str(tmp_path))
        win = FXNamingManager()
        assert win._db is None
        assert not win._save_button.isEnabled()
        win.close()

    def test_launch_never_creates_a_database_on_the_share(
        self, qapp, tmp_path, monkeypatch, no_dialogs
    ):
        """The preselected show comes from the current METAL job, not from a
        supe's choice — launching must stay read-only even when every modal
        would answer Yes."""
        from fx_naming.core import paths

        monkeypatch.delenv("FX_NAMING_DB", raising=False)
        monkeypatch.setenv("FX_NAMING_ROOT", str(tmp_path))
        monkeypatch.setattr(paths, "current_show", lambda: SHOW)
        monkeypatch.setattr("fx_naming.ui.main_window.current_show", lambda: SHOW)

        win = FXNamingManager()
        try:
            assert win._db is None
            assert not (tmp_path / "projects" / SHOW / "Data" / "fx_naming.db").exists()
            assert not (tmp_path / "projects").exists()
            assert "no FX naming sheet yet" in win._status_label.text()
            assert not win._save_button.isEnabled()
        finally:
            win.close()

    def test_declining_creation_leaves_nothing_behind(
        self, qapp, tmp_path, monkeypatch, no_dialogs
    ):
        monkeypatch.delenv("FX_NAMING_DB", raising=False)
        monkeypatch.setenv("FX_NAMING_ROOT", str(tmp_path))
        monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.No)

        win = FXNamingManager()
        try:
            win._show_combo.setEditText(SHOW)
            win._load_show()
            assert win._db is None
            assert not (tmp_path / "projects").exists()
        finally:
            win.close()

    def test_opening_a_new_show_creates_the_database(self, window, tmp_path):
        expected = tmp_path / "projects" / SHOW / "Data" / "fx_naming.db"
        assert window._db is not None
        assert window._db.db_path == expected
        assert expected.is_file()

    def test_new_show_starts_with_an_empty_sheet_and_seeded_vocabulary(self, window):
        assert window._table.conventions() == []
        assert {t.field for t in window._db.tokens()} == set(FIELDS)

    def test_controls_enable_once_a_show_is_open(self, window):
        assert window._save_button.isEnabled()
        assert window._vocab_button.isEnabled()


class TestBuilder:
    def test_add_button_is_disabled_until_every_column_is_selected(self, window):
        window._builder.clear_selection()
        assert not window._builder._add_button.isEnabled()
        select(window, asset_type="char", element="smoke", lod="fg", variation="010")
        assert not window._builder._add_button.isEnabled()
        select(window, cache_type="volume")
        assert window._builder._add_button.isEnabled()

    def test_preview_shows_the_composed_name(self, window):
        window._builder.clear_selection()
        select(window, **TOKENS)
        assert window._builder._preview.text() == FULL_NAME

    def test_adds_one_convention_to_the_sheet(self, window):
        add(window, **TOKENS)
        assert sheet_names(window) == {FULL_NAME}

    def test_multi_select_creates_the_cross_product(self, window):
        window._builder.clear_selection()
        select(window, asset_type="char", variation="010", cache_type="volume")
        for value in ("smoke", "fire"):
            window._builder.select_token("element", value)
        for value in ("fg", "bg"):
            window._builder.select_token("lod", value)
        assert len(window._builder.pending_conventions()) == 4

        window._builder._emit_conventions()
        assert sheet_names(window) == {
            "charSmokeFgVolume_010", "charSmokeBgVolume_010",
            "charFireFgVolume_010", "charFireBgVolume_010",
        }

    def test_notes_apply_to_the_whole_batch(self, window):
        window._builder.clear_selection()
        select(window, **TOKENS)
        window._builder._notes.setText("hero element")
        window._builder._emit_conventions()
        assert window._table.conventions()[0].notes == "hero element"

    def test_selection_clears_after_a_successful_add(self, window):
        add(window, **TOKENS)
        assert window._builder.pending_conventions() == []

    def test_re_adding_the_same_convention_is_skipped_and_reported(self, window):
        add(window, **TOKENS)
        add(window, **TOKENS)
        assert sheet_names(window) == {FULL_NAME}
        assert "already on the sheet" in window._status_label.text()

    def test_adding_stamps_the_author(self, window):
        add(window, **TOKENS)
        assert window._table.conventions()[0].created_by


class TestVocabularyEdits:
    def test_new_token_appears_and_is_selected(self, window, monkeypatch):
        from fx_naming.ui import main_window as mw

        class FakeDialog:
            def __init__(self, *a, **k):
                pass

            def exec(self):
                return mw.QDialog.Accepted

            def result_token(self):
                return "element", "vortex", "Vortex"

        monkeypatch.setattr(mw, "AddTokenDialog", FakeDialog)
        window._on_token_add_requested("element")

        assert "vortex" in {t.value for t in window._db.tokens("element")}
        assert window._builder.selected_tokens()["element"] == ["vortex"]

    def test_retiring_a_used_token_flags_the_row(self, window):
        add(window, **TOKENS)
        window._db.retire_token("element", "smoke")
        window._on_vocabulary_changed()
        assert not window._save_button.isEnabled()

    def test_builder_only_offers_active_tokens(self, window):
        window._db.retire_token("element", "smoke")
        window._builder.set_vocabulary(window._db.tokens())
        lists = window._builder._lists["element"]
        values = {lists.item(row).text() for row in range(lists.count())}
        assert "smoke" not in values


class TestSave:
    def test_writes_the_sheet_to_the_database(self, window):
        add(window, **TOKENS)
        window._save()
        assert {c.full_name for c in window._db.conventions()} == {FULL_NAME}

    def test_a_saved_sheet_reloads_identically(self, window):
        add(window, **TOKENS)
        window._save()
        window._reload_from_db()
        assert sheet_names(window) == {FULL_NAME}

    def test_save_clears_the_dirty_flag(self, window):
        add(window, **TOKENS)
        assert window._dirty is True
        window._save()
        assert window._dirty is False

    def test_saved_rows_carry_the_author(self, window):
        add(window, **TOKENS)
        window._save()
        assert window._db.conventions()[0].created_by

    def test_removing_a_row_retires_it_rather_than_deleting_it(self, window):
        add(window, **TOKENS)
        window._save()
        window._table.selectRow(0)
        window._remove_selection()
        window._save()

        assert window._db.conventions() == []
        retired = window._db.conventions(include_retired=True)
        assert [c.full_name for c in retired] == [FULL_NAME]
        assert retired[0].active is False

    def test_notes_edited_in_the_table_are_persisted(self, window):
        add(window, **TOKENS)
        window._save()
        window._table.item(0, len(FIELDS) + 1).setText("changed")
        window._save()
        assert window._db.conventions()[0].notes == "changed"

    def test_save_is_blocked_while_a_row_has_errors(self, window):
        # An off-vocabulary row can only arrive via a direct sheet load, which
        # is what a sheet authored before a token was retired looks like.
        window._table.set_conventions([NamingConvention(**{**TOKENS, "element": "unicorn"})])
        window._validate()
        assert not window._save_button.isEnabled()

    def test_revert_discards_unsaved_changes(self, window):
        add(window, **TOKENS)
        window._revert()
        assert sheet_names(window) == set()
        assert window._dirty is False


class TestSheetLabelAndStatus:
    def test_label_counts_active_and_retired(self, window):
        add(window, **TOKENS)
        add(window, **{**TOKENS, "element": "fire"})
        window._table.item(0, len(FIELDS) + 2).setCheckState(
            __import__("PySide6.QtCore", fromlist=["Qt"]).Qt.Unchecked
        )
        assert "1 active" in window._sheet_label.text()
        assert "1 retired" in window._sheet_label.text()

    def test_duplicate_to_builder_loads_the_row_tokens(self, window):
        add(window, **TOKENS)
        window._table.selectRow(0)
        window._duplicate_selection()
        assert window._builder.selected_tokens() == {f: [TOKENS[f]] for f in FIELDS}


class TestExistingDatabase:
    def test_opens_a_sheet_authored_earlier(self, qapp, tmp_path, monkeypatch, no_dialogs):
        monkeypatch.delenv("FX_NAMING_DB", raising=False)
        monkeypatch.setenv("FX_NAMING_ROOT", str(tmp_path))
        path = tmp_path / "projects" / SHOW / "Data" / "fx_naming.db"
        db = NamingDatabase(path, show=SHOW)
        db.initialize()
        db.save_sheet([NamingConvention(**TOKENS, notes="from an earlier session")], user="supe")

        win = FXNamingManager(show=SHOW)
        try:
            assert sheet_names(win) == {FULL_NAME}
            assert win._table.conventions()[0].notes == "from an earlier session"
            assert win._dirty is False
        finally:
            win.close()

    def test_incompatible_database_is_reported_and_not_loaded(
        self, qapp, tmp_path, monkeypatch, no_dialogs
    ):
        monkeypatch.delenv("FX_NAMING_DB", raising=False)
        monkeypatch.setenv("FX_NAMING_ROOT", str(tmp_path))
        path = tmp_path / "projects" / SHOW / "Data" / "fx_naming.db"
        db = NamingDatabase(path, show=SHOW)
        db.initialize()
        db.set_meta("schema_version", "99")

        win = FXNamingManager(show=SHOW)
        try:
            assert win._db is None
            assert "schema v99" in win._status_label.text()
        finally:
            win.close()


class TestStudioDefaults:
    """The database that replaced Q:/METAL/data/naming_convention.json."""

    @pytest.fixture
    def blank(self, qapp, tmp_path, monkeypatch, no_dialogs):
        for var in ("FX_NAMING_DB", "FX_NAMING_DEFAULTS_DB", "FX_NAMING_LEGACY_JSON"):
            monkeypatch.delenv(var, raising=False)
        monkeypatch.setenv("FX_NAMING_ROOT", str(tmp_path))
        # Don't block on the modal vocabulary dialog.
        from PySide6.QtWidgets import QDialog

        monkeypatch.setattr(QDialog, "exec", lambda self: QDialog.Accepted)
        win = FXNamingManager()
        yield win
        win.close()

    def test_button_is_usable_before_any_show_is_open(self, blank):
        """A TD setting up the studio defaults for the first time has no show
        sheet to open yet."""
        assert blank._db is None
        assert blank._defaults_button.isEnabled()

    def test_creates_the_defaults_database(self, blank, tmp_path):
        blank._open_studio_defaults()
        assert (tmp_path / "data" / "fx_naming_defaults.db").is_file()

    def test_imports_an_existing_legacy_json(self, blank, tmp_path):
        import json

        from fx_naming.core.defaults import open_defaults

        legacy = tmp_path / "data" / "naming_convention.json"
        legacy.parent.mkdir(parents=True, exist_ok=True)
        legacy.write_text(json.dumps({"type": ["char", "env", "prop"]}), encoding="utf-8")

        blank._open_studio_defaults()
        assert {t.value for t in open_defaults().tokens("asset_type")} == {"char", "env", "prop"}

    def test_declining_creation_writes_nothing(self, blank, tmp_path, monkeypatch):
        monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.No)
        blank._open_studio_defaults()
        assert not (tmp_path / "data" / "fx_naming_defaults.db").exists()

    def test_a_new_show_is_seeded_from_the_studio_defaults(self, blank, tmp_path):
        import json

        legacy = tmp_path / "data" / "naming_convention.json"
        legacy.parent.mkdir(parents=True, exist_ok=True)
        legacy.write_text(json.dumps({"type": ["studioA", "studioB"]}), encoding="utf-8")
        blank._open_studio_defaults()

        blank._show_combo.setEditText(SHOW)
        blank._load_show()
        assert {t.value for t in blank._db.tokens("asset_type")} == {"studioA", "studioB"}
        assert "studio defaults" in blank._status_label.text()

    def test_a_show_created_without_defaults_uses_the_built_ins(self, window):
        from fx_naming.core.schema import DEFAULT_VOCABULARY

        expected = {v for v, _ in DEFAULT_VOCABULARY["asset_type"]}
        assert {t.value for t in window._db.tokens("asset_type")} == expected
        assert "built-in defaults" in window._status_label.text()

    def test_defaults_edits_do_not_change_an_authored_show(self, window, tmp_path):
        from fx_naming.core.defaults import ensure_defaults

        before = {t.value for t in window._db.tokens("asset_type")}
        db, _ = ensure_defaults()
        db.add_token("asset_type", "addedlater")
        assert {t.value for t in window._db.tokens("asset_type")} == before


class TestExport:
    def test_exports_the_working_sheet_to_csv(self, window, monkeypatch, tmp_path):
        from fx_naming.ui import main_window as mw

        target = tmp_path / "sheet.csv"
        monkeypatch.setattr(
            mw.QFileDialog, "getSaveFileName", lambda *a, **k: (str(target), "")
        )
        add(window, **TOKENS)
        window._export_csv()
        assert FULL_NAME in target.read_text(encoding="utf-8")
