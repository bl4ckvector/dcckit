# CrowdX - Quick Start Guide

## What Was Created

I've built **CrowdX**, a complete Maya Python tool for transferring skin weights between joints using text-based mapping files. The tool follows your pipeline's architecture and conventions.

### Tool Structure
```
Maya/CrowdX/
├── src/crowd_pipeline/          # Main Python package
│   ├── bootstrap.py            # Path setup & reload
│   ├── skin_transfer.py        # Core transfer logic
│   ├── ui.py                   # PySide2 window
│   └── __init__.py
├── config/shelves/
│   └── shelf_CrowdX.mel         # Maya shelf button
├── scripts/
│   ├── install_maya.py         # Installation script
│   └── test_crowdx.py           # Test/demo script
├── example_mapping.txt         # Sample mapping file
├── install_maya.bat            # Windows installer
├── install_maya.sh             # Mac/Linux installer
└── README.md                   # Full documentation
```

## Quick Setup (Run in Maya Script Editor)

The simplest way to try CrowdX:

1. Open Maya Script Editor: **Windows > General Editors > Script Editor**
2. Switch to **Python** tab
3. Copy-paste this code:

```python
import sys
from pathlib import Path

# Point to your CrowdX installation
crowdx_path = Path(r"C:\Users\mohanraj.s\Documents\GitHub\PIPELINE-TOOLS\Maya\CrowdX\src")
common_utils_path = crowdx_path.parent.parent / "common_utils"

sys.path.insert(0, str(crowdx_path))
sys.path.insert(0, str(common_utils_path))

from crowd_pipeline import show_crowdx_window
show_crowdx_window()
```

4. Click **Execute** button
5. The CrowdX window opens immediately

**Note:** Adjust the path if your GitHub repo is in a different location.

## Usage

### Selecting Meshes in Maya

Before clicking "Add Selected Mesh", make sure you've properly selected mesh geometry:

**✓ Correct ways to select:**
- Click directly on a mesh in the viewport
- Select the mesh's transform node in the outliner
- Select the mesh shape node in the outliner
- Multi-select: Shift+click multiple meshes, then add all at once

**✗ Won't work:**
- Selecting groups or hierarchies
- Selecting joints/bones (these go in the mapping file)
- Selecting locators or other non-mesh objects

### Step 1: Create a Mapping File

Create a text file with joint mappings:

```
# Single source to target
Root=Hips
Spine=Chest

# Multiple sources combine to one target
Root_M,Spine1_M,Spine2_M=Hips
Shoulder_L,Shoulder_R=Chest
```

**Key Features:**
- **Single mapping**: `SourceJoint=TargetJoint`
- **Multiple sources**: `Source1,Source2,Source3=TargetJoint`
  - Weights from all sources are **combined** on the target
  - No spaces around commas: `Root_M,Spine1_M,Spine2_M`
- Comments start with `#`
- One mapping per line

### Step 2: Open CrowdX

Click the **CrowdX** shelf button in Maya.

### Step 3: Select Mapping & Meshes

1. **Browse...** → Select your mapping file
2. **Add Selected Mesh** → Select meshes in viewport and click to add them
3. **Transfer Skin** → Watch the log as it processes

### Step 4: Check Results

The transfer log shows:
- ✓ Successful transfers
- ✗ Failed transfers with reasons
- Summary statistics

## Key Features

✅ **Text-Based Mapping** — Simple `Source=Target` format, one per line
✅ **Batch Processing** — Transfer skin on multiple meshes at once
✅ **Visual Feedback** — Real-time transfer log
✅ **Error Handling** — Robust error messages for debugging
✅ **Hot-Reload** — Click shelf button to reload code during development
✅ **No External Dependencies** — Uses only Maya + PySide2 (bundled)

## Python API

For scripting, you can use the `SkinTransfer` class directly:

```python
from crowd_pipeline.skin_transfer import SkinTransfer

# Create manager
transfer = SkinTransfer()

# Load mapping from file
mapping = transfer.parse_mapping_file("path/to/mapping.txt")
transfer.load_mapping(mapping)

# Transfer on one mesh
successful, failed = transfer.transfer_skin("meshName")

# Or multiple meshes
results = transfer.transfer_multiple_meshes(["mesh1", "mesh2", "mesh3"])
print(results)  # {"mesh1": (3, 0), "mesh2": (3, 1), ...}
```

