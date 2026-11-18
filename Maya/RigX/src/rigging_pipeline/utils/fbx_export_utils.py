"""
FBX Export Utility Module for RigX

Provides functionality to:
- Duplicate selected geometries
- Create groups and organize hierarchy
- Unlock channels
- Scale geometries
- Export to FBX with specific options
"""

import os

try:
    import maya.cmds as cmds
    MAYA_AVAILABLE = True
except ImportError:
    MAYA_AVAILABLE = False
    print("Warning: Maya modules not available.")


class FBXExporter:
    """Handles FBX export operations for rigged geometry"""
    
    def __init__(self):
        """Initialize FBX exporter"""
        self.export_group_name = "fbx_export"
        self.duplicated_geos = []
        self.export_group = None
    
    def validate_selection(self, selection):
        """Validate that selection exists and objects are valid"""
        if not selection:
            cmds.warning("No geometries selected. Please select the geometries to export.")
            return False
        
        for obj in selection:
            if not cmds.objExists(obj):
                cmds.warning(f"Object '{obj}' does not exist.")
                return False
        
        return True
    
    def duplicate_geometries(self, geometries):
        """Duplicate selected geometries without renaming them"""
        duplicated = []
        
        cmds.undoInfo(openChunk=True, chunkName="FBXExportDuplicate")
        
        try:
            for geo in geometries:
                # Duplicate the geometry - keeps Maya default naming (geo1, geo2, etc)
                dup = cmds.duplicate(geo)[0]
                duplicated.append(dup)
                print(f"✓ Duplicated: {geo} -> {dup}")
            
            cmds.undoInfo(closeChunk=True)
            self.duplicated_geos = duplicated
            return duplicated
            
        except Exception as e:
            cmds.undoInfo(closeChunk=True)
            raise RuntimeError(f"Error duplicating geometries: {str(e)}")
    
    def unlock_geometry_channels(self, geometries):
        """Unlock all channels for geometries"""
        channels_to_unlock = [
            'translateX', 'translateY', 'translateZ',
            'rotateX', 'rotateY', 'rotateZ',
            'scaleX', 'scaleY', 'scaleZ',
            'visibility'
        ]
        
        cmds.undoInfo(openChunk=True, chunkName="FBXExportUnlockChannels")
        
        try:
            for geo in geometries:
                for channel in channels_to_unlock:
                    attr = f"{geo}.{channel}"
                    if cmds.objExists(attr):
                        try:
                            cmds.setAttr(attr, lock=False)
                            if cmds.getAttr(attr, settable=True):
                                cmds.setAttr(attr, keyable=True)
                        except Exception:
                            pass
                
                print(f"✓ Unlocked channels for: {geo}")
            
            cmds.undoInfo(closeChunk=True)
            
        except Exception as e:
            cmds.undoInfo(closeChunk=True)
            raise RuntimeError(f"Error unlocking channels: {str(e)}")
    
    def create_export_group(self, geometries):
        """Create a group named 'fbx_export' and parent geometries to it"""
        cmds.undoInfo(openChunk=True, chunkName="FBXExportCreateGroup")
        
        try:
            # Create the export group
            if cmds.objExists(self.export_group_name):
                export_group = self.export_group_name
                print(f"✓ Using existing group: {export_group}")
            else:
                export_group = cmds.createNode('transform', name=self.export_group_name)
                print(f"✓ Created group: {export_group}")
            
            # Unparent and parent geometries to the group
            for geo in geometries:
                try:
                    # Get current parent
                    current_parent = cmds.listRelatives(geo, parent=True)
                    
                    # Unparent from current parent if exists
                    if current_parent:
                        cmds.parent(geo, world=True)
                        print(f"✓ Unparented: {geo}")
                    
                    # Parent to export group
                    cmds.parent(geo, export_group)
                    cmds.rename(geo, geo.rstrip('1'))
                    print(f"✓ Parented: {geo} to {export_group}")
                    
                except Exception as e:
                    cmds.warning(f"Could not parent '{geo}': {str(e)}")
            
            cmds.undoInfo(closeChunk=True)
            self.export_group = export_group
            return export_group
            
        except Exception as e:
            cmds.undoInfo(closeChunk=True)
            raise RuntimeError(f"Error creating export group: {str(e)}")
    
    def scale_export_group(self, export_group, scale_value=10.0):
        """Scale the export group to the specified value"""
        cmds.undoInfo(openChunk=True, chunkName="FBXExportScale")
        
        try:
            cmds.setAttr(f"{export_group}.scaleX", scale_value)
            cmds.setAttr(f"{export_group}.scaleY", scale_value)
            cmds.setAttr(f"{export_group}.scaleZ", scale_value)
            
            print(f"✓ Scaled {export_group} to {scale_value}")
            cmds.undoInfo(closeChunk=True)
            
        except Exception as e:
            cmds.undoInfo(closeChunk=True)
            raise RuntimeError(f"Error scaling export group: {str(e)}")
    
    def freeze_scale(self, export_group):
        """Freeze transformations (scale) for the export group"""
        cmds.undoInfo(openChunk=True, chunkName="FBXExportFreezeScale")
        
        try:
            cmds.makeIdentity(export_group, apply=True, scale=True, translate=False, rotate=False)
            print(f"✓ Froze scale for: {export_group}")
            cmds.undoInfo(closeChunk=True)
            
        except Exception as e:
            cmds.undoInfo(closeChunk=True)
            raise RuntimeError(f"Error freezing scale: {str(e)}")
    
    def export_to_fbx(self, export_group, export_path):
        """Export the export group to FBX format"""
        if not export_path.lower().endswith('.fbx'):
            raise ValueError("Export path must end with .fbx")
        
        # Ensure directory exists
        export_dir = os.path.dirname(export_path)
        if export_dir and not os.path.exists(export_dir):
            os.makedirs(export_dir)
        
        cmds.undoInfo(openChunk=True, chunkName="FBXExportFile")
        
        try:
            # Select the export group
            cmds.select(export_group, noExpand=True)
            
            # Export to FBX using cmds.file
            # Notes: Using proper Maya cmds.file() API instead of MEL
            cmds.file(
                export_path,
                force=True,
                type="FBX export",
                pr=True,
                es=True
            )
            
            print(f"✓ Exported FBX to: {export_path}")
            cmds.undoInfo(closeChunk=True)
            return True
            
        except Exception as e:
            cmds.undoInfo(closeChunk=True)
            raise RuntimeError(f"Error exporting FBX: {str(e)}")
    
    def export_fbx_full_pipeline(self, geometries, export_path, scale_value=10.0):
        """Run the complete FBX export pipeline"""
        results = {
            'success': False,
            'duplicated': [],
            'grouped': None,
            'export_path': export_path,
            'message': ''
        }
        
        try:
            # Step 1: Validate selection
            if not self.validate_selection(geometries):
                results['message'] = "Invalid selection"
                return results
            
            # Step 2: Duplicate geometries (keeps original Maya naming)
            duplicated = self.duplicate_geometries(geometries)
            results['duplicated'] = duplicated
            
            # Step 3: Unlock channels
            self.unlock_geometry_channels(duplicated)
            
            # Step 4: Create export group and parent geometries
            export_group = self.create_export_group(duplicated)
            results['grouped'] = export_group
            
            # Step 5: Scale the export group
            self.scale_export_group(export_group, scale_value)
            
            # Step 6: Freeze scale
            self.freeze_scale(export_group)
            
            # Step 7: Export to FBX
            self.export_to_fbx(export_group, export_path)
            
            results['success'] = True
            results['message'] = f"Successfully exported to: {export_path}"
            
        except Exception as e:
            results['message'] = f"Error: {str(e)}"
            print(f"❌ FBX Export Error: {str(e)}")
        
        return results


def export_fbx_with_options(geometries, export_path, scale_value=10.0):
    """Convenience function to run the full FBX export pipeline"""
    exporter = FBXExporter()
    return exporter.export_fbx_full_pipeline(geometries, export_path, scale_value)
