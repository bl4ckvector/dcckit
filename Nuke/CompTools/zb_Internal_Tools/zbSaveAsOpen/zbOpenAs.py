#!/usr/bin/env python
# -*- coding: utf-8 -*-
# vibecoded by Prasannakumar T Bhat, for zebuFX
import os
import re
import getpass
import shutil
import nuke
import sys
import subprocess
import traceback

from zshotContextUI import ZShotContextWidget
from zbSaveAsOpen_helper import (
    QtWidgets, QtCore, QtGui, QAction, PYSIDE_AVAILABLE,
    get_file_owner, format_filesize, get_script_comment,
    parse_script_name, format_mod_time, get_sanitized_username,
    get_user_script_dir
)

class ScriptTreeWidgetItem(QtWidgets.QTreeWidgetItem):
    """Custom QTreeWidgetItem that supports multi-level numeric, version-aware, and tie-breaking sorting across groups, subgroups, and files."""
    def __lt__(self, other):
        col = self.treeWidget().sortColumn()
        
        # 1. Primary Sort by current Column
        if col in (1, 3):  # Date/Time (1) or Filesize (3): numeric comparison
            val_self = self.data(col, QtCore.Qt.UserRole)
            val_other = other.data(col, QtCore.Qt.UserRole)
            if val_self is not None and val_other is not None and val_self != val_other:
                return float(val_self) < float(val_other)
        elif col == 0:  # File Name: smart version comparison inside identical base groups
            base_self = self.data(0, QtCore.Qt.UserRole + 2)
            base_other = other.data(0, QtCore.Qt.UserRole + 2)
            if base_self is not None and base_other is not None and base_self == base_other:
                ver_self = self.data(0, QtCore.Qt.UserRole + 1)
                ver_other = other.data(0, QtCore.Qt.UserRole + 1)
                if ver_self is not None and ver_other is not None and ver_self != ver_other:
                    return ver_self < ver_other
            text_self = self.text(col).lower()
            text_other = other.text(col).lower()
            if text_self != text_other:
                return text_self < text_other
        else:  # Owner, Folder, Comment: string comparison
            text_self = self.text(col).lower()
            text_other = other.text(col).lower()
            if text_self != text_other:
                return text_self < text_other

        # 2. Level-by-level Tie-breaker 1: Check Date/Time timestamp (mtime stored in col 1)
        mtime_self = self.data(1, QtCore.Qt.UserRole)
        mtime_other = other.data(1, QtCore.Qt.UserRole)
        if mtime_self is not None and mtime_other is not None and mtime_self != mtime_other:
            return float(mtime_self) < float(mtime_other)
            
        # 3. Level-by-level Tie-breaker 2: Check Version tuple
        ver_self = self.data(0, QtCore.Qt.UserRole + 1)
        ver_other = other.data(0, QtCore.Qt.UserRole + 1)
        if ver_self is not None and ver_other is not None and ver_self != ver_other:
            return ver_self < ver_other
            
        # 4. Final fallback to raw filename string comparison
        return self.text(0).lower() < other.text(0).lower()


class ScriptScannerThread(QtCore.QThread):
    progressSignal = QtCore.Signal(int, int)  # current, total
    scanComplete = QtCore.Signal(list)
    
    def __init__(self, base_path="", is_autosave_mode=False, is_recents_mode=False, recent_files=None, parent=None):
        super(ScriptScannerThread, self).__init__(parent)
        self.base_path = base_path
        self.is_autosave_mode = is_autosave_mode
        self.is_recents_mode = is_recents_mode
        self.recent_files = recent_files or []
        self.is_cancelled = False
        
    def cancel(self):
        self.is_cancelled = True
        
    def run(self):
        found_files = []
        if self.is_cancelled:
            self.scanComplete.emit([])
            return
            
        file_list = []
        if self.is_recents_mode:
            for full_path in self.recent_files:
                if self.is_cancelled:
                    return
                full_path = full_path.replace("\\", "/").strip()
                if not full_path:
                    continue
                is_autosave = bool(re.search(r'\.autosave\d*$', full_path.lower()))
                if full_path.lower().endswith(".nk") or is_autosave:
                    if os.path.exists(full_path):
                        root_dir = os.path.dirname(full_path)
                        file = os.path.basename(full_path)
                        file_list.append((root_dir, file))
        elif self.is_autosave_mode:
            if not self.base_path or not os.path.exists(self.base_path):
                self.scanComplete.emit([])
                return
            for root_dir, dirs, files in os.walk(self.base_path):
                if self.is_cancelled:
                    return
                for file in files:
                    if file.lower() == "thumbs.db":
                        continue
                    if file.startswith(".autosave") or bool(re.search(r'\.autosave\d*$', file.lower())):
                        file_list.append((root_dir, file))
        else:
            if not self.base_path or not os.path.exists(self.base_path):
                self.scanComplete.emit([])
                return
            for root_dir, dirs, files in os.walk(self.base_path):
                if self.is_cancelled:
                    return
                for file in files:
                    if file.startswith(".") or file.lower() == "thumbs.db":
                        continue
                    is_autosave = bool(re.search(r'\.autosave\d*$', file.lower()))
                    if file.lower().endswith(".nk") and not is_autosave:
                        file_list.append((root_dir, file))
                    
        total_files = len(file_list)
        self.progressSignal.emit(0, total_files)
        
        for i, (root_dir, file) in enumerate(file_list):
            if self.is_cancelled:
                return
            full_path = os.path.join(root_dir, file).replace("\\", "/")
            
            try:
                st = os.stat(full_path)
                size_bytes = st.st_size
                mtime = st.st_mtime  # Explicitly last modification time
            except Exception:
                st = None
                size_bytes = 0
                mtime = 0
                
            if self.is_recents_mode:
                parts = root_dir.replace("\\", "/").split("/")
                parts_lower = [p.lower() for p in parts]
                if "shots" in parts_lower:
                    s_idx = parts_lower.index("shots")
                    show = parts[s_idx - 2] if s_idx >= 2 else ""
                    rel = "/".join(parts[s_idx + 1:])
                    parent_folder = f"{show}/{rel}" if show else rel
                elif "projects" in parts_lower:
                    pr_idx = parts_lower.index("projects")
                    parent_folder = "/".join(parts[pr_idx + 1:])
                else:
                    parent_folder = root_dir
            else:
                rel_dir = os.path.relpath(root_dir, self.base_path).replace("\\", "/")
                parent_folder = "scripts root" if rel_dir == "." else rel_dir
                
            owner = get_file_owner(full_path, st)
            filesize_str = format_filesize(size_bytes)
            mod_time_str = format_mod_time(mtime)
            base_name, ver_str, ver_tuple, major_int = parse_script_name(file)
            
            found_files.append({
                "filename": file,
                "filepath": full_path,
                "parent_folder": parent_folder,
                "owner": owner,
                "filesize_bytes": size_bytes,
                "filesize_str": filesize_str,
                "mod_time_str": mod_time_str,
                "mtime": mtime,
                "base_name": base_name,
                "ver_tuple": ver_tuple,
                "major_int": major_int
            })
            self.progressSignal.emit(i + 1, total_files)
            
        self.scanComplete.emit(found_files)


