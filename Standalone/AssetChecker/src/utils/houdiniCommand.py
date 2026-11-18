#!/usr/bin/env python
"""
Optimized Houdini script for Asset Checker workflow.
Modular functions for each workflow step.
"""

import subprocess
import hou  # type: ignore
import os
os.environ["ASSET"] = "{ ASSET }"  # Set Houdini user preferences directory
import sys
import time
import datetime
from pxr import Usd, UsdGeom, Sdf, Vt # type: ignore
from typing import Dict, Any, Optional


class AssetCheckerWorkflow:
    """Asset Checker workflow class with modular functions."""
    
    def __init__(self):
        """Initialize the workflow."""
        self.workflow_params = {}
        self.render_engine = "Karma"  # Default render engine
    
    def normalize_path(self, path: str) -> str:
        """Normalize Windows paths for Houdini."""
        return path.replace("\\", "/")
    
    def parse_workflow_parameters(self) -> Dict[str, Any]:
        """Parse and normalize workflow parameters."""
        params = {
            'master': "{ master }",
            'output': "{ output }",
            'camera': "{ camera }",
            'camera_path': "{ camera_path }",
            'trn': "{ trn }",
            'frames_per_rig': "{ frames_per_rig }",
            'render_pass': "{ render_pass }",
            'samples_min': "{ samples_min }",
            'samples_max': "{ samples_max }",
            'resolution': "{ resolution }",
            'hdri': "{ hdri }",
            'hdri_path': "{ hdri_path }",
            'asset_rotation': "{ asset_rotation }",
            'light_rotation': "{ light_rotation }",
            'hardware': "{ hardware }",
            'prune_grooms': "{ prune_grooms }",
            'texture_path': "{ texture_path }",
            'render_engine': "{ render_engine }",
        }

        # Normalize paths
        params['output'] = self.normalize_path(params['output'])
        params['master'] = self.normalize_path(params['master'])
        params['hdri_path'] = self.normalize_path(params['hdri_path'])
        params['camera_path'] = self.normalize_path(params['camera_path'])
        params['texture_path'] = self.normalize_path(params['texture_path'])

        self.workflow_params = params
        return params
    
    def load_houdini_template(self) -> bool:
        """Load the Houdini template file."""
        print(f"Loading asset checker template for {self.workflow_params.get('render_engine', 'karma')}...")
        
        try:
            if self.workflow_params.get('render_engine', 'karma') == "prman":
                self.render_engine = "RenderMan"
                template_path = "Q:/METAL/templates/QC/assetChecker_prman.hip"
                if os.path.exists(template_path):
                    hou.hipFile.load(template_path)
                else:
                    print(f"Error: Template file not found at {template_path}")
                    return False
            else:
                self.render_engine = "Karma"
                template_path = "Q:/METAL/templates/QC/assetChecker_karma.hip"
                if os.path.exists(template_path):
                    hou.hipFile.load(template_path)
                else:
                    print(f"Error: Template file not found at {template_path}")
                    return False
            return True
        except Exception as e:
            print(f"Error loading template: {e}")
            return False

    def set_usd_stage_path(self, usd_path: str) -> bool:
        """Set USD path for stage node /stage/Master_USD_IN"""
        print(f"Setting USD path for /stage/Master_USD_IN: {usd_path}")
        
        try:
            stage_node = hou.node("/stage/Master_USD_IN")
            if stage_node:
                stage_node.parm("filepath1").set(usd_path)
                print("Set USD path for /stage/Master_USD_IN")
                return True
            else:
                print("Warning: Node /stage/Master_USD_IN not found")
                return False
        except Exception as e:
            print(f"Error setting USD path for stage node: {e}")
            return False
    
    def set_usd_camera_path(self, camera_path: str) -> bool:
        """Set USD path for stage node /stage/SequenceCam_USD_IN"""
        print(f"Setting camera path for /stage/SequenceCam_USD_IN: {camera_path}")

        try:
            camera_node = hou.node("/stage/SequenceCam_USD_IN")
            if camera_node:
                camera_node.parm("filepath1").set(camera_path)
                print("Set USD path for /stage/SequenceCam_USD_IN")
                return True
            else:
                print("Warning: Node /stage/SequenceCam_USD_IN not found")
                return False
        except Exception as e:
            print(f"Error setting USD path for camera node: {e}")
            return False

    def set_usd_geometry_path(self, usd_path: str) -> bool:
        """Set USD path for geometry import node /obj/geo1/usdimport1."""
        print(f"Setting USD path for /obj/geo1/usdimport1: {usd_path}")
        
        try:
            obj_node = hou.node("/obj/geo1")
            if obj_node:
                usd_import_node = obj_node.node("usdimport1")
                if usd_import_node:
                    usd_import_node.parm("filepath1").set(usd_path)
                    print("Set USD path for /obj/geo1/usdimport1")
                    return True
                else:
                    print("Warning: Node /obj/geo1/usdimport1 not found")
                    return False
            else:
                print("Warning: Node /obj/geo1 not found")
                return False
        except Exception as e:
            print(f"Error setting USD path for /obj/geo1/usdimport1: {e}")
            return False
    
    def setup_camera_position(self) -> bool:
        """Set camera position based on geometry bounding box."""
        print("Setting camera position based on bounding box of /obj/geo1...")
        
        try:
            obj_node = hou.node("/obj/geo1")
            cam_node = hou.node("/obj/cam_AssetChecker")
            
            if not obj_node or not cam_node:
                print("Warning: Required nodes not found for camera setup")
                return False
            
            sop_node = obj_node.displayNode()
            if not sop_node:
                print("Warning: No display node found in /obj/geo1")
                return False
                
            geo = sop_node.geometry()
            bbox = geo.boundingBox()
            center = bbox.center()
            size = bbox.sizevec()
            max_size = max(size)
            
            cam_position = (center[0], center[1], center[2] + max_size * 2)
            cam_node.parmTuple("t").set(cam_position)
            print(f"Camera positioned at: {cam_position}")
            return True
            
        except Exception as e:
            print(f"Error setting camera position: {e}")
            return False
    
    def cook_center_frame_node(self, node_path: str = "/obj/center_frame_bbox") -> bool:
        """Cook the center frame bounding box node."""
        try:
            center_frame_node = hou.node(node_path)
            if center_frame_node:
                print(f"Preparing to cook {node_path} node...")
                
                # Cook input dependencies first
                for input_node in center_frame_node.inputs():
                    if input_node:
                        print(f"Cooking dependency: {input_node.path()}")
                        input_node.cook(force=True)
                
                # Wait for node updates
                time.sleep(0.1)
                
                print(f"Cooking {node_path} node...")
                center_frame_node.cook(force=True)
                print("Node cooked successfully")
                return True
            else:
                print(f"Warning: Node {node_path} not found")
                return False
                
        except Exception as e:
            print(f"Error cooking {node_path} node: {e}")
            print("Continuing workflow despite cooking failure...")
            return False

    def set_prune_grooms(self, prune: str) -> bool:
        """Set the prune grooms parameter."""
        try:
            prune_groom_node = hou.node("/stage/prune_grooms")
            rgs_groom_node = hou.node("/stage/rgs_visibility_grooms")
            if prune == "1":
                print("Pruning grooms...")
                if prune_groom_node and rgs_groom_node:
                    prune_groom_node.parm("primpattern1").set("%type:BasisCurves") # prune all BasisCurves a.k.a. grooms
                    if self.render_engine == "Karma":
                        rgs_groom_node.parm("xn__primvarskarmaobjectrendervisibility_control_5bcfg").set("") # set render visibility off for grooms
                    else:
                        rgs_groom_node.parm("xn__primvarsriattributesvisibilitycamera_rzbckk").set(0) # set camera visibility off for grooms
                        rgs_groom_node.parm("xn__primvarsriattributesvisibilityindirect_02bckk").set(0) # set indirect visibility off for grooms
                        rgs_groom_node.parm("xn__primvarsriattributesvisibilitytransmission_j9bckk").set(0) # set transmission visibility off for grooms
                    print("Grooms pruned successfully") 
                    return True
                else:
                    print("Warning: Node /stage/prune_grooms  not found") 
                    return False
            else:
                return True  # No pruning needed, return success     
        except Exception as e:
            print(f"Error pruning grooms: {e}")
            return False

    def set_turntable_mode(self, trn_value: str, cam_prim: str) -> bool:
        """Set turntable rotation mode."""
        try:
            trn_node = hou.node("/stage/Zebu_Lookdev_Control")
            if trn_node:
                if self.workflow_params.get('camera', 'default') == "custom" and cam_prim != "":
                    trn_node.parm("trn_mode").set("1")  # Set to custom camera override turntable mode
                    print("Set turntable mode to custom camera override")
                else:
                    trn_node.parm("trn_mode").set(trn_value)
                    print(f"Set turntable mode to default asset turntable value")
                return True
            else:
                print("Warning: Node /stage/Zebu_Lookdev_Control not found")
                return False
        except Exception as e:
            print(f"Error setting turntable mode: {e}")
            return False

    def set_light_rig_controls(self, hdri: str, hdri_path: str, asset_rotation: str, light_rotation: str) -> bool:
        """ Set the light rigs and its controls. """
        try:
            light_control_node = hou.node("/stage/Zebu_Lookdev_Control")
            custom_domelight_node = hou.node("/stage/CustomHDRI")
            asset_rot = int(asset_rotation)
            light_rot = int(light_rotation)
            if light_control_node:
                if hdri == "sunny": # Sunny HDRI
                    light_control_node.parm("enable_dc").set(1)
                    light_control_node.parm("enable_lng").set(0)
                    light_control_node.parm("enable_cstm1").set(0)
                    light_control_node.parm("asset_rot_enable_dc").set(asset_rot)    #Asset rotation
                    light_control_node.parm("light_rot_enable_dc").set(light_rot)    #Light rotation
                elif hdri == "overcast": # Overcast HDRI
                    light_control_node.parm("enable_lng").set(1)
                    light_control_node.parm("enable_dc").set(0)
                    light_control_node.parm("enable_cstm1").set(0)
                    light_control_node.parm("asset_rot_enable_lng").set(asset_rot)  #Asset rotation
                    light_control_node.parm("light_rot_enable_lng").set(light_rot)  #Light rotation
                elif hdri == "sunnyOvercast": # Sunny & Overcast HDRI
                    light_control_node.parm("enable_dc").set(1)
                    light_control_node.parm("enable_lng").set(1)
                    light_control_node.parm("enable_cstm1").set(0)
                    light_control_node.parm("asset_rot_enable_dc").set(asset_rot)   #Asset rotation Sunny
                    light_control_node.parm("asset_rot_enable_lng").set(asset_rot)  #Asset rotation Overcast
                    light_control_node.parm("light_rot_enable_dc").set(light_rot)   #Light rotation Sunny
                    light_control_node.parm("light_rot_enable_lng").set(light_rot)  #Light rotation Overcast
                elif hdri == "custom": # Custom HDRI
                    light_control_node.parm("enable_dc").set(0)
                    light_control_node.parm("enable_lng").set(0)
                    light_control_node.parm("enable_cstm1").set(1)
                    light_control_node.parm("asset_rot_enable_cstm1").set(asset_rot) #Asset rotation
                    light_control_node.parm("light_rot_enable_cstm1").set(light_rot) #Light rotation
                    # Set custom HDRI path
                    if custom_domelight_node:
                        custom_domelight_node.parm("xn__inputstexturefile_r3ah").set(hdri_path)
                    else:
                        print("Warning: Node /stage/CustomHDRI not found, Setting custom domelight color as white")
                elif hdri == "sunnyOvercastCustom": # Sunny & Overcast & Custom HDRI
                    light_control_node.parm("enable_dc").set(1)
                    light_control_node.parm("enable_lng").set(1)
                    light_control_node.parm("enable_cstm1").set(1)
                    light_control_node.parm("asset_rot_enable_dc").set(asset_rot)   #Asset rotation Sunny
                    light_control_node.parm("asset_rot_enable_lng").set(asset_rot)  #Asset rotation Overcast
                    light_control_node.parm("asset_rot_enable_cstm1").set(asset_rot) #Asset rotation Custom
                    light_control_node.parm("light_rot_enable_dc").set(light_rot)   #Light rotation Sunny
                    light_control_node.parm("light_rot_enable_lng").set(light_rot)  #Light rotation Overcast
                    light_control_node.parm("light_rot_enable_cstm1").set(light_rot) #Light rotation Custom
                    #Set custom HDRI path
                    if custom_domelight_node:
                        custom_domelight_node.parm("xn__inputstexturefile_r3ah").set(hdri_path)
                    else:
                        print("Warning: Node /stage/CustomHDRI not found, Setting custom domelight color as white")
                else: # Default case
                    print("Warning: Unknown light rig type, setting default controls")
            else:
                print("Warning: Node /stage/Zebu_Lookdev_Control not found")
                return False
        except Exception as e:
            print(f"Error setting Light Rig controls : {e}")
            return False
    def set_frames_per_rig(self, frames_value: str, cam_start_frame: float, cam_end_frame: float, cam_prim: str) -> bool:
        """Set frames per rig parameter."""
        try:
            frames_node = hou.node("/stage/Zebu_Lookdev_Control")
            if frames_node:
                if self.workflow_params.get('camera', 'default') == "custom" and cam_prim != "":
                    # If custom camera is set, use its frame range
                    if ((cam_start_frame <= cam_end_frame) and (cam_start_frame >= 1001.0) and (cam_end_frame >= 1001.0)):
                        # Ensure the custom camera has a valid frame range
                        frames_node.parm("frame_per_rig").set(float((cam_end_frame - cam_start_frame) + 1))
                        print(f"Set frames per rig to: {int((cam_end_frame - cam_start_frame) + 1)} based on custom camera")
                    else:
                        print("Warning: Custom camera frame range is invalid, using default frames per rig value")
                        frames_node.parm("frame_per_rig").set(float(frames_value))
                        print(f"Set frames per rig to: {frames_value}")
                else:
                    frames_node.parm("frame_per_rig").set(float(frames_value))
                    print(f"Set frames per rig to: {frames_value}")

                # Set the geopath to rotate ########################### REMOVE LATER ################
                #frames_node.parm("geopath").set("/charSlenderLoris") ############# REMOVE LATER ############

                # Then click or execute the set_frame_range button
                frames_node.parm("set_frame_range").pressButton()
                return True
            else:
                print("Warning: Node /stage/Zebu_Lookdev_Control not found")
                return False
        except Exception as e:
            print(f"Error setting frames per rig: {e}")
            return False

    def set_texture_paths(self, texture_path: str, frames_per_rig: str) -> bool:
        """Set texture paths for the asset, if texture pass is enabled."""
        print(f"Setting texture paths: {texture_path}")
        
        try:
            if texture_path:
                texture_tt_node = hou.node("/stage/Texture_TT")
                actual_tex_path = ""
                if texture_tt_node:
                    texture_tt_node.parm("frame_per_rig").set(float(frames_per_rig))  # Set frames per rig

                    ## Temporary, REMOVE LATER #############
                    #texture_tt_node.parm("geopath").set("/charSlenderLoris") ############# REMOVE LATER ############
                    ##############################################

                    if self.workflow_params.get('camera', 'default') == "custom":
                        texture_tt_node.parm("enable_rot").set(0)  # Disable rotation for custom camera
                    else:
                        texture_tt_node.parm("enable_rot").set(1)  # Enable rotation for default camera
                    
                    if self.render_engine == "Karma":
                        actual_tex_path= f"{texture_path}/exr"
                    elif self.render_engine == "RenderMan":
                        actual_tex_path = f"{texture_path}/tex"
                    #file_list = [f for f in os.listdir(actual_tex_path) if os.path.isfile(os.path.join(actual_tex_path, f))]
                    #if self.render_engine == "Karma":
                    #    if not file_list or not any(f.endswith('.exr') for f in file_list):
                    #       print("Warning: No valid texture files found in the specified directory")
                    #        return False
                    #elif self.render_engine == "RenderMan":
                    #    if not file_list or not any(f.endswith('.tex') for f in file_list):
                    #        print("Warning: No valid texture files found in the specified directory")
                    #        return False
                    texture_tt_node.parm("texture_path").set(actual_tex_path)  # Set the texture path

                    texture_file_names = [f for f in os.listdir(actual_tex_path) if os.path.isfile(os.path.join(actual_tex_path, f))]
                    if not texture_file_names:
                        print(f"No texture files found in the specified path: {actual_tex_path}")
                    # Extract unique paths (assuming textures are in subdirectories)
                    unique_texture_names = set()
                    for i in texture_file_names:
                        texture_name_udim=os.path.splitext(i)[0] # Get the file name without extension
                        texture_extension = os.path.splitext(i)[1] # Get the file extension
                        texture_name = texture_name_udim[0:-4] # Remove the last 4 characters (e.g. "1001")
                        unique_texture_names.add(texture_name)
                    # Convert string parameters to appropriate types
                    unique_texture_length = len(unique_texture_names)
                    #total_frames = (int(frames_per_rig) * unique_texture_length) + 1000
                    texture_tt_node.parm("num_texture").set(unique_texture_length) # Set the number of textures

                    return True
                    #else:
                    #    print("Warning: No textures found in the current directory")
                    #    return False

                else:
                    print("Warning: Node /stage/Texture_TT not found")
                    return False

            else:
                print("Warning: No texture path found")
                return True
        except Exception as e:
            print(f"Error setting texture paths: {e}")
            return False

    def set_render_products(self, render_node: str, render_dir: str) -> bool:
        """Set render products based on the render pass."""
        print(f"Setting render products for {render_node}")
        try:
            if render_node == "beauty": # set products for beauty render pass
                hou.node("/stage/renderproduct_beauty_beauty").parm("productName").set(str(f"{render_dir}/$LIGHTRIG/beauty/$F4.exr"))
                if self.render_engine == "RenderMan":
                    hou.node("/stage/renderproduct_beauty_a").parm("productName").set(str(f"{render_dir}/$LIGHTRIG/Alpha/$F4.exr"))
                    hou.node("/stage/renderproduct_beauty_matteid0").parm("productName").set(f"{render_dir}/$LIGHTRIG/MatteID0/$F4.exr")
                    hou.node("/stage/renderproduct_beauty_matteid1").parm("productName").set(f"{render_dir}/$LIGHTRIG/MatteID1/$F4.exr")
                    hou.node("/stage/renderproduct_beauty_matteid2").parm("productName").set(f"{render_dir}/$LIGHTRIG/MatteID2/$F4.exr")
                    hou.node("/stage/renderproduct_beauty_matteid3").parm("productName").set(f"{render_dir}/$LIGHTRIG/MatteID3/$F4.exr")
                    hou.node("/stage/renderproduct_beauty_matteid4").parm("productName").set(f"{render_dir}/$LIGHTRIG/MatteID4/$F4.exr")
                    hou.node("/stage/renderproduct_beauty_matteid5").parm("productName").set(f"{render_dir}/$LIGHTRIG/MatteID5/$F4.exr")
                    hou.node("/stage/renderproduct_beauty_matteid6").parm("productName").set(f"{render_dir}/$LIGHTRIG/MatteID6/$F4.exr")
                    hou.node("/stage/renderproduct_beauty_matteid7").parm("productName").set(f"{render_dir}/$LIGHTRIG/MatteID7/$F4.exr")
                    hou.node("/stage/renderproductbeauty_matteidUserColor").parm("productName").set(f"{render_dir}/$LIGHTRIG/MatteID_UserColor/$F4.exr")
                hou.node("/stage/renderproduct_beauty_Ngn").parm("productName").set(str(f"{render_dir}/$LIGHTRIG/NormalGeometric/$F4.exr"))
                hou.node("/stage/renderproduct_beauty_uv").parm("productName").set(str(f"{render_dir}/$LIGHTRIG/uv/$F4.exr"))
                hou.node("/stage/renderproduct_beauty_pref").parm("productName").set(str(f"{render_dir}/$LIGHTRIG/Pref/$F4.exr"))
                hou.node("/stage/renderproduct_beauty_groomid").parm("productName").set(str(f"{render_dir}/$LIGHTRIG/groomid/$F4.exr"))
                hou.node("/stage/renderproduct_beauty_albedo").parm("productName").set(str(f"{render_dir}/$LIGHTRIG/albedo/$F4.exr"))
                hou.node("/stage/renderproduct_beauty_directDiffuse").parm("productName").set(str(f"{render_dir}/$LIGHTRIG/directDiffuse/$F4.exr"))
                hou.node("/stage/renderproduct_beauty_directSpecular").parm("productName").set(str(f"{render_dir}/$LIGHTRIG/directSpecular/$F4.exr"))
                hou.node("/stage/renderproduct_beauty_emissive").parm("productName").set(str(f"{render_dir}/$LIGHTRIG/emissive/$F4.exr"))
                hou.node("/stage/renderproduct_beauty_subsurface").parm("productName").set(str(f"{render_dir}/$LIGHTRIG/subsurface/$F4.exr"))
                hou.node("/stage/renderproduct_beauty_Nn").parm("productName").set(str(f"{render_dir}/$LIGHTRIG/Normal/$F4.exr"))
            elif render_node == "default": # set products for default render pass
                hou.node("/stage/renderproduct_default_beauty").parm("productName").set(str(f"{render_dir}/$LIGHTRIG/beauty/$F4.exr"))
                if self.render_engine == "RenderMan":
                    hou.node("/stage/renderproduct_default_a").parm("productName").set(str(f"{render_dir}/$LIGHTRIG/Alpha/$F4.exr"))
                hou.node("/stage/renderproduct_default_Ngn").parm("productName").set(str(f"{render_dir}/$LIGHTRIG/NormalGeometric/$F4.exr"))
                hou.node("/stage/renderproduct_default_uv").parm("productName").set(str(f"{render_dir}/$LIGHTRIG/uv/$F4.exr"))
                hou.node("/stage/renderproduct_default_pref").parm("productName").set(str(f"{render_dir}/$LIGHTRIG/Pref/$F4.exr"))
                hou.node("/stage/renderproduct_default_groomid").parm("productName").set(str(f"{render_dir}/$LIGHTRIG/groomid/$F4.exr"))
            elif render_node == "texture": # set products for texture render pass
                hou.node("/stage/renderproduct_texture_beauty").parm("productName").set(str(f"{render_dir}/beauty/$TEXTURENAME/$F4.exr"))
                hou.node("/stage/renderproduct_texture_Ngn").parm("productName").set(str(f"{render_dir}/NormalGeometric/$TEXTURENAME/$F4.exr"))
                hou.node("/stage/renderproduct_texture_uv").parm("productName").set(str(f"{render_dir}/uv/$TEXTURENAME/$F4.exr"))
                hou.node("/stage/renderproduct_texture_pref").parm("productName").set(str(f"{render_dir}/Pref/$TEXTURENAME/$F4.exr"))
                hou.node("/stage/renderproduct_texture_groomid").parm("productName").set(str(f"{render_dir}/groomid/$TEXTURENAME/$F4.exr"))
            else:
                print(f"Warning: Unknown render node {render_node}, skipping product setup")
                return False
            print(f"Render products set for {render_node} in {render_dir}")
            return True
        except Exception as e: 
            print(f"Error setting render products for {render_node}: {e}")
            return False

    def set_render_settings(self, cam_prim: str) -> bool:
        """Configure render settings based on the selected render engine."""
        print(f"Setting render settings for {self.render_engine}...")
        
        if self.render_engine != "Karma":
            if self.render_engine == "RenderMan":
                try:
                    # Get parameters from workflow
                    resolution = self.workflow_params.get('resolution', '1920x1080').split('x')
                    width = int(resolution[0])
                    height = int(resolution[1])
                    samples_min = int(self.workflow_params.get('samples_min', 9))
                    samples_max = int(self.workflow_params.get('samples_max', 128))
                    output_dir = self.workflow_params.get('output', '')
                    hardware_type = self.workflow_params.get('hardware', 'cpu')  # Default to CPU
                    
                    # RenderMan beauty settings
                    beauty_node = hou.node("/stage/prman_rendersettings_beauty")
                    beauty_edit_node_prman = hou.node("/stage/prman_rendersettings_beauty_edit")
                    if beauty_node:
                        beauty_node.parm("resolutionx").set(width)
                        beauty_node.parm("resolutiony").set(height)
                        beauty_edit_node_prman.parm("resolution1").set(width)
                        beauty_edit_node_prman.parm("resolution2").set(height)
                        render_dir = f"{output_dir}/prman/beauty"
                        beauty_node.parm("picture").set(render_dir)
                        self.set_render_products("beauty", render_dir)  # Set render products for beauty
                        beauty_node.parm("xn__riRiPixelVariance_n3ac").set(0.01)
                        beauty_node.parm("xn__rihiderminsamples_n3af").set(samples_min)
                        beauty_node.parm("xn__rihidermaxsamples_n3af").set(samples_max)
                        if cam_prim != "" and self.workflow_params.get('camera', 'default') == "custom":  # Check if camera type is custom &  cam_prim is not empty
                            beauty_node.parm("camera").set(str(cam_prim))
                            #beauty_edit_node_prman.parm("camera").set(str(cam_prim))  # Set camera for beauty edit node
                        print("Applied settings to prman_rendersettings_beauty")
                    else:
                        print("Warning: /stage/prman_rendersettings_beauty node not found")

                    # RenderMan default settings
                    default_node = hou.node("/stage/prman_rendersettings_default")
                    default_edit_node_prman = hou.node("/stage/prman_rendersettings_default_edit")
                    if default_node:
                        default_node.parm("resolutionx").set(width)
                        default_node.parm("resolutiony").set(height)
                        default_edit_node_prman.parm("resolution1").set(width)
                        default_edit_node_prman.parm("resolution2").set(height)
                        render_dir = f"{output_dir}/prman/default"
                        default_node.parm("picture").set(render_dir)
                        self.set_render_products("default", render_dir)  # Set render products for default
                        default_node.parm("xn__riRiPixelVariance_n3ac").set(0.01)
                        default_node.parm("xn__rihiderminsamples_n3af").set(samples_min)
                        default_node.parm("xn__rihidermaxsamples_n3af").set(samples_max)
                        if cam_prim != "" and self.workflow_params.get('camera', 'default') == "custom":  # Check if cam_prim is not empty
                            default_node.parm("camera").set(str(cam_prim))
                            default_edit_node_prman.parm("camera").set(str(cam_prim))  # Set camera for default edit node
                        print("Applied settings to prman_rendersettings_default")
                    else:
                        print("Warning: /stage/prman_rendersettings_default node not found")

                    # RenderMan reference settings
                    ref_node = hou.node("/stage/prman_rendersettings_ref")
                    if ref_node:
                        ref_node.parm("resolutionx").set(width)
                        ref_node.parm("resolutiony").set(height)
                        render_dir = f"{output_dir}/prman/ref"
                        #ref_node.parm("picture").set(render_dir)
                        ref_node.parm("xn__riRiPixelVariance_n3ac").set(0.01)
                        ref_node.parm("xn__rihiderminsamples_n3af").set(samples_min)
                        ref_node.parm("xn__rihidermaxsamples_n3af").set(samples_max)
                        if cam_prim != "" and self.workflow_params.get('camera', 'default') == "custom":  # Check if cam_prim is not empty
                            ref_node.parm("camera").set(str(cam_prim))
                        print("Applied settings to prman_rendersettings_ref")
                    else:
                        print("Warning: /stage/prman_rendersettings_ref node not found")

                    # RenderMan texture settings
                    texture_node = hou.node("/stage/prman_rendersettings_texture")
                    #texture_edit_node_prman = hou.node("/stage/prman_rendersettings_texture_edit")
                    if texture_node:
                        texture_node.parm("resolutionx").set(width)
                        texture_node.parm("resolutiony").set(height)
                        #texture_edit_node_prman.parm("resolution1").set(width)
                        #texture_edit_node_prman.parm("resolution2").set(height)
                        render_dir = f"{output_dir}/prman/texture/Unlit/$TEXTURENAME/$F4.exr"
                        texture_node.parm("picture").set(render_dir)
                        hou.node("/stage/usdrender_rop_texture").parm("outputimage").set(render_dir)
                        texture_node.parm("xn__riRiPixelVariance_n3ac").set(0.01)
                        texture_node.parm("xn__rihiderminsamples_n3af").set(samples_min)
                        texture_node.parm("xn__rihidermaxsamples_n3af").set(samples_max)
                        if cam_prim != "" and self.workflow_params.get('camera', 'default') == "custom":
                            texture_node.parm("camera").set(str(cam_prim))
                            #texture_edit_node_prman.parm("camera").set(str(cam_prim))  # Set camera for texture edit node
                        print("Applied settings to prman_rendersettings_texture")
                    else:
                        print("Warning: /stage/prman_rendersettings_texture node not found")

                    # Set hardware type
                    usdrender_beauty_node = hou.node("/stage/usdrender_rop_beauty")
                    usdrender_default_node = hou.node("/stage/usdrender_rop_default")
                    usdrender_ref_node = hou.node("/stage/usdrender_rop_ref")
                    usdrender_texture_node = hou.node("/stage/usdrender_rop_texture")
                    if usdrender_beauty_node and usdrender_default_node and usdrender_ref_node and usdrender_texture_node:
                        if hardware_type == "xpu": # set to XPU rendering, default will be CPU
                            usdrender_beauty_node.parm("renderer").set("HdPrmanXpuLoaderRendererPlugin")
                            usdrender_default_node.parm("renderer").set("HdPrmanXpuLoaderRendererPlugin")
                            usdrender_ref_node.parm("renderer").set("HdPrmanXpuLoaderRendererPlugin")
                            usdrender_texture_node.parm("renderer").set("HdPrmanXpuLoaderRendererPlugin")
                        print(f"Set to {hardware_type} rendering for RenderMan")

                    return True
                except Exception as e:
                    print(f"Error setting RenderMan render settings: {e}")
                    return False
            else:
                print(f"Skipping Karma-specific settings for {self.render_engine} renderer")
                return True
        
        if self.render_engine != "RenderMan":
            if self.render_engine == "Karma":
                try:
                    # Get parameters from workflow
                    resolution = self.workflow_params.get('resolution', '1920x1080').split('x')
                    width = int(resolution[0])
                    height = int(resolution[1])
                    samples_min = int(self.workflow_params.get('samples_min', 9))
                    samples_max = int(self.workflow_params.get('samples_max', 128))
                    output_dir = self.workflow_params.get('output', '')
                    hardware_type = self.workflow_params.get('hardware', 'cpu')  # Default to CPU

                    # Beauty render settings
                    beauty_node = hou.node("/stage/karmarendersettings_beauty")
                    beauty_edit_node = hou.node("/stage/karmarendersettings_beauty_edit")
                    if beauty_node:
                        beauty_node.parm("resolutionx").set(width)
                        beauty_node.parm("resolutiony").set(height)
                        beauty_edit_node.parm("resolution1").set(width)
                        beauty_edit_node.parm("resolution2").set(height)
                        render_dir = f"{output_dir}/karma/beauty"
                        beauty_node.parm("picture").set(render_dir)
                        self.set_render_products("beauty", render_dir)  # Set render products for beauty
                        beauty_node.parm("engine").set(hardware_type)  # Default to XPU/GPU
                        beauty_node.parm("samplesperpixel").set(samples_min)  # CPU samples
                        beauty_node.parm("pathtracedsamples").set(samples_max)  # XPU/GPU samples
                        if cam_prim != "" and self.workflow_params.get('camera', 'default') == "custom":  # Check if camera type is custom &  cam_prim is not empty
                            beauty_node.parm("camera").set(str(cam_prim))
                            beauty_edit_node.parm("camera").set(str(cam_prim))  # Set camera for beauty edit node
                        print("Applied settings to karmarendersettings_beauty")
                    else:
                        print("Warning: /stage/karmarendersettings_beauty node not found")
                    
                    # Default render settings
                    default_node = hou.node("/stage/karmarendersettings_default")
                    default_edit_node = hou.node("/stage/karmarendersettings_default_edit")
                    if default_node:
                        default_node.parm("resolutionx").set(width)
                        default_node.parm("resolutiony").set(height)
                        default_edit_node.parm("resolution1").set(width)
                        default_edit_node.parm("resolution2").set(height)
                        render_dir = f"{output_dir}/karma/default"
                        default_node.parm("picture").set(render_dir)
                        self.set_render_products("default", render_dir)  # Set render products for default
                        default_node.parm("engine").set(hardware_type)  # Default to XPU/GPU
                        default_node.parm("samplesperpixel").set(samples_min)  # CPU samples
                        default_node.parm("pathtracedsamples").set(samples_max)  # XPU/GPU samples
                        if cam_prim != "" and self.workflow_params.get('camera', 'default') == "custom":  # Check if cam_prim is not empty
                            default_node.parm("camera").set(str(cam_prim))
                            default_edit_node.parm("camera").set(str(cam_prim))  # Set camera for default edit node
                        print("Applied settings to karmarendersettings_default")
                    else:
                        print("Warning: /stage/karmarendersettings_default node not found")

                    # Texture render settings
                    texture_node = hou.node("/stage/karmarendersettings_texture")
                    #texture_edit_node = hou.node("/stage/karmarendersettings_texture_edit")
                    if texture_node:
                        texture_node.parm("resolutionx").set(width)
                        texture_node.parm("resolutiony").set(height)
                        #texture_edit_node.parm("resolution1").set(width)
                        #texture_edit_node.parm("resolution2").set(height)
                        render_dir = f"{output_dir}/karma/texture/Unlit/$TEXTURENAME/$F4.exr"
                        texture_node.parm("picture").set(render_dir)
                        #self.set_render_products("texture", render_dir)  # Set render products for texture
                        texture_node.parm("engine").set(hardware_type)  # Default to XPU/GPU
                        texture_node.parm("samplesperpixel").set(samples_min)  # CPU samples
                        texture_node.parm("pathtracedsamples").set(samples_max)  # XPU/GPU samples
                        if cam_prim != "" and self.workflow_params.get('camera', 'default') == "custom":  # Check if cam_prim is not empty
                            texture_node.parm("camera").set(str(cam_prim))
                            #texture_edit_node.parm("camera").set(str(cam_prim))  # Set camera for texture edit node
                        print("Applied settings to karmarendersettings_texture")
                    else:
                        print("Warning: /stage/karmarendersettings_texture node not found")
                    
                    # Reference render settings
                    ref_node = hou.node("/stage/karmarendersettings_ref")
                    if ref_node:
                        ref_node.parm("resolutionx").set(width)
                        ref_node.parm("resolutiony").set(height)
                        render_dir = f"{output_dir}/karma/ref"
                        #ref_node.parm("picture").set(render_dir))
                        ref_node.parm("engine").set(hardware_type)  # Default to XPU/GPU
                        ref_node.parm("samplesperpixel").set(samples_min)  # CPU samples
                        ref_node.parm("pathtracedsamples").set(samples_max)  # XPU/GPU samples
                        if cam_prim != "" and self.workflow_params.get('camera', 'default') == "custom":  # Check if cam_prim is not empty
                            ref_node.parm("camera").set(str(cam_prim))
                        print("Applied settings to karmarendersettings_ref")
                    else:
                        print("Warning: /stage/karmarendersettings_ref node not found")
                    
                    print(f"Set to {hardware_type} rendering for Karma")
                    
                    return True
                except Exception as e:
                    print(f"Error setting Karma render settings: {e}")
                    return False

    def execute_render_pass(self, render_pass: str, hdri: str) -> bool:
        """Execute the specified render pass."""
        try:
            lookdev_control_node = hou.node("/stage/Zebu_Lookdev_Control")
            if not lookdev_control_node:
                print("Warning: Node /stage/Zebu_Lookdev_Control not found")
                return False
            if (self.workflow_params.get('camera', 'default') == "custom") and (lookdev_control_node.parm("trn_mode").eval() == "1"):
                #set 'frames_per_rig' from lookdev control node variable 'frame_per_rig' 
                frames_per_rig = lookdev_control_node.parm("frame_per_rig").eval()
            else:
                #set 'frames_per_rig' from workflow parameters
                frames_per_rig = int(self.workflow_params.get('frames_per_rig', 1))
            beauty_node = hou.node("/stage/usdrender_rop_beauty")
            grey_node = hou.node("/stage/usdrender_rop_default")
            texture_node = hou.node("/stage/usdrender_rop_texture")
            texture_tt_node = hou.node("/stage/Texture_TT")
            # Set frame range based on current frame and frames_per_rig
            start_frame = 1001  # Standard start frame
            end_frame_texture = 1001  # Default end frame for texture node
            #Setting the end Frame by multiplying number of lightrigs
            if hdri == "sunnyOvercast":
                end_frame = start_frame + ((frames_per_rig*2) - 1) # 2 lightrigs 
            elif hdri == "sunnyOvercastCustom":
                end_frame = start_frame + ((frames_per_rig*3) - 1) # 3 lightrigs
            else:
                end_frame = start_frame + (frames_per_rig - 1) # 1 lightrig
            if beauty_node:
                # Set the frame range on the render node
                beauty_node.parm("f1").set(start_frame)
                beauty_node.parm("f2").set(end_frame)
            if grey_node:
                # Set the frame range on the render node
                grey_node.parm("f1").set(start_frame)
                grey_node.parm("f2").set(end_frame)
            if texture_node and texture_tt_node:
                # Set the frame range on the render node
                texture_node.parm("f1").set(start_frame)
                end_frame_texture = (int(texture_tt_node.parm("num_texture").eval()) * int(self.workflow_params.get('frames_per_rig', 1))) + 1000  # Set end frame for texture node
                texture_node.parm("f2").set(end_frame_texture)
                print(f"Set end frame for texture node: {end_frame_texture}")
            if render_pass == "beauty":
                print(f"Rendering frames {start_frame} to {end_frame}")
                out_node = hou.node("/out/fetch_rop_beauty")
                if out_node:
                    out_node.render()
                    print("Executed beauty render pass")
                    return True
                else:
                    print("Warning: Node /out/fetch_rop_beauty not found")
                    return False
                    
            elif render_pass == "grey":
                print(f"Rendering frames {start_frame} to {end_frame}")
                out_node = hou.node("/out/fetch_rop_default")
                if out_node:
                    out_node.render()
                    print("Executed grey render pass")
                    return True
                else:
                    print("Warning: Node /out/fetch_rop_default not found")
                    return False
            
            elif render_pass == "texture":
                    print(f"Rendering frames {start_frame} to {end_frame_texture}")
                    out_node = hou.node("/out/fetch_rop_texture")
                    if out_node:
                        out_node.render()
                        print("Executed texture render pass")
                        return True
                    else:
                        print("Warning: Node /out/fetch_rop_texture not found")
                        return False
                
            elif render_pass == "beautyTexture":
                    print(f"Rendering frames {start_frame} to {end_frame_texture}")
                    out_node = hou.node("/out/merge_beauty_texture")
                    if out_node:
                        out_node.render()
                        print("Executed beauty & texture render passes")
                        return True
                    else:
                        print("Warning: Node /out/merge_beauty_texture not found")
                        return False
            else:
                print(f"Unknown render pass: {render_pass}. No action taken.")
                return False
                
        except Exception as e:
            print(f"Error executing render pass: {e}")
            return False
    
    def save_hip_file(self, output_dir: str) -> Optional[str]:
        """Save the processed Houdini file with timestamp."""
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        output_hip = os.path.join(output_dir, f"asset_checker_{timestamp}.hip")
        
        try:
            hou.hipFile.save(output_hip)
            print(f"Saved processed hip file: {output_hip}")
            return output_hip
        except Exception as e:
            print(f"Error saving hip file: {e}")
            return None
    
    def make_video(self, output_dir: str) -> bool:
        """Create a video from the rendered frames."""
        print("Creating video from rendered frames...")
        try:
            # Assuming ffmpeg is installed and available in PATH
            video_output = os.path.join(output_dir, "rendered_video.mp4")
            command = [
                "Q:/METAL/softwares/Launchers/assetCheckerDaily.bat",
                video_output
            ]
            subprocess.run(command, check=True)
            print(f"Video created successfully: {video_output}")
            return True
        except subprocess.CalledProcessError as e:
            print(f"Error creating video: {e}")
            return False

    def run_workflow(self) -> bool:
        """Execute the complete asset checker workflow."""
        print("Starting Asset Checker workflow...")
        
        # Parse parameters
        params = self.parse_workflow_parameters()
        
        # Load template
        if not self.load_houdini_template():
            print("Failed to load template. Exiting.")
            return False
        
        # Set USD paths
        usd_path = params['master']
        print(f"Setting USD master path: {usd_path}")

        # Set custom camera path if specified
        cam_prim = ""
        cam_start_frame = 1001  # Default start frame
        cam_end_frame = 1001  # Default end frame
        custom_camera_success = False  # Track custom camera success
        if self.workflow_params.get('camera', 'default') == "custom":
            cam_path = params['camera_path']
            if cam_path != "":
                print(f"Setting camera path: {cam_path}")
                custom_camera_success = self.set_usd_camera_path(cam_path)
                if not (custom_camera_success):
                    print("Warning: Failed to set custom camera path, using default camera")
                else:
                    # Open the custom camera USD file to get the camera prim and frame range
                    cam_stage = Usd.Stage.Open(cam_path)
                    if cam_stage:
                        cam_prim_list = list(x.GetPath() for x in cam_stage.Traverse() if x.IsA(UsdGeom.Camera)) # Get the camera prim list
                        cam_prim = (cam_prim_list[0] if len(cam_prim_list) > 0 else "") # Get the first camera prim
                        if cam_prim == "":
                            print("Warning: No camera prim found in the custom camera USD file, using default camera")
                        else:
                            cam_start_frame = cam_stage.GetStartTimeCode() # getting start frame from the custom camera USD file
                            cam_end_frame = cam_stage.GetEndTimeCode() # getting end frame from the custom camera USD file
        

        stage_success = self.set_usd_stage_path(usd_path)
        geo_success = self.set_usd_geometry_path(usd_path)
        
        if not (stage_success or geo_success):
            print("Warning: Failed to set USD paths on any nodes")
        
        
        # Setup camera
        self.setup_camera_position()
        
        # Cook center frame node
        self.cook_center_frame_node()

        
        # Set additional parameters
        print("Setting additional parameters...")
        self.set_prune_grooms(params['prune_grooms'])
        self.set_turntable_mode(params['trn'], cam_prim)
        self.set_light_rig_controls(params['hdri'], params['hdri_path'], params['asset_rotation'], params['light_rotation'])
        self.set_frames_per_rig(params['frames_per_rig'], cam_start_frame, cam_end_frame, cam_prim)
        if 'texture' in self.workflow_params.get('render_pass', 'default'): # Check if texture pass is enabled
            self.set_texture_paths(params['texture_path'], params['frames_per_rig']) #set texture paths if texture pass is enabled

        # Set render settings
        self.set_render_settings(cam_prim)

        # Save file
        saved_file = self.save_hip_file(params['output'])
        
        if saved_file:
            print(f"Hip file saved successfully: {saved_file}")
            # And Execute render pass
            result = self.execute_render_pass(params['render_pass'], params['hdri'])
            if not result:
                print("Error executing render pass. Exiting workflow.")
                return False
            else:
                print(f"Render pass {params['render_pass']} executed successfully.")
                made_video = self.make_video(params['output'])
            if not made_video:
                print("Error creating video from rendered frames. Exiting workflow.")
                return False
            else:
                print("Video created successfully from rendered frames.")
                print("Asset Checker workflow completed successfully!")
            return True
        else:
            print("Workflow completed with errors.")
            return False


def main():
    """Main workflow function."""
    workflow = AssetCheckerWorkflow()
    success = workflow.run_workflow()
    
    if not success:
        sys.exit(1)


if __name__ == "__main__":
    main()