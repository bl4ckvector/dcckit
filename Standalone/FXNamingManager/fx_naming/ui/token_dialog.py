"""
token_dialog.py — manage the show's controlled token vocabulary.

Two entry points:

* ``AddTokenDialog``       — inline "+ new value" from the builder panel
* ``TokenVocabularyDialog`` — full per-field vocabulary management

Vocabulary edits write to the database immediately (they are not part of the
sheet's working copy): a new token must exist before it can be selected, and
retiring one has to report how many authored rows still reference it.
"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from ..core import (
    FIELD_LABELS,
    FIELDS,
    KIND_DEFAULTS,
    NamingDatabase,
    NamingDBSchemaError,
    TokenEntry,
    has_errors,
    resolve_vocabulary,
    validate_token_value,
)


class AddTokenDialog(QDialog):
    """Add one value to one field's vocabulary."""

    def __init__(self, field: str, existing: list[TokenEntry], parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"New {FIELD_LABELS.get(field, field)}")
        self.setMinimumWidth(400)
        self._field = field
        self._existing = existing

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(8)

        form = QFormLayout()
        self._value = QLineEdit()
        self._value.setPlaceholderText("letters and digits only, e.g. smoke")
        self._value.textChanged.connect(self._validate)
        form.addRow("Value", self._value)

        self._label = QLineEdit()
        self._label.setPlaceholderText("Optional description shown as a tooltip")
        form.addRow("Description", self._label)
        layout.addLayout(form)

        self._issue = QLabel()
        self._issue.setObjectName("issue_label")
        self._issue.setWordWrap(True)
        layout.addWidget(self._issue)

        self._buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self._buttons.accepted.connect(self.accept)
        self._buttons.rejected.connect(self.reject)
        layout.addWidget(self._buttons)

        self._validate()
        self._value.setFocus()

    def _validate(self) -> None:
        text = self._value.text().strip()
        if not text:
            self._issue.setText("")
            self._buttons.button(QDialogButtonBox.Ok).setEnabled(False)
            return
        issues = validate_token_value(self._field, text, self._existing)
        self._issue.setText("\n".join(str(i) for i in issues))
        self._issue.setProperty("state", "error" if has_errors(issues) else "")
        self._issue.style().unpolish(self._issue)
        self._issue.style().polish(self._issue)
        self._buttons.button(QDialogButtonBox.Ok).setEnabled(not has_errors(issues))

    def result_token(self) -> tuple[str, str, str]:
        """``(field, value, label)`` as entered."""
        return self._field, self._value.text().strip(), self._label.text().strip()


