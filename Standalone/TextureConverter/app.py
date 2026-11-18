import os
import sys

# The embedded Metal python is an *embeddable* distribution whose ._pth
# suppresses the implicit script-dir / PYTHONPATH entries, so `from func import
# converter` cannot resolve on its own. Putting this file's own directory on
# sys.path makes the launch work under any python (embedded, system, or hython).
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# The embedded Metal python on the share — the only interpreter here that has
# OpenImageIO installed. Artists' machines have a bare system python and no
# internet, so `pip install OpenImageIO` is not an option for them.
STUDIO_PYTHON = r"Q:\METAL\softwares\ProgramFiles\python\python.exe"
_RELAUNCH_FLAG = "TEXTURECONVERTER_RELAUNCHED"


def _relaunch_under_studio_python(exc):
    """Hand over to the studio python when this one cannot import OpenImageIO.

    Artists launch the deployed copy by typing `python app.py` in the tool
    folder, which picks up whatever python is on PATH — usually one without
    OpenImageIO. Rather than dying on a raw ModuleNotFoundError they cannot act
    on offline, re-exec once under the interpreter that does have it. The env
    flag guards against a relaunch loop if that python is broken too.
    """
    import subprocess

    already_tried = os.environ.get(_RELAUNCH_FLAG) == "1"
    is_studio = os.path.normcase(sys.executable) == os.path.normcase(STUDIO_PYTHON)
    if not already_tried and not is_studio and os.path.exists(STUDIO_PYTHON):
        print(f"[TextureConverter] {sys.executable} has no OpenImageIO ({exc}).")
        print(f"[TextureConverter] Relaunching with {STUDIO_PYTHON} ...", flush=True)
        env = dict(os.environ)
        env[_RELAUNCH_FLAG] = "1"
        raise SystemExit(
            subprocess.call(
                [STUDIO_PYTHON, os.path.abspath(__file__)] + sys.argv[1:], env=env
            )
        )
    raise SystemExit(
        f"[TextureConverter] ERROR: {exc}\n"
        f"  interpreter: {sys.executable}\n"
        f"  This tool needs OpenImageIO, which is installed in the embedded Metal\n"
        f"  python at {STUDIO_PYTHON}\n"
        f"  (not found or already tried). Launch the tool with run_ui.bat, or run\n"
        f"  the standalone conv.exe from Q:\\METAL\\softwares\\Launchers instead."
    )


# IMPORTANT: this import must stay ABOVE every PySide6 import.
# `func.converter` imports OpenImageIO, whose DLLs need the system MSVC runtime
# (MSVCP140.dll 14.4x). shiboken6 ships its own MSVCP140.dll 14.29, so if PySide6
# is imported first Windows binds OpenImageIO to that stale copy and the process
# dies with an access violation on the first ImageBuf read — a hard crash with no
# Python traceback. Importing OpenImageIO first makes System32's newer runtime win,
# which PySide6 then happily reuses.
try:
    from func import converter
except ImportError as _exc:
    _relaunch_under_studio_python(_exc)

from PySide6.QtWidgets import QApplication, QMainWindow, QWidget, QAbstractItemView, QMenu
from PySide6.QtUiTools import QUiLoader
from PySide6.QtCore import QFile, QAbstractListModel, Qt, QModelIndex, QMimeData, QTextStream
from PySide6.QtGui import QIcon, QDragEnterEvent, QDropEvent, QPalette, QColor
import time
import threading
import traceback
from pathlib import Path
from PySide6.QtWidgets import QTreeWidgetItem
from PySide6.QtWidgets import QFileDialog
from collections import Counter
from PySide6.QtCore import QRunnable, QThreadPool, Signal, QObject
from ui import Ui_Main  # Assuming a Ui_Main class generated from ui/main.ui file

__version__ = "1.1.0"

ROOT_PATH = Path(__file__).parent
SUPPORTED_FORMATS = [
    "EXR", "TEX", "PNG", "JPEG", "JPG", "BMP", "TIFF", "TIF", "HDR", "HDRI", "CR2", "CR3",
]

