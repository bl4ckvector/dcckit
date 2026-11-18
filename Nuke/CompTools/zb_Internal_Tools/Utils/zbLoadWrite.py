"""
LoadWrite - Foundry Nuke 16 Python Tool

This tool provides dual-mode media loading functionality:
1. Selected Nodes Mode:
   - Converts selected Write nodes into corresponding Read nodes.
   - Supports WriteGeo and WriteGeo2 (creating ReadGeo2/ReadGeo when available).
   - Supports DeepWrite (creating DeepRead when available).
   - Safely copies compatible settings (file path, frame range, colorspace, proxy,
     premult, raw) while strictly avoiding Write-only knobs.
   - For MOV and MP4 video containers, prompts the user once to select a starting
     frame (Original, 1000, or 1001) with dialog title 'Start at:' and configures the
     Read node's frame range and frame-number mapping accordingly.
   - Places the new reader node adjacent to the source writer node.
   - Allows creating multiple Read nodes for the same file.
   - When loaded media format differs from Nuke root format, adds a Reformat node
     next to the read node, offset to around -100 in Y axis.

2. Folder Scanning Mode:
   - When no nodes are selected, opens Nuke's native folder selection dialog.
   - Recursively traverses the chosen directory.
   - Detects image sequences by grouping files by directory, prefix, extension,
     and frame-number padding length.
   - Preserves actual first and last frame numbers from disk.
   - For MOV and MP4 video files, asks the user once to choose the starting frame
     (Original, 1000, or 1001) with dialog title 'Start at:' and applies the choice across all videos.
   - If the user cancels the start-frame dialog, skips video loading gracefully
     without creating broken nodes or crashing.
   - Does not prompt for image sequences or still images; preserves their actual ranges.
   - Also supports 3D geometry and deep image files where compatible reader
     classes are installed.
   - Allows creating multiple Read nodes for the same file.
   - When loaded media format differs from Nuke root format, adds a Reformat node
     next to the read node, offset to around -100 in Y axis.
   - Automatically arranges created nodes in a clean grid in the Node Graph.
   - Gracefully handles missing files, unsupported formats, and cancelled dialogs.
"""

import os
import sys
import re
import nuke


try:
    from PySide6 import QtWidgets, QtCore
except ImportError:
    try:
        from PySide2 import QtWidgets, QtCore
    except ImportError:
        QtWidgets = None
        QtCore = None

# ---------------------------------------------------------------------------
# Supported Media Format Definitions
# ---------------------------------------------------------------------------

# Single-file media containers (frame ranges MUST NOT be inferred from digits)
VIDEO_EXTENSIONS = {
    '.mov', '.mp4', '.m4v', '.mxf', '.avi', '.mkv',
    '.webm', '.r3d', '.braw', '.wmv', '.flv', '.ogg', '.ogv'
}

# Video extensions that trigger the start-frame selection dialog
VIDEO_PROMPT_EXTENSIONS = {'.mov', '.mp4'}

# Allowed starting frame choices for video containers
VIDEO_START_FRAME_CHOICES = ('Original', '1000', '1001')

# Image sequence / still formats supported by Nuke's standard Read node
IMAGE_EXTENSIONS = {
    '.exr', '.dpx', '.png', '.jpg', '.jpeg', '.tif', '.tiff',
    '.tga', '.bmp', '.cin', '.hdr', '.pic', '.sgi', '.iff',
    '.psd'
}

# 3D Geometry formats (handled by ReadGeo / ReadGeo2)
GEO_EXTENSIONS = {
    '.abc', '.fbx', '.obj', '.usd', '.usda', '.usdc', '.usdz'
}

# Deep image formats (handled by DeepRead)
DEEP_EXTENSIONS = {
    '.dtex'
}

# Supported reader node classes in Nuke
READER_NODE_CLASSES = ('Read', 'ReadGeo', 'ReadGeo2', 'DeepRead')

# Supported writer node classes in Nuke
WRITER_NODE_CLASSES = ('Write', 'WriteGeo', 'WriteGeo2', 'DeepWrite')


# ---------------------------------------------------------------------------
# Path & Sequence Helper Utilities
# ---------------------------------------------------------------------------

def normalize_media_path(path):
    """
    Normalizes a file path for duplicate comparison:
    - Standardizes sequence hash tokens (e.g., '####') to printf format ('%04d').
    - Converts backslashes to forward slashes.
    - Normalizes case on Windows platforms.
    """
    if not path:
        return ""
    p = path.strip()
    # Convert #### -> %04d, # -> %d
    p = re.sub(r'#+', lambda m: f"%0{len(m.group(0))}d" if len(m.group(0)) > 1 else "%d", p)
    p = os.path.normpath(p).replace('\\', '/')
    if sys.platform.startswith('win'):
        p = p.lower()
    return p


