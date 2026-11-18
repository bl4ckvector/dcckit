# CrowdX - Joint Skin Transfer Tool

CrowdX is a standalone Maya tool for transferring skin weights between joints using flexible mapping files. It can be launched directly from CrowdX or via the RigX shelf.

## Quick Start

### Launch from CrowdX
Copy and paste contents of `scripts/run_in_script_editor.py` into Maya's Python Script Editor and execute.

### Launch from RigX Shelf
1. Install RigX: `python Maya/RigX/scripts/install_maya.py`
2. In Maya, find the **CrowdX** button in the RigX shelf
3. Click to open the CrowdX window

## Features

### 1. Skeleton Snap & Import
Snap an imported skeleton to match the scene hierarchy exactly.

**Usage:**
- Select a **Mapping**: Choose from available `.json` mapping files (Biped Map, etc.)
  - Or click **Browse File** to load custom mapping file
- Select **Maya Skeleton**: Defaults to `config/crowd_Jnt.ma` 
  - Or click **Browse** to choose different skeleton file
- Click **Run Skeleton Snap**

**Mapping File Format (JSON):**
```json
{
  "name": "Biped Mapping",
  "description": "Standard biped skeleton mapping",
  "mappings": {
    "Root,Hips": "Hips",
    "Spine,Spine1": "Spine",
    "LeftShoulder,LeftArm": "LeftShoulder"
  }
}
```

Alternative text format (legacy):
```
Target=Source
Target1,Target2=Source
# Comment line
```

### 2. Joint Skin Transfer
Transfer skin weights between joints using mapping files.

**Usage:**
- Select a **Mapping**: Choose from available `.json` files or browse for custom file
- Add **Target Meshes**: 
  - Select mesh in viewport
  - Click **Add Selected Mesh**
- Click **Run Transfer**

## Configuration

### Available Mappings

Mapping files are stored in `config/` with `*_map.json` pattern:
- `config/biped_map.json` - Standard biped character mapping

To add new mappings:
1. Create new `config/my_custom_map.json` (or `config/quad_map.json`)
2. Restart Maya or reload CrowdX
3. New mapping appears in dropdown selector

### Default Skeleton File

The default skeleton used for import is `config/crowd_Jnt.ma`. This file contains a basic joint hierarchy that can be customized for your pipeline.

## Architecture

```
CrowdX/
├── src/
│   └── crowd_pipeline/          # CrowdX tool code
│       ├── bootstrap.py         # Path setup & hot-reload
│       ├── ui.py                # PySide2 main window
│       ├── skeleton_snap.py     # Skeleton snapping logic
│       ├── skin_transfer.py     # Skin weight transfer
│       ├── mapping_loader.py    # JSON/text mapping parser
│       └── __init__.py
├── config/
│   ├── biped_map.json           # Biped skeleton mapping
│   ├── crowd_Jnt.ma             # Default skeleton hierarchy
│   ├── icons/
│   └── shelves/
│       └── shelf_SkinX.mel       # CrowdX shelf button
├── scripts/
│   ├── install_maya.py          # Install to Maya prefs
│   ├── launch_toolkit.py         # Open main window
│   └── run_in_script_editor.py  # Dev testing
└── README.md
```

## Development & Hot-Reloading

CrowdX supports hot-reloading during development:

1. Edit Python files in `src/crowd_pipeline/`
2. Click the CrowdX shelf button OR run `reload_crowdx()` in Script Editor
3. Code changes load immediately without restarting Maya

## Troubleshooting

### "No mappings found" error
- Check that mapping files exist in `config/` with `*_map.json` naming
- Verify JSON files are valid (use online JSON validator)
- Restart Maya if mappings were added after startup

### Skeleton snap fails with "joint not found"
- Verify mapping file matches source skeleton joint names exactly
- Use "Browse File" to load alternative mapping
- Check console for detailed error messages

### Skin transfer shows "0 successful"
- Ensure mapping file is valid and contains expected joint mappings
- Verify meshes are properly selected and added to list
- Check that source joints exist in scene with exact names

## Version

CrowdX v1.3.0
