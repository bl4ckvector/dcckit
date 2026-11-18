"""
Juicer Render - Menu Integration & UI Panel
Clean, native Nuke-style interface
"""
import nuke
import nukescripts
import multiprocessing
import os
import shutil
import time
import tempfile
import re
from JuicerRender import JuicerRender, UpdateRenderWidget, logger
from nukescripts import panels
from PySide6.QtWidgets import *
from PySide6.QtCore import *
from PySide6.QtGui import *

try:
    from Utils import zbScriptBackup
except ImportError:
    try:
        from zb_Internal_Tools.Utils import zbScriptBackup
    except ImportError:
        try:
            import zbScriptBackup
        except ImportError:
            import sys
            tools_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "zb_Internal_Tools"))
            if tools_dir not in sys.path:
                sys.path.append(tools_dir)
            utils_dir = os.path.join(tools_dir, "Utils")
            if utils_dir not in sys.path:
                sys.path.append(utils_dir)
            try:
                from Utils import zbScriptBackup
            except ImportError:
                import zbScriptBackup


# ---------------------------------------------------------------------------
# Juicer Settings
# ---------------------------------------------------------------------------

# When True, BackdropNode and StickyNote nodes are included in the minimal
# script backup alongside the render dependency tree.
#   BackdropNodes : only those that spatially contain at least one dependency
#                   node are kept (orphan backdrops are skipped).
#   StickyNotes   : all notes present in the script are included.
# Set to False to keep the backup strictly limited to render nodes only.
MINIMAL_BACKUP_INCLUDE_ANNOTATIONS = True

# Extensions that do not support multi-file parallel rendering
MOVIE_EXTENSIONS = ['.mov', '.mp4', '.m4v', '.avi', '.mxf', '.wav', '.mp3', '.mkv']


class ScanWorker(QThread):
    """Background worker for non-blocking disk scans."""
    result_ready = Signal(list, list, bool)

    def __init__(self, render_path, first, last):
        super().__init__()
        self.render_path = render_path
        self.first = first
        self.last = last

    def run(self):
        try:
            import nukescripts
            existing = []
            missing = []
            # Limit range to avoid insanity (e.g. 100k frames)
            safe_last = min(self.last, self.first + 10000)
            for f in range(self.first, safe_last + 1):
                try:
                    f_path = nukescripts.replaceHashes(self.render_path) % f
                except:
                    f_path = self.render_path
                
                if os.path.exists(f_path):
                    existing.append(f)
                else:
                    missing.append(f)
            self.result_ready.emit(existing, missing, True)
        except Exception:
            self.result_ready.emit([], [], False)


