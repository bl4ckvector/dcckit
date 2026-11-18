import maya.cmds as cmds
import json
import os
from pxr import Usd, Sdf, UsdGeom 

class UsdAttributeConnector:
    def __init__(self):
        self.window_name = "USDAttrConnect"
        self.build_ui()

    def build_ui(self):
        if cmds.window(self.window_name, exists=True):
            cmds.deleteUI(self.window_name)

        self.window = cmds.window(self.window_name, title="USD Universal Exporter", widthHeight=(400, 500))
        cmds.columnLayout(adjustableColumn=True, rowSpacing=10, columnOffset=['both', 10])

        # ==================================================================
        # SECTION 1: ATTRIBUTE MANAGER (Does not affect Export)
        # ==================================================================
        cmds.frameLayout(label="1. Attribute Manager (Tag Objects)", collapsable=False, marginHeight=5, bgc=[0.2, 0.2, 0.2])
        cmds.columnLayout(adjustableColumn=True, rowSpacing=5)
        
        self.driver_tf = cmds.textFieldButtonGrp(
            label='Driver:', placeholderText='ctrl.translateY', buttonLabel='< Load',
            buttonCommand=self.load_driver, columnWidth3=[50, 250, 50])

        self.objects_tf = cmds.textFieldButtonGrp(
            label='Objects:', placeholderText='pSphere1...', buttonLabel='< Load',
            buttonCommand=self.load_objects, columnWidth3=[50, 250, 50])

        self.attr_name_tf = cmds.textFieldGrp(
            label='Primvar Name:', text='Cscale', placeholderText='e.g., Cwetness', columnWidth2=[80, 270])

        cmds.button(label="Add & Connect Attribute", height=30, bgc=[0.3, 0.5, 0.7], command=self.create_connection)
        cmds.button(label="Debug: Print JSON of Selection", height=20, bgc=[0.3, 0.3, 0.3], command=self.debug_json)
        
        cmds.setParent('..') 
        cmds.setParent('..') 

        cmds.separator(height=15, style='in')

        # ==================================================================
        # SECTION 2: EXPORT (Independent - Uses Viewport Selection)
        # ==================================================================
        cmds.frameLayout(label="2. Export & Patch Selection (Auto-Detect)", collapsable=False, marginHeight=5, bgc=[0.25, 0.3, 0.25])
        cmds.columnLayout(adjustableColumn=True, rowSpacing=5)
        
        cmds.text(label="Select objects/groups in the viewport and click Export.\nNo need to load them above.", 
                  align="center", font="smallObliqueLabelFont")

        self.file_path_tf = cmds.textFieldButtonGrp(
            label='File Path:', text='C:/temp/universal_geo.usd', buttonLabel='...',
            buttonCommand=self.browse_file, columnWidth3=[60, 240, 30])
            
        self.anim_cb = cmds.checkBoxGrp(
            label='Export Animation:', value1=True, 
            columnWidth2=[100, 20],
            changeCommand=self.toggle_anim_fields 
        )

        cmds.rowLayout(numberOfColumns=2, columnWidth2=[200, 200])
        self.start_frame = cmds.floatFieldGrp(label='Start:', value1=1.0, columnWidth2=[50, 80])
        self.end_frame = cmds.floatFieldGrp(label='End:', value1=120.0, columnWidth2=[50, 80])
        cmds.setParent('..')

        cmds.button(label="EXPORT SELECTION & PATCH", height=40, bgc=[0.8, 0.4, 0.4], command=self.export_and_patch)
        cmds.setParent('..')
        cmds.setParent('..')

        cmds.showWindow(self.window)

    # --- UI HELPERS ---
    def toggle_anim_fields(self, *args):
        state = cmds.checkBoxGrp(self.anim_cb, query=True, value1=True)
        cmds.floatFieldGrp(self.start_frame, edit=True, enable=state)
        cmds.floatFieldGrp(self.end_frame, edit=True, enable=state)

    def load_driver(self, *args):
        sel = cmds.ls(selection=True)
        if sel:
            attrs = cmds.channelBox('mainChannelBox', query=True, selectedMainAttributes=True)
            txt = f"{sel[0]}.{attrs[0]}" if attrs else f"{sel[0]}."
            cmds.textFieldButtonGrp(self.driver_tf, edit=True, text=txt)

    def load_objects(self, *args):
        sel = cmds.ls(selection=True)
        if sel:
            cmds.textFieldButtonGrp(self.objects_tf, edit=True, text=" ".join(sel))

    def browse_file(self, *args):
        path = cmds.fileDialog2(fileFilter="USD Files (*.usd *.usda *.usdc)", dialogStyle=2)
        if path:
            cmds.textFieldButtonGrp(self.file_path_tf, edit=True, text=path[0])

    # --- SECTION 1 LOGIC: ADDING ATTRIBUTES ---
    def create_connection(self, *args):
        driver = cmds.textFieldButtonGrp(self.driver_tf, query=True, text=True)
        obj_list = cmds.textFieldButtonGrp(self.objects_tf, query=True, text=True).split()
        attr_name = cmds.textFieldGrp(self.attr_name_tf, query=True, text=True)

        if not driver or not obj_list: return

        for obj in obj_list:
            shapes = cmds.listRelatives(obj, shapes=True, fullPath=True)
            if not shapes: continue
            shape = shapes[0]

            if not cmds.attributeQuery(attr_name, node=shape, exists=True):
                cmds.addAttr(shape, longName=attr_name, attributeType='float', keyable=True)
            
            if not cmds.isConnected(driver, f"{shape}.{attr_name}"):
                cmds.connectAttr(driver, f"{shape}.{attr_name}", force=True)

            # JSON Management
            json_attr = "USD_UserExportedAttributesJson"
            existing_data = {}
            
            if not cmds.attributeQuery(json_attr, node=shape, exists=True):
                cmds.addAttr(shape, longName=json_attr, dataType='string')
            else:
                current_val = cmds.getAttr(f"{shape}.{json_attr}")
                if current_val:
                    try:
                        existing_data = json.loads(current_val)
                    except:
                        pass 
            
            existing_data[attr_name] = f"userProperties:{attr_name}"
            cmds.setAttr(f"{shape}.{json_attr}", json.dumps(existing_data), type='string')
            
        print(f"✅ Added '{attr_name}' to list on {len(obj_list)} objects.")

    def debug_json(self, *args):
        # Helper to check what is on the SELECTED objects
        sel = cmds.ls(sl=True, dag=True, long=True)
        for obj in sel:
            if cmds.attributeQuery("USD_UserExportedAttributesJson", node=obj, exists=True):
                print(f"Found on {obj}: {cmds.getAttr(obj + '.USD_UserExportedAttributesJson')}")

    # --- SECTION 2 LOGIC: EXPORTING & PATCHING ---
    def export_and_patch(self, *args):
        file_path = cmds.textFieldButtonGrp(self.file_path_tf, query=True, text=True)
        export_anim = cmds.checkBoxGrp(self.anim_cb, query=True, value1=True)
        start = cmds.floatFieldGrp(self.start_frame, query=True, value1=True)
        end = cmds.floatFieldGrp(self.end_frame, query=True, value1=True)
        
        # 1. DEEP SCAN SELECTION
        # Use dag=True to grab children (hierarchy)
        # Use shapes=True to skip transforms if you want, but getting everything is safer
        selection_tree = cmds.ls(sl=True, dag=True, long=True)
        
        if not selection_tree:
            cmds.warning("Nothing selected in viewport! Please select geometry or groups to export.")
            return

        attrs_to_patch = set()
        
        # Scan every single node in the hierarchy for our tag
        for node in selection_tree:
            json_attr = "USD_UserExportedAttributesJson"
            if cmds.attributeQuery(json_attr, node=node, exists=True):
                val = cmds.getAttr(f"{node}.{json_attr}")
                if val:
                    try:
                        data = json.loads(val)
                        # Collect ALL keys found
                        for key in data.keys():
                            attrs_to_patch.add(key)
                    except:
                        pass
        
        print(f"🔎 Scanning Selection Found These Attributes: {attrs_to_patch}")

        # 2. EXPORT (Standard Maya Behavior)
        # We assume the user wants to export what is selected.
        options = [
            "exportUVs=1",
            "exportColorSets=1",
            "exportAttributes=1",
            "defaultPrim=1",
            "shadingMode=none",      
            "exportMaterials=0",     
            "exportCameras=0",       
            "exportLights=0"         
        ]
        
        if export_anim:
            options.append("animation=1")
            options.append(f"startTime={start}")
            options.append(f"endTime={end}")
        else:
            options.append("animation=0") 
        
        cmds.file(file_path, force=True, options=";".join(options), typ="USD Export", pr=True, es=True)

        # 3. PATCH
        # We pass the list we discovered from the selection scan
        self.patch_usd_file(file_path, list(attrs_to_patch))

    def patch_usd_file(self, file_path, attr_list):
        if not attr_list:
            print("ℹ️ Exported successfully, but no custom attributes were detected to patch.")
            return

        stage = Usd.Stage.Open(file_path)
        if not stage: return

        total_fixed = 0
        
        for prim in stage.Traverse():
            for attr_name in attr_list:
                bad_name = f"userProperties:{attr_name}"
                bad_attr = prim.GetAttribute(bad_name)
                
                if bad_attr.IsValid():
                    good_name = f"primvars:{attr_name}"
                    new_attr = prim.CreateAttribute(good_name, Sdf.ValueTypeNames.Float)
                    
                    times = bad_attr.GetTimeSamples()
                    if times:
                        for t in times:
                            new_attr.Set(bad_attr.Get(t), t)
                    else:
                        new_attr.Set(bad_attr.Get())

                    primvar_api = UsdGeom.PrimvarsAPI(prim)
                    pv = primvar_api.GetPrimvar(attr_name)
                    pv.SetInterpolation(UsdGeom.Tokens.constant)
                    
                    prim.RemoveProperty(bad_name)
                    total_fixed += 1

        stage.GetRootLayer().Save()
        print(f"✅ PATCH COMPLETE: Fixed {total_fixed} attributes.")


def launch_usd_attribute_connector():
    """Launch the USD Attribute Connector tool."""
    try:
        # Check if window already exists and close it
        if cmds.window("USDAttrConnect", exists=True):
            cmds.deleteUI("USDAttrConnect")
        
        tool = UsdAttributeConnector()
        return tool
    except Exception as e:
        cmds.warning(f"Failed to launch USD Attribute Connector: {str(e)}")
        import traceback
        traceback.print_exc()
        return None