def standardize_sequence_path(path):
    """
    Converts sequence hash tokens (####) in a path to Nuke's standard %04d format.
    """
    if not path:
        return ""
    return re.sub(
        r'#+',
        lambda m: f"%0{len(m.group(0))}d" if len(m.group(0)) > 1 else "%d",
        path.strip()
    ).replace('\\', '/')


def resolve_sequence_on_disk(file_path):
    """
    Inspects disk for a file or sequence pattern to find actual first and last frames.
    
    Returns:
        (standardized_path, min_frame, max_frame)
        If no files or directory found, returns (standardized_path, None, None).
    """
    std_path = standardize_sequence_path(file_path)
    dir_name = os.path.dirname(std_path)
    base_name = os.path.basename(std_path)

    if not os.path.isdir(dir_name):
        return std_path, None, None

    # Search for printf frame pattern (%0Nd or %d)
    m = re.search(r'%(0(\d+))?d', base_name)
    if not m:
        # Not a formatted sequence pattern; check if single file exists
        if os.path.isfile(std_path):
            return std_path, 1, 1
        return std_path, None, None

    padding_str = m.group(2)
    padding = int(padding_str) if padding_str else 0
    prefix = base_name[:m.start()]
    suffix = base_name[m.end():]

    esc_prefix = re.escape(prefix)
    esc_suffix = re.escape(suffix)

    if padding > 0:
        file_regex = re.compile(rf'^{esc_prefix}(\d{{{padding}}}){esc_suffix}$')
    else:
        file_regex = re.compile(rf'^{esc_prefix}(\d+){esc_suffix}$')

    frames = []
    try:
        for fname in os.listdir(dir_name):
            match = file_regex.match(fname)
            if match:
                frames.append(int(match.group(1)))
    except Exception:
        pass

    if frames:
        return std_path, min(frames), max(frames)

    return std_path, None, None


def get_video_duration_from_disk(file_path):
    """
    Attempts to read container duration from MOV/MP4 header using pure Python struct parsing.
    Returns estimated frame count based on Nuke root fps (or 24.0), or None if unparseable.
    """
    if not os.path.isfile(file_path):
        return None
    try:
        import struct
        with open(file_path, 'rb') as f:
            while True:
                header = f.read(8)
                if len(header) < 8:
                    break
                size, atom_type = struct.unpack('>I4s', header)
                if size == 1:
                    hdr2 = f.read(8)
                    if len(hdr2) < 8:
                        break
                    size = struct.unpack('>Q', hdr2)[0] - 16
                elif size == 0:
                    break
                else:
                    size -= 8

                if size < 0:
                    break

                if atom_type == b'moov':
                    moov_data = f.read(min(size, 2 * 1024 * 1024))
                    pos = 0
                    while pos + 8 <= len(moov_data):
                        atom_sz, a_type = struct.unpack('>I4s', moov_data[pos:pos+8])
                        if atom_sz < 8 or pos + atom_sz > len(moov_data):
                            break
                        if a_type == b'mvhd':
                            payload = moov_data[pos+8:pos+atom_sz]
                            version = payload[0]
                            if version == 1 and len(payload) >= 32:
                                timescale, dur = struct.unpack('>IQ', payload[20:32])
                            elif version == 0 and len(payload) >= 20:
                                timescale, dur = struct.unpack('>II', payload[12:20])
                            else:
                                break
                            if timescale > 0 and dur > 0:
                                sec = dur / float(timescale)
                                fps = 24.0
                                if nuke and hasattr(nuke, 'root') and nuke.root() and nuke.root().knob('fps'):
                                    try:
                                        fps = float(nuke.root()['fps'].value())
                                    except Exception:
                                        pass
                                return max(1, int(round(sec * fps)))
                        pos += atom_sz
                    break
                else:
                    f.seek(size, 1)
    except Exception:
        pass
    return None


# ---------------------------------------------------------------------------
# Duplicate Detection & Dialogs
# ---------------------------------------------------------------------------

def get_existing_reader_paths():
    """
    Scans the current Nuke script and returns a set of normalized file paths
    from existing reader nodes (e.g., Read, ReadGeo, ReadGeo2, DeepRead).
    Explicitly excludes writer nodes (Write, WriteGeo, WriteGeo2, DeepWrite).
    """
    existing_paths = set()
    if not nuke:
        return existing_paths

    for node in nuke.allNodes():
        if node.Class() in READER_NODE_CLASSES and node.Class() not in WRITER_NODE_CLASSES:
            file_knob = node.knob('file')
            if file_knob:
                val = file_knob.value()
                if val:
                    norm = normalize_media_path(val)
                    if norm:
                        existing_paths.add(norm)
    return existing_paths


