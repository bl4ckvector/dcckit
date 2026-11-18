"""Vocabulary dialog tests — add / retire / re-activate, driven offscreen."""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PySide6", reason="PySide6 is required for the UI tests")

from PySide6.QtWidgets import QApplication, QDialogButtonBox, QMessageBox  # noqa: E402

from fx_naming.core.database import NamingDatabase  # noqa: E402
from fx_naming.core.schema import NamingConvention, TokenEntry  # noqa: E402
from fx_naming.ui.token_dialog import AddTokenDialog, TokenVocabularyDialog  # noqa: E402


@pytest.fixture(scope="session")
def qapp():
    yield QApplication.instance() or QApplication([])


@pytest.fixture
def db(tmp_path) -> NamingDatabase:
    database = NamingDatabase(tmp_path / "Data" / "fx_naming.db", show="A-Lib")
    database.initialize()
    return database


class TestAddTokenDialog:
    def _dialog(self, qapp, field="element", existing=()) -> AddTokenDialog:
        return AddTokenDialog(field, list(existing))

    def _ok_enabled(self, dialog: AddTokenDialog) -> bool:
        return dialog._buttons.button(QDialogButtonBox.Ok).isEnabled()

    def test_ok_disabled_while_empty(self, qapp):
        dialog = self._dialog(qapp)
        assert not self._ok_enabled(dialog)

    def test_ok_enabled_for_a_legal_value(self, qapp):
        dialog = self._dialog(qapp)
        dialog._value.setText("vortex")
        assert self._ok_enabled(dialog)

    @pytest.mark.parametrize("value", ["hero_smoke", "hero smoke", "smoke-01", "s" * 25])
    def test_ok_disabled_for_an_illegal_value(self, qapp, value):
        dialog = self._dialog(qapp)
        dialog._value.setText(value)
        assert not self._ok_enabled(dialog)
        assert dialog._issue.text()

    def test_ok_disabled_for_a_duplicate(self, qapp):
        existing = [TokenEntry(field="element", value="smoke")]
        dialog = self._dialog(qapp, existing=existing)
        dialog._value.setText("smoke")
        assert not self._ok_enabled(dialog)

    def test_retired_duplicate_is_allowed_with_a_warning(self, qapp):
        existing = [TokenEntry(field="element", value="smoke", active=False)]
        dialog = self._dialog(qapp, existing=existing)
        dialog._value.setText("smoke")
        assert self._ok_enabled(dialog)
        assert "retired" in dialog._issue.text()

    def test_result_token_is_trimmed(self, qapp):
        dialog = self._dialog(qapp)
        dialog._value.setText("  vortex  ")
        dialog._label.setText("  Vortex  ")
        assert dialog.result_token() == ("element", "vortex", "Vortex")

    def test_issue_clears_when_the_field_is_emptied(self, qapp):
        dialog = self._dialog(qapp)
        dialog._value.setText("bad value")
        assert dialog._issue.text()
        dialog._value.setText("")
        assert dialog._issue.text() == ""