class MultiRenderDialog(QDialog):
    """Clean, high-performance render submission dialog using PySide6."""
    
    def __init__(self, nodes, use_slate=False, parent=None):
        # Parent to Nuke main window
        if parent is None:
            parent = QApplication.activeWindow()
        super(MultiRenderDialog, self).__init__(parent)
        
        self.setWindowTitle("Juicer Render")
        self.nodes = nodes
        self.is_mov = any(
            os.path.splitext(node['file'].value().lower())[1] in MOVIE_EXTENSIONS
            for node in nodes
        )
        self.cpu_total = multiprocessing.cpu_count()
        self.error_click_count = 0
        self.overwrite_confirm_count = 0
        self.has_missing_frames = True
        self.is_overwriting = False
        
        self.setMinimumWidth(550)
        
        # Debounce timer for faster UI interaction
        self.update_timer = QTimer()
        self.update_timer.setSingleShot(True)
        self.update_timer.setInterval(200) # 200ms debounce
        self.update_timer.timeout.connect(self._do_background_scan)
        
        self.current_worker = None
        
        self._setup_ui(use_slate)
        self._update_range_preview()
        self._update_warning_message()

    def _setup_ui(self, use_slate):
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        layout.setContentsMargins(15, 15, 15, 15)

        # --- Section 0: Node Details ---
        if self.nodes:
            node = self.nodes[0]
            
            node_name_lbl = QLabel(f"<b>Node:</b> {node.fullName()}")
            node_file_lbl = QLabel(f"<b>File:</b> {os.path.basename(node['file'].value())}")
            node_file_lbl.setToolTip(node['file'].value())
            node_file_lbl.setWordWrap(True)
            node_file_lbl.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
            
            layout.addWidget(node_name_lbl)
            layout.addWidget(node_file_lbl)
            
            sep = QFrame()
            sep.setFrameShape(QFrame.HLine)
            sep.setFrameShadow(QFrame.Sunken)
            layout.addWidget(sep)

        # --- Section 1: Frame Range ---
        layout.addWidget(QLabel("<b>FRAME RANGE</b>"))
        
        range_row = QHBoxLayout()
        range_row.setSpacing(10)
        
        self.range_type_combo = QComboBox()
        self.range_type_combo.addItems(["global", "input", "custom"])
        self.range_type_combo.setFixedWidth(120)
        self.range_type_combo.currentIndexChanged.connect(self._on_range_type_changed)
        
        self.custom_range_edit = QLineEdit()
        self.custom_range_edit.setPlaceholderText("Range (e.g. 1001-1100)")
        self.custom_range_edit.setEnabled(False)
        self.custom_range_edit.textChanged.connect(self._update_warning_message)
        
        self.slate_check = QCheckBox("Include slate")
        self.slate_check.setChecked(use_slate)
        self.slate_check.stateChanged.connect(self._on_slate_changed)
        
        range_row.addWidget(QLabel("Type:"))
        range_row.addWidget(self.range_type_combo)
        range_row.addWidget(self.custom_range_edit)
        range_row.addWidget(self.slate_check)
        layout.addLayout(range_row)

        line1 = QFrame()
        line1.setFrameShape(QFrame.HLine)
        line1.setFrameShadow(QFrame.Sunken)
        layout.addWidget(line1)

        # --- Section 2: Render Options ---
        layout.addWidget(QLabel("<b>RENDER OPTIONS</b>"))
        
        options_layout = QGridLayout()
        options_layout.setSpacing(10)
        
        options_layout.addWidget(QLabel("No. of Nukes:"), 0, 0)
        self.chunks_spin = QSpinBox()
        self.chunks_spin.setRange(1, self.cpu_total)
        self.chunks_spin.setValue(1)
        self.chunks_spin.setFixedWidth(80)
        options_layout.addWidget(self.chunks_spin, 0, 1)
        
        self.missing_check = QCheckBox("Missing frames only")
        self.missing_check.stateChanged.connect(self._on_missing_only_changed)
        options_layout.addWidget(self.missing_check, 0, 2)
        
        self.cont_check = QCheckBox("Continue on error")
        self.cont_check.setChecked(True)
        options_layout.addWidget(self.cont_check, 0, 3)
        
        layout.addLayout(options_layout)

        if self.is_mov:
            self.chunks_spin.setEnabled(False)
            self.missing_check.setEnabled(False)
            self.cont_check.setEnabled(False)

        # --- Section 3: Backup ---
        layout.addWidget(QLabel("<b>SCRIPT BACKUP</b>"))
        self.backup_check = QCheckBox("Minimal backup (dependencies only)")
        self.backup_check.setChecked(True)
        layout.addWidget(self.backup_check)

        layout.addStretch()

        # --- Section 4: Warning ---
        self.warning_label = QLabel("")
        self.warning_label.setWordWrap(True)
        self.warning_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.warning_label)

        # --- Section 5: Submit ---
        self.submit_btn = QPushButton("Make Juice")
        self.submit_btn.setObjectName("make_juice")
        self.submit_btn.clicked.connect(self.accept)
        layout.addWidget(self.submit_btn)

    def _on_missing_only_changed(self):
        self.error_click_count = 0
        self.overwrite_confirm_count = 0
        self._update_warning_message()

    def _on_range_type_changed(self):
        is_custom = self.range_type_combo.currentText() == "custom"
        self.custom_range_edit.setEnabled(is_custom)
        self._update_range_preview()
        self._update_warning_message()

    def _on_slate_changed(self):
        self._update_range_preview()
        self._update_warning_message()

    def _update_range_preview(self):
        range_type = self.range_type_combo.currentText()
        if range_type == "custom":
            return
            
        try:
            first = int(nuke.root().firstFrame())
            last = int(nuke.root().lastFrame())
            
            if range_type == "input" and self.nodes:
                node = self.nodes[0]
                first = int(node.firstFrame())
                last = int(node.lastFrame())
            
            if self.slate_check.isChecked():
                first -= 1
            
            self.custom_range_edit.setText(f"{first}-{last}")
        except Exception as e:
            self.custom_range_edit.setText("1-100")

    def _update_warning_message(self):
        """Trigger a debounced background scan."""
        self.warning_label.setText('<span style="color: #888;">Scanning disk...</span>')
        self.update_timer.start()

    def _do_background_scan(self):
        """Initiate the background thread for disk scanning."""
        if not self.nodes: return
        
        # Cancel any existing scan
        if self.current_worker and self.current_worker.isRunning():
            self.current_worker.terminate()
            self.current_worker.wait()
            
        try:
            node = self.nodes[0]
            render_path = node['file'].value()
            fr_str = self.custom_range_edit.text()
            
            if "-" in fr_str:
                first, last = map(int, fr_str.split("-"))
            else:
                first = last = int(fr_str or 0)
                
            self.current_worker = ScanWorker(render_path, first, last)
            self.current_worker.result_ready.connect(self._on_scan_complete)
            self.current_worker.start()
        except:
            self.warning_label.setText("")

    def _on_scan_complete(self, existing, missing, success):
        """Update the UI with results from the background scan."""
        if not success:
            self.warning_label.setText("")
            return
            
        try:
            self.has_missing_frames = True
            self.is_overwriting = False
            msg = ""
            
            if self.missing_check.isChecked():
                if not missing:
                    font_size = 12 + (self.error_click_count * 5)
                    msg = f'<span style="color: #ff4444; font-size: {font_size}px;"><b>no missing frames to render</b></span>'
                    self.has_missing_frames = False
                else:
                    ranges = []
                    if missing:
                        start_f = missing[0]
                        for i in range(1, len(missing)):
                            if missing[i] != missing[i-1] + 1:
                                ranges.append(f"{start_f}-{missing[i-1]}" if start_f != missing[i-1] else str(start_f))
                                start_f = missing[i]
                        ranges.append(f"{start_f}-{missing[-1]}" if start_f != missing[-1] else str(start_f))
                    msg = f'<span style="color: #f29c36;"><b>Missing frames:</b> {", ".join(ranges)}</span>'
            else:
                if existing:
                    self.is_overwriting = True
                    font_size = 12
                    if getattr(self, 'overwrite_confirm_count', 0) > 0:
                        font_size = 24
                    msg = f'<span style="color: #ff4444; font-size: {font_size}px;"><b>Warning:</b> {len(existing)} frames exist and will be OVERWRITTEN!</span>'
                else:
                    msg = '<span style="color: #6a9955;">Clean render: No existing files found.</span>'
            
            self.warning_label.setText(msg)
        except Exception:
            self.warning_label.setText("")

    def accept(self):
        if self.missing_check.isChecked() and not self.has_missing_frames:
            self.error_click_count += 1
            self._update_warning_message()
            return
            
        if self.is_overwriting and self.overwrite_confirm_count == 0:
            self.overwrite_confirm_count = 1
            self._update_warning_message()
            return
            
        super(MultiRenderDialog, self).accept()

    # Properties to maintain compatibility with existing submission logic
    @property
    def range_type(self): return self.range_type_combo
    def range_type_value(self): return self.range_type_combo.currentText()
    
    @property
    def custom_range(self): return self.custom_range_edit
    def custom_range_value(self): return self.custom_range_edit.text()
    
    @property
    def include_slate(self): return self.slate_check
    def include_slate_value(self): return self.slate_check.isChecked()
    
    @property
    def chunks_knob(self): return self.chunks_spin
    def chunks_value(self): return self.chunks_spin.value()
    
    @property
    def missing_only(self): return self.missing_check
    def missing_only_value(self): return self.missing_check.isChecked()
    
    @property
    def continue_on_error(self): return self.cont_check
    def continue_on_error_value(self): return self.cont_check.isChecked()
    
    @property
    def minimal_backup(self): return self.backup_check
    def minimal_backup_value(self): return self.backup_check.isChecked()