class TokenVocabularyDialog(QDialog):
    """Per-field vocabulary management: add, retire, re-activate."""

    vocabulary_changed = Signal()

    def __init__(self, db: NamingDatabase, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Token Vocabulary")
        self.setMinimumSize(520, 460)
        self._db = db

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(8)

        intro = QLabel(
            "Values the FX supervisor allows for this show. Retired values stay "
            "in the database (so old names remain readable) but cannot be used "
            "in new conventions."
        )
        intro.setObjectName("hint_label")
        intro.setWordWrap(True)
        layout.addWidget(intro)

        field_row = QHBoxLayout()
        field_row.addWidget(QLabel("Field"))
        self._field_combo = QComboBox()
        for field in FIELDS:
            self._field_combo.addItem(FIELD_LABELS[field], field)
        self._field_combo.currentIndexChanged.connect(self._reload)
        field_row.addWidget(self._field_combo, 1)

        self._show_retired = QCheckBox("Show retired")
        self._show_retired.toggled.connect(self._reload)
        field_row.addWidget(self._show_retired)
        layout.addLayout(field_row)

        self._list = QListWidget()
        self._list.setSelectionMode(QAbstractItemView.SingleSelection)
        self._list.itemSelectionChanged.connect(self._sync_buttons)
        layout.addWidget(self._list, 1)

        button_row = QHBoxLayout()
        self._add_button = QPushButton("Add value…")
        self._add_button.clicked.connect(self._add)
        button_row.addWidget(self._add_button)

        self._retire_button = QPushButton("Retire")
        self._retire_button.setObjectName("danger_button")
        self._retire_button.clicked.connect(self._retire)
        button_row.addWidget(self._retire_button)

        self._reactivate_button = QPushButton("Re-activate")
        self._reactivate_button.clicked.connect(self._reactivate)
        button_row.addWidget(self._reactivate_button)

        button_row.addStretch(1)

        # Only meaningful on a show sheet: syncing the studio defaults into the
        # studio defaults would be a no-op.
        self._sync_button = QPushButton("Sync from Studio Defaults…")
        self._sync_button.setToolTip(
            "Pull the studio defaults into this show.\n"
            "Needed for a show created before the studio defaults changed — a new "
            "sheet is already seeded from them."
        )
        self._sync_button.clicked.connect(self._sync_from_defaults)
        self._sync_button.setVisible(self._is_show_sheet())
        button_row.addWidget(self._sync_button)

        close_button = QPushButton("Close")
        close_button.clicked.connect(self.accept)
        button_row.addWidget(close_button)
        layout.addLayout(button_row)

        self._reload()

    def _is_show_sheet(self) -> bool:
        try:
            return self._db.kind != KIND_DEFAULTS
        except (OSError, NamingDBSchemaError):
            return False

    # ---- helpers -----------------------------------------------------------

    @property
    def _field(self) -> str:
        return self._field_combo.currentData()

    def _selected(self) -> TokenEntry | None:
        items = self._list.selectedItems()
        return items[0].data(Qt.UserRole) if items else None

    def _reload(self) -> None:
        self._list.clear()
        tokens = self._db.tokens(self._field, include_retired=True)
        for token in tokens:
            if not token.active and not self._show_retired.isChecked():
                continue
            item = QListWidgetItem(token.display + ("" if token.active else "   (retired)"))
            item.setData(Qt.UserRole, token)
            if not token.active:
                item.setForeground(Qt.gray)
            self._list.addItem(item)
        self._sync_buttons()

    def _sync_buttons(self) -> None:
        token = self._selected()
        self._retire_button.setEnabled(token is not None and token.active)
        self._reactivate_button.setEnabled(token is not None and not token.active)

    # ---- actions -----------------------------------------------------------

    def _add(self) -> None:
        dialog = AddTokenDialog(self._field, self._db.tokens(include_retired=True), self)
        if dialog.exec() != QDialog.Accepted:
            return
        field, value, label = dialog.result_token()
        self._db.add_token(field, value, label)
        self._reload()
        self.vocabulary_changed.emit()

    def _retire(self) -> None:
        token = self._selected()
        if token is None:
            return
        confirm = QMessageBox.question(
            self, "Retire value",
            f"Retire '{token.value}' from {FIELD_LABELS[token.field]}?\n\n"
            f"It stays in the database and existing names keep resolving, but it "
            f"cannot be used in new conventions.",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if confirm != QMessageBox.Yes:
            return
        in_use = self._db.retire_token(token.field, token.value)
        self._reload()
        self.vocabulary_changed.emit()
        if in_use:
            QMessageBox.warning(
                self, "Value still in use",
                f"'{token.value}' was retired, but {in_use} active convention(s) "
                f"on the sheet still use it. Those rows will now fail validation "
                f"until you remove them or re-activate the value.",
            )

    def _sync_from_defaults(self) -> None:
        """Pull the studio defaults into this show's vocabulary.

        Shows the exact plan first, and asks merge-vs-replace explicitly: replace
        retires the show's own values, which is right when a sheet was seeded from
        a wrong vocabulary and wrong when a supe deliberately added show values.
        """
        vocabulary, source = resolve_vocabulary()
        if not vocabulary:
            QMessageBox.information(
                self, "Nothing to sync from",
                "No studio defaults are available. Set them up with Studio Defaults… first.",
            )
            return

        merge_plan = self._db.vocabulary_plan(vocabulary, retire_missing=False)
        replace_plan = self._db.vocabulary_plan(vocabulary, retire_missing=True)

        if not any(merge_plan[k] for k in ("add", "update")) and not replace_plan["retire"]:
            QMessageBox.information(
                self, "Already in sync",
                f"This show's vocabulary already matches the {source}.",
            )
            return

        box = QMessageBox(self)
        box.setWindowTitle("Sync from Studio Defaults")
        box.setText(f"Sync this show's vocabulary from the {source}.")
        box.setInformativeText(
            "Merge — add {} missing value(s), refresh {}, retire nothing.\n"
            "Replace — the same, and retire {} value(s) not in the defaults so the "
            "show matches the studio exactly.\n\n"
            "Nothing is ever deleted; retired values stay in the database.".format(
                len(merge_plan["add"]), len(merge_plan["update"]), len(replace_plan["retire"])
            )
        )
        detail = []
        for label, key, plan in (
            ("add", "add", merge_plan),
            ("refresh", "update", merge_plan),
            ("retire (Replace only)", "retire", replace_plan),
        ):
            items = plan[key]
            if items:
                detail.append(
                    "{} ({}):\n  ".format(label, len(items))
                    + "\n  ".join(f"{f}:{v}" for f, v in items)
                )
        if replace_plan["in_use"]:
            detail.append(
                "WARNING - active conventions still use values Replace would retire:\n  "
                + "\n  ".join(f"{t} - {n} convention(s)" for t, n in sorted(replace_plan["in_use"].items()))
                + "\nThose rows would fail validation until fixed."
            )
        box.setDetailedText("\n\n".join(detail))

        merge_button = box.addButton("Merge", QMessageBox.AcceptRole)
        replace_button = box.addButton("Replace", QMessageBox.DestructiveRole)
        box.addButton(QMessageBox.Cancel)
        box.setDefaultButton(merge_button)
        box.exec()

        clicked = box.clickedButton()
        if clicked not in (merge_button, replace_button):
            return
        retire_missing = clicked is replace_button

        try:
            counts = self._db.replace_vocabulary(vocabulary, retire_missing=retire_missing)
        except (OSError, NamingDBSchemaError) as exc:
            QMessageBox.critical(self, "Sync failed", str(exc))
            return

        self._show_retired.setChecked(False)
        self._reload()
        self.vocabulary_changed.emit()
        QMessageBox.information(
            self, "Sync complete",
            "{} added, {} updated, {} retired.".format(
                counts["added"], counts["updated"], counts["retired"]
            ),
        )

    def _reactivate(self) -> None:
        token = self._selected()
        if token is None:
            return
        self._db.add_token(token.field, token.value, token.label)
        self._reload()
        self.vocabulary_changed.emit()