class StartAtDialog(QtWidgets.QDialog if QtWidgets else object):
    """
    Modal dialog displaying exactly 3 buttons: Original, 1000, 1001.
    Always focuses the center button ('1000').
    """
    def __init__(self, parent=None):
        super(StartAtDialog, self).__init__(parent)
        self.setWindowTitle("Start at:")
        self.choice = None
        self.setModal(True)

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(16)

        label = QtWidgets.QLabel("Choose starting frame for video file(s):")
        layout.addWidget(label)

        btn_layout = QtWidgets.QHBoxLayout()
        btn_layout.setSpacing(10)

        self.btn_orig = QtWidgets.QPushButton("Original")
        self.btn_1000 = QtWidgets.QPushButton("1000")
        self.btn_1001 = QtWidgets.QPushButton("1001")

        for btn in (self.btn_orig, self.btn_1000, self.btn_1001):
            btn.setMinimumWidth(80)
            btn.setMinimumHeight(28)

        # 3 buttons: original (left), 1000 (center), 1001 (right)
        btn_layout.addWidget(self.btn_orig)
        btn_layout.addWidget(self.btn_1000)
        btn_layout.addWidget(self.btn_1001)
        layout.addLayout(btn_layout)

        self.btn_orig.clicked.connect(lambda: self._select("Original"))
        self.btn_1000.clicked.connect(lambda: self._select("1000"))
        self.btn_1001.clicked.connect(lambda: self._select("1001"))

        # Default and keyboard focus on center button (1000)
        self.btn_1000.setDefault(True)
        self.btn_1000.setFocus()

    def showEvent(self, event):
        super(StartAtDialog, self).showEvent(event)
        self.btn_1000.setFocus()

    def _select(self, val):
        self.choice = val
        self.accept()


def prompt_video_start_frame():
    """
    Shows a dialog asking the user to choose the starting frame
    with 3 buttons: 'Original', '1000', '1001', with focus always on '1000'.
    
    Returns:
        str: 'Original', '1000', or '1001' if chosen.
        None: if the user cancelled the dialog.
    """
    if not QtWidgets:
        return 'Original'

    try:
        parent = QtWidgets.QApplication.activeWindow()
        dialog = StartAtDialog(parent)
        dialog.exec_() if hasattr(dialog, 'exec_') else dialog.exec()
        return dialog.choice
    except Exception as e:
        print(f"[LoadWrite] Error showing start frame dialog: {e}")
        return None


def pick_directory():
    """
    Prompts the user to select a directory using Nuke's native file/folder browser dialog.
    """
    if not nuke:
        return None

    try:
        chosen = nuke.getFilename("Select Folder to Scan Media", default="")
        if not chosen:
            return None
        chosen = os.path.abspath(chosen).replace('\\', '/')
        if os.path.isfile(chosen):
            chosen = os.path.dirname(chosen)
        if os.path.isdir(chosen):
            return chosen
    except Exception as e:
        print(f"[LoadWrite] Error opening native file/folder browser: {e}")

    return None


# ---------------------------------------------------------------------------
# Nuke Node Creation & Settings Copying
# ---------------------------------------------------------------------------

def get_reader_class_for_source(src_node):
    """
    Determines the appropriate reader node class for a source writer node.
    Verifies that the reader class is available in the current Nuke environment.
    """
    if not nuke:
        return None

    src_class = src_node.Class()
    if src_class == 'Write':
        return 'Read'
    elif src_class in ('WriteGeo', 'WriteGeo2'):
        if hasattr(nuke.nodes, 'ReadGeo2'):
            return 'ReadGeo2'
        elif hasattr(nuke.nodes, 'ReadGeo'):
            return 'ReadGeo'
        return None
    elif src_class == 'DeepWrite':
        if hasattr(nuke.nodes, 'DeepRead'):
            return 'DeepRead'
        return None
    return None


def create_reader_node(node_class):
    """
    Safely creates a node without opening its control panel and deselects
    existing nodes to prevent accidental automatic pipe connections.
    """
    if not nuke:
        return None

    for n in nuke.selectedNodes():
        n.setSelected(False)

    try:
        return nuke.createNode(node_class, inpanel=False)
    except Exception:
        if hasattr(nuke.nodes, node_class):
            constructor = getattr(nuke.nodes, node_class)
            return constructor()
        raise