# Formats this tool can read but not write. They still belong in
# SUPPORTED_FORMATS so the file dialog, the drop handler and the tree accept
# them -- they are only stripped out of the output combo.
INPUT_ONLY_FORMATS = ["HDR", "HDRI", "CR2", "CR3"]


def _fmt_time(seconds: float) -> str:
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = seconds % 60
    return f"{h:02d}:{m:02d}:{s:05.2f}"

class ImageConverterWindow(QWidget):
    def __init__(self):
        super().__init__()
        # Load the UI
        self.ui = Ui_Main()
        self.ui.setupUi(self)

        self.txmake_path = self._get_txmake_path()
        self.rawtoaces_path = self._get_rawtoaces_path()

        # Initialize the UI
        self._init_ui()

    def _init_ui(self):
        # Hiding Elements
        self.ui.settingsButton.hide()
        self.ui.progressBar.hide()

        # Applying stylesheet from ui/style.qss
        style_file = QFile(":/style/style")
        style_file.open(QFile.ReadOnly  | QFile.Text)
        self.setStyleSheet(bytes(style_file.readAll()).decode("utf-8"))
        style_file.close()

        # Adding items to combo box
        if self.txmake_path:
            self.ui.formatsCombo.addItems(SUPPORTED_FORMATS)
        else:
            self.ui.formatsCombo.addItems([fmt for fmt in SUPPORTED_FORMATS if fmt != "TEX"])
        # Read-only formats: valid as input, never offered as an output.
        for fmt in INPUT_ONLY_FORMATS:
            index = self.ui.formatsCombo.findText(fmt)
            if index != -1:
                self.ui.formatsCombo.removeItem(index)

        self.ui.bitsCombo.addItems([
            "32 bit",
            "16 bit"
        ])
        self.ui.compressionCombo.addItems([
            "zip", "rle", "zips", "piz", "pxr24", "b44", "b44a", "dwaa", "dwab", "none"
        ])

        # show the info bar if txmake is not found
        if not self.txmake_path:
            self.ui.infoBar.show()
            self.ui.infoLabel.setText("Pixar Renderman not found. Set RMANTREE to enable *.TEX format support.")

        # Connecting signals to slots
        self.ui.addButton.clicked.connect(self._on_add_button_clicked)
        self.ui.clearButton.clicked.connect(self._clear_all)
        self.ui.formatsCombo.currentIndexChanged.connect(
            lambda: self.ui.bitsCombo.setVisible(self.ui.formatsCombo.currentText() == "EXR")
        )
        self.ui.outButton.clicked.connect(self._browse_output_folder)
        self.ui.runButton.clicked.connect(self._on_run_button_clicked)
        self.ui.closeInfoButton.clicked.connect(self.ui.infoBar.hide)

        self._clear_all()

    # When user drops supported files or folders onto the tree view, this method will be called
    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            urls = event.mimeData().urls()
            # Accept if any url is a supported file or a directory
            if any(
                url.isLocalFile() and (
                    Path(url.toLocalFile()).suffix[1:].upper() in SUPPORTED_FORMATS or
                    Path(url.toLocalFile()).is_dir()
                )
                for url in urls
            ):
                event.acceptProposedAction()
            else:
                event.ignore()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent):
        if event.mimeData().hasUrls():
            urls = event.mimeData().urls()
            files_to_add = []
            for url in urls:
                if url.isLocalFile():
                    path = Path(url.toLocalFile())
                    if path.is_dir():
                        # Add all supported images in the folder (non-recursive)
                        for file in path.iterdir():
                            if file.is_file() and file.suffix[1:].upper() in SUPPORTED_FORMATS:
                                files_to_add.append(file)
                    elif path.suffix[1:].upper() in SUPPORTED_FORMATS:
                        files_to_add.append(path)

            if files_to_add:
                self._add_files_to_treeview(files_to_add)
            event.acceptProposedAction()
        else:
            event.ignore()

    def _get_txmake_path(self):
        txmake = converter._resolve_txmake()
        if not txmake:
            print("Pixar Renderman not found. Set RMANTREE environment variable if needed.")
        return txmake

    def _get_rawtoaces_path(self):
        """rawtoaces demosaics .cr2/.cr3; without it those inputs cannot be read."""
        rawtoaces = converter._resolve_rawtoaces()
        if not rawtoaces:
            print("rawtoaces not found. Set RAWTOACES environment variable if needed.")
        return rawtoaces

    def _on_add_button_clicked(self):
        menu = QMenu(self)
        menu.addAction("Add Files…", self._add_files_dialog)
        menu.addAction("Add Folder / Sequence…", self._add_folder_dialog)
        menu.exec(self.ui.addButton.mapToGlobal(self.ui.addButton.rect().bottomLeft()))

    def _add_files_dialog(self):
        exts = " ".join(f"*.{f.lower()}" for f in SUPPORTED_FORMATS)
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Select Images",
            str(ROOT_PATH),
            f"Images ({exts})"
        )
        files_to_add = [
            Path(p) for p in files
            if Path(p).is_file() and Path(p).suffix[1:].upper() in SUPPORTED_FORMATS
        ]
        if files_to_add:
            self._add_files_to_treeview(files_to_add)

    def _add_folder_dialog(self):
        folder = QFileDialog.getExistingDirectory(self, "Select Folder / Sequence")
        if folder:
            files_to_add = [
                f for f in sorted(Path(folder).iterdir())
                if f.is_file() and f.suffix[1:].upper() in SUPPORTED_FORMATS
            ]
            if files_to_add:
                self._add_files_to_treeview(files_to_add)

    def _add_files_to_treeview(self, files):
        tree = self.ui.treeWidget
        self.ui.treeWidget.setStyleSheet("QTreeWidget {background-image: url({none});}")
        if files:
            # Enable elements
            self.ui.runButton.setEnabled(True)
            self.ui.clearButton.setEnabled(True)

        # Setting input path as output path if its empty
        if not self.ui.outPathLine.text():
            first_file = files[0]
            if first_file.is_file():
                self.ui.outPathLine.setText(str(first_file.parent))

        # If first time, set up columns
        if tree.columnCount() < 3:
            tree.setColumnCount(3)
            tree.setHeaderLabels(["NAME", "FORMAT", "SIZE"])
            # Set the name column width larger by default
            tree.setColumnWidth(0, 300)  # Adjust 300 to your preferred width
        icon = QIcon(":/icons/image")
        for file in files:
            name = file.name
            fmt = file.suffix[1:].upper()
            file_size = file.stat().st_size
            if file_size >= 1024 * 1024:
                size = f"{file_size / (1024 * 1024):.2f} MB"
            else:
                size = f"{file_size // 1024} KB"
            item = QTreeWidgetItem([name, fmt, size])
            item.setIcon(0, icon)
            item.setData(0, Qt.UserRole, str(file))  # Store full file path
            tree.addTopLevelItem(item)

    def _clear_all(self):
        tree = self.ui.treeWidget
        tree.clear()
        tree.setColumnCount(0)
        tree.setHeaderLabels([])
        # Set placeholder image as background to listView
        placeholder_image_path = ":/icons/placeholder"
        self.ui.treeWidget.setStyleSheet(f"""
                QTreeWidget {{
                    background-image: url({placeholder_image_path});
                    background-repeat: no-repeat;
                    background-position: center;
                    border: 2px dashed #3c3c3c;
                }}
            """)
        # Disabling elements
        self.ui.runButton.setEnabled(False)
        self.ui.clearButton.setEnabled(False)
        # Clear output path
        self.ui.outPathLine.clear()

    def _browse_output_folder(self):
        output_folder = QFileDialog.getExistingDirectory(
            self,
            "Select Output Folder")
        if output_folder:
            self.ui.outPathLine.setText(output_folder)

    def _get_input_format(self):
        """Determine the input format based on the files in the tree view."""
        formats = []
        tree = self.ui.treeWidget
        for i in range(tree.topLevelItemCount()):
            item = tree.topLevelItem(i)
            if item:
                fmt = item.text(1)
                formats.append(fmt)
        if formats:
            input_format = Counter(formats).most_common(1)[0][0]
        else:
            input_format = None

        return input_format
    
    def _on_run_button_clicked(self):
        """Run the conversion based on selected input and output formats."""
        # Gather output format and bits
        out_format = self.ui.formatsCombo.currentText()
        in_format = self._get_input_format()
        out_bits = self.ui.bitsCombo.currentText() if out_format == "EXR" else None
        # TEX is written by txmake, which takes the same EXR compression names.
        # Leaving it out here is what made every published .tex uncompressed.
        out_compression = (
            self.ui.compressionCombo.currentText()
            if out_format in ("EXR", "TEX")
            else None
        )
        output_folder = f"{self.ui.outPathLine.text()}/{out_format}/"

        # Checks
        if in_format and not self.txmake_path and "HDR" in in_format:
            self.ui.infoBar.show()
            self.ui.infoLabel.setText("Pixar Renderman not found. Set RMANTREE to enable *.HDR/ *.HDRI support.")
            return

        if in_format in ("CR2", "CR3") and not self.rawtoaces_path:
            self.ui.infoBar.show()
            self.ui.infoLabel.setText("rawtoaces not found. Set RAWTOACES to enable *.CR2/ *.CR3 support.")
            return

        print(f"Running conversion from {in_format} to {out_format} with bits {out_bits} to folder {output_folder}")
        # If output folder does not exist, create it
        if not os.path.exists(output_folder):
            os.makedirs(output_folder)

        # Map (input_format, output_format) to converter function names
        format_map = {
            ("EXR", "TEX"): converter.exr_to_tex,
            ("TEX", "PNG"): converter.tex_to_png,
            ("TEX", "JPEG"): converter.tex_to_jpeg,
            ("TEX", "JPG"): converter.tex_to_jpg,
            ("TEX", "BMP"): converter.tex_to_bmp,
            ("TEX", "TIFF"): converter.tex_to_tiff,
            ("TEX", "TIF"): converter.tex_to_tif,
            ("TEX", "EXR"): converter.tex_to_exr,
            ("EXR", "PNG"): converter.exr_to_png,
            ("EXR", "JPEG"): converter.exr_to_jpeg,
            ("EXR", "JPG"): converter.exr_to_jpg,
            ("EXR", "BMP"): converter.exr_to_bmp,
            ("EXR", "TIFF"): converter.exr_to_tiff,
            ("EXR", "TIF"): converter.exr_to_tif,
            ("PNG", "EXR"): converter.png_to_exr,
            ("PNG", "TEX"): converter.png_to_tex,
            ("PNG", "JPEG"): converter.png_to_jpeg,
            ("PNG", "JPG"): converter.png_to_jpg,
            ("PNG", "BMP"): converter.png_to_bmp,
            ("PNG", "TIFF"): converter.png_to_tiff,
            ("PNG", "TIF"): converter.png_to_tif,
            ("JPEG", "EXR"): converter.jpeg_to_exr,
            ("JPEG", "TEX"): converter.jpeg_to_tex,
            ("JPEG", "PNG"): converter.jpeg_to_png,
            ("JPEG", "JPG"): converter.jpeg_to_jpg,
            ("JPEG", "BMP"): converter.jpeg_to_bmp,
            ("JPEG", "TIFF"): converter.jpeg_to_tiff,
            ("JPEG", "TIF"): converter.jpeg_to_tif,
            ("JPG", "EXR"): converter.jpg_to_exr,
            ("JPG", "TEX"): converter.jpg_to_tex,
            ("JPG", "PNG"): converter.jpg_to_png,
            ("JPG", "JPEG"): converter.jpg_to_jpeg,
            ("JPG", "BMP"): converter.jpg_to_bmp,
            ("JPG", "TIFF"): converter.jpg_to_tiff,
            ("JPG", "TIF"): converter.jpg_to_tif,
            ("BMP", "EXR"): converter.bmp_to_exr,
            ("BMP", "TEX"): converter.bmp_to_tex,
            ("BMP", "PNG"): converter.bmp_to_png,
            ("BMP", "JPEG"): converter.bmp_to_jpeg,
            ("BMP", "JPG"): converter.bmp_to_jpg,
            ("BMP", "TIFF"): converter.bmp_to_tiff,
            ("BMP", "TIF"): converter.bmp_to_tif,
            ("TIFF", "EXR"): converter.tiff_to_exr,
            ("TIFF", "TEX"): converter.tiff_to_tex,
            ("TIFF", "PNG"): converter.tiff_to_png,
            ("TIFF", "JPEG"): converter.tiff_to_jpeg,
            ("TIFF", "JPG"): converter.tiff_to_jpg,
            ("TIFF", "BMP"): converter.tiff_to_bmp,
            ("TIFF", "TIF"): converter.tiff_to_tif,
            ("TIF", "EXR"): converter.tif_to_exr,
            ("TIF", "TEX"): converter.tif_to_tex,
            ("TIF", "PNG"): converter.tif_to_png,
            ("TIF", "JPEG"): converter.tif_to_jpeg,
            ("TIF", "JPG"): converter.tif_to_jpg,
            ("TIF", "BMP"): converter.tif_to_bmp,
            ("TIF", "TIFF"): converter.tif_to_tiff,
            # Camera RAW is demosaiced by rawtoaces into ACES2065-1 (AP0),
            # not the ACEScg the txmake-backed conversions above produce.
            ("CR2", "EXR"): converter.cr2_to_exr,
            ("CR3", "EXR"): converter.cr3_to_exr,
        }
        class WorkerSignals(QObject):
            progress = Signal(int)
            finished = Signal(bool)

        class ConverterWorker(QRunnable):
            def __init__(self, input_path_str, in_format, out_format, out_bits, out_compression, output_folder, format_map, signals, counter, lock, total):
                super().__init__()
                self.input_path_str = input_path_str
                self.in_format = in_format
                self.out_format = out_format
                self.out_bits = out_bits
                self.out_compression = out_compression
                self.output_folder = output_folder
                self.format_map = format_map
                self.signals = signals
                self.counter = counter
                self.lock = lock
                self.total = total

            def run(self):
                t_worker = time.perf_counter()
                input_path_str = self.input_path_str
                try:
                    if not input_path_str or not os.path.exists(input_path_str):
                        print(f"Error: Input file '{input_path_str}' does not exist.", flush=True)
                    else:
                        input_path = Path(input_path_str)
                        key = (self.in_format, self.out_format)
                        func = self.format_map.get(key)
                        if func:
                            output_filename = input_path.stem + "." + self.out_format.lower()
                            output_file_path = os.path.join(self.output_folder, output_filename)
                            tmp_path = output_file_path + ".converting"
                            if os.path.exists(tmp_path):
                                os.remove(tmp_path)
                            if self.out_format == "EXR":
                                success = func(str(input_path), tmp_path, compression=self.out_compression, bit_depth=self.out_bits)
                            elif self.out_format == "TEX":
                                success = func(str(input_path), tmp_path, compression=self.out_compression)
                            else:
                                success = func(str(input_path), tmp_path)
                            if success and os.path.exists(tmp_path):
                                os.replace(tmp_path, output_file_path)
                            elif os.path.exists(tmp_path):
                                os.remove(tmp_path)
                        else:
                            print(f"No converter found for {self.in_format} to {self.out_format}", flush=True)
                except Exception:
                    # A QRunnable that raises would otherwise die silently — the
                    # traceback never reaches the console and the batch just stalls.
                    print(f"Error: conversion of '{input_path_str}' raised:", flush=True)
                    traceback.print_exc()
                print(f"[File] {os.path.basename(input_path_str or '')}  worker_total={time.perf_counter()-t_worker:.2f}s", flush=True)

                with self.lock:
                    self.counter[0] += 1
                    done = self.counter[0]

                self.signals.progress.emit(int(done / self.total * 100))
                if done == self.total:
                    self.signals.finished.emit(True)

        # Prepare items
        items = [self.ui.treeWidget.topLevelItem(i) for i in range(self.ui.treeWidget.topLevelItemCount()) if self.ui.treeWidget.topLevelItem(i)]
        if not items:
            return

        shared_signals = WorkerSignals()
        counter = [0]
        lock = threading.Lock()
        self._batch_start = time.perf_counter()
        self._batch_total = len(items)

        def update_progress(val):
            self.ui.progressBar.setValue(val)

        shared_signals.progress.connect(update_progress)
        shared_signals.finished.connect(self._on_conversion_completed)
        self._on_conversion_started()
        print(f"\n[Batch] Starting {self._batch_total} file(s): {in_format} -> {out_format}")

        pool = QThreadPool.globalInstance()
        for item in items:
            input_path_str = item.data(0, Qt.UserRole)
            worker = ConverterWorker(input_path_str, in_format, out_format, out_bits, out_compression, output_folder, format_map, shared_signals, counter, lock, len(items))
            pool.start(worker)

    def _on_conversion_started(self):
        """Handle the start of the conversion process."""
        self.ui.infoBar.hide()
        self.ui.runButton.setText("Converting...")
        self.ui.runButton.setEnabled(False)
        self.ui.progressBar.setValue(0)
        self.ui.progressBar.show()
        self.ui.progressBar.setMaximum(100)
    
    def _on_conversion_completed(self):
        """Handle the completion of the conversion process."""
        elapsed = time.perf_counter() - self._batch_start
        avg_s = elapsed / self._batch_total
        print(f"[Batch] {self._batch_total} file(s) done in {_fmt_time(elapsed)}  (avg {avg_s:.2f}s/file)\n")
        self.ui.progressBar.setValue(100)
        self.ui.progressBar.hide()
        self.ui.runButton.setText("Convert")
        self.ui.runButton.setEnabled(True)
        self.ui.infoBar.show()
        self.ui.infoLabel.setText("Image conversion completed successfully!")
        self.ui.infoBar.setStyleSheet("background-color: #2dc182; color: #121212;")


