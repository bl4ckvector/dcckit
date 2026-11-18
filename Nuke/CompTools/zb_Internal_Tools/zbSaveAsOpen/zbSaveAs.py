#!/usr/bin/env python
# -*- coding: utf-8 -*-
# vibecoded by Prasannakumar T Bhat, for zebuFX
# v2.0
import os
import nuke

from zbSaveAsOpen_helper import (
    QtWidgets, QtCore, QtGui, QAction, PYSIDE_AVAILABLE,
    get_tasks, get_subfolders, get_sanitized_username,
    get_next_version, file_exists, check_file_exists_anywhere,
    get_next_available_version, get_current_info, get_next_minor_version,
    major_v_up, minor_v_up, save_version_up
)



class PaddedSpinBox(QtWidgets.QSpinBox):
    """Custom spinbox that displays values with 3-digit zero padding."""
    def textFromValue(self, value):
        return f"{value:03d}"


class SaveAsDialog(QtWidgets.QDialog):
    """Custom Save As dialog with sequence, shot, and version controls."""
    
    def __init__(self, parent=None):
        super(SaveAsDialog, self).__init__(parent)
        self.setWindowTitle("Save As")
        self.setModal(True)
        # Get context from current script if available
        self.current_info = get_current_info()
        self.setMinimumWidth(900)
        self.init_ui()
        
    def init_ui(self):
        """Initialize the user interface."""
        layout = QtWidgets.QVBoxLayout()
        
        # Single row: Show, Sequence, Shot, Task, and Version
        top_row = QtWidgets.QHBoxLayout()
        
        # Shot Context Display
        self.show_val = os.environ.get("METAL_SHOW", "")
        self.seq_val = os.environ.get("METAL_SEQ", "")
        self.shot_val = os.environ.get("METAL_SHOT", "")
        self.dept_val = os.environ.get("METAL_DEPT", "")
        
        try:
            from zshotContextUI import ZShotContextWidget
            self.context_widget = ZShotContextWidget()
            self.context_widget.contextChanged.connect(self.on_context_changed)
            top_row.addWidget(self.context_widget)
            
            # Initial values from widget if valid
            w_show = self.context_widget.get_show()
            w_seq = self.context_widget.get_seq()
            w_shot = self.context_widget.get_shot()
            w_dept = self.context_widget.get_dept()
            if w_show and w_seq and w_shot and w_dept:
                self.show_val = w_show
                self.seq_val = w_seq
                self.shot_val = w_shot
                self.dept_val = w_dept
        except Exception as e:
            print("Failed to load context widget:", e)
            context_text = f"<b>Context:</b> {self.show_val} / {self.seq_val} / {self.shot_val} / {self.dept_val}"
            self.context_label = QtWidgets.QLabel(context_text)
            top_row.addWidget(self.context_label)
            
        top_row.addStretch()
        
        second_row = QtWidgets.QHBoxLayout()

        # Subfolder text input with autocomplete
        subfolder_label = QtWidgets.QLabel("Subfolder:")
        self.subfolder_input = QtWidgets.QLineEdit()
        
        # Add validator to allow letters and numbers
        try:
            from PySide6.QtGui import QRegularExpressionValidator
            from PySide6.QtCore import QRegularExpression
            subfolder_regex = QRegularExpression("^[a-zA-Z0-9]*$")
            subfolder_validator = QRegularExpressionValidator(subfolder_regex)
        except ImportError:
            from PySide2.QtGui import QRegExpValidator
            from PySide2.QtCore import QRegExp
            subfolder_regex = QRegExp("^[a-zA-Z0-9]*$")
            subfolder_validator = QRegExpValidator(subfolder_regex)
        self.subfolder_input.setValidator(subfolder_validator)

        # Add autocomplete for subfolders
        subfolder_completer = QtWidgets.QCompleter(get_subfolders())
        subfolder_completer.setCaseSensitivity(QtCore.Qt.CaseInsensitive)
        self.subfolder_input.setCompleter(subfolder_completer)
        self.subfolder_input.textChanged.connect(self.on_task_changed)

        # Prefill default subfolder
        # Prefill default subfolder
        default_subfolder = ""
        current_path = nuke.root().name()
        username = get_sanitized_username()
        
        if current_path and current_path != 'Root':
            parent_dir = os.path.basename(os.path.dirname(current_path))
            # Use parent folder if it's letters only and not the username folder itself
            if parent_dir.isalpha() and parent_dir != username:
                default_subfolder = parent_dir

        self.subfolder_input.setText(default_subfolder)
        
        subfolder_layout = QtWidgets.QVBoxLayout()
        subfolder_layout.addWidget(subfolder_label)
        subfolder_layout.addWidget(self.subfolder_input)
        second_row.addLayout(subfolder_layout)

        # Task text input with autocomplete
        task_label = QtWidgets.QLabel("Task:")
        self.task_input = QtWidgets.QLineEdit()
        
        # Add validator to allow letters and numbers
        try:
            from PySide6.QtGui import QRegularExpressionValidator
            from PySide6.QtCore import QRegularExpression
            letter_digit_regex = QRegularExpression("^[a-zA-Z0-9]*$")
            letter_digit_validator = QRegularExpressionValidator(letter_digit_regex)
        except ImportError:
            from PySide2.QtGui import QRegExpValidator
            from PySide2.QtCore import QRegExp
            letter_digit_regex = QRegExp("^[a-zA-Z0-9]*$")
            letter_digit_validator = QRegExpValidator(letter_digit_regex)
        self.task_input.setValidator(letter_digit_validator)
        
        # Add autocomplete for tasks
        task_completer = QtWidgets.QCompleter(get_tasks())
        task_completer.setCaseSensitivity(QtCore.Qt.CaseInsensitive)
        self.task_input.setCompleter(task_completer)
        self.task_input.textChanged.connect(self.on_task_changed)

        task_layout = QtWidgets.QVBoxLayout()
        task_layout.addWidget(task_label)
        task_layout.addWidget(self.task_input)
        second_row.addLayout(task_layout)
        
        # Version input: Major spinbox (with 3-digit padding)
        major_label = QtWidgets.QLabel("Major:")
        self.major_spinbox = PaddedSpinBox()
        self.major_spinbox.setMinimum(0)
        self.major_spinbox.setMaximum(999)
        self.major_spinbox.setValue(1)
        self.major_spinbox.valueChanged.connect(self.on_filename_change)
        
        major_layout = QtWidgets.QVBoxLayout()
        major_layout.addWidget(major_label)
        major_layout.addWidget(self.major_spinbox)
        second_row.addLayout(major_layout)
        
        # Version input: Minor spinbox (with 3-digit padding)
        minor_label = QtWidgets.QLabel("Minor:")
        self.minor_spinbox = PaddedSpinBox()
        self.minor_spinbox.setMinimum(0)
        self.minor_spinbox.setMaximum(999)
        self.minor_spinbox.setValue(1)
        self.minor_spinbox.valueChanged.connect(self.on_filename_change)
        
        minor_layout = QtWidgets.QVBoxLayout()
        minor_layout.addWidget(minor_label)
        minor_layout.addWidget(self.minor_spinbox)
        second_row.addLayout(minor_layout)
        
        layout.addLayout(top_row)
        layout.addLayout(second_row)
        
        # File path preview row (label above, preview fills full row)
        preview_label = QtWidgets.QLabel("File Name:")
        self.preview_text = QtWidgets.QLabel("")
        self.preview_text.setStyleSheet("color: gray; font-style: italic;")
        self.preview_text.setWordWrap(True)
        self.preview_text.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Preferred)

        preview_layout = QtWidgets.QVBoxLayout()
        preview_layout.addWidget(preview_label)
        preview_layout.addWidget(self.preview_text)
        layout.addLayout(preview_layout)
        
        # Update preview on initialization
        self.on_filename_change()
        
        # Buttons
        button_layout = QtWidgets.QHBoxLayout()
        
        self.nuke_save_button = QtWidgets.QPushButton("Nuke Save As")
        self.nuke_save_button.clicked.connect(self.nuke_save_as_clicked)

        self.save_button = QtWidgets.QPushButton("Save")
        self.save_button.setDefault(True)  # Set as default for Enter key
        self.save_button.clicked.connect(self.save_clicked)

        self.cancel_button = QtWidgets.QPushButton("Cancel")
        self.cancel_button.clicked.connect(self.reject)

        # Left-aligned Nuke Save As, then stretch, then Save/Cancel right-aligned
        button_layout.addWidget(self.nuke_save_button)
        button_layout.addStretch()
        button_layout.addWidget(self.save_button)
        button_layout.addWidget(self.cancel_button)
        
        layout.addLayout(button_layout)
        
        # --- PREFILL VALUES (after all elements are created) ---
        if self.current_info:
            # Prefill from existing script context
            self.task_input.blockSignals(True)
            self.task_input.setText(self.current_info['task'])
            self.task_input.blockSignals(False)
            
            if self.current_info.get('subfolder'):
                self.subfolder_input.blockSignals(True)
                self.subfolder_input.setText(self.current_info['subfolder'])
                self.subfolder_input.blockSignals(False)
        else:
            # Prefill defaults for newline
            current_path = nuke.root().name()
            default_task = self.dept_val
            if current_path and current_path != 'Root':
                filename = os.path.basename(current_path)
                import re
                parts = re.split(r'_v\d+', filename)
                if len(parts) > 1:
                    prefix = parts[0]
                    prefix_parts = prefix.split('_')
                    if prefix_parts and prefix_parts[-1].isalnum():
                        default_task = prefix_parts[-1]
                        dept = self.dept_val
                        if default_task.lower() == dept.lower():
                            default_task = dept
            self.task_input.setText(default_task)

        # Update preview and compute max version+1 at the very end
        self.on_task_changed()
        
        self.setLayout(layout)
        
    def on_context_changed(self, show, seq, shot, dept):
        """Update context values when context widget changes."""
        self.show_val = show
        self.seq_val = seq
        self.shot_val = shot
        self.dept_val = dept
        self.on_task_changed()
    
    def on_task_changed(self):
        """When task or subfolder changes, check for next available version and update spinboxes."""
        if not hasattr(self, 'task_input') or not hasattr(self, 'subfolder_input'):
            return
            
        show = self.show_val
        seq = self.seq_val
        shot = self.shot_val
        task = self.task_input.text().strip()
        
        dept = self.dept_val
        if task.lower() == dept.lower() and task != dept:
            self.task_input.blockSignals(True)
            self.task_input.setText(dept)
            self.task_input.blockSignals(False)
            task = dept

        # Disable subfolder input for department task
        if task.lower() == dept.lower():
            self.subfolder_input.blockSignals(True)
            self.subfolder_input.clear()
            self.subfolder_input.setEnabled(False)
            self.subfolder_input.blockSignals(False)
        else:
            self.subfolder_input.setEnabled(True)

        subfolder = self.subfolder_input.text().strip()
        
        
        # If all required fields are filled, lookup the next available version
        # Subfolder can be empty
        if show and seq and shot and task and dept:
            try:
                next_version = get_next_version(show, seq, shot, task, dept)
                # Extract major from next_version string (e.g., "v003.001" -> 3)
                version_part = next_version.replace('v', '')
                parts = version_part.split('.')
                if len(parts) == 2:
                    major_val = int(parts[0])
                    # Update spinboxes: set major to next available, minor to 001
                    self.major_spinbox.blockSignals(True)
                    self.minor_spinbox.blockSignals(True)
                    self.major_spinbox.setValue(major_val)
                    self.minor_spinbox.setValue(1)
                    self.major_spinbox.blockSignals(False)
                    self.minor_spinbox.blockSignals(False)
            except Exception:
                pass
        
        # Update preview after task change
        self.on_filename_change()
    
    def on_filename_change(self):
        """Update filename preview when any field changes."""
        # Check if all elements exist
        if not hasattr(self, 'task_input') or not hasattr(self, 'preview_text') or not hasattr(self, 'subfolder_input'):
            return
        
        show = self.show_val
        seq = self.seq_val
        shot = self.shot_val
        task = self.task_input.text().strip()
        dept = self.dept_val
        if task.lower() == dept.lower():
            task = dept
        subfolder = self.subfolder_input.text().strip()
        major = self.major_spinbox.value()
        minor = self.minor_spinbox.value()
        version = f"v{major:03d}.{minor:03d}"

        # Generate preview
        if show and seq and shot and task and dept:
            filename = f"{show}_{seq}_{shot}_{task}_{version}.nk"
            username = get_sanitized_username()
            
            shot_path = os.environ.get("METAL_SHOTPATH", f"Q:/METAL/projects/{show}/Production/Shots/{seq}/{shot}")
            if subfolder:
                full_path = f"{shot_path}/{dept}/nuke/scripts/{username}/{subfolder}/{filename}"
            else:
                full_path = f"{shot_path}/{dept}/nuke/scripts/{username}/{filename}"
            
            preview = filename
            self.preview_text.setToolTip(f"<b style='color: black;'>{full_path}</b>")

            # Check if file already exists at strict path (Red - Overwrite)
            try:
                strict_exists = file_exists(show, seq, shot, task, version, subfolder, dept)
                global_exists = check_file_exists_anywhere(show, seq, shot, task, version, dept)
                
                if strict_exists:
                    self.preview_text.setStyleSheet("color: red; font-style: italic; font-weight: bold;")
                    self.preview_text.setText(f"{full_path}\n(Will Overwrite!)")
                elif global_exists:
                    self.preview_text.setStyleSheet("color: orange; font-style: italic; font-weight: bold;")
                    self.preview_text.setText(f"{full_path}\n(File exists in another folder!)")
                else:
                    self.preview_text.setStyleSheet("color: gray; font-style: italic;")
                    self.preview_text.setText(full_path) # Reset text just in case
            except Exception:
                self.preview_text.setStyleSheet("color: gray; font-style: italic;")
                self.preview_text.setText(full_path)
        else:
            dept_preview = dept if dept else "[Department]"
            shot_path = os.environ.get("METAL_SHOTPATH", "Q:/METAL/projects/[Show]/Production/Shots/[Sequence]/[Shot]")
            if subfolder:
                 full_path_preview = f"{shot_path}/{dept_preview}/nuke/scripts/[Username]/[Subfolder]/[Show]_[Sequence]_[Shot]_[Task]_[Version].nk"
            else:
                 full_path_preview = f"{shot_path}/{dept_preview}/nuke/scripts/[Username]/[Show]_[Sequence]_[Shot]_[Task]_[Version].nk"
            self.preview_text.setToolTip(f"<b style='color: black;'>{full_path_preview}</b>")
            self.preview_text.setStyleSheet("color: gray; font-style: italic;")
            self.preview_text.setText(full_path_preview)



    def nuke_save_as_clicked(self):
        """Open Nuke's built-in Save As dialog (no preset path)."""
        try:
            nuke.scriptSaveAs("")
            self.reject()
        except Exception as e:
            print(e)
            pass
    
    def save_clicked(self):
        """Handle save button click."""
        show = self.show_val
        seq = self.seq_val
        shot = self.shot_val
        task = self.task_input.text().strip()
        dept = self.dept_val
        if task.lower() == dept.lower():
            task = dept
        subfolder = self.subfolder_input.text().strip()
        major = self.major_spinbox.value()
        minor = self.minor_spinbox.value()
        version = f"v{major:03d}.{minor:03d}"
        
        if not (show and seq and shot and dept):
            nuke.message("Context is missing! Please make sure METAL environment variables are set.")
            return
        
        if not task:
            nuke.message("Please enter a task")
            return
            
        # if not subfolder:
        #     nuke.message("Please enter a subfolder")
        #     return
        
        if not version:
            nuke.message("Please enter a version")
            return
        
        filename = f"{show}_{seq}_{shot}_{task}_{version}.nk"
        
        username = get_sanitized_username()
        shot_path = os.environ.get("METAL_SHOTPATH", f"Q:/METAL/projects/{show}/Production/Shots/{seq}/{shot}")
        if subfolder:
            base_path = f"{shot_path}/{dept}/nuke/scripts/{username}/{subfolder}/"
        else:
            base_path = f"{shot_path}/{dept}/nuke/scripts/{username}/"
        filepath = os.path.join(base_path, filename).replace("\\", "/")
        
        # Check if file already exists
        if file_exists(show, seq, shot, task, version, subfolder, dept):
            confirm = QtWidgets.QMessageBox.question(
                self, "Overwrite Warning",
                f"The file already exists:\n{filename}\n\nDo you want to overwrite it?",
                QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No
            )
            if confirm == QtWidgets.QMessageBox.No:
                return

        # Create directories if they don't exist
        try:
            os.makedirs(base_path, exist_ok=True)
        except Exception as e:
            nuke.message(f"Error creating directory: {str(e)}")
            return
        
        try:
            nuke.scriptSaveAs(filepath)
            # nuke.message(f"Script saved as: {filename}") # Removed annoying popup
            self.accept()
        except Exception as e:
            nuke.message(f"Error saving script: {str(e)}")