def configure_video_reader(reader, file_path, start_frame, src_writer=None):
    """
    Configures a Read node for a video container (.mov, .mp4) with the chosen start frame:
    - Sets the file path (using fromUserText if available to trigger container evaluation).
    - Determines source duration from container metadata, source writer, or disk file.
    - Preserves native container frame range in both first/last and origfirst/origlast (e.g. 1 to 70)
      to prevent Nuke's container decoder from clamping lookups and failing with 'out of frame range'.
    - Sets frame-number mapping (frame_mode = 'start at', frame = start_frame) to map
      timeline playhead frames to the container's native frames (e.g. 1000 -> 1, 1069 -> 70).
    """
    # 1. Set file path
    file_knob = reader.knob('file')
    if file_knob:
        if hasattr(file_knob, 'fromUserText'):
            try:
                file_knob.fromUserText(file_path)
            except Exception:
                file_knob.setValue(file_path)
        else:
            file_knob.setValue(file_path)

    # 2. Determine container duration
    orig_first = int(reader['origfirst'].value()) if reader.knob('origfirst') else 1
    orig_last = int(reader['origlast'].value()) if reader.knob('origlast') else 1
    duration = orig_last - orig_first + 1

    if duration <= 1:
        # Check source writer if available
        if src_writer:
            if src_writer.knob('use_limit') and src_writer['use_limit'].value():
                w_first = int(src_writer['first'].value())
                w_last = int(src_writer['last'].value())
                if w_last >= w_first:
                    duration = w_last - w_first + 1
            elif src_writer.knob('first') and src_writer.knob('last'):
                w_first = int(src_writer['first'].value())
                w_last = int(src_writer['last'].value())
                if w_last > w_first:
                    duration = w_last - w_first + 1

    if duration <= 1:
        # Check if reader['last'] has a valid range
        if reader.knob('last') and reader.knob('first'):
            l_val = int(reader['last'].value())
            f_val = int(reader['first'].value())
            if l_val > f_val:
                duration = l_val - f_val + 1

    if duration <= 1 and os.path.isfile(file_path):
        disk_dur = get_video_duration_from_disk(file_path)
        if disk_dur and disk_dur > 1:
            duration = disk_dur

    duration = max(1, duration)

    # 3. Preserve original native media range in origfirst/origlast (e.g. 1 to duration)
    # Do NOT set origfirst/origlast to start_frame, as that breaks Nuke's container frame lookups.
    native_first = orig_first
    native_last = orig_first + duration - 1

    if reader.knob('origfirst'):
        try:
            reader['origfirst'].setValue(native_first)
        except Exception:
            pass
    if reader.knob('origlast'):
        try:
            reader['origlast'].setValue(native_last)
        except Exception:
            pass

    # 4. Set valid source frame range (first, last)
    # CRITICAL NUKE 16 BEHAVIOR:
    # In Nuke's C++ Read node architecture for container formats (MOV, MP4),
    # the 'first' and 'last' knobs define the valid bounds of the source frames
    # requested from the underlying decoder (e.g. mov64Reader).
    # Setting 'first' to a timeline frame like 1000 causes Nuke's evaluation pipeline
    # to clamp the source frame lookup to >= 1000, which causes mov64Reader to fail
    # with "out of frame range" because the video only contains frames 1 to duration.
    # Therefore, 'first' and 'last' MUST remain at the native container range
    # (native_first to native_last, e.g. 1 to 70).
    if reader.knob('first'):
        try:
            reader['first'].setValue(native_first)
        except Exception:
            pass
    if reader.knob('last'):
        try:
            reader['last'].setValue(native_last)
        except Exception:
            pass

    # Ensure before/after behavior holds the boundary frames gracefully
    if reader.knob('before'):
        try:
            reader['before'].setValue('hold')
        except Exception:
            pass
    if reader.knob('after'):
        try:
            reader['after'].setValue('hold')
        except Exception:
            pass

    # 5. Set frame-number mapping based on start_frame choice
    choice_str = str(start_frame).strip().lower() if start_frame is not None else 'original'
    if choice_str == 'original':
        # Preserve video's native/original frame mapping
        if reader.knob('frame_mode'):
            try:
                reader['frame_mode'].setValue('expression')
            except Exception:
                pass
        if reader.knob('frame'):
            try:
                reader['frame'].setValue('')
            except Exception:
                pass
    else:
        # 1000 or 1001: map video to the selected timeline start frame
        target_frame = str(start_frame)
        if reader.knob('frame_mode'):
            fm_knob = reader.knob('frame_mode')
            mode_set = False
            try:
                enum_values = fm_knob.values() if hasattr(fm_knob, 'values') and callable(fm_knob.values) else []
                if 'start at' in enum_values:
                    fm_knob.setValue('start at')
                    mode_set = True
                elif 'startat' in enum_values:
                    fm_knob.setValue('startat')
                    mode_set = True
                elif len(enum_values) > 1:
                    fm_knob.setValue(1)
                    mode_set = True
            except Exception:
                pass

            if not mode_set:
                try:
                    fm_knob.setValue('start at')
                    mode_set = True
                except Exception:
                    try:
                        fm_knob.setValue(1)
                        mode_set = True
                    except Exception:
                        pass

            if reader.knob('frame'):
                current_mode = ""
                try:
                    current_mode = str(fm_knob.value()).lower()
                except Exception:
                    pass

                if "start" in current_mode or mode_set:
                    reader['frame'].setValue(target_frame)
                else:
                    # Fallback expression mode
                    try:
                        offset = int(target_frame) - native_first
                        if offset > 0:
                            reader['frame'].setValue(f"frame-{offset}")
                        elif offset < 0:
                            reader['frame'].setValue(f"frame+{-offset}")
                        else:
                            reader['frame'].setValue("frame")
                    except Exception:
                        reader['frame'].setValue(target_frame)
        elif reader.knob('frame'):
            reader['frame'].setValue(target_frame)


