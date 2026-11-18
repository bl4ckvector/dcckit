# ----------------------------------------------------------------------------------------------------------
# Read Node Scanner
#
# Features:
# - Scan all Read nodes in current script (including inside Groups)
# - Displays Node Name, Full Name, Folder Path, and File Path in a scalable table
# - Progress bar for scanning large scripts
# - Copy to clipboard functionality
# - Export results to CSV
#
# Usage:
# scan_read_nodes_gui()
# ----------------------------------------------------------------------------------------------------------

import os
import csv
import sys
import nuke
import nukescripts

try:
    from PySide6 import QtWidgets, QtCore, QtGui
except ImportError:
    from PySide2 import QtWidgets, QtCore, QtGui


class ReadNodeScannerUI(QtWidgets.QDialog):

    def __init__(self, parent=None):
        super(ReadNodeScannerUI, self).__init__(parent)

        self.setWindowTitle("Read Node Scanner")
        self.resize(900, 500)
        self.setMinimumSize(600, 300)

        # ----------------------------------------------------------
        # Main Layout
        # ----------------------------------------------------------
        self.main_layout = QtWidgets.QVBoxLayout(self)

        # ----------------------------------------------------------
        # Table Widget
        # ----------------------------------------------------------
        self.table = QtWidgets.QTableWidget()
        self.table.setColumnCount(2)
        self.table.setHorizontalHeaderLabels([
            "Node", 
            "File Path"
        ])
        
        # Table properties
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        
        # Header properties
        header = self.table.horizontalHeader()
        header.setStretchLastSection(True)
        # Interactive mode allows user to resize columns
        try:
            header.setSectionResizeMode(QtWidgets.QHeaderView.Interactive)
        except AttributeError:
            header.setResizeMode(QtWidgets.QHeaderView.Interactive)
            
        self.main_layout.addWidget(self.table)

        # ----------------------------------------------------------
        # Progress Bar
        # ----------------------------------------------------------
        self.progress_bar = QtWidgets.QProgressBar()
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(True)
        self.main_layout.addWidget(self.progress_bar)

        # ----------------------------------------------------------
        # Buttons Layout
        # ----------------------------------------------------------
        self.btn_layout = QtWidgets.QHBoxLayout()

        self.scan_btn = QtWidgets.QPushButton("Scan Reads")
        self.scan_btn.setMinimumHeight(30)
        
        self.copy_btn = QtWidgets.QPushButton("Copy Selected")
        self.copy_all_btn = QtWidgets.QPushButton("Copy All")
        self.export_csv_btn = QtWidgets.QPushButton("Export CSV")

        self.btn_layout.addWidget(self.scan_btn)
        self.btn_layout.addStretch()
        self.btn_layout.addWidget(self.copy_btn)
        self.btn_layout.addWidget(self.copy_all_btn)
        self.btn_layout.addWidget(self.export_csv_btn)

        self.main_layout.addLayout(self.btn_layout)

        # ----------------------------------------------------------
        # Signals & Slots
        # ----------------------------------------------------------
        self.scan_btn.clicked.connect(self.scan_reads)
        self.copy_btn.clicked.connect(self.copy_selected)
        self.copy_all_btn.clicked.connect(self.copy_all)
        self.export_csv_btn.clicked.connect(self.export_csv)
        self.table.itemDoubleClicked.connect(self.on_item_double_clicked)


    # ------------------------------------------------------------------------------------------------------

    def get_all_groups(self, node=None):
        """Recursively get all Group nodes in the script."""
        groups = []
        nodes = nuke.root().nodes() if node is None else node.nodes()
        for n in nodes:
            if n.Class() == "Group":
                groups.append(n)
                groups.extend(self.get_all_groups(n))
        return groups

    def scan_reads(self):
        """Scan and populate the table with Read node data."""
        
        # Disable sorting while populating
        self.table.setSortingEnabled(False)
        self.table.setRowCount(0)
        self.progress_bar.setValue(0)
        QtWidgets.QApplication.processEvents()

        # Collect all groups including root
        all_groups = [nuke.root()] + self.get_all_groups()
        reads = []

        for g in all_groups:
            for n in g.nodes():
                if n.Class() == "Read":
                    reads.append(n)

        total_reads = len(reads)
        if total_reads == 0:
            self.progress_bar.setValue(100)
            return

        self.table.setRowCount(total_reads)

        for i, node in enumerate(reads):
            full_name = node.fullName()
            file_path = node["file"].value()

            item_node = QtWidgets.QTableWidgetItem(full_name)
            item_file = QtWidgets.QTableWidgetItem(file_path)

            self.table.setItem(i, 0, item_node)
            self.table.setItem(i, 1, item_file)

            # Update progress
            progress = int(float(i + 1) / total_reads * 100)
            self.progress_bar.setValue(progress)
            
            # Process events every 10 nodes to keep UI responsive
            if i % 10 == 0:
                QtWidgets.QApplication.processEvents()

        self.table.resizeColumnsToContents()
        # Enable sorting after populating
        self.table.setSortingEnabled(True)

    def on_item_double_clicked(self, item):
        """Focus the selected node in the DAG."""
        row = item.row()
        node_item = self.table.item(row, 0)
        if not node_item:
            return
            
        full_name = node_item.text()
        node = nuke.toNode(full_name)
        
        if node:
            # Find the top-level node in the root context (for groups)
            top_node = node
            while top_node.parent() and top_node.parent() != nuke.root():
                top_node = top_node.parent()
                
            # Clear selection in root
            with nuke.root():
                for n in nuke.allNodes():
                    n.setSelected(False)
            
            top_node.setSelected(True)
            
            try:
                # Zoom to the node in DAG
                nuke.zoom(1.0, [float(top_node.xpos()), float(top_node.ypos())])
            except Exception:
                pass

    # ------------------------------------------------------------------------------------------------------

    def get_row_text(self, row):
        """Get tab-separated text for a specific row."""
        cols = []
        for col in range(self.table.columnCount()):
            item = self.table.item(row, col)
            cols.append(item.text() if item else "")
        return "\t".join(cols)

    def copy_selected(self):
        """Copy selected rows to clipboard."""
        selected_rows = sorted(list(set(item.row() for item in self.table.selectedItems())))
        if not selected_rows:
            return
            
        lines = [self.get_row_text(r) for r in selected_rows]
        text = "\n".join(lines)
        QtWidgets.QApplication.clipboard().setText(text)

    def copy_all(self):
        """Copy all rows to clipboard."""
        lines = []
        for r in range(self.table.rowCount()):
            lines.append(self.get_row_text(r))
        text = "\n".join(lines)
        QtWidgets.QApplication.clipboard().setText(text)

    def export_csv(self):
        """Export table contents to a CSV file."""
        if self.table.rowCount() == 0:
            nuke.message("No data to export. Please scan reads first.")
            return

        file_path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "Export CSV", "", "CSV Files (*.csv)"
        )
        
        if not file_path:
            return

        try:
            mode = 'w' if sys.version_info.major >= 3 else 'wb'
            kwargs = {'newline': ''} if sys.version_info.major >= 3 else {}
            
            with open(file_path, mode, **kwargs) as f:
                writer = csv.writer(f)
                
                # Write headers
                headers = [self.table.horizontalHeaderItem(i).text() for i in range(self.table.columnCount())]
                writer.writerow(headers)
                
                # Write rows
                for r in range(self.table.rowCount()):
                    row_data = []
                    for c in range(self.table.columnCount()):
                        item = self.table.item(r, c)
                        row_data.append(item.text() if item else "")
                    writer.writerow(row_data)
                    
            nuke.message("Exported successfully to:\n{}".format(file_path))
            
        except Exception as e:
            nuke.message("Failed to export CSV:\n{}".format(e))


# ----------------------------------------------------------------------------------------------------------
# Launch Function
# ----------------------------------------------------------------------------------------------------------

def scan_read_nodes_gui():
    
    # Keep reference to avoid garbage collection
    global _read_scanner_panel
    _read_scanner_panel = ReadNodeScannerUI()
    _read_scanner_panel.show()


# ----------------------------------------------------------------------------------------------------------
# Optional Menu Entry
# ----------------------------------------------------------------------------------------------------------

# menu = nuke.menu("Nuke")
# menu.addCommand(
#     "Scripts/Read Node Scanner",
#     "scan_read_nodes_gui()"
# )

# ----------------------------------------------------------------------------------------------------------