class TestTokenVocabularyDialog:
    def test_lists_active_values_for_the_selected_field(self, qapp, db):
        dialog = TokenVocabularyDialog(db)
        dialog._field_combo.setCurrentIndex(1)  # element
        values = {
            dialog._list.item(row).data(0x0100).value  # Qt.UserRole
            for row in range(dialog._list.count())
        }
        assert "smoke" in values

    def test_retired_values_are_hidden_by_default(self, qapp, db):
        db.retire_token("element", "smoke")
        dialog = TokenVocabularyDialog(db)
        dialog._field_combo.setCurrentIndex(1)
        texts = [dialog._list.item(r).text() for r in range(dialog._list.count())]
        assert not any(t.startswith("smoke") for t in texts)

    def test_show_retired_reveals_them(self, qapp, db):
        db.retire_token("element", "smoke")
        dialog = TokenVocabularyDialog(db)
        dialog._field_combo.setCurrentIndex(1)
        dialog._show_retired.setChecked(True)
        texts = [dialog._list.item(r).text() for r in range(dialog._list.count())]
        assert any(t.startswith("smoke") and "retired" in t for t in texts)

    def test_add_writes_through_to_the_database(self, qapp, db, monkeypatch):
        from fx_naming.ui import token_dialog as td

        class FakeDialog:
            def __init__(self, *a, **k):
                pass

            def exec(self):
                return td.QDialog.Accepted

            def result_token(self):
                return "element", "vortex", "Vortex"

        monkeypatch.setattr(td, "AddTokenDialog", FakeDialog)
        dialog = TokenVocabularyDialog(db)
        dialog._field_combo.setCurrentIndex(1)

        changed = []
        dialog.vocabulary_changed.connect(lambda: changed.append(True))
        dialog._add()

        assert "vortex" in {t.value for t in db.tokens("element")}
        assert changed

    def test_cancelled_add_writes_nothing(self, qapp, db, monkeypatch):
        from fx_naming.ui import token_dialog as td

        class FakeDialog:
            def __init__(self, *a, **k):
                pass

            def exec(self):
                return td.QDialog.Rejected

            def result_token(self):
                raise AssertionError("must not be read when cancelled")

        monkeypatch.setattr(td, "AddTokenDialog", FakeDialog)
        before = len(db.tokens("element"))
        dialog = TokenVocabularyDialog(db)
        dialog._add()
        assert len(db.tokens("element")) == before

    def test_retire_marks_the_value_inactive(self, qapp, db, monkeypatch):
        monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.Yes)
        monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: QMessageBox.Ok)

        dialog = TokenVocabularyDialog(db)
        dialog._field_combo.setCurrentIndex(1)
        dialog._list.setCurrentRow(0)
        retired_value = dialog._selected().value
        dialog._retire()

        assert retired_value not in {t.value for t in db.tokens("element")}

    def test_declining_the_retire_prompt_changes_nothing(self, qapp, db, monkeypatch):
        monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.No)
        dialog = TokenVocabularyDialog(db)
        dialog._field_combo.setCurrentIndex(1)
        dialog._list.setCurrentRow(0)
        value = dialog._selected().value
        dialog._retire()
        assert value in {t.value for t in db.tokens("element")}

    def test_retiring_a_used_value_warns_with_the_row_count(self, qapp, db, monkeypatch):
        db.save_sheet([NamingConvention(
            asset_type="chr", element="smoke", lod="hi", variation="A", cache_type="vdb"
        )])
        monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.Yes)
        warnings: list[str] = []
        monkeypatch.setattr(
            QMessageBox, "warning",
            lambda _parent, _title, text, *a, **k: warnings.append(text) or QMessageBox.Ok,
        )

        dialog = TokenVocabularyDialog(db)
        dialog._field_combo.setCurrentIndex(1)
        for row in range(dialog._list.count()):
            dialog._list.setCurrentRow(row)
            if dialog._selected().value == "smoke":
                break
        dialog._retire()

        assert warnings and "1 active convention" in warnings[0]

    def test_reactivate_restores_a_retired_value(self, qapp, db):
        db.retire_token("element", "smoke")
        dialog = TokenVocabularyDialog(db)
        dialog._field_combo.setCurrentIndex(1)
        dialog._show_retired.setChecked(True)
        for row in range(dialog._list.count()):
            dialog._list.setCurrentRow(row)
            if dialog._selected().value == "smoke":
                break
        dialog._reactivate()

        assert "smoke" in {t.value for t in db.tokens("element")}

    def test_buttons_track_the_selected_value_state(self, qapp, db):
        db.retire_token("element", "smoke")
        dialog = TokenVocabularyDialog(db)
        dialog._field_combo.setCurrentIndex(1)
        dialog._show_retired.setChecked(True)

        dialog._list.clearSelection()
        assert not dialog._retire_button.isEnabled()
        assert not dialog._reactivate_button.isEnabled()

        for row in range(dialog._list.count()):
            dialog._list.setCurrentRow(row)
            if dialog._selected().value == "smoke":
                break
        assert dialog._reactivate_button.isEnabled()
        assert not dialog._retire_button.isEnabled()

    def test_sync_button_hidden_on_the_studio_defaults_itself(self, qapp, tmp_path, monkeypatch):
        from fx_naming.core.defaults import ensure_defaults

        for var in ("FX_NAMING_DB", "FX_NAMING_DEFAULTS_DB", "FX_NAMING_LEGACY_JSON"):
            monkeypatch.delenv(var, raising=False)
        monkeypatch.setenv("FX_NAMING_ROOT", str(tmp_path))
        defaults_db, _ = ensure_defaults()
        dialog = TokenVocabularyDialog(defaults_db)
        assert dialog._sync_button.isVisible() is False

    def test_sync_button_shown_on_a_show_sheet(self, qapp, db):
        dialog = TokenVocabularyDialog(db)
        assert dialog._is_show_sheet() is True

    def test_merge_pulls_the_defaults_in_without_retiring(
        self, qapp, tmp_path, monkeypatch
    ):
        """Reproduces the reported bug: a show seeded before the studio defaults
        changed keeps its old names until it is synced."""
        from PySide6.QtWidgets import QMessageBox as QMB

        from fx_naming.core.database import NamingDatabase
        from fx_naming.core.defaults import ensure_defaults
        from fx_naming.core.paths import database_path
        from fx_naming.core.schema import TokenEntry

        for var in ("FX_NAMING_DB", "FX_NAMING_DEFAULTS_DB", "FX_NAMING_LEGACY_JSON"):
            monkeypatch.delenv(var, raising=False)
        monkeypatch.setenv("FX_NAMING_ROOT", str(tmp_path))

        stale = NamingDatabase(database_path("A-Lib"), show="A-Lib")
        stale.initialize(vocabulary=[TokenEntry(field="asset_type", value="chr")])
        ensure_defaults()

        dialog = TokenVocabularyDialog(stale)
        # Click "Merge" on the plan box.
        monkeypatch.setattr(QMB, "exec", lambda self: None)
        monkeypatch.setattr(QMB, "information", lambda *a, **k: QMB.Ok)
        monkeypatch.setattr(
            QMB, "clickedButton",
            lambda self: next(b for b in self.buttons() if b.text() == "Merge"),
        )
        dialog._sync_from_defaults()

        values = {t.value for t in stale.tokens("asset_type")}
        assert "char" in values      # studio value arrived
        assert "chr" in values       # merge retires nothing

    def test_replace_retires_the_stale_values(self, qapp, tmp_path, monkeypatch):
        from PySide6.QtWidgets import QMessageBox as QMB

        from fx_naming.core.database import NamingDatabase
        from fx_naming.core.defaults import ensure_defaults
        from fx_naming.core.paths import database_path
        from fx_naming.core.schema import TokenEntry

        for var in ("FX_NAMING_DB", "FX_NAMING_DEFAULTS_DB", "FX_NAMING_LEGACY_JSON"):
            monkeypatch.delenv(var, raising=False)
        monkeypatch.setenv("FX_NAMING_ROOT", str(tmp_path))

        stale = NamingDatabase(database_path("A-Lib"), show="A-Lib")
        stale.initialize(vocabulary=[TokenEntry(field="asset_type", value="chr")])
        ensure_defaults()

        dialog = TokenVocabularyDialog(stale)
        monkeypatch.setattr(QMB, "exec", lambda self: None)
        monkeypatch.setattr(QMB, "information", lambda *a, **k: QMB.Ok)
        monkeypatch.setattr(
            QMB, "clickedButton",
            lambda self: next(b for b in self.buttons() if b.text() == "Replace"),
        )
        dialog._sync_from_defaults()

        assert "chr" not in {t.value for t in stale.tokens("asset_type")}
        assert "char" in {t.value for t in stale.tokens("asset_type")}

    def test_cancel_changes_nothing(self, qapp, tmp_path, monkeypatch):
        from PySide6.QtWidgets import QMessageBox as QMB

        from fx_naming.core.database import NamingDatabase
        from fx_naming.core.defaults import ensure_defaults
        from fx_naming.core.paths import database_path
        from fx_naming.core.schema import TokenEntry

        for var in ("FX_NAMING_DB", "FX_NAMING_DEFAULTS_DB", "FX_NAMING_LEGACY_JSON"):
            monkeypatch.delenv(var, raising=False)
        monkeypatch.setenv("FX_NAMING_ROOT", str(tmp_path))

        stale = NamingDatabase(database_path("A-Lib"), show="A-Lib")
        stale.initialize(vocabulary=[TokenEntry(field="asset_type", value="chr")])
        ensure_defaults()

        dialog = TokenVocabularyDialog(stale)
        monkeypatch.setattr(QMB, "exec", lambda self: None)
        monkeypatch.setattr(QMB, "clickedButton", lambda self: None)
        dialog._sync_from_defaults()

        assert {t.value for t in stale.tokens("asset_type")} == {"chr"}

    def test_switching_field_reloads_the_list(self, qapp, db):
        dialog = TokenVocabularyDialog(db)
        dialog._field_combo.setCurrentIndex(0)  # asset_type
        asset_values = {dialog._list.item(r).text() for r in range(dialog._list.count())}
        dialog._field_combo.setCurrentIndex(4)  # cache_type
        cache_values = {dialog._list.item(r).text() for r in range(dialog._list.count())}
        assert asset_values and cache_values and asset_values != cache_values