def copy_compatible_knobs(src_node, dst_node):
    """
    Copies compatible settings from source writer to destination reader.
    Strictly avoids copying Write-only knobs (channels, file_type, render_order,
    callbacks, format-specific compression knobs, etc.).
    """
    # 1. Colorspace
    if src_node.knob('colorspace') and dst_node.knob('colorspace'):
        val = src_node['colorspace'].value()
        if val and val != 'default':
            try:
                dst_node['colorspace'].setValue(val)
            except Exception:
                pass

    # 2. Proxy path
    if src_node.knob('proxy') and dst_node.knob('proxy'):
        val = src_node['proxy'].value()
        if val:
            try:
                dst_node['proxy'].setValue(val)
            except Exception:
                pass

    # 3. Premult and Raw
    for knob_name in ('raw', 'premult'):
        if src_node.knob(knob_name) and dst_node.knob(knob_name):
            try:
                dst_node[knob_name].setValue(src_node[knob_name].value())
            except Exception:
                pass


def formats_match(fmt1, fmt2):
    """
    Checks if two Nuke Format objects match in resolution and pixel aspect ratio.
    Returns True if they match, False if they differ.
    """
    if not fmt1 or not fmt2:
        return True
    try:
        if fmt1.width() <= 0 or fmt1.height() <= 0:
            return True
        if fmt2.width() <= 0 or fmt2.height() <= 0:
            return True
        w_match = (fmt1.width() == fmt2.width())
        h_match = (fmt1.height() == fmt2.height())
        par_match = abs(fmt1.pixelAspect() - fmt2.pixelAspect()) < 0.0001
        return w_match and h_match and par_match
    except Exception:
        return True


def check_and_add_reformat(reader):
    """
    Checks if the reader node's format differs from the Nuke root format.
    If it differs, creates and attaches a Reformat node configured to match the root format.
    Positions the Reformat node next to the reader node, offset to around -100 in Y axis.
    Returns the created Reformat node, or None if formats match or node is unsupported.
    """
    if not nuke or not reader:
        return None

    # Only 2D image readers (Read) have image stream formats that can be reformatted with Reformat
    if reader.Class() != 'Read':
        return None

    try:
        reader_format = reader.format()
        root_format = nuke.root().format()
    except Exception:
        return None

    if formats_match(reader_format, root_format):
        return None

    try:
        for n in nuke.selectedNodes():
            n.setSelected(False)

        reformat = nuke.createNode('Reformat', inpanel=False)
        reformat.setInput(0, reader)

        if reformat.knob('type'):
            reformat['type'].setValue('to format')

        if reformat.knob('format'):
            if root_format.name():
                try:
                    reformat['format'].setValue(root_format.name())
                except Exception:
                    reformat['format'].setValue(nuke.root()['format'].value())
            else:
                reformat['format'].setValue(nuke.root()['format'].value())

        reformat.setXpos(reader.xpos())
        reformat.setYpos(reader.ypos() + 100)
        return reformat
    except Exception as e:
        print(f"[LoadWrite] Error creating Reformat node for '{reader.name()}': {e}")
        return None


def arrange_nodes_in_grid(nodes, columns=5, x_spacing=250, y_spacing=200):
    """
    Arranges a collection of nodes in a neat grid in the Node Graph.
    Positions downstream Reformat nodes next to their attached reader nodes,
    offset to around -100 in Y axis.
    Positions the grid below existing nodes if present.
    """
    if not nodes or not nuke:
        return

    other_nodes = [n for n in nuke.allNodes() if n not in nodes]
    if other_nodes:
        min_x = min(n.xpos() for n in other_nodes)
        max_y = max(n.ypos() for n in other_nodes)
        start_x = min_x
        start_y = max_y + 150
    else:
        start_x = 0
        start_y = 0

    # Separate primary nodes from attached downstream reformats
    primary_nodes = []
    attached_reformats = {}
    for n in nodes:
        if n.Class() == 'Reformat' and n.input(0) and n.input(0) in nodes:
            attached_reformats[n.input(0)] = n
        else:
            primary_nodes.append(n)

    for idx, node in enumerate(primary_nodes):
        col = idx % columns
        row = idx // columns
        node.setXpos(start_x + col * x_spacing)
        node.setYpos(start_y + row * y_spacing)

        if node in attached_reformats:
            rf = attached_reformats[node]
            rf.setXpos(node.xpos())
            rf.setYpos(node.ypos() + 100)