def _find_render_nodes(nodes):
    """
    Recursively find all enabled Write, DeepWrite, and WriteGeo nodes from a list of nodes.
    If a Group node is encountered, search inside it.
    """
    render_nodes = []
    classes = {"Write", "DeepWrite", "WriteGeo", "fileOut", "pbWrite",}
    
    for node in nodes:
        # Ignore disabled nodes
        if node.knob('disable') and node['disable'].value():
            continue
            
        if node.Class() in classes:
            if node not in render_nodes:
                render_nodes.append(node)
        elif node.Class() == "Group":
            try:
                inner_nodes = node.nodes()
                render_nodes.extend(_find_render_nodes(inner_nodes))
            except Exception as e:
                logger.error(f"Error scanning group node {node.name()}: {e}")
                
    # Deduplicate while preserving order
    seen = set()
    deduped = []
    for node in render_nodes:
        if node not in seen:
            seen.add(node)
            deduped.append(node)
    return deduped


def submit_selected_to_render():
    """Submit selected render nodes (Write, DeepWrite, WriteGeo, or nested inside Groups) to the render queue."""
    try:
        # Find all render-capable nodes (Write, DeepWrite, WriteGeo) including within selected Groups, ignoring disabled ones
        selected = nuke.selectedNodes()
        nodes = _find_render_nodes(selected)
        if not nodes:
            nuke.message("Please select at least one enabled Write, DeepWrite, WriteGeo, or Group node containing them.")
            return
        
        # Ensure script has a name before proceeding
        try:
            orig_script = nuke.scriptName()
            if not orig_script:
                nuke.message("Please save your Nuke script before rendering.")
                return
        except RuntimeError:
            nuke.message("Please save your Nuke script before rendering.")
            return
        
        # Ensure render panel is initialized
        _ensure_panel_initialized()
        
        success_count = 0
        error_count = 0
        script_saved = False
        
        # Multiple selection popup loop (once per node)
        for node in nodes:
            # Check for video/audio file type for default slate setting
            use_slate_default = False
            try:
                file_val = node['file'].value()
                if file_val:
                    use_slate_default = os.path.splitext(file_val.lower())[1] in MOVIE_EXTENSIONS
            except Exception:
                pass
                
            # Show render dialog for this specific node
            dialog = MultiRenderDialog([node], use_slate=use_slate_default)
            if not dialog.exec():
                logger.info("Submission cancelled by user.")
                break  # Cancel the remaining nodes if user cancels the popup
            
            # Save the script now that the user has accepted, but only once
            if not script_saved:
                try:
                    nuke.scriptSave()
                    script_saved = True
                except Exception:
                    logger.warning("User cancelled save, aborting submission.")
                    break
            
            # Process render submission
            success = _process_render_submission(node, dialog)
            if success:
                success_count += 1
            else:
                error_count += 1
                
        #remove_tab_completely("User")
        
        # Show summary
        if success_count > 0:
            msg = f"Successfully submitted {success_count} node(s) to Juicer Render."
            if error_count > 0:
                msg += f"\n\n{error_count} node(s) failed."
        elif error_count > 0:
            nuke.message(f"Failed to submit any nodes. Check the console for errors.")
        
    except Exception as e:
        logger.error(f"Error in render submission: {e}")
        nuke.message(f"Error submitting render job:\n{str(e)}")