def show_save_dialog():
    """Show the SaveAs dialog."""
    dialog = SaveAsDialog()
    dialog.exec_()



def nuke_save_or_saveas():
    """
    Smart save function:
    - If untitled ('Root'), opens Save As dialog.
    - If modified, validates ownership (username in path).
        - If ownership mismatch, warns and opens Save As dialog.
    - Otherwise, saves the current script.
    """
    try:
        root_name = nuke.root().name()
        
        if root_name == 'Root':
            show_save_dialog()
            return

        # If modified, validate that the current user owns this script
        if nuke.root().modified():
            username = get_sanitized_username()
            # Normalize slashes for comparison
            normalized_path = root_name.replace('\\', '/')
            path_parts = normalized_path.split('/')
            
            if username not in path_parts:
                 msg_box = QtWidgets.QMessageBox()
                 msg_box.setWindowTitle("Access Warning")
                 msg_box.setIcon(QtWidgets.QMessageBox.Warning)
                 msg_box.setText(f"Access Warning:\n\nThis script is not within your user directory ({username}).\n\nWhat would you like to do?")
                 
                 save_anyway_btn = msg_box.addButton("Save anyway", QtWidgets.QMessageBox.ActionRole)
                 save_anyway_btn.setStyleSheet("color: red; font-weight: bold;")
                 
                 save_as_btn = msg_box.addButton("Save As", QtWidgets.QMessageBox.AcceptRole)
                 cancel_btn = msg_box.addButton(QtWidgets.QMessageBox.Cancel)
                 
                 msg_box.setDefaultButton(save_as_btn) # Set Save As as default for Enter key
                 
                 msg_box.exec_()
                 
                 if msg_box.clickedButton() == save_anyway_btn:
                      nuke.scriptSave("")
                      print(f"Script overwritten by user: {root_name}")
                      return
                 elif msg_box.clickedButton() == save_as_btn:
                      show_save_dialog()
                      return
                 else:
                      return

        nuke.scriptSave("")
        print(f"Script saved: {root_name}")

    except Exception as e:
        nuke.message(f"Error saving script:\n{str(e)}")