# ---------------------------------------------------------------------------
# Mode 1: Selected Nodes Processing
# ---------------------------------------------------------------------------

def process_selected_nodes():
    """
    Processes selected Write, WriteGeo, and DeepWrite nodes:
    - Instantiates corresponding reader nodes.
    - Copies output file path and compatible settings.
    - Preserves actual frame ranges from disk or fallback to node/project ranges.
    - For MOV/MP4 videos, prompts for start frame (Original/1000/1001) once and retimes properly.
    - Positions new reader node beside each source node.
    - Allows creating multiple Read nodes for the same file.
    - Adds a Reformat node configured to root format if loaded media format differs from root.
    """
    selected = nuke.selectedNodes()
    writer_nodes = [n for n in selected if n.Class() in WRITER_NODE_CLASSES]

    if not writer_nodes:
        nuke.message(
            "No supported Write nodes selected.\n\n"
            "Please select Write, WriteGeo, or DeepWrite nodes, "
            "or deselect all nodes to scan a folder."
        )
        return []

    created_nodes = []

    # Pre-check for any MOV/MP4 video candidates to ask dialog only once
    has_video_candidates = False
    for src in writer_nodes:
        target_class = get_reader_class_for_source(src)
        if not target_class:
            continue
        file_knob = src.knob('file')
        if not file_knob or not file_knob.value().strip():
            continue
        raw_path = file_knob.value().strip()
        ext_lower = os.path.splitext(raw_path)[1].lower()
        if ext_lower in VIDEO_PROMPT_EXTENSIONS:
            has_video_candidates = True
            break

    video_start_frame = None
    video_loading_cancelled = False
    if has_video_candidates:
        video_start_frame = prompt_video_start_frame()
        if video_start_frame is None:
            video_loading_cancelled = True
            print("[LoadWrite] Video start-frame selection cancelled. Skipping MOV/MP4 video files.")

    for src in writer_nodes:
        src_class = src.Class()
        target_class = get_reader_class_for_source(src)

        if not target_class:
            print(
                f"[LoadWrite] Appropriate reader class for {src_class} "
                f"('{src.name()}') is not available in this Nuke installation. Skipping."
            )
            continue

        file_knob = src.knob('file')
        if not file_knob or not file_knob.value().strip():
            print(f"[LoadWrite] Node '{src.name()}' has an empty file path. Skipping.")
            continue

        raw_path = file_knob.value().strip()

        # Inspect disk for sequence frame range
        std_path, disk_first, disk_last = resolve_sequence_on_disk(raw_path)

        ext_lower = os.path.splitext(raw_path)[1].lower()
        is_prompt_video = ext_lower in VIDEO_PROMPT_EXTENSIONS

        if is_prompt_video and video_loading_cancelled:
            print(f"[LoadWrite] Skipping video '{src.name()}' ({raw_path}) because start-frame dialog was cancelled.")
            continue

        try:
            reader = create_reader_node(target_class)

            if is_prompt_video:
                configure_video_reader(reader, std_path, video_start_frame, src_writer=src)
            else:
                reader['file'].setValue(std_path)

                # Frame range handling for Read and DeepRead (excluding video containers)
                if target_class in ('Read', 'DeepRead') and ext_lower not in VIDEO_EXTENSIONS:
                    if disk_first is not None and disk_last is not None:
                        first_frame = disk_first
                        last_frame = disk_last
                    elif src.knob('use_limit') and src['use_limit'].value():
                        first_frame = int(src['first'].value())
                        last_frame = int(src['last'].value())
                    else:
                        first_frame = int(nuke.root()['first_frame'].value())
                        last_frame = int(nuke.root()['last_frame'].value())

                    reader['first'].setValue(first_frame)
                    reader['last'].setValue(last_frame)
                    if reader.knob('origfirst'):
                        reader['origfirst'].setValue(first_frame)
                    if reader.knob('origlast'):
                        reader['origlast'].setValue(last_frame)

            # Copy compatible settings
            copy_compatible_knobs(src, reader)

            # Position beside source node
            reader.setXpos(src.xpos() )
            reader.setYpos(src.ypos() + 150)

            created_nodes.append(reader)
            print(f"[LoadWrite] Created {target_class} '{reader.name()}' from {src.name()}.")

            # Check and add Reformat node if loaded media format differs from Nuke root format
            reformat = check_and_add_reformat(reader)
            if reformat:
                created_nodes.append(reformat)
                print(f"[LoadWrite] Added Reformat '{reformat.name()}' to match root format for '{reader.name()}'.")

        except Exception as e:
            print(f"[LoadWrite] Error creating reader for '{src.name()}': {e}")

    if created_nodes:
        for n in created_nodes:
            n.setSelected(True)

    return created_nodes


