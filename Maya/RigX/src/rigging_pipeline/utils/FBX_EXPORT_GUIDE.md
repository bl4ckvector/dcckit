"""
FBX Export Tool Usage Guide - RigX Utility Tools

This module provides an easy-to-use FBX exporter for Maya that processes geometry exports.
Located under: RigX > Utility Tools > Others Tab > FBX Export section

================================================================================
FEATURES
================================================================================

The FBX Export tool performs the following operations:

1. ✓ Duplicate selected geometries (preserves originals)
2. ✓ Group duplicated geometries into a single "fbx_export" group
3. ✓ Remove '1' suffix from geometry names (e.g., "mesh1" -> "mesh")
4. ✓ Unlock all channels:
   - Translate X, Y, Z
   - Rotate X, Y, Z
   - Scale X, Y, Z
   - Visibility
5. ✓ Unparent geometries from their original parent
6. ✓ Scale the fbx_export group to desired value (default: 10.0)
7. ✓ Freeze transformations (scale)
8. ✓ Export to FBX with options:
   - Geometry only (no deformers/skin)
   - No materials
   - No animation
   - No history

================================================================================
USAGE
================================================================================

1. In Maya, open a scene with geometry:
   - Select the geometries you want to export
   - Open RigX Utility Tools (Shelf > RigX > Utility Tools)
   
2. Navigate to the "Others" tab

3. In the "FBX Export" section:
   - Click "Browse" to select the export location
   - (Optional) Adjust the "Scale Value" if needed (default: 10.0)
   
4. Make sure your desired geometries are selected

5. Click "Export Selected Geometries to FBX"

6. Wait for the operation to complete
   - A success message will appear in the viewport
   - The FBX file will be created at your specified location

================================================================================
PARAMETERS
================================================================================

Export Path (Required)
  - Text field and Browse button to select FBX save location
  - File must end with .fbx extension
  - Directory will be created if it doesn't exist

Scale Value (Optional)
  - Default: 10.0
  - Adjustable from 0.1 to 1000.0
  - Controls the scale of the fbx_export group before freezing

================================================================================
EXAMPLE WORKFLOW
================================================================================

Scenario: Export character body geometry scaled for game engine

1. Select mesh objects:
   - Select Body_GEO
   - Shift+Click Head_GEO
   - Shift+Click Hands_GEO

2. Open RigX Utility Tools
   - Click shelf button "RigX Utility Tools"

3. Configure export:
   - Click "Browse"
   - Navigate to: D:\Exports\MyCharacter\
   - Name file: Character_Body_Mesh.fbx
   - Scale Value: 10 (already default)

4. Execute:
   - Click "Export Selected Geometries to FBX"
   - Monitor the viewport for success message

5. Result:
   - New "fbx_export" group created in scene
   - Duplicate geometries (Body_GEO, etc.) created
   - Suffixes removed from duplicates
   - Group scaled and frozen
   - FBX file exported to specified location
   - Original geometries remain untouched

================================================================================
TECHNICAL DETAILS
================================================================================

Backend Module: fbx_export_utils.py
Main Class: FBXExporter

Methods:
  - validate_selection()        : Verify selected objects exist
  - duplicate_geometries()      : Create duplicates with suffix
  - remove_suffix_from_geometries() : Remove '1' suffix
  - unlock_geometry_channels()  : Unlock all transform channels
  - create_export_group()       : Create and organize hierarchy
  - scale_export_group()        : Scale group to specified value
  - freeze_scale()              : Apply transformations to geometry
  - export_to_fbx()             : Export to FBX with Maya FBX options
  - export_fbx_full_pipeline()  : Execute complete workflow

Undo Support:
  - Each operation is wrapped in an undo chunk
  - The entire operation can be undone with Ctrl+Z

Error Handling:
  - Validates all inputs before processing
  - Provides clear error messages
  - Attempts to clean up on failure

================================================================================
TROUBLESHOOTING
================================================================================

Problem: "No geometries selected" warning
Solution: Make sure you have selected mesh objects before clicking Export

Problem: "Export path must end with .fbx"
Solution: Ensure your file path ends with .fbx extension (e.g., model.fbx)

Problem: "Cannot rename" warnings for specific objects
Solution: Some geometry names may conflict. Check for existing objects in the scene

Problem: FBX file is empty or missing geometries
Solution: 
  - Verify geometries are valid mesh objects
  - Check that geometries are not locked in the outliner
  - Ensure sufficient disk space for export

================================================================================
ADVANCED USAGE
================================================================================

Using from Python/MEL:

    # In Maya Python Shell:
    from rigging_pipeline.utils.fbx_export_utils import export_fbx_with_options
    
    geometries = ['Body_GEO', 'Head_GEO']
    export_path = 'C:/Exports/character_mesh.fbx'
    scale_value = 10.0
    
    results = export_fbx_with_options(geometries, export_path, scale_value)
    
    if results['success']:
        print(f"Success: {results['message']}")
    else:
        print(f"Error: {results['message']}")

Customizing Scale Value:

  - The scale value can be any positive number
  - Common values:
    * 1.0   : No scaling (1:1 ratio)
    * 10.0  : Scale up 10x (default, common for game engines)
    * 0.1   : Scale down 10x
    * 100.0 : Ultra scale up

================================================================================
NOTES
================================================================================

- The original geometries in your Maya scene are NOT modified
- The fbx_export group and duplicated geometries remain in the scene
- You can delete these after exporting if needed
- The tool uses Python 2.7.x FBX SDK features compatible with Maya 2018+
- All operations respect Maya's undo system

================================================================================
VERSION HISTORY
================================================================================

1.0.0 (Initial Release)
  - Basic FBX export functionality
  - Geometry duplication and processing
  - Channel unlocking
  - Scale and freeze operations
  - UI integration with Utility Tools

================================================================================
"""