class OpenAsDialog(QtWidgets.QDialog):
    """Custom Open As dialog with context browser, autosave/owner filters, progress bar, treeview, and action buttons."""
    
    def __init__(self, parent=None):
        super(OpenAsDialog, self).__init__(parent)
        self.setWindowTitle("Open Nuke Script")
        self.resize(1150, 650)
        self.setModal(True)
        self.scanner_thread = None
        self.all_found_files = []
        config_path = os.path.join(os.path.expanduser("~/.nuke"), "zfx_config.ini").replace("\\", "/")
        self.settings = QtCore.QSettings(config_path, QtCore.QSettings.IniFormat)
        
        self.init_ui()
        self.restore_saved_settings()
        # Launch window immediately and start background load
        QtCore.QTimer.singleShot(50, self.start_scanning)

    def init_ui(self):
        layout = QtWidgets.QVBoxLayout(self)
        layout.setSpacing(10)
        
        # 1. Top row: Shot Context Widget and filter checkboxes on the exact same row
        top_row = QtWidgets.QHBoxLayout()
        self.shot_context = ZShotContextWidget()
        self.shot_context.contextChanged.connect(self.on_context_changed)
        top_row.addWidget(self.shot_context)
        
        top_row.addSpacing(15)
        
        # Source mode radio buttons: Shot (1st item), Mine (2nd item), From Path, Recents, Autosave
        self.source_btn_group = QtWidgets.QButtonGroup(self)
        
        self.shot_rb = QtWidgets.QRadioButton("Shot")
        self.shot_rb.setToolTip("Browse all Nuke scripts from the selected shot context")
        self.shot_rb.setChecked(True)
        self.shot_rb.toggled.connect(self.on_source_mode_changed)
        self.source_btn_group.addButton(self.shot_rb)
        top_row.addWidget(self.shot_rb)
        
        self.mine_rb = QtWidgets.QRadioButton("Mine")
        self.mine_rb.setToolTip("Browse only your Nuke scripts from the selected shot context")
        self.mine_rb.toggled.connect(self.on_source_mode_changed)
        self.source_btn_group.addButton(self.mine_rb)
        top_row.addWidget(self.mine_rb)

        self.from_path_rb = QtWidgets.QRadioButton("From Path")
        self.from_path_rb.setToolTip("Browse Nuke scripts from a custom folder path")
        self.from_path_rb.toggled.connect(self.on_source_mode_changed)
        self.source_btn_group.addButton(self.from_path_rb)
        top_row.addWidget(self.from_path_rb)
        
        self.recents_rb = QtWidgets.QRadioButton("Recents")
        self.recents_rb.setToolTip("Browse recently opened Nuke scripts")
        self.recents_rb.toggled.connect(self.on_source_mode_changed)
        self.source_btn_group.addButton(self.recents_rb)
        top_row.addWidget(self.recents_rb)
        
        self.autosave_rb = QtWidgets.QRadioButton("Autosave")
        self.autosave_rb.setToolTip("Browse files from your Nuke autosave folder")
        self.autosave_rb.toggled.connect(self.on_source_mode_changed)
        self.source_btn_group.addButton(self.autosave_rb)
        top_row.addWidget(self.autosave_rb)
        
        top_row.addSpacing(15)
        search_label = QtWidgets.QLabel("Search:")
        self.search_input = QtWidgets.QLineEdit()
        self.search_input.setPlaceholderText("Filter across all columns...")
        try:
            self.search_input.setClearButtonEnabled(True)
        except AttributeError:
            pass
        self.search_input.textChanged.connect(self.on_search_changed)
        top_row.addWidget(search_label)
        top_row.addWidget(self.search_input, 1)
        
        layout.addLayout(top_row)

        # Folder Path paste widget (shown in 'From Path' mode, placed just below context widget)
        self.folder_path_container = QtWidgets.QWidget()
        folder_layout = QtWidgets.QHBoxLayout(self.folder_path_container)
        folder_layout.setContentsMargins(0, 0, 0, 0)
        folder_layout.setSpacing(6)
        
        folder_label = QtWidgets.QLabel("Folder Path:")
        self.folder_path_input = QtWidgets.QLineEdit()
        self.folder_path_input.setPlaceholderText("Paste folder path here (if file path is pasted, its parent folder will be used)...")
        try:
            self.folder_path_input.setClearButtonEnabled(True)
        except AttributeError:
            pass
        self.folder_path_input.textChanged.connect(self.on_folder_path_changed)
        
        self.browse_folder_btn = QtWidgets.QPushButton("Browse...")
        self.browse_folder_btn.setToolTip("Browse for folder")
        self.browse_folder_btn.setAutoDefault(False)
        self.browse_folder_btn.clicked.connect(self.on_browse_folder_clicked)
        
        folder_layout.addWidget(folder_label)
        folder_layout.addWidget(self.folder_path_input, 1)
        folder_layout.addWidget(self.browse_folder_btn)
        
        self.folder_path_container.setVisible(False)
        layout.addWidget(self.folder_path_container)
        
        # Progress Bar for background file loading
        self.progress_bar = QtWidgets.QProgressBar()
        self.progress_bar.setTextVisible(True)
        self.progress_bar.setFormat("Scanning scripts... %v/%m")
        self.progress_bar.setVisible(False)
        self.progress_bar.setFixedHeight(16)
        layout.addWidget(self.progress_bar)
        
        # 2. Middle section: TreeView widget listing all files
        self.tree = QtWidgets.QTreeWidget()
        self.tree.setHeaderLabels(["File Name", "Date/Time", "Owner", "Filesize", "Folder"])
        self.tree.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
        self.tree.setAlternatingRowColors(True)
        self.tree.setSortingEnabled(True)
        total_w = 1150
        self.tree.setColumnWidth(0, int(total_w * 0.40))  # File Name (40%)
        self.tree.setColumnWidth(1, int(total_w * 0.15))  # Date/Time (15%)
        self.tree.setColumnWidth(2, int(total_w * 0.15))  # Owner (15%)
        self.tree.setColumnWidth(3, int(total_w * 0.15))  # Filesize (15%)
        self.tree.setColumnWidth(4, int(total_w * 0.15))  # Folder (15%)
        self.tree.itemSelectionChanged.connect(self.on_tree_selection_changed)
        self.tree.itemDoubleClicked.connect(self.on_tree_double_clicked)
        
        # Setup context menu for right-click actions on tree items
        self.tree.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.on_tree_context_menu)
        layout.addWidget(self.tree)
        
        # 3. Below treeview: Text input box exclusively for pasting nuke file path
        path_layout = QtWidgets.QHBoxLayout()
        path_label = QtWidgets.QLabel("Paste Path:")
        self.path_input = QtWidgets.QLineEdit()
        self.path_input.setPlaceholderText("Paste exact .nk script path here (overrides tree selection)...")
        self.path_input.textChanged.connect(self.on_path_input_changed)
        path_layout.addWidget(path_label)
        path_layout.addWidget(self.path_input)
        layout.addLayout(path_layout)
        
        # Info label below path text input showing selected or pasted path status
        self.info_label = QtWidgets.QLabel("Select a script from the tree or paste a valid path above.")
        self.info_label.setWordWrap(True)
        layout.addWidget(self.info_label)
        
        # 4. Below text box & info label: Buttons layout
        button_layout = QtWidgets.QHBoxLayout()
        
        self.nuke_open_btn = QtWidgets.QPushButton("Nuke Open")
        self.nuke_open_btn.setToolTip("Open Nuke's native file browser")
        self.nuke_open_btn.setAutoDefault(False)
        self.nuke_open_btn.clicked.connect(self.on_nuke_open_clicked)
        
        self.import_btn = QtWidgets.QPushButton("Import Script")
        self.import_btn.setToolTip("Import script nodes directly into the active Nuke composition canvas")
        self.import_btn.setAutoDefault(False)
        self.import_btn.clicked.connect(self.on_import_clicked)

        self.import_as_group_btn = QtWidgets.QPushButton("Import as Group")
        self.import_as_group_btn.setToolTip("Import script nodes into a new Group node")
        self.import_as_group_btn.setAutoDefault(False)
        self.import_as_group_btn.clicked.connect(self.on_import_as_group_clicked)
        
        self.open_new_btn = QtWidgets.QPushButton("Open in New")
        self.open_new_btn.setToolTip("Launch a new Nuke instance with the selected script")
        self.open_new_btn.setAutoDefault(False)
        self.open_new_btn.clicked.connect(self.on_open_new_clicked)
        
        self.clear_open_btn = QtWidgets.QPushButton("Clear and Open")
        self.clear_open_btn.setToolTip("Clear the current Nuke script canvas and open the selected script")
        self.clear_open_btn.setDefault(True)
        self.clear_open_btn.setAutoDefault(True)
        self.clear_open_btn.clicked.connect(self.on_clear_and_open_clicked)
        
        # Order: Nuke Open left-aligned, stretch, Import Script, Import as Group, Open in New, Clear and Open
        button_layout.addWidget(self.nuke_open_btn)
        button_layout.addStretch()
        button_layout.addWidget(self.import_btn)
        button_layout.addWidget(self.import_as_group_btn)
        button_layout.addWidget(self.open_new_btn)
        button_layout.addWidget(self.clear_open_btn)
        layout.addLayout(button_layout)
        
        # Set focus to Clear and Open button by default
        self.clear_open_btn.setFocus()
        
        # Make all text labels on the panel selectable and copyable by mouse and right-click menu (especially info text)
        for label in self.findChildren(QtWidgets.QLabel):
            label.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse | QtCore.Qt.TextSelectableByKeyboard)
            label.setCursor(QtCore.Qt.IBeamCursor)
            label.setContextMenuPolicy(QtCore.Qt.ActionsContextMenu)
            if QAction:
                copy_act = QAction("Copy Text", label)
                copy_act.triggered.connect(lambda checked=False, l=label: QtWidgets.QApplication.clipboard().setText(l.selectedText() or l.text()))
                label.addAction(copy_act)

        self.update_action_buttons_state()

    def update_action_buttons_state(self):
        """Enable/disable action buttons according to the current mode (e.g. autosave mode)."""
        is_autosave = self.autosave_rb.isChecked()
        self.open_new_btn.setEnabled(not is_autosave)
        self.clear_open_btn.setEnabled(not is_autosave)
        if is_autosave:
            self.clear_open_btn.setDefault(False)
        else:
            self.clear_open_btn.setDefault(True)

    def keyPressEvent(self, event):
        """Route Enter key to trigger Clear and Open button, and Esc key to close panel."""
        if event.key() in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter):
            if self.clear_open_btn.isEnabled():
                self.on_clear_and_open_clicked()
            return
        elif event.key() == QtCore.Qt.Key_Escape:
            self.reject()
            return
        super(OpenAsDialog, self).keyPressEvent(event)

    def restore_saved_settings(self):
        """Restore previous session's column widths, sort order, and checkboxes."""
        geom = self.settings.value("window_geometry")
        if geom is not None:
            self.restoreGeometry(geom)
            
        header_state = self.settings.value("tree_header_state")
        if header_state is not None:
            self.tree.header().restoreState(header_state)
        else:
            self.tree.sortByColumn(0, QtCore.Qt.AscendingOrder)
            
        # Fix horizontal scrollbar issue by stretching the first column instead of the last
        self.tree.header().setStretchLastSection(False)
        try:
            self.tree.header().setSectionResizeMode(0, QtWidgets.QHeaderView.Stretch)
        except AttributeError:
            try:
                self.tree.header().setResizeMode(0, QtWidgets.QHeaderView.Stretch)
            except Exception:
                pass
                
        # Restore last used custom folder path if any
        last_folder = self.settings.value("last_from_path", "")
        if last_folder and hasattr(self, 'folder_path_input'):
            self.folder_path_input.setText(str(last_folder))

        # Always launch on Shot mode
        self.shot_rb.setChecked(True)
        self.shot_context.setEnabled(True)
        if hasattr(self, 'folder_path_container'):
            self.folder_path_container.setVisible(False)
        self.update_action_buttons_state()
        self.setWindowTitle("Open Nuke Script")

    def save_current_settings(self):
        """Save column widths and sort order."""
        try:
            self.settings.setValue("window_geometry", self.saveGeometry())
            self.settings.setValue("tree_header_state", self.tree.header().saveState())
            if hasattr(self, 'folder_path_input') and self.folder_path_input.text().strip():
                self.settings.setValue("last_from_path", self.folder_path_input.text().strip())
            # Clean up old saved modes so dialog always launches on Shot mode
            self.settings.remove("source_mode")
            self.settings.remove("my_files_only")
        except Exception as e:
            print(f"Failed to save settings: {e}")

    def closeEvent(self, event):
        self.save_current_settings()
        if self.scanner_thread and self.scanner_thread.isRunning():
            self.scanner_thread.cancel()
        super(OpenAsDialog, self).closeEvent(event)

    def reject(self):
        self.save_current_settings()
        if self.scanner_thread and self.scanner_thread.isRunning():
            self.scanner_thread.cancel()
        super(OpenAsDialog, self).reject()

    def accept(self):
        self.save_current_settings()
        if self.scanner_thread and self.scanner_thread.isRunning():
            self.scanner_thread.cancel()
        super(OpenAsDialog, self).accept()

    def on_context_changed(self, show, seq, shot, dept):
        if self.shot_rb.isChecked() or self.mine_rb.isChecked():
            self.start_scanning()

    def on_source_mode_changed(self, checked):
        if not checked:
            return
            
        self.update_action_buttons_state()
            
        if self.shot_rb.isChecked() or self.mine_rb.isChecked():
            self.folder_path_container.setVisible(False)
            if not self.path_input.text().strip():
                self.shot_context.setEnabled(True)
            self.setWindowTitle("Open Nuke Script")
        elif self.from_path_rb.isChecked():
            self.folder_path_container.setVisible(True)
            self.shot_context.setEnabled(False)
            self.setWindowTitle("Open Nuke Script - FROM PATH MODE")
            self.folder_path_input.setFocus()
            self.folder_path_input.selectAll()
        elif self.recents_rb.isChecked():
            self.folder_path_container.setVisible(False)
            self.shot_context.setEnabled(False)
            self.setWindowTitle("Open Nuke Script - RECENTS MODE")
        elif self.autosave_rb.isChecked():
            self.folder_path_container.setVisible(False)
            self.shot_context.setEnabled(False)
            self.setWindowTitle("Open Nuke Script - AUTOSAVE MODE")
            
        # Fast path: switching between Shot and Mine re-filters from cache without re-scanning
        if (self.shot_rb.isChecked() or self.mine_rb.isChecked()) and getattr(self, 'current_mode_type', None) == "shot":
            self.populate_from_cache()
            return
            
        self.start_scanning()

    def sanitize_folder_path(self, raw_path):
        """Extract valid directory from pasted string, ignoring filename if a file path is provided."""
        if not raw_path:
            return ""
        p = raw_path.strip().strip('"').strip("'").strip().replace("\\", "/")
        if not p:
            return ""
        # Remove trailing slash unless it's a drive root like 'C:/'
        if len(p) > 3 and p.endswith("/"):
            p = p.rstrip("/")
        # If it's already an existing directory
        if os.path.isdir(p):
            return p
        # If it's an existing file, use its parent folder
        if os.path.isfile(p):
            return os.path.dirname(p).replace("\\", "/")
        # If parent directory exists or path has a file extension, resolve to parent folder
        parent = os.path.dirname(p).replace("\\", "/")
        if os.path.isdir(parent):
            return parent
        if "." in os.path.basename(p):
            return parent
        return p

    def on_folder_path_changed(self, text):
        if not self.from_path_rb.isChecked():
            return
        clean_text = text.strip().strip('"').strip("'").strip().replace("\\", "/")
        if not clean_text:
            self.tree.clear()
            empty_item = QtWidgets.QTreeWidgetItem(self.tree)
            empty_item.setText(0, "Please paste or browse a folder path above...")
            empty_item.setFlags(QtCore.Qt.NoItemFlags)
            self.info_label.setText("Please paste or browse a folder path above.")
            self.info_label.setStyleSheet("")
            return
            
        resolved_folder = self.sanitize_folder_path(clean_text)
        # If a file path was pasted, auto-update the line edit to show the resolved parent folder
        if resolved_folder and resolved_folder != clean_text and (os.path.isfile(clean_text) or "." in os.path.basename(clean_text)):
            self.folder_path_input.blockSignals(True)
            self.folder_path_input.setText(resolved_folder)
            self.folder_path_input.blockSignals(False)
            
        self.start_scanning()

    def on_browse_folder_clicked(self):
        curr_path = self.folder_path_input.text().strip()
        start_dir = curr_path if (curr_path and os.path.isdir(curr_path)) else ""
        chosen_dir = QtWidgets.QFileDialog.getExistingDirectory(self, "Select Folder to Scan", start_dir)
        if chosen_dir:
            chosen_dir = chosen_dir.replace("\\", "/")
            self.folder_path_input.setText(chosen_dir)

    def get_recent_files_list(self):
        """Retrieve unique recent file paths from Nuke API and ~/.nuke/recent_files."""
        recent_paths = []
        
        # 1. Check nuke.recentFile API (most up-to-date in session)
        if hasattr(nuke, "recentFile"):
            try:
                for i in range(0, 100):
                    try:
                        rf = nuke.recentFile(i)
                        if not rf:
                            continue
                        rf = str(rf).replace("\\", "/").strip()
                        if rf and rf not in recent_paths:
                            recent_paths.append(rf)
                    except Exception:
                        continue
            except Exception:
                pass

        # 2. Check ~/.nuke/recent_files file
        candidates = [
            os.path.expanduser("~/.nuke/recent_files"),
            os.path.join(os.environ.get("USERPROFILE", ""), ".nuke", "recent_files")
        ]
        for recent_files_file in candidates:
            recent_files_file = recent_files_file.replace("\\", "/")
            if os.path.exists(recent_files_file):
                try:
                    with open(recent_files_file, "r", encoding="utf-8", errors="ignore") as f:
                        for line in f:
                            p = line.strip().replace("\\", "/")
                            if p and p not in recent_paths:
                                recent_paths.append(p)
                except Exception as e:
                    print(f"Error reading recent_files: {e}")
                break
                
        return recent_paths

    def start_scanning(self):
        if self.scanner_thread and self.scanner_thread.isRunning():
            self.scanner_thread.cancel()
            self.scanner_thread.wait(500)
            
        self.tree.clear()
        self.all_found_files = []
        
        if self.autosave_rb.isChecked():
            self.current_mode_type = "autosave"
            user_profile = os.environ.get("USERPROFILE", os.path.expanduser("~"))
            candidates = [
                os.path.join(user_profile, "Documents", "nukeAutosave"),
                os.path.join(os.path.expanduser("~"), "Documents", "nukeAutosave"),
            ]
            base_path = ""
            for cand in candidates:
                cand = cand.replace("\\", "/")
                if os.path.exists(cand):
                    base_path = cand
                    break
            if not base_path:
                base_path = os.path.join(os.path.expanduser("~"), "Documents", "nukeAutosave").replace("\\", "/")
            is_autosave = True
            is_recents = False
            recent_files = []
            self.progress_bar.setFormat("Scanning Nuke Autosave files... %v/%m")
        elif self.from_path_rb.isChecked():
            self.current_mode_type = "from_path"
            raw_path = self.folder_path_input.text().strip()
            folder_path = self.sanitize_folder_path(raw_path)
            if not folder_path:
                empty_item = QtWidgets.QTreeWidgetItem(self.tree)
                empty_item.setText(0, "Please paste or browse a folder path above...")
                empty_item.setFlags(QtCore.Qt.NoItemFlags)
                self.progress_bar.setVisible(False)
                return
            if not os.path.exists(folder_path):
                empty_item = QtWidgets.QTreeWidgetItem(self.tree)
                empty_item.setText(0, f"Folder not found: {folder_path}")
                empty_item.setFlags(QtCore.Qt.NoItemFlags)
                self.progress_bar.setVisible(False)
                return
            base_path = folder_path
            is_autosave = False
            is_recents = False
            recent_files = []
            folder_display_name = os.path.basename(folder_path.rstrip("/")) or folder_path
            self.progress_bar.setFormat(f"Scanning scripts in {folder_display_name}... %v/%m")
        elif self.recents_rb.isChecked():
            self.current_mode_type = "recents"
            base_path = ""
            is_autosave = False
            is_recents = True
            recent_files = self.get_recent_files_list()
            self.progress_bar.setFormat("Loading Recent scripts... %v/%m")
        else:  # self.shot_rb.isChecked() or self.mine_rb.isChecked()
            self.current_mode_type = "shot"
            show = self.shot_context.get_show()
            seq = self.shot_context.get_seq()
            shot = self.shot_context.get_shot()
            dept = self.shot_context.get_dept()
            
            if not self.shot_context.validate():
                empty_item = QtWidgets.QTreeWidgetItem(self.tree)
                empty_item.setText(0, "Please select show, seq, shot, and department...")
                empty_item.setFlags(QtCore.Qt.NoItemFlags)
                self.progress_bar.setVisible(False)
                return
                
            base_path = f"Q:/METAL/projects/{show}/Production/Shots/{seq}/{shot}/{dept}/nuke/scripts/".replace("\\", "/")
            is_autosave = False
            is_recents = False
            recent_files = []
            self.progress_bar.setFormat(f"Scanning {dept}/nuke/scripts... %v/%m")
                
        if not is_recents:
            if not os.path.exists(base_path):
                empty_item = QtWidgets.QTreeWidgetItem(self.tree)
                empty_item.setText(0, "No script folder found (or directory does not exist)")
                empty_item.setFlags(QtCore.Qt.NoItemFlags)
                self.progress_bar.setVisible(False)
                return
        else:
            if not recent_files:
                empty_item = QtWidgets.QTreeWidgetItem(self.tree)
                empty_item.setText(0, "No recent scripts found...")
                empty_item.setFlags(QtCore.Qt.NoItemFlags)
                self.progress_bar.setVisible(False)
                return
            
        # Start background scan
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        
        self.scanner_thread = ScriptScannerThread(
            base_path=base_path,
            is_autosave_mode=is_autosave,
            is_recents_mode=is_recents,
            recent_files=recent_files,
            parent=self
        )
        self.scanner_thread.progressSignal.connect(self.on_scan_progress)
        self.scanner_thread.scanComplete.connect(self.on_scan_complete)
        self.scanner_thread.start()

    def on_scan_progress(self, current, total):
        self.progress_bar.setMaximum(max(1, total))
        self.progress_bar.setValue(current)

    def on_scan_complete(self, found_files):
        self.progress_bar.setVisible(False)
        self.all_found_files = found_files
        self.populate_from_cache()

    def configure_tree_item_data(self, item, file_dict):
        """Assign all sorting and selection metadata to an item regardless of hierarchy level."""
        item.setData(0, QtCore.Qt.UserRole, file_dict["filepath"])
        item.setData(0, QtCore.Qt.UserRole + 1, file_dict["ver_tuple"])
        item.setData(0, QtCore.Qt.UserRole + 2, file_dict["base_name"])
        item.setData(1, QtCore.Qt.UserRole, file_dict["mtime"])
        item.setData(3, QtCore.Qt.UserRole, file_dict["filesize_bytes"])

    def populate_from_cache(self):
        self.tree.clear()
        
        files_to_show = self.all_found_files
        
        # Only 'Mine' filters to the current user's files (filtered version of Shot mode)
        if self.mine_rb.isChecked():
            curr_user = get_sanitized_username().lower()
            raw_user = os.getenv('USERNAME', '').lower()
            user_variants = {curr_user, raw_user, curr_user.replace(".", "_"), raw_user.replace(".", "_")}
            user_variants.discard("")
            
            def is_user_file(f):
                owner_clean = f["owner"].lower()
                owner_san = owner_clean.replace(".", "_")
                fp_clean = f["filepath"].replace("\\", "/").lower()
                fp_san = fp_clean.replace(".", "_")
                for u in user_variants:
                    if u in owner_clean or u in owner_san:
                        return True
                    if owner_clean in u or owner_san in u:
                        return True
                    if u in fp_clean or u in fp_san:
                        return True
                return False
                
            files_to_show = [f for f in files_to_show if is_user_file(f)]
            
        if not files_to_show:
            empty_item = QtWidgets.QTreeWidgetItem(self.tree)
            empty_item.setText(0, "No matching files found...")
            empty_item.setFlags(QtCore.Qt.NoItemFlags)
            return

        # Recents mode: display directly as flat list without grouping
        if self.recents_rb.isChecked():
            self.tree.setSortingEnabled(False)
            for file_info in files_to_show:
                item = ScriptTreeWidgetItem(self.tree)
                item.setText(0, file_info["filename"])
                item.setText(1, file_info["mod_time_str"])
                item.setText(2, file_info["owner"])
                item.setText(3, file_info["filesize_str"])
                item.setText(4, file_info["parent_folder"])
                self.configure_tree_item_data(item, file_info)
            self.tree.setSortingEnabled(True)
            if hasattr(self, 'search_input') and self.search_input.text():
                self.on_search_changed(self.search_input.text())
            return

        # Group by base script name
        groups = {}
        for item in files_to_show:
            b_name = item["base_name"]
            if b_name not in groups:
                groups[b_name] = []
            groups[b_name].append(item)
            
        self.tree.setSortingEnabled(False)
        
        for base_name in sorted(groups.keys(), key=lambda x: x.lower()):
            group_files = groups[base_name]
            group_files.sort(key=lambda x: (x["ver_tuple"], x["filename"].lower()), reverse=True)
            
            # If there is only 1 file in this entire base group, display it directly as a root item without grouping or subgrouping
            if len(group_files) == 1:
                file_info = group_files[0]
                single_item = ScriptTreeWidgetItem(self.tree)
                single_item.setText(0, file_info["filename"])
                single_item.setText(1, file_info["mod_time_str"])
                single_item.setText(2, file_info["owner"])
                single_item.setText(3, file_info["filesize_str"])
                single_item.setText(4, file_info["parent_folder"])
                self.configure_tree_item_data(single_item, file_info)
                continue

            # Otherwise, create Level 1 base script name group item
            latest = group_files[0]
            parent_item = ScriptTreeWidgetItem(self.tree)
            parent_item.setText(0, latest["filename"])
            parent_item.setText(1, latest["mod_time_str"])
            parent_item.setText(2, latest["owner"])
            parent_item.setText(3, latest["filesize_str"])
            parent_item.setText(4, latest["parent_folder"])
            self.configure_tree_item_data(parent_item, latest)
            
            # Subgroup by major version integer
            major_groups = {}
            for file_info in group_files:
                m_int = file_info["major_int"]
                if m_int not in major_groups:
                    major_groups[m_int] = []
                major_groups[m_int].append(file_info)
                
            for m_int in sorted(major_groups.keys(), reverse=True):
                m_files = major_groups[m_int]
                m_files.sort(key=lambda x: (x["ver_tuple"], x["filename"].lower()), reverse=True)
                
                # If there is only 1 minor version in this major version group, attach directly without creating a redundant subgroup layer
                if len(m_files) == 1:
                    file_info = m_files[0]
                    child_item = ScriptTreeWidgetItem(parent_item)
                    child_item.setText(0, file_info["filename"])
                    child_item.setText(1, file_info["mod_time_str"])
                    child_item.setText(2, file_info["owner"])
                    child_item.setText(3, file_info["filesize_str"])
                    child_item.setText(4, file_info["parent_folder"])
                    self.configure_tree_item_data(child_item, file_info)
                else:
                    latest_major = m_files[0]
                    major_item = ScriptTreeWidgetItem(parent_item)
                    major_item.setText(0, latest_major["filename"])
                    major_item.setText(1, latest_major["mod_time_str"])
                    major_item.setText(2, latest_major["owner"])
                    major_item.setText(3, latest_major["filesize_str"])
                    major_item.setText(4, latest_major["parent_folder"])
                    self.configure_tree_item_data(major_item, latest_major)
                    
                    # Level 3: Individual script files in this major group
                    for file_info in m_files:
                        child_item = ScriptTreeWidgetItem(major_item)
                        child_item.setText(0, file_info["filename"])
                        child_item.setText(1, file_info["mod_time_str"])
                        child_item.setText(2, file_info["owner"])
                        child_item.setText(3, file_info["filesize_str"])
                        child_item.setText(4, file_info["parent_folder"])
                        self.configure_tree_item_data(child_item, file_info)
                
        # Re-enabling sorting automatically re-applies restored user sort column and order
        self.tree.setSortingEnabled(True)
        self.tree.collapseAll()
        if hasattr(self, 'search_input') and self.search_input.text().strip():
            self.on_search_changed(self.search_input.text())

    def on_search_changed(self, text):
        self.filter_tree(text.strip().lower())

    def filter_tree(self, query):
        if not hasattr(self, 'tree'):
            return
            
        q_tokens = query.split() if query else []
            
        def item_matches(item, tokens):
            if not tokens:
                return True
                
            # Check if ALL tokens are found somewhere in the item's columns
            for token in tokens:
                token_matched = False
                for col in range(self.tree.columnCount()):
                    if col == 3:
                        continue
                    val = item.text(col)
                    if val and token in val.lower():
                        token_matched = True
                        break
                        
                if not token_matched:
                    # Explicitly include version numbers in matching
                    ver_tuple = item.data(0, QtCore.Qt.UserRole + 1)
                    if ver_tuple and isinstance(ver_tuple, tuple) and len(ver_tuple) >= 2:
                        ver_str = f"v{ver_tuple[0]:03d}.{ver_tuple[1]:03d}".lower()
                        if token in ver_str:
                            token_matched = True
                            
                if not token_matched:
                    return False # if any token is missing, the item doesn't match
                    
            return True

        def filter_item(item, tokens):
            matched_self = item_matches(item, tokens)
            any_child_matched = False
            
            for i in range(item.childCount()):
                child = item.child(i)
                child_matched = filter_item(child, tokens)
                if child_matched:
                    any_child_matched = True
                    
            should_show = matched_self or any_child_matched
            item.setHidden(not should_show)
            
            if tokens and any_child_matched and item.childCount() > 0:
                item.setExpanded(True)
                
            return should_show

        for i in range(self.tree.topLevelItemCount()):
            top_item = self.tree.topLevelItem(i)
            filter_item(top_item, q_tokens)

        if not q_tokens:
            self.tree.collapseAll()

    def on_tree_selection_changed(self):
        if self.path_input.text().strip():
            return
        selected_items = self.tree.selectedItems()
        if selected_items:
            filepath = selected_items[0].data(0, QtCore.Qt.UserRole)
            if filepath:
                comment = get_script_comment(filepath)
                if comment:
                    # Support for both /n and \n as new lines
                    comment = comment.replace('\\n', '\n').replace('/n', '\n')
                    self.info_label.setText(f"Selected: {filepath}\nComment: {comment}")
                else:
                    self.info_label.setText(f"Selected: {filepath}")
                self.info_label.setStyleSheet("")
            else:
                self.info_label.setText("No valid script selected.")
        else:
            self.info_label.setText("Select a script from the tree or paste a valid path above.")

    def on_path_input_changed(self, text):
        text_clean = text.strip()
        if text_clean:
            self.tree.setEnabled(False)
            self.shot_context.setEnabled(False)
            if os.path.exists(text_clean):
                self.info_label.setText(f"File exists: {text_clean}")
                self.info_label.setStyleSheet("color: #4CAF50; font-weight: bold;")
            else:
                self.info_label.setText(f"File not found: {text_clean}")
                self.info_label.setStyleSheet("color: #F44336; font-weight: bold;")
        else:
            self.tree.setEnabled(True)
            if self.shot_rb.isChecked() or self.mine_rb.isChecked():
                self.shot_context.setEnabled(True)
            self.info_label.setStyleSheet("")
            self.on_tree_selection_changed()

    def on_tree_double_clicked(self, item, column):
        if item.childCount() == 0 and self.clear_open_btn.isEnabled():
            self.on_clear_and_open_clicked()

    def on_tree_context_menu(self, position):
        try:
            item = self.tree.itemAt(position)
            if not item:
                return
            filepath = item.data(0, QtCore.Qt.UserRole)
            if not filepath or not os.path.exists(filepath):
                return
                
            menu = QtWidgets.QMenu(self)
            col = self.tree.columnAt(position.x())
            col_title = self.tree.headerItem().text(col) if col >= 0 else "Item"
            cell_text = item.text(col) if col >= 0 else ""
            
            copy_cell_action = menu.addAction(f"Copy {col_title}") if cell_text else None
            copy_action = menu.addAction("Copy File Path")
            reveal_action = menu.addAction("Reveal in Explorer")
            dup_major_action = menu.addAction("Duplicate Major")
            dup_minor_action = menu.addAction("Duplicate Minor")
            
            is_autosave = bool(re.search(r'\.autosave\d*$', str(filepath).lower())) or self.autosave_rb.isChecked()
            if is_autosave:
                dup_major_action.setEnabled(False)
                dup_minor_action.setEnabled(False)
            
            action = menu.exec_(self.tree.viewport().mapToGlobal(position))
            if not action:
                return
                
            if copy_cell_action and action == copy_cell_action:
                clipboard = QtWidgets.QApplication.clipboard()
                clipboard.setText(cell_text)
                self.info_label.setText(f"Copied {col_title} to clipboard: {cell_text}")
                self.info_label.setStyleSheet("color: #00BCD4; font-weight: bold;")
            elif action == copy_action:
                clipboard = QtWidgets.QApplication.clipboard()
                clipboard.setText(filepath)
                self.info_label.setText(f"Copied path to clipboard: {filepath}")
                self.info_label.setStyleSheet("color: #00BCD4; font-weight: bold;")
            elif action == dup_major_action:
                self.duplicate_script(filepath, major=True)
            elif action == dup_minor_action:
                self.duplicate_script(filepath, major=False)
            elif action == reveal_action:
                win_path = os.path.normpath(filepath)
                subprocess.Popen(['explorer', '/select,', win_path])
        except Exception as e:
            print(f"Context menu error: {e}")
            traceback.print_exc()

    def on_import_clicked(self):
        """Import selected script nodes directly into the active Nuke composition."""
        filepath = self.get_target_filepath()
        if not filepath or not os.path.exists(filepath):
            nuke.message("Please specify a valid Nuke script path to import.")
            return
        try:
            self.save_current_settings()
            if self.scanner_thread and self.scanner_thread.isRunning():
                self.scanner_thread.cancel()
            self.accept()
            nuke.nodePaste(filepath)
            print(f"Imported nodes from: {filepath}")
        except Exception as e:
            nuke.message(f"Error importing script nodes:\n{str(e)}")

    def on_import_as_group_clicked(self):
        """Import selected script nodes into a new Group node."""
        filepath = self.get_target_filepath()
        if not filepath or not os.path.exists(filepath):
            nuke.message("Please specify a valid Nuke script path to import.")
            return
            
        try:
            size_bytes = os.path.getsize(filepath)
            size_mb = size_bytes / (1024 * 1024)
            
            if size_bytes > 2000000:  # 2MB
                if not nuke.ask(f"File is quite BIG, {size_mb:.2f}MB and importing could take some seconds.\nDo you want to continue?\nIn case, don't close Nuke or move anything"):
                    return
                    
            self.save_current_settings()
            if self.scanner_thread and self.scanner_thread.isRunning():
                self.scanner_thread.cancel()
            self.accept()
            
            nuke.localization.pauseLocalization()
            
            group = nuke.createNode("Group")
            fileName = os.path.basename(filepath)
            fileName = fileName.replace('.nk', '')
            fileName = re.sub(r'[^a-zA-Z0-9_]', '_', fileName)
            
            group.knob('name').setValue(f"SCRIPT_IMPORTED_{fileName}")
            group.knob('label').setValue(filepath)
            group.knob('note_font_size').setValue(20)
            group.knob('tile_color').setValue(0x99000000)
            group.knob('note_font_color').setValue(4294967041)
            group.knob('note_font').setValue("bold")

            group.begin()
            nuke.nodePaste(filepath)
            group.end()
            
            nuke.showDag(group)
            print(f"Imported script into group from: {filepath}")
        except Exception as e:
            nuke.message(f"Error importing script as group:\n{str(e)}")

    def duplicate_script(self, filepath, major=True):
        try:
            dir_name = get_user_script_dir(filepath)
            os.makedirs(dir_name, exist_ok=True)
            filename = os.path.basename(filepath)
            name_no_ext, ext = os.path.splitext(filename)
            
            match = re.search(r'([._]v)(\d+)(?:\.(\d+))?(?:\.(\d+))?([a-zA-Z0-9_-]*)$', name_no_ext, re.IGNORECASE)
            if not match:
                match = re.search(r'([._])(\d+)(?:\.(\d+))?(?:\.(\d+))?([a-zA-Z0-9_-]*)$', name_no_ext)
                
            if not match:
                nuke.message(f"Could not parse version number from filename:\n{filename}")
                return
                
            prefix = name_no_ext[:match.start()] + match.group(1)
            major_str = match.group(2)
            minor_str = match.group(3)
            sub_str = match.group(4)
            suffix = match.group(5) or ""
            
            curr_major = int(major_str)
            curr_minor = int(minor_str) if minor_str else None
            
            step = 1
            while True:
                if major:
                    new_major = curr_major + step
                    new_major_str = str(new_major).zfill(len(major_str))
                    if curr_minor is not None:
                        new_minor_str = "1".zfill(len(minor_str))
                        candidate_name = f"{prefix}{new_major_str}.{new_minor_str}{suffix}{ext}"
                    else:
                        candidate_name = f"{prefix}{new_major_str}{suffix}{ext}"
                else:
                    if curr_minor is not None:
                        new_minor = curr_minor + step
                        new_minor_str = str(new_minor).zfill(len(minor_str))
                        candidate_name = f"{prefix}{major_str}.{new_minor_str}{suffix}{ext}"
                    else:
                        new_minor_str = str(step).zfill(3)
                        candidate_name = f"{prefix}{major_str}.{new_minor_str}{suffix}{ext}"
                        
                candidate_path = os.path.join(dir_name, candidate_name).replace("\\", "/")
                if not os.path.exists(candidate_path):
                    break
                step += 1
                if step > 9999:
                    nuke.message("Could not generate a unique duplicate filename.")
                    return
                    
            shutil.copy(filepath, candidate_path)
            # Set timestamps to current time instead of preserving original modified time
            try:
                os.utime(candidate_path, None)
            except Exception:
                pass
            
            base_old = os.path.splitext(filepath)[0]
            base_new = os.path.splitext(candidate_path)[0]
            for comp_ext in ['.comment', '.txt', '.note', '.json']:
                if os.path.exists(base_old + comp_ext):
                    try:
                        shutil.copy(base_old + comp_ext, base_new + comp_ext)
                        os.utime(base_new + comp_ext, None)
                    except Exception:
                        pass
                        
            print(f"Duplicated script to: {candidate_path}")
            self.info_label.setText(f"Duplicated script to: {os.path.basename(candidate_path)}")
            self.info_label.setStyleSheet("color: #4CAF50; font-weight: bold;")
            
            self.start_scanning()
        except Exception as e:
            nuke.message(f"Error duplicating script:\n{str(e)}")

    def get_target_filepath(self):
        pasted_path = self.path_input.text().strip()
        if pasted_path:
            return pasted_path
        selected_items = self.tree.selectedItems()
        if selected_items:
            return selected_items[0].data(0, QtCore.Qt.UserRole)
        return ""

    def on_nuke_open_clicked(self):
        """Open Nuke's built-in script browser."""
        try:
            if self.scanner_thread and self.scanner_thread.isRunning():
                self.scanner_thread.cancel()
            self.reject()
            if hasattr(self, 'from_path_rb') and self.from_path_rb.isChecked():
                folder = self.sanitize_folder_path(self.folder_path_input.text())
                if folder and os.path.exists(folder):
                    nuke.scriptOpen(folder)
                    return
            show = self.shot_context.get_show()
            seq = self.shot_context.get_seq()
            shot = self.shot_context.get_shot()
            dept = self.shot_context.get_dept()
            if show and seq and shot and dept and (self.shot_rb.isChecked() or self.mine_rb.isChecked()):
                browse_dir = f"Q:/METAL/projects/{show}/Production/Shots/{seq}/{shot}/{dept}/nuke/scripts/".replace("\\", "/")
                if os.path.exists(browse_dir):
                    nuke.scriptOpen(browse_dir)
                    return
            nuke.scriptOpen("")
        except Exception as e:
            print(f"Error calling Nuke scriptOpen: {e}")



    def on_clear_and_open_clicked(self):
        """Clear current Nuke canvas and open the selected script in the current session."""
        if not self.clear_open_btn.isEnabled():
            return
        filepath = self.get_target_filepath()
        if not filepath or not os.path.exists(filepath):
            nuke.message("Please specify a valid Nuke script path.")
            return
        try:
            if self.scanner_thread and self.scanner_thread.isRunning():
                self.scanner_thread.cancel()
            self.accept()
            nuke.scriptClear()
            nuke.scriptOpen(filepath)
            print(f"Cleared canvas and opened Nuke script: {filepath}")
        except Exception as e:
            nuke.message(f"Error clearing and opening script:\n{str(e)}")

    def on_open_new_clicked(self):
        """Launch a new Nuke instance with the selected script."""
        if not self.open_new_btn.isEnabled():
            return
        filepath = self.get_target_filepath()
        if not filepath or not os.path.exists(filepath):
            nuke.message("Please specify a valid Nuke script path.")
            return
        try:
            if self.scanner_thread and self.scanner_thread.isRunning():
                self.scanner_thread.cancel()
            self.accept()
            
            nuke_exe = nuke.exePath() if hasattr(nuke, "exePath") else sys.executable
            args = [nuke_exe]
            
            if hasattr(nuke, "env"):
                try:
                    if nuke.env["nukex"]:
                        args.append("--nukex")
                except Exception:
                    pass
                    
            args.append(filepath)
            subprocess.Popen(args)
            print(f"Launched new Nuke instance for: {filepath}")
        except Exception as e:
            nuke.message(f"Error launching new Nuke instance:\n{str(e)}")


def show_open_dialog():
    """Show the OpenAs dialog."""
    dialog = OpenAsDialog()
    dialog.exec_()