# ---------------------------------------------------------------------------
# Mode 2: Recursive Folder Scanning & Sequence Detection
# ---------------------------------------------------------------------------

def scan_directory_for_media(folder_path):
    """
    Recursively scans folder_path:
    - Groups image sequence files by directory, prefix, extension, and padding length.
    - Identifies min and max frame numbers on disk.
    - Handles single-file media (MOV, MP4, etc.) separately without inferring frame ranges.
    - Groups geometry files and deep files.
    """
    sequences = []
    single_files = []
    geo_files = []
    deep_files = []

    for root_dir, dirs, files in os.walk(folder_path):
        # Skip hidden directories (.git, .thumbnails, etc.)
        dirs[:] = [d for d in dirs if not d.startswith('.')]
        dirs.sort()
        files.sort()

        norm_root = root_dir.replace('\\', '/')
        image_groups = {}
        stills = []

        for fname in files:
            if fname.startswith('.'):
                continue

            stem, ext = os.path.splitext(fname)
            ext_lower = ext.lower()

            if ext_lower in VIDEO_EXTENSIONS:
                # Video file: do not infer frame range from digits in filename
                single_files.append({
                    'type': 'video',
                    'path': f"{norm_root}/{fname}",
                    'ext': ext_lower
                })
            elif ext_lower in GEO_EXTENSIONS:
                geo_files.append({
                    'type': 'geo',
                    'path': f"{norm_root}/{fname}",
                    'ext': ext_lower
                })
            elif ext_lower in DEEP_EXTENSIONS:
                deep_files.append({
                    'type': 'deep',
                    'path': f"{norm_root}/{fname}",
                    'ext': ext_lower
                })
            elif ext_lower in IMAGE_EXTENSIONS:
                # Detect trailing frame numbers at the end of the stem
                match = re.match(r'^(.*?)(\d+)$', stem)
                if match:
                    prefix = match.group(1)
                    frame_str = match.group(2)
                    frame_num = int(frame_str)
                    padding = len(frame_str)
                    group_key = (prefix, ext_lower, padding)
                    if group_key not in image_groups:
                        image_groups[group_key] = []
                    image_groups[group_key].append((frame_num, fname))
                else:
                    stills.append(f"{norm_root}/{fname}")

        # Process grouped image sequences
        for (prefix, ext_lower, padding), entries in image_groups.items():
            frames = [e[0] for e in entries]
            min_frame = min(frames)
            max_frame = max(frames)
            count = len(entries)

            if count > 1:
                pattern = f"{norm_root}/{prefix}%0{padding}d{ext_lower}"
                sequences.append({
                    'type': 'sequence',
                    'pattern': pattern,
                    'ext': ext_lower,
                    'first': min_frame,
                    'last': max_frame,
                    'count': count
                })
            else:
                single_fname = entries[0][1]
                single_path = f"{norm_root}/{single_fname}"
                # If padding >= 2 and preceded by standard separator or standard VFX format,
                # treat as a single-frame sequence
                if padding >= 2 and (prefix.endswith(('.', '_', '-')) or ext_lower in ('.exr', '.dpx', '.cin')):
                    pattern = f"{norm_root}/{prefix}%0{padding}d{ext_lower}"
                    sequences.append({
                        'type': 'sequence',
                        'pattern': pattern,
                        'ext': ext_lower,
                        'first': min_frame,
                        'last': max_frame,
                        'count': 1
                    })
                else:
                    stills.append(single_path)

        for still_path in stills:
            single_files.append({
                'type': 'still',
                'path': still_path,
                'ext': os.path.splitext(still_path)[1].lower()
            })

    return sequences, single_files, geo_files, deep_files