def main():
    app = QApplication(sys.argv)
    window = ImageConverterWindow()
    window.setWindowTitle(f"Texture Converter v{__version__}")
    window.setGeometry(100, 100, 800, 600)  # Set initial size and position
    window.setWindowIcon(QIcon(":/icons/icon"))  # Assuming you have an icon in your resources
    # Setting dark mode
    app.setStyle("Fusion")
    dark_palette = app.palette()
    dark_palette.setColor(QPalette.Window, QColor("#121212"))
    dark_palette.setColor(QPalette.WindowText, QColor("#ffffff"))
    dark_palette.setColor(QPalette.Base, QColor("#1e1e1e"))
    dark_palette.setColor(QPalette.AlternateBase, QColor("#2e2e2e"))
    dark_palette.setColor(QPalette.ToolTipBase, QColor("#ffffff"))
    dark_palette.setColor(QPalette.ToolTipText, QColor("#121212"))
    dark_palette.setColor(QPalette.Text, QColor("#ffffff"))
    dark_palette.setColor(QPalette.Button, QColor("#1e1e1e"))
    dark_palette.setColor(QPalette.ButtonText, QColor("#ffffff"))
    dark_palette.setColor(QPalette.BrightText, QColor("#ff0000"))
    dark_palette.setColor(QPalette.Link, QColor("#2f98f9"))
    app.setPalette(dark_palette)
    window.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()