def _ensure_panel_initialized():
    """Ensure the Juicer panel is properly initialized."""
    try:
        obj = render_panel.customKnob.getObject()
        if obj is None or not hasattr(obj, 'widget'):
            load_python_panel(render_panel)
    except Exception as e:
        logger.error(f"Error initializing panel: {e}")
        load_python_panel(render_panel)


def _process_render_submission(node, dialog):
    """Process a single render submission with proper error handling."""
    range_type = dialog.range_type_value()
    custom_val = dialog.custom_range_value()
    include_slate = dialog.include_slate_value()
    chunks = int(dialog.chunks_value())
    minimal_backup = dialog.minimal_backup_value()
    missing_only = dialog.missing_only_value()
    continue_on_error = dialog.continue_on_error_value()
    
    try:
        # Resolve frame range
        if range_type == "custom":
            fr = custom_val
        else:
            if range_type == "global":
                first = int(nuke.root().firstFrame())
                last = int(nuke.root().lastFrame())
            else:  # input
                first = int(node.firstFrame())
                last = int(node.lastFrame())
            
            if include_slate:
                first -= 1
            
            fr = f"{first}-{last}"
        
        # Always take both minimal and full backups
        minimal_path, full_path = zbScriptBackup.create_script_backups(
            node=node,
            include_annotations=MINIMAL_BACKUP_INCLUDE_ANNOTATIONS
        )

        # Juicer submission will use checkbox to decide which one to use
        render_script = (minimal_path or full_path) if minimal_backup else (full_path or minimal_path)

        if not render_script:
            render_script = nuke.scriptName()
        
        # Submit render job
        UpdateRenderWidget(
            render_panel, 
            node, 
            frame_range=fr, 
            chunks=chunks, 
            script_path=render_script,
            missing_only=missing_only,
            continue_on_error=continue_on_error,
            nuke_node=node.fullName()
        )
        
        logger.info(f"Submitted {node.fullName()} for rendering: frames {fr}")
        return True
        
    except Exception as e:
        logger.error(f"Failed to submit {node.fullName()}: {e}", exc_info=True)
        return False