## File Format Reference

### Mapping File (.txt)

```
# Lines starting with # are comments
# One mapping per line: SourceJoint=TargetJoint

Root=Hips               # Transfer Root weights to Hips
Spine=Chest
Shoulder_L=Arm_L
# You can comment out mappings to skip them
# OldJoint=NewJoint
```

**Rules:**
- One joint pair per line
- Format: `SourceJoint=TargetJoint`
- Whitespace around `=` is trimmed
- Empty lines and comments (lines starting with `#`) are ignored
- Joint names are case-sensitive and must match exactly

## How It Works

1. **Load Mapping**: Parses text file into a dictionary
2. **Find Skin Cluster**: Gets the `skinCluster` node for each mesh
3. **Query Source Weights**: Gets weight values for source joint
4. **Apply to Target**: Sets the exact same weights on target joint
5. **Verify**: Checks that both source and target joints exist

### Weight Transfer

CrowdX copies weights vertex-by-vertex. If the source joint has 0.5 weight on vertex 0, the target joint will get exactly 0.5 weight on that same vertex.

## Common Use Cases

### Character Rig Rework
You've updated your rig structure and need to transfer skin to new joints:
```
# old_rig_to_new_rig.txt
RootCtl=NewHips
SpineCtl=NewChest
ArmL_Ctl=NewArmL
```

### Skeleton Standardization
Transfer from non-standard names to your pipeline standard:
```
# custom_to_standard.txt
Bone_001=Hips
Bone_002=Spine
Bone_003=Chest
```

### Batch Character Setup
Use one mapping file for all characters in an asset library.

## Troubleshooting

| Issue | Solution |
|-------|----------|
| "No mesh selected" error | Select a mesh geometry in the viewport, then click "Add Selected Mesh". You can select the mesh shape directly OR its transform. |
| Mesh won't add to list | Make sure the object is actually a mesh (not a group or locator). Try selecting its shape node explicitly. |
| Transfer fails after adding mesh | The mesh needs a skin cluster. Apply smooth bind to it first: `Skin > Bind Skin > Smooth Bind` |
| "No skin cluster found" | Mesh hasn't been skinned yet. Use `Skin > Bind Skin > Smooth Bind` on the mesh. |
| Joint names not found | Check spelling in your mapping file - joint names are **case-sensitive** and must match exactly. |
| Maya crashes | Save your scene first, test with a simple mapping on one mesh. |
| Window won't open | Make sure the path in the Script Editor code points to your actual CrowdX installation location. |

## Development & Hot-Reload

When modifying Python files in `src/crowd_pipeline/`:

1. Edit the `.py` file
2. Click the CrowdX shelf button
3. Changes reload automatically (no Maya restart needed)

This works because the shelf button calls `reload_all()` which purges old modules.

## File Locations

| File | Purpose |
|------|---------|
| `src/crowd_pipeline/bootstrap.py` | Path setup, reload logic |
| `src/crowd_pipeline/skin_transfer.py` | Core transfer engine |
| `src/crowd_pipeline/ui.py` | PySide2 UI window |
| `config/shelves/shelf_CrowdX.mel` | Shelf button definition |
| `scripts/install_maya.py` | Installation entry point |
| `scripts/test_crowdx.py` | Test/demo script |
| `example_mapping.txt` | Sample joint mapping |
| `README.md` | Full documentation |

## Version

- **CrowdX v1.0.0** (2026-06-18)
- Requires: Maya 2020+ with PySide2
- License: Same as PIPELINE-TOOLS repository

## Support

For questions or issues:
1. Check the **Transfer Log** in the UI for specific error messages
2. Review the **README.md** in Maya/CrowdX/ for detailed docs
3. Test with **example_mapping.txt** first
4. Run **scripts/test_crowdx.py** for diagnostic info

---

**Happy rigging!** 🎨
