import sys
import os
import subprocess
from pathlib import Path
from PySide6.QtWidgets import QApplication, QWidget, QDialog, QButtonGroup
from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtUiTools import QUiLoader

ROOT_PATH = Path(__file__).resolve().parent
PROJECTS_PATH = r"Q:\METAL\projects"

class MainApp(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._load_ui()
        self._setup_window()
        self._connect_buttons()
        self._connect_icons()
        self.initial_variables()
        self._fill_default_values()
        self._connect_signals()

        # Local variables
        self.textureFolderPath = None
        self.master_file_path = None
    
    def _load_ui(self):
        """Load the UI file."""
        ui_file = ROOT_PATH / 'ui' / 'main_window.ui'
        loader = QUiLoader()
        self.ui = loader.load(str(ui_file), self)

        # Hide elements that are not needed
        self.ui.hdriPickerView.hide()
    
    def _setup_window(self):
        """Configure window properties."""
        self.setWindowTitle("Asset Checker")
        
        # Set window to frameless and translucent
        # self.setWindowFlags(Qt.FramelessWindowHint)
        # self.setAttribute(Qt.WA_TranslucentBackground)
        # self.setAttribute(Qt.WA_NoSystemBackground, True)

        # Set window icon
        icon_path = ROOT_PATH / 'resources' / 'star.png'
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))
        
        # Load stylesheet
        style_file = ROOT_PATH / 'ui' / 'style.qss'
        if style_file.exists():
            self.setStyleSheet(style_file.read_text())
        
        # set up layout
        self.setLayout(self.ui.layout())

    def _connect_icons(self):
        """Connect icons to the ui elements."""
        self.ui.deadlineButton.setIcon(QIcon(str(ROOT_PATH / 'resources' / 'icons' / 'deadline.png')))
        self.ui.openCamFileButton.setIcon(QIcon(str(ROOT_PATH / 'resources' / 'icons' / 'folder.png')))
        self.ui.openHdriFileButton.setIcon(QIcon(str(ROOT_PATH / 'resources' / 'icons' / 'folder.png')))
    
    def _connect_buttons(self):
        """Connect button signals to their respective slots."""
        self.ui.projectButton.clicked.connect(self.open_context_picker)
        self.ui.camRenderButton.clicked.connect(lambda: self.change_page('cam'))
        self.ui.turntableButton.clicked.connect(lambda: self.change_page('turntable'))
        self.ui.variantButton.clicked.connect(lambda: self.change_page('variant'))
        self.ui.runButton.clicked.connect(self.run_asset_checker)

    def _fill_default_values(self):
        """Fill default values for the UI elements."""
        self.ui.minCamSampleLine.setText("9")
        self.ui.maxCamSampleLine.setText("128")

        self.ui.fpRigInput.setText("8")

    def _connect_signals(self):
        """Connect signals to their respective slots."""
        self.ui.engineCombo.currentTextChanged.connect(self.engine_changed)
        self.ui.hdriCombo.currentTextChanged.connect(lambda x: self.hdri_changed(x))
        self.ui.textureVariantCombo.currentTextChanged.connect(lambda x: self.find_asset_texture_path(variant=x))
        self.ui.textureVersionsCombo.currentTextChanged.connect(lambda x: self.find_asset_texture_path(version=x))

    def hdri_changed(self, value):
        """Handle changes to the HDRI selection."""
        print("HDRI changed to:", value)
        if value == "custom" or value == "sunny + Overcast + Custom":
            self.ui.hdriPickerView.show()
        else:
            self.ui.hdriPickerView.hide()

    def toggle_camera_picker(self, state):
        """Toggle visibility of camera picker based on checkbox state."""
        if  self.ui.customCameraCheck.isChecked():
            self.ui.camPicker.show()
            self.ui.defaultCameraCheck.setChecked(False)  # Uncheck default camera checkbox
        else:
            self.ui.camPicker.hide()
            self.ui.defaultCameraCheck.setChecked(True)  # Check default camera checkbox

    def engine_changed(self, value):
        print("Engine changed to:", value)
        if value == "Karma":
            self.ui.minCamSampleLine.setText("9")
            self.ui.maxCamSampleLine.setText("128")
        elif value == "Render Man":
            self.ui.minCamSampleLine.setText("4")
            self.ui.maxCamSampleLine.setText("16")

    def change_page(self, page):
        """Change the current page in the application."""
        if page == 'cam':
            print("Changing to camera render page")
            self.ui.stackedWidget.setCurrentIndex(0)
        elif page == 'turntable':
            print("Changing to turntable render page")
            self.ui.stackedWidget.setCurrentIndex(2)
        elif page == 'variant':
            print("Changing to variant render page")
            self.ui.stackedWidget.setCurrentIndex(1)
        else:
            print(f"Unknown page: {page}")

    def initial_variables(self):
        """Initialize variables for the main application."""
        self.showName = None
        self.context = None

    def update_context_info(self):
        if not self.showName or not self.context:
            print("No context information available.")
            return
        else:
            print(f"Context updated: Show - {self.showName}, Context - {self.context}")
            self.ui.projectButton.setText(f"{self.showName}")
            self.ui.projectLabel.setText(f"{self.context}")
            self.find_asset_texture_path()
            self.find_asset_master_files()


            # if len(self.context.split(' | ')) == 2:
            #     print("Setting task to assets")
            #     self.ui.tagCombo.setCurrentText("assets")
            # elif len(self.context.split(' | ')) == 3:
            #     print("Setting task to shots")
            #     self.ui.tagCombo.setCurrentText("shots")
            # else:
            #     print("Setting task to builds")
            #     self.ui.tagCombo.setCurrentText("builds")

    def open_context_picker(self):
        ui_file = os.path.join(ROOT_PATH, 'ui', 'context_dialog.ui')
        loader = QUiLoader()
        dialog = loader.load(ui_file, QDialog(self))
        dialog.resize(350, 350)
        dialog.setWindowFlags(dialog.windowFlags() | Qt.WindowStaysOnTopHint)
        dialog.setWindowIcon(QIcon(os.path.join(ROOT_PATH, 'resources', 'star.png')))
        dialog.setStyleSheet(open(os.path.join(ROOT_PATH, 'ui', 'style.qss')).read())

        # handle button clicks in dialog
        dialog.okButton.clicked.connect(lambda: set_context_and_close())
        dialog.cancelButton.clicked.connect(dialog.reject)

        # hiding the context picker elements initially
        dialog.assetFlow.hide()
        dialog.animFlow.hide()
        dialog.label_2.hide()
        dialog.label_3.hide()
        dialog.assetDepartmentCombo.hide()
        dialog.shotDepartmentCombo.hide()

        # show names from PROJECTS_PATH
        shows = [d for d in os.listdir(PROJECTS_PATH) if os.path.isdir(os.path.join(PROJECTS_PATH, d))]
        dialog.projectCombo.addItems(shows)
        dialog.projectCombo.currentTextChanged.connect(lambda text: on_project_changed(text))
        dialog.projectCombo.setCurrentIndex(0)  # Set default to first show

        


        def on_project_changed(value):
            # Untoggle both buttons
            print("Project changed to:", value)
            if dialog.assetSwitch.isChecked():
                update_flow_visibility(dialog.assetSwitch)
            elif dialog.shotSwitch.isChecked():
                update_flow_visibility(dialog.shotSwitch)
            else:
                dialog.assetFlow.hide()
                dialog.animFlow.hide()

        def on_elements_changed(value):
            # load departments into assetDepartmentCombo
            assets_path = os.path.join(PROJECTS_PATH, dialog.projectCombo.currentText(),"Production" , 'Assets', value)
            if os.path.exists(assets_path):
                departments = [d for d in os.listdir(assets_path) if os.path.isdir(os.path.join(assets_path, d))]
                # filter publish and master folder
                departments = [d for d in departments if d.lower() != 'publish' and d.lower() != 'master']
                departments.sort()
                # Clear and populate the assetDepartmentCombo
                dialog.assetDepartmentCombo.clear()
                dialog.assetDepartmentCombo.addItems(departments)
                dialog.assetDepartmentCombo.setCurrentIndex(0)
            else:
                dialog.assetDepartmentCombo.clear()
                dialog.assetDepartmentCombo.addItem("No departments found")

        def on_scenes_changed(value):
            # load shots into shotCombo
            shots_path = os.path.join(PROJECTS_PATH, dialog.projectCombo.currentText(), "Production", 'Shots', value)
            if os.path.exists(shots_path):
                shots = [d for d in os.listdir(shots_path) if os.path.isdir(os.path.join(shots_path, d))]
                # filter publish and master folder
                shots = [d for d in shots if d.lower() != 'publish' and d.lower() != 'master']
                shots.sort()
                # Clear and populate the shotCombo
                dialog.shotCombo.clear()
                dialog.shotCombo.addItems(shots)
                dialog.shotCombo.setCurrentIndex(0)
            else:
                dialog.shotCombo.clear()
                dialog.shotCombo.addItem("No shots found")

        def on_shots_changed(value):
            # load departments into shotDepartmentCombo
            scene_name = dialog.sceneCombo.currentText()
            shots_path = os.path.join(PROJECTS_PATH, dialog.projectCombo.currentText(), "Production", 'Shots',scene_name, value)
            if os.path.exists(shots_path):
                departments = [d for d in os.listdir(shots_path) if os.path.isdir(os.path.join(shots_path, d))]
                # filter publish and master folder
                departments = [d for d in departments if d.lower() != 'publish' and d.lower() != 'master']
                departments.sort()
                # Clear and populate the shotDepartmentCombo
                dialog.shotDepartmentCombo.clear()
                dialog.shotDepartmentCombo.addItems(departments)
                dialog.shotDepartmentCombo.setCurrentIndex(0)
            else:
                dialog.shotDepartmentCombo.clear()
                dialog.shotDepartmentCombo.addItem("No departments found")

        def update_flow_visibility(button):
            if button == dialog.assetSwitch:
                dialog.assetFlow.show()
                dialog.animFlow.hide()

                # load elements into assetFlow comboboxes
                assets_path = os.path.join(PROJECTS_PATH, dialog.projectCombo.currentText(),"Production" , 'Assets')
                if os.path.exists(assets_path):
                    assets = [d for d in os.listdir(assets_path) if os.path.isdir(os.path.join(assets_path, d))]
                    dialog.elementCombo.clear()
                    dialog.elementCombo.addItems(assets)
                    dialog.elementCombo.setCurrentIndex(0)
                else:
                    dialog.elementCombo.clear()
                    dialog.elementCombo.addItem("No assets found")

            elif button == dialog.shotSwitch:
                dialog.assetFlow.hide()
                dialog.animFlow.show()

                # load elements into animFlow comboboxes
                shots_path = os.path.join(PROJECTS_PATH, dialog.projectCombo.currentText(), "Production", 'Shots')
                if os.path.exists(shots_path):
                    shots = [d for d in os.listdir(shots_path) if os.path.isdir(os.path.join(shots_path, d))]
                    dialog.sceneCombo.clear()
                    dialog.sceneCombo.addItems(shots)
                    dialog.sceneCombo.setCurrentIndex(0)
                else:
                    dialog.sceneCombo.clear()
        # Group assetSwitch and shotSwitch as radio buttons
        self.flowButtonGroup = QButtonGroup(self)
        # Group assetSwitch and shotSwitch as radio buttons
        self.flowButtonGroup = QButtonGroup(self)
        self.flowButtonGroup.addButton(dialog.assetSwitch)
        self.flowButtonGroup.addButton(dialog.shotSwitch)
        self.flowButtonGroup.buttonToggled.connect(
            lambda button, checked: update_flow_visibility(button) if checked else None
        )
        
        # handling combobox changes
        dialog.elementCombo.currentTextChanged.connect(lambda text: on_elements_changed(text))
        dialog.sceneCombo.currentTextChanged.connect(lambda text: on_scenes_changed(text))
        dialog.shotCombo.currentTextChanged.connect(lambda text: on_shots_changed(text))

        # If info exists, set it in the dialog
        if self.showName:
            dialog.projectCombo.setCurrentText(self.showName)
            if self.context:
                self.context = self.context.replace("/", " | ")  # Convert context to display format
                context_split = self.context.split(' | ')
                print("context length is ", len(context_split))
                print("context split is ", context_split)
                
                if len(context_split) == 1:  # Asset context
                    element = context_split[0]
                    dialog.assetSwitch.setChecked(True)
                    dialog.elementCombo.setCurrentText(element)
                    # dialog.assetDepartmentCombo.setCurrentText(department)
                else:
                    scene, shot = context_split
                    dialog.shotSwitch.setChecked(True)
                    dialog.sceneCombo.setCurrentText(scene)
                    dialog.shotCombo.setCurrentText(shot)
                    # dialog.shotDepartmentCombo.setCurrentText(department)
        
        def on_project_changed(value):
            # Untoggle both buttons
            print("Project changed to:", value)
            if dialog.assetSwitch.isChecked():
                update_flow_visibility(dialog.assetSwitch)
            elif dialog.shotSwitch.isChecked():
                update_flow_visibility(dialog.shotSwitch)
            else:
                dialog.assetFlow.hide()
                dialog.animFlow.hide()
            update_banner()
        
        def on_elements_changed(value):
            # load departments into assetDepartmentCombo
            assets_path = os.path.join(PROJECTS_PATH, dialog.projectCombo.currentText(),"Production" , 'Assets', value)
            if os.path.exists(assets_path):
                departments = [d for d in os.listdir(assets_path) if os.path.isdir(os.path.join(assets_path, d))]
                # filter publish and master folder
                departments = [d for d in departments if d.lower() != 'publish' and d.lower() != 'master']
                departments.sort()
                # Clear and populate the assetDepartmentCombo
                dialog.assetDepartmentCombo.clear()
                dialog.assetDepartmentCombo.addItems(departments)
                dialog.assetDepartmentCombo.setCurrentIndex(0)
            else:
                dialog.assetDepartmentCombo.clear()
                dialog.assetDepartmentCombo.addItem("No departments found")
            update_banner()

        def on_scenes_changed(value):
            # load shots into shotCombo
            shots_path = os.path.join(PROJECTS_PATH, dialog.projectCombo.currentText(), "Production", 'Shots', value)
            if os.path.exists(shots_path):
                shots = [d for d in os.listdir(shots_path) if os.path.isdir(os.path.join(shots_path, d))]
                # filter publish and master folder
                shots = [d for d in shots if d.lower() != 'publish' and d.lower() != 'master']
                shots.sort()
                # Clear and populate the shotCombo
                dialog.shotCombo.clear()
                dialog.shotCombo.addItems(shots)
                dialog.shotCombo.setCurrentIndex(0)
            else:
                dialog.shotCombo.clear()
                dialog.shotCombo.addItem("No shots found")
            update_banner()

        def on_shots_changed(value):
            # load departments into shotDepartmentCombo
            scene_name = dialog.sceneCombo.currentText()
            shots_path = os.path.join(PROJECTS_PATH, dialog.projectCombo.currentText(), "Production", 'Shots',scene_name, value)
            if os.path.exists(shots_path):
                departments = [d for d in os.listdir(shots_path) if os.path.isdir(os.path.join(shots_path, d))]
                # filter publish and master folder
                departments = [d for d in departments if d.lower() != 'publish' and d.lower() != 'master']
                departments.sort()
                # Clear and populate the shotDepartmentCombo
                dialog.shotDepartmentCombo.clear()
                dialog.shotDepartmentCombo.addItems(departments)
                dialog.shotDepartmentCombo.setCurrentIndex(0)
            else:
                dialog.shotDepartmentCombo.clear()
                dialog.shotDepartmentCombo.addItem("No departments found")
            update_banner()
            

        def update_banner():
            show_name = dialog.projectCombo.currentText()
            dialog.projectButton.setText(show_name)
            if dialog.assetSwitch.isChecked() or dialog.shotSwitch.isChecked():
                context_info = f"{dialog.elementCombo.currentText()}" if dialog.assetSwitch.isChecked() else f"{dialog.sceneCombo.currentText()} | {dialog.shotCombo.currentText()}"
                dialog.projectLabel.setText(context_info)

        def set_context_and_close():
            show_name = dialog.projectCombo.currentText()
            if dialog.assetSwitch.isChecked():
                context_info = f"{dialog.elementCombo.currentText()}"
            else:
                context_info = f"{dialog.sceneCombo.currentText()} | {dialog.shotCombo.currentText()}"
            print("Context info set to:", context_info)
            print("Show name set to:", show_name)
            # Setting the context information in the main window
            self.showName = show_name
            self.context = context_info
            self.update_context_info()
            dialog.accept()  # Close the dialog

        dialog.setWindowTitle("Select Context")
        # Set window position to center of the main window
        dialog.move(self.x() + 50, self.y() + 50)
        # Show the dialog
        dialog.setModal(True)
        dialog.show()
        # updating banner
        update_banner()
        

    def get_houdini_bin_path(self):
        """Get the Houdini binary path from the machine."""
        #in most case C:/Program Files/Side Effects Software/Houdini 20.5.445/bin/hython.exe
        # check in c drive for houdini bin path
        houdini_path = "C:/Program Files/Side Effects Software/Houdini 20.5.445/bin/hython.exe"
        if os.path.exists(houdini_path):
            return houdini_path
        elif os.path.exists("C:/Program Files/Side Effects Software/Houdini 20.5.522/bin/hython.exe"):
            return "C:/Program Files/Side Effects Software/Houdini 20.5.522/bin/hython.exe"
        return None

    def find_asset_master_files(self):
        """Find the asset master files based on the current context."""
        if self.context:
            asset_name = self.context
            # Construct the path to the asset master file
            asset_master_file = Path(f"Q:/METAL/projects/{self.showName}/Production/Assets/{asset_name}/publish/master")
            print(f"Looking for asset master files at: {asset_master_file}")
            # list all files in the asset master folder
            if asset_master_file.exists():
                master_files = list(asset_master_file.glob("*.usda"))
            # add them to self.ui.masterFileCombo
            if master_files:
                self.ui.masterFileCombo.clear()
                # Extract variant names from USD file names
                variant_names = []
                for f in master_files:
                    # Split filename and extract variant part
                    name_parts = f.stem.split('_')  # f.stem removes .usda extension
                    if len(name_parts) >= 3 and name_parts[-1] == 'master':
                        variant = name_parts[-2]  # Get the variant part (AvA, AvB, etc.)
                        variant_names.append(variant)
                
                if variant_names:
                    self.ui.masterFileCombo.addItems(variant_names)
                    self.ui.masterFileCombo.setCurrentIndex(0)
                
    def find_asset_texture_path(self, variant=None, version=None):
        """Find the asset texture path based on the current context."""
        if not self.context:
            return
            
        asset_name = self.context
        # Construct the path to the asset texture file
        asset_texture_path = Path(f"Q:/METAL/projects/{self.showName}/Production/Assets/{asset_name}/publish/texture")
        print(f"Looking for asset texture path at: {asset_texture_path}")

        if variant:
            print(f"Variant selected: {variant}")
            asset_texture_path = asset_texture_path / variant
            textureVariantFolderPath = asset_texture_path  # Keep as Path object for iterdir()
            if textureVariantFolderPath.exists():
                subfolders = [f.name for f in textureVariantFolderPath.iterdir() if f.is_dir()]
                subfolders.sort(reverse=True)  # Sort in reverse order
                self.ui.textureVersionsCombo.clear()
                self.ui.textureVersionsCombo.addItems(subfolders)
            else:
                self.ui.textureVersionsCombo.clear()
            return
        
        if version:
            print(f"Version selected: {version}")
            asset_texture_path = asset_texture_path / self.ui.textureVariantCombo.currentText() / version
            self.textureFolderPath = str(asset_texture_path).replace("\\", "/")
            print(f"Texture folder path set to: {self.textureFolderPath}")
            return

        # load sub folder names into self.ui.textureVariantCombo (initial load)
        if asset_texture_path.exists():
            subfolders = [f.name for f in asset_texture_path.iterdir() if f.is_dir()]
            # Only update if the content has changed to avoid duplicates
            current_items = [self.ui.textureVariantCombo.itemText(i) for i in range(self.ui.textureVariantCombo.count())]
            if current_items != subfolders:
                self.ui.textureVariantCombo.clear()
                self.ui.textureVersionsCombo.clear()
                self.ui.textureVariantCombo.addItems(subfolders)
        else:
            self.ui.textureVariantCombo.clear()
            self.ui.textureVersionsCombo.clear()

    def run_asset_checker(self):
        """Run the asset checker with arguments"""
        usd_master = Path(f"Q:/METAL/projects/{self.showName}/Production/Assets/{self.context}/publish/master/{self.context}_{self.ui.masterFileCombo.currentText()}_master.usda")
        if not usd_master:
            print("Asset master file not found.")
            return False

        cam = "custom" if self.ui.customCameraCheck.isChecked() else "default" # use the default camera
        cam_path = self.ui.camFilePath.currentText() if self.ui.customCameraCheck.isChecked() else "None"
        trn = "0" if not self.ui.customCameraCheck.isChecked() else "1"
        fpr = self.ui.fpRigInput.text() if self.ui.fpRigInput.text() else "8" # frames per rig, default is 8
        hdr = self.ui.hdriCombo.currentText().replace(" + ", "") if self.ui.hdriCombo.currentText() else "Overcast" # default HDRI
        hdr_path = self.ui.customHdriPathLine.text() if self.ui.hdriPickerView.isVisible() else "None" # custom HDRI path if visible
        asset_rotation = "1" if self.ui.rotateAssetCheckbox.isChecked() else "0" # asset rotation
        light_rotation = "1" if self.ui.rotateLightCheckbox.isChecked() else "0" # light rotation
        # Convert resolution display names to actual resolution values
        resolution_text = self.ui.resolutionCombo.currentText() if self.ui.resolutionCombo.currentText() else "HD 720p"
        resolution_map = {
            "HD 720p": "1280x720",
            "HD 1080p": "1920x1080", 
            "UHD 2160p": "3840x2160"
        }
        resolution = resolution_map.get(resolution_text, "1280x720")

        sample_min = self.ui.minCamSampleLine.text() if self.ui.minCamSampleLine.text() else "9"  # Minimum samples for camera
        sample_max = self.ui.maxCamSampleLine.text() if self.ui.maxCamSampleLine.text() else "128"  # Maximum samples for camera

        render_pass = self.ui.passCombo.currentText().replace(" + ", "") if self.ui.passCombo.currentText() else "beauty"  # Render pass, default is 'texture'
        hardware = "cpu" if self.ui.hwCombo.currentText() == "CPU" else "xpu"  # Hardware, default is 'cpu'
        prune_grooms = "0" if self.ui.groomsCombo.currentText() == "On" else "1"  # Prune grooms, default is '0'
        render_engine = "karma"  if self.ui.engineCombo.currentText() == "Karma" else "prman"  # Render engine, default is 'prman'
        houdini_bin = self.get_houdini_bin_path()  # Get Houdini binary path
        print("Houdini binary path:", houdini_bin)
        if "20.5.445" not in houdini_bin and render_engine == "prman":
            print("Local Houdini version is not compatible with PRMan. Trying with Deadline.")
            houdini_bin = "C:/Program Files/Side Effects Software/Houdini 20.5.445/bin/hython.exe"
            # return False
        # REMOVE LATER
        houdini_bin = "C:/Program Files/Side Effects Software/Houdini 20.5.445/bin/hython.exe"
        

        # Example command using the default arguments from assetChecker.py
        cmd = [
            "python", "utils/assetChecker.py",
            "-m", str(usd_master),
            "-asset", self.context,
            "-cam", cam,
            "-campath", cam_path,
            "-trn", trn,
            "-fpr", fpr,
            "-hdr", hdr,
            "-hdrpath", hdr_path, # custom HDRI path
            "-arot", asset_rotation, # asset rotation
            "-lrot", light_rotation, # light rotation
            "-res", resolution,
            "-smin", sample_min, # -smin for prman minimum samples, for karma this will specify only the CPU samples
            "-smax", sample_max, # -smax for prman maximum samples, for karma this will specify only the GPU samples
            "-pass", render_pass,
            "-out", f"Q:/METAL/softwares/Temp/output/{self.context}",
            "-hw", hardware, # use CPU/XPU for rendering
            "-prune-grooms", prune_grooms,
            "-texture-path", self.textureFolderPath if self.textureFolderPath else "None",  # Path to the texture folder
            "-render-engine", render_engine, # specify the render engine, can be 'prman' or 'karma'
            "--houdini-bin", houdini_bin,  # Path to the Houdini binary
            "--deadline-bin", "C:/Program Files/Thinkbox/Deadline10/bin/deadlinecommand.exe",  # Path to the Deadline command
        ]

        print("Running Asset Checker with arguments:")
        print(" ".join(cmd))
        print("-" * 50)
        
        try:
            # Run the command
            result = subprocess.run(cmd, cwd=os.path.dirname(__file__))
            return result.returncode == 0
        except Exception as e:
            print(f"Error running asset checker: {e}")
            return False

def main():
    app = QApplication(sys.argv)
    window = MainApp()
    window.resize(720, 350)
    window.show()
    sys.exit(app.exec())

if __name__ == '__main__':
    main()