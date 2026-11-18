"""Deadline UI dialogs.

Extracted from batchRender_v22.0_Beta_Testing.py (the single source of truth).
Contains DeadlineConfigDialog (Deadline server/job settings dialog) and
RenderJobWindow (per-job render log window with per-frame progress bars).

NO LONGER BYTE-FOR-BYTE WITH THE MONOLITH: both classes were restyled to the
3.0 look on 2026-08-31 (DIVERGES FROM MONOLITH, UI only). What did NOT change is
every behaviour contract `func/app_core.py` drives them through --
`DeadlineConfigDialog.get_config()` returns the same eight keys, and
RenderJobWindow keeps its whole live-render surface (`bind_worker`,
`handle_worker_message`, `update_frame_progress`, `insert_frame_header`,
`clear_table_for_new_pass`, `on_render_finished`, `stop_render` ...). That
mattered more than usual: these two are wired into the live Deadline submit and
local render paths.
"""

import os
import time
import re
from datetime import datetime
from html import escape

from PySide6.QtWidgets import (
    QDialog, QWidget, QVBoxLayout, QGridLayout, QHBoxLayout,
    QGroupBox, QLabel, QLineEdit, QPushButton, QCheckBox,
    QScrollArea, QFrame, QSizePolicy, QTextEdit,
    QTableWidget, QTableWidgetItem, QAbstractItemView, QProgressBar,
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics

from ui.shared.widgets import DESIGN_TOKENS, StatusColorDelegate, GlassyProgressBar
# THE 3.0 KIT. Every name here is used at module level or inside a method that
# resolves against globals -- after the package split, a name that is merely
# "obviously available" is a NameError waiting for the first artist to open the
# window (see CLAUDE.md, "Split-package import invariant").
#
# `_Glass3Dialog` comes from ui.shared.dialogs and there is NO import cycle:
# dialogs.py imports the shared kit and func.config, never ui.deadline.
from ui.shared.dialogs import _Glass3Dialog
from ui.shared import theme3, widgets3, icons3, paint3
from func.config import CONFIG_FILE_PATH, logger, _deadline_os_login_name, DEFAULT_DEADLINE_PRIORITY
# CONFIDENTIAL SPLIT (2026-09-02): the config dialog's pool list goes through the
# factory, never a direct import of the crown-jewel submitter -- so this UI works
# in server mode (pools from the server) AND a protected build can exclude
# func/deadline/submitter.py. `_find_deadlinecommand` was imported here but never
# used; dropped.
from func.deadline.remote import fetch_pool_names


# ---------------------------------------------------------------------------
# 3.0 skin helpers for RenderJobWindow
# ---------------------------------------------------------------------------
#
# ONE DEFINITION PER MEANING. The 2.0 window spelled the same button four times
# in four f-strings, so "the cancel button turned green when the render
# finished" was four places to keep in step and they had already drifted. These
# take a STATE and return the style, which is the only arrangement that cannot
# drift.


def _pass_label_qss(state):
    """A pass name in the Render Passes panel, coloured by what it is doing."""
    tok = theme3.TOKENS
    col = widgets3.status3(tok).get(state, tok["text_faint"])
    weight = 600 if state != "queued" else 500
    return ("background: transparent; color: %s; font-size: 12px; "
            "font-weight: %d;" % (col, weight))


def _action_btn_qss(tone="danger"):
    """The Cancel / Finished button. `tone` is "danger", "done" or "quiet".

    IT IS A TINT AND AN OUTLINE, never a filled block. On this palette a filled
    block is what the S5 primary button looks like, and "Cancel Render" must not
    wear the same clothes as "Launch Render" -- an artist reaching for one and
    hitting the other loses a farm submission.
    """
    tok = theme3.TOKENS
    st = widgets3.status3(tok)
    col = {"danger": st["failed"], "done": st["done"],
           "quiet": tok["text_dim"]}.get(tone, st["failed"])
    c = QColor(col)
    return ("QPushButton {{ background-color: rgba({r},{g},{b},0.12);"
            " color: {col}; border: 1px solid rgba({r},{g},{b},0.38);"
            " border-radius: 9px; padding: 7px 16px; font-weight: 600;"
            " font-size: 12px; }}"
            "QPushButton:hover {{ background-color: rgba({r},{g},{b},0.24);"
            " border: 1px solid {col}; }}"
            "QPushButton:pressed {{ background-color: rgba({r},{g},{b},0.34); }}"
            .format(r=c.red(), g=c.green(), b=c.blue(), col=col))


def _frame_bar_qss():
    """A per-frame progress bar.

    ORANGE, BECAUSE A RUNNING FRAME IS THE DEFINITION OF LIVE. It ramps toward
    `white` (#F5EFE9) and NOT toward #FFFFFF: a glow taken to pure white on an
    orange palette goes chalky at its core and stops looking like light.
    """
    tok = theme3.TOKENS
    return ("QProgressBar {{ border: 1px solid {line}; border-radius: 8px;"
            " text-align: center; color: {text}; background: {track};"
            " font-weight: 700; font-size: 11px; }}"
            "QProgressBar::chunk {{ background: qlineargradient(x1:0,y1:0,"
            "x2:1,y2:0, stop:0 {accent}, stop:1 {warm}); border-radius: 7px; }}"
            .format(line=tok["line"], text=tok["text"], track=tok["track"],
                    accent=tok["accent"],
                    warm=paint3.mix(tok["accent"], tok["white"], 0.35).name()))


def _row_btn_qss():
    """The small "Logs" button that lives inside a table row."""
    tok = theme3.TOKENS
    return ("QPushButton {{ background-color: {panel}; color: {dim};"
            " border: 1px solid {line}; border-radius: 8px; padding: 4px 12px;"
            " font-weight: 600; font-size: 11px; }}"
            "QPushButton:hover {{ background-color: {hover};"
            " border: 1px solid {edge}; color: {text}; }}"
            .format(panel=tok["panel"], dim=tok["text_dim"], line=tok["line"],
                    text=tok["text"], hover=tok["card_hover"],
                    edge=paint3.mix(tok["line"], tok["accent"], 0.55).name()))


class DeadlineConfigDialog(_Glass3Dialog):
    """Deadline server + job defaults -- RESTYLED to 3.0 on 2026-08-31.

    THE BEHAVIOUR CONTRACT IS UNCHANGED. `func/app_core.py` (~6026) constructs
    it, `exec()`s it and does `self.config['deadline'].update(dialog.get_config())`
    -- so `get_config()` still returns the same eight keys, including BOTH
    `pools` (the list) and `pool` (the same list comma-joined), because the
    submitter reads one and older configs on disk carry the other.

    Every name the old dialog exposed is still here and still means the same
    thing: `config_data`, `pool_checkboxes`, `_pool_vbox`, `pool_add_edit`,
    `priority_edit`, `chunk_size_edit`, `_server_value`, `_username_value`,
    `_department_value`, `_add_pool_from_edit`.

    THE TOP FOUR FIELDS ARE READ-ONLY AND ALWAYS WERE. Server, Username,
    Department and Repository are decided by this machine (the OS login, the
    Deadline client's own configuration), not by this dialog, so they are shown
    as chips rather than as editable boxes. An editable box that silently
    ignores what is typed into it is worse than a label.
    """

    #: The pools every lighting artist expects to see whether or not the farm is
    #: reachable. Live pools from `deadlinecommand` are MERGED ON TOP of these
    #: rather than replacing them -- if the repository cannot be reached the
    #: dialog must still open with something usable in it.
    DEFAULT_POOL_NAMES = [
        "fx_pool", "lgt_4090", "lgt_comp_4090", "lgt_houdini",
        "lgt_houdini_new_machines", "lgt_low_config",
    ]

    def __init__(self, current_config, parent=None):
        super().__init__("Deadline Configuration", parent, width=660)
        # Keep the FULL app config (not just the 'deadline' sub-dict) so the pool
        # list can route through the server in submit_mode="server" -- it carries
        # submit_mode / server_url / server_token.
        self._app_config = current_config or {}
        self.config_data = self._app_config.get('deadline', {}) or {}
        tok = theme3.TOKENS

        # APPEND, never replace: the shell has already installed the popup's
        # transparent background and the field skin, and overwriting the sheet
        # here would strip both and leave a grey Windows dialog behind the card.
        self.setStyleSheet(
            self.styleSheet()
            + widgets3.check3_qss()
            + widgets3.scroll3_qss()
            + """
              QLabel#ro {{
                  color: {text};
                  background-color: {field};
                  border: 1px solid {line};
                  border-radius: 8px;
                  padding: 6px 10px;
                  font-size: 12px;
                  font-weight: 600;
              }}
              QLabel#cap {{ color: {blue}; font-size: 10px;
                            font-weight: 700; letter-spacing: 0.8px; }}
            """.format(text=tok["text"], field=tok["field"], line=tok["line"],
                       blue=widgets3.label_blue(tok)))

        hint = QLabel("Server details come from this machine. Choose the pools "
                      "your jobs are allowed to run on.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        self.body_layout.addWidget(hint)
        self.body_layout.addSpacing(6)

        # ---- the read-only machine facts ------------------------------------
        self._server_value = self.config_data.get('server', 'localhost')
        self._username_value = _deadline_os_login_name()
        self._department_value = self.config_data.get('department',
                                                      'ZFX - LIGHTING')

        info = QGridLayout()
        info.setHorizontalSpacing(14)
        info.setVerticalSpacing(6)
        facts = (
            ("SERVER", self._server_value, None),
            ("USERNAME", self._username_value,
             "Read-only: the OS login on this PC (USERNAME / USER / getpass)"),
            ("DEPARTMENT", self._department_value, None),
            ("REPOSITORY", "//10.190.11.13/DeadlineRepository",
             "Set in the Deadline client, not here"),
        )
        for i, (cap_text, value, tip) in enumerate(facts):
            cap = QLabel(cap_text)
            cap.setObjectName("cap")
            val = QLabel(str(value))
            val.setObjectName("ro")
            if tip:
                val.setToolTip(tip)
            col = (i % 2) * 2
            info.addWidget(cap, (i // 2) * 2, col)
            info.addWidget(val, (i // 2) * 2 + 1, col)
        info.setColumnStretch(0, 1)
        info.setColumnStretch(2, 1)
        self.body_layout.addLayout(info)
        self.body_layout.addSpacing(10)

        # ---- pools -----------------------------------------------------------
        extra_pools = self.config_data.get('extra_pools', [])
        if not isinstance(extra_pools, list):
            extra_pools = [p for p in (extra_pools or '').split(',')
                           if p.strip()]
        live_pools = fetch_pool_names(self._app_config)
        all_pool_names = list(self.DEFAULT_POOL_NAMES)
        for p in live_pools:
            if p and p not in all_pool_names:
                all_pool_names.append(p)
        for p in extra_pools:
            name = str(p).strip()
            if name and name not in all_pool_names:
                all_pool_names.append(name)

        selected_pools_raw = self.config_data.get('pools')
        if selected_pools_raw is None:
            selected_pools_raw = [
                p.strip()
                for p in (self.config_data.get('pool') or 'lgt_houdini').split(',')
                if p.strip()]
        if not isinstance(selected_pools_raw, list):
            selected_pools_raw = [p.strip() for p in
                                  str(selected_pools_raw or '').split(',')
                                  if p.strip()]
        selected_pool_set = (set(selected_pools_raw) if selected_pools_raw
                             else {'lgt_houdini'})

        pools_cap = QLabel("POOLS")
        pools_cap.setObjectName("cap")
        self.body_layout.addWidget(pools_cap)

        pool_container = QWidget()
        pool_container.setStyleSheet("background: transparent;")
        pool_container.setToolTip("A job runs only on the pools ticked here. A "
                                  "scene with its own per-scene pools overrides "
                                  "this.")
        self._pool_vbox = QVBoxLayout(pool_container)
        self._pool_vbox.setContentsMargins(0, 0, 0, 0)
        self._pool_vbox.setSpacing(2)
        self.pool_checkboxes = {}
        for name in all_pool_names:
            cb = QCheckBox(name)
            cb.setChecked(name in selected_pool_set)
            self.pool_checkboxes[name] = cb
            self._pool_vbox.addWidget(cb)
        self._pool_vbox.addStretch(1)

        scroll = QScrollArea()
        scroll.setWidget(pool_container)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.viewport().setStyleSheet("background: transparent;")
        # SIZED BY WHAT IS IN IT, capped -- not a bare maximum. With a maximum
        # only, a six-pool list is handed the room for twelve and the dialog
        # wears a dead band; that mistake has now been made twice in this
        # project (the mode-dialog sheet at 880x470, and the submit popup's job
        # list) and this is the shape of the fix. Rows are MEASURED: a typed row
        # height is wrong the moment the font changes.
        row_h = QFontMetrics(theme3.font(12, QFont.Weight.Medium)).height() + 8
        scroll.setFixedHeight(int(min(168,
                                      max(1, len(all_pool_names)) * row_h + 8)))
        self.body_layout.addWidget(scroll)

        add_row = QHBoxLayout()
        add_row.setSpacing(9)
        self.pool_add_edit = QLineEdit()
        self.pool_add_edit.setPlaceholderText("Add a pool that is not listed...")
        self.pool_add_edit.setMinimumHeight(34)
        add_pool_btn = widgets3.SplitButton("Add", "check", 0.0)
        add_pool_btn.clicked.connect(self._add_pool_from_edit)
        # Enter in the field does the same thing as the button. Typing a name
        # and pressing Return is what everybody tries first.
        self.pool_add_edit.returnPressed.connect(self._add_pool_from_edit)
        add_row.addWidget(self.pool_add_edit, 1)
        add_row.addWidget(add_pool_btn)
        self.body_layout.addLayout(add_row)
        self.body_layout.addSpacing(8)

        # ---- priority / chunk -------------------------------------------------
        pc = QHBoxLayout()
        pc.setSpacing(9)
        prio_cap = QLabel("PRIORITY")
        prio_cap.setObjectName("cap")
        chunk_cap = QLabel("CHUNK SIZE")
        chunk_cap.setObjectName("cap")
        self.priority_edit = QLineEdit(
            str(self.config_data.get('priority', DEFAULT_DEADLINE_PRIORITY)))
        self.chunk_size_edit = QLineEdit(
            str(self.config_data.get('chunk_size', 1)))
        for w in (self.priority_edit, self.chunk_size_edit):
            w.setFixedWidth(88)
            w.setMinimumHeight(34)
            w.setAlignment(Qt.AlignCenter)
        pc.addWidget(prio_cap)
        pc.addWidget(self.priority_edit)
        pc.addSpacing(22)
        pc.addWidget(chunk_cap)
        pc.addWidget(self.chunk_size_edit)
        pc.addStretch(1)
        self.body_layout.addLayout(pc)
        self.body_layout.addSpacing(6)

        self.add_buttons(ok_text="OK", cancel_text="Cancel")
        self.adjustSize()
        self.setFixedHeight(self.sizeHint().height())
        self._center_on_primary()

    def _add_pool_from_edit(self):
        """Append a pool typed into the field, ticked, and clear the field."""
        text = self.pool_add_edit.text().strip()
        if not text:
            return
        if text in self.pool_checkboxes:
            # Already there -- tick it rather than silently doing nothing, which
            # looks like the button is broken.
            self.pool_checkboxes[text].setChecked(True)
            self.pool_add_edit.clear()
            return
        cb = QCheckBox(text)
        cb.setChecked(True)
        self.pool_checkboxes[text] = cb
        # BEFORE THE STRETCH, not at the end: the layout's last item is the
        # stretch that keeps a short list pinned to the top, and inserting after
        # it puts the new pool below a spring where nobody will find it.
        self._pool_vbox.insertWidget(max(0, self._pool_vbox.count() - 1), cb)
        self.pool_add_edit.clear()

    def get_config(self):
        """Return deadline configuration dict. Jobs run only on selected pools."""
        selected_pools = [name for name, cb in self.pool_checkboxes.items() if cb.isChecked()]
        if not selected_pools:
            selected_pools = ['lgt_houdini']
        default_pools = ["fx_pool", "lgt_4090", "lgt_comp_4090", "lgt_houdini", "lgt_houdini_new_machines", "lgt_low_config"]
        extra = [n for n in self.pool_checkboxes if n not in default_pools]
        try:
            prio = int(self.priority_edit.text() or DEFAULT_DEADLINE_PRIORITY)
        except ValueError:
            prio = 50
        try:
            chunk = int(self.chunk_size_edit.text() or 1)
        except ValueError:
            chunk = 1
        return {
            'server': self._server_value or 'localhost',
            'username': self._username_value or os.environ.get('USERNAME', 'User'),
            'department': self._department_value or '',
            'pools': selected_pools,
            'pool': ','.join(selected_pools),
            'extra_pools': extra,
            'priority': prio,
            'chunk_size': max(1, chunk),
        }


class RenderJobWindow(QDialog):
    """Per-job render log window with per-frame progress bars."""
    def __init__(self, pass_name: str, all_passes: list = None, parent=None):
        super().__init__(parent)
        self.pass_name = pass_name
        self.all_passes = all_passes or [pass_name]  # List of all selected passes
        self.worker = None
        self.thread = None
        self._active_process = None
        self._is_stopping = False
        self._frame_rows = {}  # frame_str -> row index
        self._frame_bars = {}  # frame_str -> QProgressBar
        self._frame_times = {}  # frame_str -> (start_time, end_time)
        self._frame_range = ""  # Will be set when we know the frame range
        self._frame_logs = {}  # frame_str -> list of log lines for that frame
        self._frame_ram_peak = {}  # frame_str -> peak RAM value
        self._current_active_frame = None  # Track which frame is currently being rendered
        self._pass_states = {}  # pass_name -> "queued", "rendering", "done", "cancelled"
        self._pass_labels = {}  # pass_name -> QLabel widget
        self._current_rendering_pass = None  # Track which pass is currently being rendered
        # Initialize all passes as "queued" (gray)
        for p in self.all_passes:
            self._pass_states[p] = "queued"

        self.setWindowTitle(f"Render Job - {pass_name}")
        # Increase base window width by ~20% for more horizontal space
        self.setMinimumSize(1200, 600)

        # 3.0 SKIN (2026-08-31). This window stays a NORMAL resizable QDialog
        # rather than moving onto `_Glass3Dialog`: that shell is a fixed-width
        # card for a short question, and this is a live monitor an artist drags
        # bigger to watch forty frames render. A painted card would have to
        # re-implement resizing, and would buy nothing -- everything in here is
        # a table, a bar and a button, none of which glow outside their own
        # rectangle. So it is the PALETTE that changes, not the mechanism.
        _t3 = theme3.TOKENS
        theme3.load_fonts()
        # NO TABLE RULES AT DIALOG LEVEL. A parent's stylesheet cascades onto
        # its children and MERGES with theirs, so putting `table3_qss()` here as
        # well as on the table meant the parent's `::item { color: #FFFFFF }`
        # won and the Status column lost the colour that is its whole meaning.
        # The table installs its own skin, twelve lines down, with the item
        # colour deliberately omitted.
        self.setStyleSheet(
            "QDialog {{ background-color: {bg}; }}"
            "QWidget {{ font-family: \"Montserrat\", \"Segoe UI\", sans-serif; }}"
            "QLabel {{ background: transparent; color: {dim}; }}".format(
                bg=_t3["bg"], dim=_t3["text_dim"])
            + widgets3.scroll3_qss())

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(8)
        root.setStretch(1, 1)  # Make content widget stretchable

        # Main content area (status + table)
        content_widget = QWidget()
        content_layout = QVBoxLayout(content_widget)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(8)
        content_widget.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

        # Status info section (top) - now titled "Render Passes" with Cancel button inside
        status_group = QGroupBox("RENDER PASSES")
        # THE TITLE IS BLUE, NOT ORANGE. Harshal's rule from the Screen 2 round:
        # blue NAMES a thing, orange means live / running / you changed this. A
        # panel heading names a thing, so it is blue -- and that leaves orange
        # free to mean "this pass is the one rendering right now", which is the
        # only question this window exists to answer.
        status_group.setStyleSheet(
            """
            QGroupBox {{
                background-color: {card};
                border: 1px solid {line};
                border-radius: 12px;
                margin-top: 9px;
                padding: 14px 12px 10px 12px;
            }}
            QGroupBox::title {{
                subcontrol-origin: margin;
                subcontrol-position: top left;
                left: 13px; padding: 0 6px;
                color: {blue};
                font-weight: 700; font-size: 10px;
                letter-spacing: 0.9px;
            }}
            """.format(card=_t3["card"], line=_t3["line"],
                       blue=widgets3.label_blue(_t3)))
        status_layout = QVBoxLayout(status_group)
        status_layout.setSpacing(4)

        # First pass name and cancel button on the same horizontal line (button on right)
        first_row_layout = QHBoxLayout()
        first_row_layout.setSpacing(8)  # Space between pass name and button

        # Create dynamic labels for each selected pass
        for idx, p in enumerate(self.all_passes):
            pass_label = QLabel(p)
            # Every pass starts QUEUED (quiet); _update_pass_state recolours it.
            pass_label.setStyleSheet(_pass_label_qss("queued"))
            self._pass_labels[p] = pass_label

            # First pass goes on the same line as cancel button
            if idx == 0:
                first_row_layout.addWidget(pass_label)

        # Add stretch to push cancel button to the right
        first_row_layout.addStretch()

        # Cancel button on the right side
        self.cancel_btn = QPushButton("Cancel Render")
        self.cancel_btn.setStyleSheet(_action_btn_qss("danger"))
        self.cancel_btn.setCursor(Qt.PointingHandCursor)
        self.cancel_btn.clicked.connect(self.stop_render)
        first_row_layout.addWidget(self.cancel_btn)

        # Add the first row (first pass + cancel button) to status layout
        status_layout.addLayout(first_row_layout)

        # Add remaining passes on separate lines
        for idx, p in enumerate(self.all_passes):
            if idx > 0:  # Skip first pass, already added above
                status_layout.addWidget(self._pass_labels[p])

        # Don't mark any pass as rendering initially - they'll be marked when they start
        # All passes start as "queued" (gray) by default

        content_layout.addWidget(status_group)

        # Current pass indicator (shows which pass is currently rendering)
        self.current_pass_label = QLabel("Ready to start...")
        self.current_pass_label.setStyleSheet(
            "background: transparent; color: %s; font-size: 13px; "
            "padding: 4px 0px; font-weight: 500;" % _t3["text_dim"])
        self.current_pass_label.setTextFormat(Qt.RichText)  # Enable HTML rendering
        content_layout.addWidget(self.current_pass_label)

        # Frames table (bottom)
        self.frames_table = QTableWidget()
        self.frames_table.setColumnCount(6)
        self.frames_table.setHorizontalHeaderLabels(["Frame", "Progress", "Status", "RAM", "Time", "Logs"])
        self.frames_table.horizontalHeader().setStretchLastSection(True)  # Allow last column to stretch
        self.frames_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.frames_table.setSelectionMode(QAbstractItemView.NoSelection)
        # Set minimum row height to accommodate buttons properly
        self.frames_table.verticalHeader().setDefaultSectionSize(40)
        self.frames_table.verticalHeader().setVisible(False)  # Hide row numbers
        # The shared 3.0 table skin -- the same one the Analyze queue wears, so
        # two tables in the same app finally look like the same table.
        #
        # `item_color=False` IS LOAD-BEARING HERE. A stylesheet's
        # `QTableWidget::item { color: ... }` beats the model's ForegroundRole,
        # so every `status_item.setForeground(...)` in this file -- orange
        # Rendering, green Done, red Terminated -- came out plain white and
        # three different states read as three identical rows. The colour IS the
        # meaning of that column.
        #
        # Caught by LOOKING at a screenshot: nothing errors, the text is right,
        # only the colour is gone. `_PassesForegroundDelegate` was tried first
        # and did NOT fix it -- Qt's stylesheet style re-applies its own rule
        # inside drawControl, after the delegate has had its say.
        self.frames_table.setStyleSheet(widgets3.table3_qss(item_color=False))
        # Set column widths
        header = self.frames_table.horizontalHeader()
        header.setStretchLastSection(True)  # Logs column can stretch
        # Set initial column widths
        self.frames_table.setColumnWidth(0, 80)   # Frame
        self.frames_table.setColumnWidth(1, 180)  # Progress (slightly wider)
        self.frames_table.setColumnWidth(2, 100)   # Status
        self.frames_table.setColumnWidth(3, 220)   # RAM (wider for peak display)
        self.frames_table.setColumnWidth(4, 100)   # Time
        self.frames_table.setColumnWidth(5, 100)    # Logs (wider to show button properly)
        # Set size policy to expand properly
        self.frames_table.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        content_layout.addWidget(self.frames_table, 1)

        root.addWidget(content_widget, 1)

    def _should_filter_log(self, log_line: str) -> bool:
        """Check if a log line should be filtered out based on user-specified patterns."""
        if not log_line:
            return True

        # The log_line parameter is the body of the log message (already extracted from [LEVEL] body format)
        # But it might also be a full log line with timestamp, so we'll handle both cases
        body = log_line

        # If it's a full log line with timestamp/level prefix, extract the body
        if body.startswith("[") and "]" in body[:16]:
            try:
                # Skip timestamp [HH:MM:SS] if present
                first_bracket_end = body.index("]")
                remaining = body[first_bracket_end + 1:].lstrip()
                # Skip level [LEVEL] if present
                if remaining.startswith("[") and "]" in remaining[:16]:
                    second_bracket_end = remaining.index("]")
                    body = remaining[second_bracket_end + 1:].lstrip()
                else:
                    body = remaining
            except Exception:
                pass

        # Check against filter patterns
        filter_patterns = [
            "--- 🚀 Starting Robust Collection Generation (as Prims) ---",
            "--- Using global strip patterns:",
            "--- Processing Automatic Asset Rules (from HDA) ---",
            "Processing Rule #",
            "✅ Auto-created (Per-Asset):",
            "--- Processing Specific 'ALL' Collections ---",
            "✅ Created (All):",
            "--- Processing Manual Rules ---",
            "Processing Manual Collection:",
            "ℹ️ Rule (Inc Only):",
            "...Searching (Include Pattern):",
            "...adding match:",
            "✅ Manual (Include): Added",
            "...Searching (Exclude Pattern):",
            "✅ Manual (Exclude): Added",
            "ℹ️ Rule (Inc/Exc):",
            "⚠️ FAILED (Include): Pattern",
            "⚠️ FAILED (Exclude): Pattern",
        ]

        for pattern in filter_patterns:
            if pattern in body:
                return True

        return False

    def open_frame_logs(self, frame_str: str):
        """Open a dialog showing logs for a specific frame."""
        frame_logs = self._frame_logs.get(str(frame_str), [])

        dialog = QDialog(self)
        dialog.setWindowTitle(f"Frame {frame_str} Logs - {self.pass_name}")
        dialog.setMinimumSize(800, 600)

        layout = QVBoxLayout(dialog)

        header = QLabel(f"Frame {frame_str} - {self.pass_name}")
        header.setStyleSheet("background: transparent; color: %s; font-weight: 700;"
                             " font-size: 17px; margin-bottom: 8px;"
                             " letter-spacing: 0.3px;"
                             % widgets3.label_blue())
        layout.addWidget(header)

        log_text = QTextEdit(readOnly=True)
        log_text.setAcceptRichText(True)
        log_text.document().setDefaultStyleSheet("span { color: inherit; }")

        if frame_logs:
            # Display all logs for this frame
            for log_line in frame_logs:
                # Parse the log line format: "[HH:MM:SS] [LEVEL] message"
                parts = log_line.split("] ", 2)
                if len(parts) >= 3:
                    ts = parts[0].replace("[", "")
                    level = parts[1].replace("[", "").lower()
                    body = parts[2]

                    # ONE STATUS PALETTE, APP-WIDE -- see widgets3.status3.
                    # These were loose hex literals repeated across three files,
                    # so "failed" was a different red depending on the window.
                    _st = widgets3.status3()
                    _t = theme3.TOKENS
                    color_map = {
                        "ok": _st["done"], "success": _st["done"],
                        "run": _st["running"],
                        "info": _t["text_dim"],
                        "warn": _st["warn"], "warning": _st["warn"],
                        "err": _st["failed"], "error": _st["failed"],
                        "sys": _t["text_faint"],
                        "done": _st["done"],
                    }
                    color = color_map.get(level, _t["text_dim"])
                    weight = "font-weight:700;" if level in ("done",) else ""
                    log_text.append(
                        f'<span style="color:#888;">[{ts}]</span> '
                        f'<span style="color:{color};{weight}">{escape(body)}</span>'
                    )
                else:
                    log_text.append(escape(log_line))
        else:
            log_text.append(f"No logs available for frame {frame_str} yet.")

        layout.addWidget(log_text, 1)

        close_btn = QPushButton("Close")
        close_btn.setStyleSheet(_row_btn_qss())
        close_btn.clicked.connect(dialog.accept)
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        btn_layout.addWidget(close_btn)
        layout.addLayout(btn_layout)

        dialog.exec()

    def bind_worker(self, worker, thread):
        """Bind a RenderWorker + QThread to this window (window becomes controller)."""
        self.worker = worker
        self.thread = thread
        # Extract frame range from job if available
        if hasattr(worker, 's') and worker.s:
            jobs = worker.s.get('jobs', [])
            if jobs:
                job = jobs[0]  # Single job per window
                f_start = job.get('f_start', '1')
                f_end = job.get('f_end', '1')
                f_step = job.get('f_step', '1')
                self._frame_range = f"{f_start}-{f_end}"
                if f_step and str(f_step) != '1':
                    self._frame_range += f"x{f_step}"

    def on_process_started(self, proc_obj):
        self._active_process = proc_obj

    def stop_render(self):
        """Stop immediately (used by Cancel button and closeEvent)."""
        if self._is_stopping:
            return
        self._is_stopping = True

        # Immediately terminate the render process
        try:
            if self.worker:
                # Hard-kill the running hython process tree, then stop loop
                try:
                    self.worker.kill_now()  # Force kill the process immediately
                except Exception:
                    pass
                try:
                    self.worker.stop()  # Stop the worker loop
                except Exception:
                    pass
        except Exception:
            pass

        # Update UI to show cancelled state
        try:
            # Mark current pass as cancelled (red) - find which pass is currently rendering
            current_rendering_pass = None
            for pass_name, state in self._pass_states.items():
                if state == "rendering":
                    current_rendering_pass = pass_name
                    break

            if current_rendering_pass:
                self._update_pass_state(current_rendering_pass, "cancelled")
            elif self.pass_name:
                self._update_pass_state(self.pass_name, "cancelled")

            # Update all frames that are currently rendering to show "Terminated" status
            for frame_str, row_idx in self._frame_rows.items():
                status_item = self.frames_table.item(row_idx, 2)  # Status column
                if status_item:
                    current_status = status_item.text()
                    # Only update if frame is still rendering (not already Done)
                    if current_status == "Rendering" or current_status == "":
                        status_item.setText("Terminated")
                        status_item.setForeground(QColor(widgets3.status3()["failed"]))

            # Update cancel button to show "Terminated" in red
            self.cancel_btn.setEnabled(False)
            self.cancel_btn.setText("Terminated")
            self.cancel_btn.setStyleSheet(_action_btn_qss("danger"))

            # Update current pass indicator to show terminated state
            if current_rendering_pass:
                from html import escape
                self.current_pass_label.setText(
                    "Terminated: <span style='color: %s; font-weight: bold;'>%s</span>"
                    % (widgets3.status3()["failed"], escape(current_rendering_pass)))

            # Log the termination
            self.append_log_line("warn", "Render terminated by user")
        except Exception:
            pass

    def closeEvent(self, event):
        # Closing the job window MUST terminate the job immediately.
        self.stop_render()
        try:
            # Give worker thread a moment to quit without freezing UI
            if self.thread:
                self.thread.quit()
                self.thread.wait(1000)
        except Exception:
            pass
        super().closeEvent(event)

    def clear_table_for_new_pass(self, pass_name: str):
        """Clear the frames table and all frame data when starting a new pass."""
        try:
            # Clear the table
            self.frames_table.setRowCount(0)

            # Clear all frame-related dictionaries
            self._frame_rows.clear()
            self._frame_bars.clear()
            self._frame_times.clear()
            self._frame_logs.clear()
            self._frame_ram_peak.clear()
            self._current_active_frame = None

            # Update current rendering pass
            self._current_rendering_pass = pass_name

            # Update the current pass indicator with HTML for colored text
            from html import escape
            # ORANGE means live on this palette, which is exactly what
            # "currently rendering" is. The label around it stays quiet so the
            # pass name is the only thing that moves.
            self.current_pass_label.setText(
                "Currently Rendering: <span style='color: %s; font-weight: bold;'>%s</span>"
                % (widgets3.status3()["running"], escape(pass_name)))
            self.current_pass_label.setStyleSheet(
                "background: transparent; color: %s; font-size: 13px;"
                " padding: 4px 0px; font-weight: 500;"
                % theme3.TOKENS["text_dim"])

        except Exception as e:
            print(f"Error clearing table: {e}")

    def _update_pass_state(self, pass_name: str, state: str):
        """Update the state and color of a pass label.
        States: 'queued' (gray), 'rendering' (orange), 'done' (green), 'cancelled' (red)
        """
        if pass_name not in self._pass_labels:
            return

        self._pass_states[pass_name] = state
        label = self._pass_labels[pass_name]

        # FOUR BRANCHES BECAME ONE LOOKUP. The 2.0 version spelled the same
        # four colours here and again in three other places; _pass_label_qss is
        # now the single definition and takes the state.
        label.setStyleSheet(_pass_label_qss(state))

    def on_render_finished(self):
        """Called when render completes successfully - update UI to show Done state."""
        try:
            # Don't mark as done if render was cancelled
            if self._is_stopping:
                # Render was cancelled, state already set to cancelled in stop_render()
                return

            # Mark current pass as done (green) only if not cancelled
            if self.pass_name and self._pass_states.get(self.pass_name) != "cancelled":
                self._update_pass_state(self.pass_name, "done")

            # Check if ALL passes are done or cancelled
            all_finished = True
            has_cancelled = False
            for pass_name, state in self._pass_states.items():
                if state not in ("done", "cancelled"):
                    all_finished = False
                    break
                if state == "cancelled":
                    has_cancelled = True

            # Only update button when ALL passes are finished
            # If any pass was cancelled, show "Terminated" in red, otherwise "Done" in green
            if all_finished:
                self.cancel_btn.setEnabled(False)
                if has_cancelled:
                    self.cancel_btn.setText("Terminated")
                    self.cancel_btn.setStyleSheet(_action_btn_qss("danger"))
                else:
                    self.cancel_btn.setText("Done")
                    self.cancel_btn.setStyleSheet(_action_btn_qss("done"))
        except Exception:
            pass

    def handle_worker_message(self, text: str):
        """Parse RenderWorker messages and update this window UI."""
        if text is None:
            return
        msg = str(text).strip("\n")
        if not msg:
            return

        level = "info"
        body = msg
        if msg.startswith("[") and "]" in msg[:16]:
            try:
                tag_end = msg.index("]")
                level = msg[1:tag_end].lower()
                body = msg[tag_end + 1:].lstrip()
            except Exception:
                level, body = "info", msg

        if level == "frame_header":
            # body: "<pass>|<frame>"
            parts = body.split("|")
            if len(parts) == 2:
                frame_num = parts[1].strip()
                # CRITICAL: When a new frame starts, ensure any previous frame's progress bar is at 100%
                # This handles cases where we move to next frame before receiving final 100% update
                for frame_str, bar in self._frame_bars.items():
                    if frame_str != frame_num and bar.value() < 100:
                        # Previous frame that wasn't finalized - set to 100%
                        bar.setValue(100)
                        # Also update Status and Time columns for previous frame
                        if frame_str in self._frame_rows:
                            prev_row = self._frame_rows[frame_str]
                            status_item = self.frames_table.item(prev_row, 2)
                            if status_item:
                                status_item.setText("Done")
                                status_item.setForeground(QColor(widgets3.status3()["done"]))
                            if frame_str in self._frame_times:
                                start_time, _ = self._frame_times[frame_str]
                                self._frame_times[frame_str] = (start_time, time.time())
                                duration = time.time() - start_time
                                # Format as H:M:S (always show hours, even if 0)
                                hours = int(duration // 3600)
                                minutes = int((duration % 3600) // 60)
                                seconds = int(duration % 60)
                                time_str = f"{hours}:{minutes:02d}:{seconds:02d}"  # Always H:M:S format
                                time_item = self.frames_table.item(prev_row, 4)
                                if time_item:
                                    time_item.setText(time_str)
                self._ensure_frame_row(frame_num)
                # Track current active frame for log storage
                self._current_active_frame = frame_num
                # Update frame range if not set
                if not self._frame_range:
                    # Will be updated when we know the full range
                    pass
                self.insert_frame_header(frame_num)
            return

        if level == "frame_sep":
            # CRITICAL: When frame separator is emitted, ensure the current frame's progress bar is at 100%
            # This handles cases where the progress bar might not have been updated to 100% before separator
            # Find the most recent frame that was being rendered and ensure it's at 100%
            if self._frame_bars:
                # Get the last frame that was updated (most recent in the table)
                # We'll update all frames that are not at 100% to ensure they show completion
                for frame_str, bar in self._frame_bars.items():
                    if bar.value() < 100:
                        # If a frame is less than 100% when separator comes, set it to 100%
                        # This ensures frames that finished but didn't get the final 100% update are shown correctly
                        bar.setValue(100)
            self.insert_frame_separator()
            return

        if level == "prog":
            # body: "<pass>|<frame>|<pct>|<metrics>"
            parts = body.split("|")
            if len(parts) >= 3:
                frame_str = parts[1].strip()
                pct_str = parts[2].strip()
                metrics_str = parts[3].strip() if len(parts) > 3 else ""
                try:
                    pct_val = int(float(pct_str))
                except Exception:
                    pct_val = 0
                self.update_frame_progress(frame_str, pct_val, metrics_str)
            return

        # Filter out unwanted log messages
        if self._should_filter_log(body):
            return

        # Store log for current frame (if we know which frame is active)
        # We'll track logs based on the most recent frame header
        if hasattr(self, '_current_active_frame') and self._current_active_frame:
            frame_key = str(self._current_active_frame)
            if frame_key not in self._frame_logs:
                self._frame_logs[frame_key] = []
            # Store timestamped log line
            ts = datetime.now().strftime("%H:%M:%S")
            self._frame_logs[frame_key].append(f"[{ts}] [{level.upper()}] {body}")

        # Store log (for frame-specific log dialogs)
        self.append_log_line(level, body)

    def append_log_html(self, html: str):
        # Log console removed - logs are now stored per-frame
        pass

    def append_log_line(self, level: str, body: str):
        # Filter out unwanted log messages
        if self._should_filter_log(body):
            return

        # Store log for current frame (if we know which frame is active)
        if hasattr(self, '_current_active_frame') and self._current_active_frame:
            frame_key = str(self._current_active_frame)
            if frame_key not in self._frame_logs:
                self._frame_logs[frame_key] = []
            # Store timestamped log line
            ts = datetime.now().strftime("%H:%M:%S")
            self._frame_logs[frame_key].append(f"[{ts}] [{level.upper()}] {body}")

    def _ensure_frame_row(self, frame_str: str) -> int:
        frame_str = str(frame_str)
        if frame_str in self._frame_rows:
            return self._frame_rows[frame_str]
        row = self.frames_table.rowCount()
        self.frames_table.insertRow(row)

        # Column 0: Frame number
        self.frames_table.setItem(row, 0, QTableWidgetItem(frame_str))

        # Column 1: Progress Bar
        bar = QProgressBar()
        bar.setRange(0, 100)
        bar.setValue(0)
        bar.setTextVisible(True)
        bar.setFormat("%p%")
        bar.setStyleSheet(_frame_bar_qss())
        self.frames_table.setCellWidget(row, 1, bar)

        # Column 2: Status (will show "Rendering" or "Done")
        status_item = QTableWidgetItem("")
        status_item.setTextAlignment(Qt.AlignCenter)
        self.frames_table.setItem(row, 2, status_item)

        # Column 3: RAM (will show RAM consumption)
        ram_item = QTableWidgetItem("")
        ram_item.setTextAlignment(Qt.AlignCenter)
        self.frames_table.setItem(row, 3, ram_item)

        # Column 4: Time (will show render duration in H:M:S format)
        time_item = QTableWidgetItem("")
        time_item.setTextAlignment(Qt.AlignCenter)
        self.frames_table.setItem(row, 4, time_item)

        # Column 5: Logs button (opens frame-specific log dialog) - centered
        log_btn = QPushButton("Logs")
        log_btn.setStyleSheet(
            _row_btn_qss()
            + "QPushButton { min-width: 56px; max-width: 80px; }")
        log_btn.clicked.connect(lambda checked, f=frame_str: self.open_frame_logs(f))
        # Create a container widget with centered layout for the button
        log_widget = QWidget()
        log_layout = QHBoxLayout(log_widget)
        log_layout.setContentsMargins(0, 0, 0, 0)
        log_layout.addStretch()
        log_layout.addWidget(log_btn)
        log_layout.addStretch()
        self.frames_table.setCellWidget(row, 5, log_widget)

        self._frame_rows[frame_str] = row
        self._frame_bars[frame_str] = bar

        # Track start time for this frame
        self._frame_times[frame_str] = (time.time(), None)

        # Initialize frame logs storage
        self._frame_logs[frame_str] = []
        self._frame_ram_peak[frame_str] = 0.0

        return row

    def update_frame_progress(self, frame_str: str, pct: int, metrics: str = ""):
        pct = max(0, min(100, int(pct)))
        row_idx = self._ensure_frame_row(frame_str)
        bar = self._frame_bars.get(str(frame_str))
        if bar:
            bar.setValue(pct)

        # Update Status column (Column 2)
        status_item = self.frames_table.item(row_idx, 2)
        if status_item:
            if pct == 100:
                status_item.setText("Done")
                status_item.setForeground(QColor(widgets3.status3()["done"]))
                # Record end time
                if frame_str in self._frame_times:
                    start_time, _ = self._frame_times[frame_str]
                    self._frame_times[frame_str] = (start_time, time.time())
                    # Update Time column (Column 4) in H:M:S format (always show hours, even if 0)
                    duration = time.time() - start_time
                    hours = int(duration // 3600)
                    minutes = int((duration % 3600) // 60)
                    seconds = int(duration % 60)
                    time_str = f"{hours}:{minutes:02d}:{seconds:02d}"  # Always H:M:S format
                    time_item = self.frames_table.item(row_idx, 4)
                    if time_item:
                        time_item.setText(time_str)
            elif pct > 0:
                status_item.setText("Rendering")
                # ORANGE, not blue: on this palette orange means LIVE and
                # blue means LABEL. A blue "Rendering" would read as a
                # column heading that had wandered into the data.
                status_item.setForeground(QColor(widgets3.status3()["running"]))
            else:
                status_item.setText("")

        # Update RAM column (Column 3) from metrics string
        # Format: "RAM: X.XX GB (peak Y.YY) | CPU: Z.Z%"
        ram_item = self.frames_table.item(row_idx, 3)
        if ram_item and metrics:
            # Extract current RAM and peak RAM from metrics string
            ram_match = re.search(r'RAM:\s*([\d.]+)\s*GB\s*\(peak\s*([\d.]+)\)', metrics)
            if ram_match:
                ram_current = float(ram_match.group(1))
                ram_peak = float(ram_match.group(2))
                # Track peak RAM for this frame
                if frame_str in self._frame_ram_peak:
                    self._frame_ram_peak[frame_str] = max(self._frame_ram_peak[frame_str], ram_peak)
                else:
                    self._frame_ram_peak[frame_str] = ram_peak
                # Display: "X.XX GB (peak Y.YY GB)"
                ram_item.setText(f"{ram_current:.2f} GB (peak {ram_peak:.2f} GB)")
            else:
                # Fallback: try to extract just current RAM
                ram_match = re.search(r'RAM:\s*([\d.]+)\s*GB', metrics)
                if ram_match:
                    ram_current = float(ram_match.group(1))
                    peak = self._frame_ram_peak.get(frame_str, ram_current)
                    ram_item.setText(f"{ram_current:.2f} GB (peak {peak:.2f} GB)")
                else:
                    ram_item.setText("")
        elif ram_item:
            ram_item.setText("")

    def insert_frame_header(self, frame_str: str):
        # Store frame header in frame logs
        frame_key = str(frame_str)
        if frame_key not in self._frame_logs:
            self._frame_logs[frame_key] = []
        ts = datetime.now().strftime("%H:%M:%S")
        self._frame_logs[frame_key].append(f"[{ts}] [HEADER] ===== Pass: {self.pass_name} | Frame: {frame_str} =====")

    def insert_frame_separator(self):
        # Store frame separator in current frame logs
        if hasattr(self, '_current_active_frame') and self._current_active_frame:
            frame_key = str(self._current_active_frame)
            if frame_key in self._frame_logs:
                ts = datetime.now().strftime("%H:%M:%S")
                self._frame_logs[frame_key].append(f"[{ts}] [SEPARATOR] " + "="*50)
