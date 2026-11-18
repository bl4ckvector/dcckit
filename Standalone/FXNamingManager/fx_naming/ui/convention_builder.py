"""
convention_builder.py — the authoring panel.

Five multi-select token columns, one per naming-convention field. Selecting more
than one value in a column produces the cross-product, so a supe can author
every combination an element needs in one action:

    chr  x  smoke,fire  x  hi,lo  x  A  x  vdb   ->  4 conventions

The live preview shows exactly what will be added (and how many), because a
cross-product is easy to get wrong by one column.
"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..core import FIELD_LABELS, FIELDS, NamingConvention, TokenEntry

#: Cap on the preview list. A wide cross-product would otherwise render
#: thousands of lines into a label and stall the UI.
_PREVIEW_LIMIT = 6


class ConventionBuilder(QWidget):
    """Token pickers + notes + preview. Emits ``conventions_added``."""

    conventions_added = Signal(list)   # list[NamingConvention]
    token_add_requested = Signal(str)  # field

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._lists: dict[str, QListWidget] = {}
        self._build()

    # ---- construction ------------------------------------------------------

    def _build(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        heading = QLabel("Author conventions")
        heading.setObjectName("section_label")
        hint = QLabel(
            "Select one or more values per column — multiple selections create "
            "every combination. Ctrl+click to multi-select."
        )
        hint.setObjectName("hint_label")
        hint.setWordWrap(True)
        layout.addWidget(heading)
        layout.addWidget(hint)

        grid = QGridLayout()
        grid.setSpacing(6)
        for column, field in enumerate(FIELDS):
            label = QLabel(FIELD_LABELS[field])
            label.setObjectName("token_column_label")
            grid.addWidget(label, 0, column)

            token_list = QListWidget()
            token_list.setSelectionMode(QAbstractItemView.ExtendedSelection)
            token_list.setMinimumHeight(140)
            token_list.itemSelectionChanged.connect(self._refresh_preview)
            self._lists[field] = token_list
            grid.addWidget(token_list, 1, column)

            add_button = QPushButton("+ new value")
            add_button.setObjectName("small_button")
            add_button.setToolTip(f"Add a new {FIELD_LABELS[field]} to this show's vocabulary")
            add_button.clicked.connect(lambda _=False, f=field: self.token_add_requested.emit(f))
            grid.addWidget(add_button, 2, column)

            grid.setColumnStretch(column, 1)
        layout.addLayout(grid)

        notes_row = QHBoxLayout()
        notes_row.setSpacing(6)
        notes_row.addWidget(QLabel("Notes"))
        self._notes = QLineEdit()
        self._notes.setPlaceholderText("Optional — applied to every convention added in this batch")
        notes_row.addWidget(self._notes, 1)
        layout.addLayout(notes_row)

        divider = QFrame()
        divider.setObjectName("divider")
        divider.setFrameShape(QFrame.HLine)
        layout.addWidget(divider)

        self._preview = QLabel()
        self._preview.setObjectName("preview_label")
        self._preview.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self._preview.setWordWrap(True)
        layout.addWidget(self._preview)

        action_row = QHBoxLayout()
        self._issue = QLabel()
        self._issue.setObjectName("issue_label")
        self._issue.setWordWrap(True)
        action_row.addWidget(self._issue, 1)

        self._clear_button = QPushButton("Clear selection")
        self._clear_button.clicked.connect(self.clear_selection)
        action_row.addWidget(self._clear_button)

        self._add_button = QPushButton("Add to sheet")
        self._add_button.setObjectName("primary_button")
        self._add_button.clicked.connect(self._emit_conventions)
        action_row.addWidget(self._add_button)
        layout.addLayout(action_row)

        self._refresh_preview()

    # ---- vocabulary --------------------------------------------------------

    def set_vocabulary(self, tokens: list[TokenEntry]) -> None:
        """Repopulate the columns, preserving the current selection by value.

        Preserving selection matters because adding one new token re-populates
        every column; losing a half-built selection each time would make
        inline vocabulary edits unusable.
        """
        selected = self.selected_tokens()
        for field, token_list in self._lists.items():
            token_list.blockSignals(True)
            token_list.clear()
            for token in (t for t in tokens if t.field == field and t.active):
                item = QListWidgetItem(token.value)
                item.setData(Qt.UserRole, token.value)
                if token.label:
                    item.setToolTip(token.label)
                token_list.addItem(item)
                if token.value in selected.get(field, ()):
                    item.setSelected(True)
            token_list.blockSignals(False)
        self._refresh_preview()

    def select_token(self, field: str, value: str) -> None:
        """Select *value* in *field*'s column, if present."""
        token_list = self._lists.get(field)
        if token_list is None:
            return
        for row in range(token_list.count()):
            item = token_list.item(row)
            if item.data(Qt.UserRole) == value:
                item.setSelected(True)
                token_list.scrollToItem(item)
                break
        self._refresh_preview()

    # ---- selection ---------------------------------------------------------

    def selected_tokens(self) -> dict[str, list[str]]:
        return {
            field: [i.data(Qt.UserRole) for i in token_list.selectedItems()]
            for field, token_list in self._lists.items()
        }

    def clear_selection(self) -> None:
        for token_list in self._lists.values():
            token_list.clearSelection()
        self._notes.clear()
        self._refresh_preview()

    def pending_conventions(self) -> list[NamingConvention]:
        """The cross-product of the current selection, in column order."""
        from itertools import product

        selection = self.selected_tokens()
        if any(not selection[field] for field in FIELDS):
            return []
        notes = self._notes.text().strip()
        return [
            NamingConvention(**dict(zip(FIELDS, combo)), notes=notes)
            for combo in product(*(selection[field] for field in FIELDS))
        ]

    # ---- preview -----------------------------------------------------------

    def _refresh_preview(self) -> None:
        selection = self.selected_tokens()
        missing = [FIELD_LABELS[f] for f in FIELDS if not selection[f]]

        if missing:
            self._preview.setText("<no name yet>")
            self._set_state(self._preview, "empty")
            self._issue.setText("Select a value for: " + ", ".join(missing))
            self._set_state(self._issue, "")
            self._add_button.setEnabled(False)
            return

        conventions = self.pending_conventions()
        names = [c.full_name for c in conventions]
        shown = names[:_PREVIEW_LIMIT]
        text = "\n".join(shown)
        if len(names) > len(shown):
            text += f"\n… and {len(names) - len(shown)} more"
        self._preview.setText(text)
        self._set_state(self._preview, "")

        self._issue.setText(
            f"{len(names)} convention{'s' if len(names) != 1 else ''} will be added"
        )
        self._set_state(self._issue, "")
        self._add_button.setEnabled(True)

    @staticmethod
    def _set_state(widget: QWidget, state: str) -> None:
        widget.setProperty("state", state)
        widget.style().unpolish(widget)
        widget.style().polish(widget)

    # ---- emit --------------------------------------------------------------

    def _emit_conventions(self) -> None:
        conventions = self.pending_conventions()
        if conventions:
            self.conventions_added.emit(conventions)