def _get_node_dependencies(write_node):
    return zbScriptBackup.get_node_dependencies(write_node)


def _get_annotation_nodes(dependency_nodes):
    return zbScriptBackup.get_annotation_nodes(dependency_nodes)


def _create_full_script_backup(node):
    return zbScriptBackup.create_full_script_backup(node=node)


def _create_minimal_script_backup(write_node):
    return zbScriptBackup.create_minimal_script_backup(
        node=write_node,
        include_annotations=MINIMAL_BACKUP_INCLUDE_ANNOTATIONS
    )

def remove_tab_completely(tab_name):
    root = nuke.root()
    knobs = list(root.allKnobs())

    inside = False
    to_delete = []

    for k in knobs:
        if isinstance(k, nuke.Tab_Knob):
            if k.label() == tab_name or k.name() == tab_name:
                inside = True
                to_delete.append(k)
                continue
            elif inside:
                # hit next tab → stop collecting
                break

        elif inside:
            to_delete.append(k)

    # 🔑 IMPORTANT: delete in reverse order
    for k in reversed(to_delete):
        try:
            root.removeKnob(k)
        except:
            pass


def _write_minimal_script(filepath, dependencies, write_node):
    return zbScriptBackup.write_minimal_script(filepath, dependencies, write_node)


class TestPanel(nukescripts.PythonPanel):
    """Container panel for the Juicer Render widget."""
    
    def __init__(self):
        super(TestPanel, self).__init__(
            title="Juicer Render", 
            id="com.juicer.panel"
        )
        self.customKnob = nuke.PyCustom_Knob(
            "Juicer Panel", 
            "", 
            "WidgetKnob()"
        )
        self.addKnob(self.customKnob)


class WidgetKnob:
    """Wrapper to embed Qt widget into Nuke panel."""
    
    def makeUI(self):
        self.widget = JuicerRender()
        return self.widget


def load_python_panel(python_panel):
    """Load the Python panel into the pane."""
    try:
        python_panel.addToPane()
        logger.info("Juicer Render panel loaded successfully")
    except Exception as e:
        logger.error(f"Error loading Juicer Render panel: {e}")
        nuke.message(f"Failed to load Juicer Render panel:\n{str(e)}")


render_panel = TestPanel()