def process_scanned_folder():
    """
    Opens folder picker, scans folder recursively, creates reader nodes for
    discovered media, allows creating multiple reads, and arranges nodes in a grid.
    For MOV/MP4 videos, asks once for starting frame (Original/1000/1001) and retimes properly.
    When loaded media format differs from root format, adds a Reformat node configured to root.
    """
    folder = pick_directory()
    if not folder:
        print("[LoadWrite] Folder selection cancelled.")
        return []

    if not os.path.isdir(folder):
        nuke.message(f"Selected folder does not exist:\n{folder}")
        return []

    sequences, single_files, geo_files, deep_files = scan_directory_for_media(folder)
    total_found = len(sequences) + len(single_files) + len(geo_files) + len(deep_files)

    if total_found == 0:
        nuke.message(f"No supported media files found in:\n{folder}")
        return []

    created_nodes = []

    # Pre-check for any MOV/MP4 video candidates to prompt only once
    has_video_candidates = any(
        item['type'] == 'video' and
        item['ext'] in VIDEO_PROMPT_EXTENSIONS
        for item in single_files
    )

    video_start_frame = None
    video_loading_cancelled = False
    if has_video_candidates:
        video_start_frame = prompt_video_start_frame()
        if video_start_frame is None:
            video_loading_cancelled = True
            print("[LoadWrite] Video start-frame selection cancelled. Skipping MOV/MP4 video files.")

    # 1. Image Sequences
    for seq in sequences:
        try:
            reader = create_reader_node('Read')
            reader['file'].setValue(seq['pattern'])
            reader['first'].setValue(seq['first'])
            reader['last'].setValue(seq['last'])
            if reader.knob('origfirst'):
                reader['origfirst'].setValue(seq['first'])
            if reader.knob('origlast'):
                reader['origlast'].setValue(seq['last'])
            created_nodes.append(reader)

            reformat = check_and_add_reformat(reader)
            if reformat:
                created_nodes.append(reformat)
        except Exception as e:
            print(f"[LoadWrite] Error loading sequence '{seq['pattern']}': {e}")

    # 2. Single-file Media (MOV, MP4, other videos, and Still images)
    for item in single_files:
        is_prompt_video = (item['type'] == 'video' and item['ext'] in VIDEO_PROMPT_EXTENSIONS)
        if is_prompt_video and video_loading_cancelled:
            print(f"[LoadWrite] Skipping video '{item['path']}' (start-frame dialog cancelled).")
            continue

        try:
            reader = create_reader_node('Read')
            if is_prompt_video:
                configure_video_reader(reader, item['path'], video_start_frame)
            elif item['type'] == 'still':
                reader['file'].setValue(item['path'])
                if reader.knob('first') and reader.knob('last'):
                    reader['first'].setValue(1)
                    reader['last'].setValue(1)
                if reader.knob('origfirst') and reader.knob('origlast'):
                    reader['origfirst'].setValue(1)
                    reader['origlast'].setValue(1)
            else:
                # Other video files (e.g. .mxf, .avi): keep default duration behavior
                reader['file'].setValue(item['path'])

            created_nodes.append(reader)

            reformat = check_and_add_reformat(reader)
            if reformat:
                created_nodes.append(reformat)
        except Exception as e:
            print(f"[LoadWrite] Error loading media '{item['path']}': {e}")

    # 3. 3D Geometry Files
    if geo_files:
        geo_class = None
        if hasattr(nuke.nodes, 'ReadGeo2'):
            geo_class = 'ReadGeo2'
        elif hasattr(nuke.nodes, 'ReadGeo'):
            geo_class = 'ReadGeo'

        if geo_class:
            for item in geo_files:
                try:
                    reader = create_reader_node(geo_class)
                    reader['file'].setValue(item['path'])
                    created_nodes.append(reader)
                except Exception as e:
                    print(f"[LoadWrite] Error loading geometry '{item['path']}': {e}")
        else:
            print("[LoadWrite] Neither ReadGeo2 nor ReadGeo is available. Geometry files were skipped.")

    # 4. Deep Image Files
    if deep_files:
        if hasattr(nuke.nodes, 'DeepRead'):
            for item in deep_files:
                try:
                    reader = create_reader_node('DeepRead')
                    reader['file'].setValue(item['path'])
                    created_nodes.append(reader)
                except Exception as e:
                    print(f"[LoadWrite] Error loading deep file '{item['path']}': {e}")
        else:
            print("[LoadWrite] DeepRead is not available. Deep files were skipped.")

    # Arrange in a clean grid in DAG
    if created_nodes:
        arrange_nodes_in_grid(created_nodes)
        for n in created_nodes:
            n.setSelected(True)
        print(f"[LoadWrite] Successfully created {len(created_nodes)} nodes from {folder}.")
    else:
        print(f"[LoadWrite] No nodes created from {folder}.")

    return created_nodes


# ---------------------------------------------------------------------------
# Main Tool Dispatcher
# ---------------------------------------------------------------------------

def load_write():
    """
    Main entry point for LoadWrite tool.
    - If nodes are selected: processes selected Write/WriteGeo/DeepWrite nodes.
    - If no nodes are selected: opens folder picker and scans for media.
    """
    if not nuke:
        print("[LoadWrite] Error: Nuke module is not available. This tool must be run inside Foundry Nuke.")
        return []

    selected = nuke.selectedNodes()
    if selected:
        return process_selected_nodes()
    else:
        return process_scanned_folder()


# Convenience alias
main = load_write

if __name__ == '__main__':
    load_write()