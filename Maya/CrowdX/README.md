# CrowdX - Joint Skin Transfer Tool

**Version:** 1.3.0

Transfer skin weights from one joint to another in Maya using text-based mapping files.

## What It Does

CrowdX transfers skin weights **from source joints to target joints**. The process:

1. **Extracts** weights from source joint(s) using OpenMaya API
2. **Combines** weights in memory
3. **Applies** weights to target joint(s) in a single batch operation
4. **Removes** weights from source joint(s) (fully transfers them)

**Key features:**
- Weights are **moved**, not copied
- Uses **OpenMaya API 2.0** for maximum performance
- All transfers happen **in memory** before writing back to Maya
- Single batch write operation with automatic normalization
- Source joint weights become zero after transfer
- If multiple sources map to one target, their weights are combined
- **Extremely fast** even for large meshes with thousands of joints

## Installation

### Quick Test (Script Editor)

1. Open Maya Script Editor: **Windows > General Editors > Script Editor**
2. Switch to **Python** tab
3. Copy-paste the code from `scripts/run_in_script_editor.py`
4. Click **Execute**

## Usage

### 1. Create a Mapping File

Create a text file (e.g., `joint_mapping.txt`) with your joint mappings:

```
# Single source to target
Root=Hips
Spine=Chest
Shoulder_L=Arm_L

# Multiple sources combine to one target
Root_M,Spine1_M,Spine2_M=Hips
Shoulder_L,Shoulder_R=Chest
```

**Format Rules:**
- **Single mapping**: `SourceJoint=TargetJoint`
- **Multiple sources**: `Source1,Source2,Source3=TargetJoint` (comma-separated, no spaces)
- Lines starting with `#` are comments
- Empty lines are ignored
- Source and target joints must exist in the skin cluster
- Multiple source weights are **combined (added together)** on the target joint

### 2. Open CrowdX

Click the **CrowdX** button on your shelf to open the transfer window.

### 3. Load Mapping File

1. Click **Browse...** to select your mapping file
2. The file path will appear in the "Mapping File" field

### 4. Select Target Meshes

1. Select meshes in the viewport that need skin transfer
2. Click **Add Selected Mesh** to add them to the list
3. Repeat for multiple meshes, or use **Clear All** to reset

### 5. Transfer Skin

1. Click **Transfer Skin** to execute the transfer
2. The transfer log will show:
   - ✓ Successful transfers
   - ✗ Failed transfers (with reasons)
   - Summary statistics

## Performance

CrowdX v1.2.0+ is heavily optimized for batch operations:

- **Viewport suspension**: Disables viewport updates during all transfers for maximum speed
- **Batch undo**: Groups all transfers into a single undo operation
- **Native Maya algorithm**: Uses `transformMoveWeights` for reliability and performance
- **Multi-mesh support**: Processes multiple meshes with a single viewport pass

**Benchmark examples:**
- ~50 joint mappings on 1 mesh: <1 second
- 10 meshes × 20 joint mappings: 2-3 seconds
- Scales linearly with mesh complexity (vertex count)

Speed depends on:
- Number of vertices per mesh (primary factor)
- Number of joint mappings
- Maya scene complexity

## Requirements

- Maya 2020+
- PySide2 (bundled with Maya)
- Selected skin clusters must contain both source and target joints

## Error Messages

| Error | Cause | Solution |
|-------|-------|----------|
| `No skin cluster found on {mesh}` | Mesh has no skin cluster | Ensure mesh is properly skinned |
| `Source joint '{joint}' not found in {skin_cluster}` | Joint not in skin cluster | Check joint name spelling in mapping |
| `Target joint '{joint}' not found in {skin_cluster}` | Joint not in skin cluster | Check joint name spelling in mapping |
| `Weight count doesn't match vertex count` | Internal error | Report to development team |

## Development

### Hot-Reload During Development

Every time you click the shelf button, the latest code is reloaded:

```python
# This happens automatically via the shelf button:
from skin_pipeline.bootstrap import reload_all
reload_all()  # Purges and reloads all skin_pipeline modules
```

Edit Python files and click the shelf button to see changes without restarting Maya.

### File Structure

```
CrowdX/
├── src/crowd_pipeline/
│   ├── bootstrap.py          # Path setup and reload
│   ├── skin_transfer.py      # Core transfer logic
│   ├── ui.py                 # PySide2 window
│   └── __init__.py           # Package exports
├── config/shelves/
│   └── shelf_CrowdX.mel       # Maya shelf configuration
├── scripts/
│   └── install_maya.py       # Installation script
└── README.md                 # This file
```

## API Reference

### SkinTransfer Class

```python
from skin_pipeline.skin_transfer import SkinTransfer

# Initialize
transfer = SkinTransfer()

# Load mapping from file
mapping = transfer.parse_mapping_file("path/to/mapping.txt")
transfer.load_mapping(mapping)

# Or load directly
transfer.load_mapping({"Root": "Hips", "Spine": "Chest"})

# Transfer on single mesh
successful, failed = transfer.transfer_skin("mesh_name")

# Transfer on multiple meshes
results = transfer.transfer_multiple_meshes(["mesh1", "mesh2", "mesh3"])
```

### Example Script

```python
import maya.cmds as cmds
from skin_pipeline.skin_transfer import SkinTransfer

# Setup
transfer = SkinTransfer()

# Single and multiple mappings
transfer.load_mapping({
    "Root": "Hips",
    "Spine": "Chest",
    "Root_M,Spine1_M,Spine2_M": "Hips",  # Combine weights
    "Shoulder_L,Shoulder_R": "Chest",    # Combine weights
})

# Get all meshes with skin
meshes = cmds.ls(type="mesh")
skinned_meshes = [m for m in meshes if cmds.listHistory(m, type="skinCluster")]

# Transfer
results = transfer.transfer_multiple_meshes(skinned_meshes, verbose=True)

# Print summary
for mesh, (success, fail) in results.items():
    print(f"{mesh}: {success} successful, {fail} failed")
```

**Multiple Source Behavior:**
- Weights from all source joints are **added together**
- Applied to the target joint with normalization enabled
- Useful for consolidating multi-joint influences into a single joint

## Troubleshooting

### Window doesn't appear
- Ensure Maya is running
- Check that PySide2 is available: `import PySide2` in Maya's Script Editor
- Verify CrowdX was installed correctly

### Transfer fails silently
- Check the transfer log for error messages
- Verify joint names in mapping file match exactly (case-sensitive)
- Ensure target mesh has a skin cluster with both source and target joints

### Maya crashes
- Try with a simpler mapping first
- Ensure no other scripts are modifying skin clusters simultaneously
- Save your scene before running transfers

## Version History

### v1.2.0 (2026-06-19)
- **Performance optimization**: Batched viewport suspension for all transfers
- Uses Maya's native `transformMoveWeights` algorithm
- Faster processing for large batch operations
- Undo operation grouping for cleaner history

### v1.1.0 (2026-06-19)
- Multiple source-to-target mappings (e.g., `Source1,Source2,Source3=Target`)
- Weight combining for consolidated transfers
- Improved error messages and logging

### v1.0.0 (2026-06-18)
- Initial release
- Text-based joint mapping
- Batch mesh processing
- Visual transfer log
- Hot-reload support

## Support

For issues or feature requests, contact the pipeline team or create an issue in the repository.
