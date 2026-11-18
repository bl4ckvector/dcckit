# AnimX - Maya Animation Pipeline

A comprehensive animation pipeline toolkit for Maya providing animation transfer, attribute management, camera utilities, and cleanup tools.

## 🚀 Quick Start

### 1. Add to Maya Python Path
```python
# Add to your Maya userSetup.py or run in Script Editor
import sys
sys.path.append('d:/Arumugam/ZebuFX/PIPELINE-TOOLS/Maya/AnimX/src')

# Import and reload the pipeline
from anim_pipeline.bootstrap import reload_all
reload_all()
```

### 2. Launch Tools
```python
from anim_pipeline import main

# Animation Transfer Tool
main.transfer_anim_tool()

# Transfer Attributes Tool
main.transfer_attributes_tool()
```

## ✨ Features

### 🎬 Animation Transfer
Transfer animation curves between objects using constraint-based baking:
- **Parent Constraint**: Full transform transfer
- **Point/Orient Constraint**: Position or rotation only
- **Point + Orient Constraint**: Combined position and rotation
- **Custom Frame Range**: Specify start/end frames
- **Sample Rate Control**: Control bake density
- **World Space Transfer**: Maintains world space transforms

### 🔧 Attribute Transfer
Copy and transfer custom attributes between objects:
- Copy user-defined attributes
- Transfer attribute values
- Maintain attribute connections
- Preserve attribute types and ranges

### 📹 Camera Utilities
Comprehensive camera management tools:
- **Camera Export**: Export camera animation to Alembic
- **Attribute Export**: Export non-standard camera attributes to JSON
- **Camera Baking**: Bake camera animation with custom frame ranges
- **Camera Creation**: Create and configure Maya cameras
- **Transform Utilities**: Full path resolution and transform management

### 🧹 Cleanup Utilities
Animation cleanup and optimization:
- Remove redundant keyframes
- Simplify animation curves
- Clean up temporary nodes
- Optimize scene performance

## 📦 Installation

### Method 1: Manual Setup

Add to your Maya `userSetup.py`:
```python
import sys
import os

# Add AnimX to Python path
animx_path = r"d:\Arumugam\ZebuFX\PIPELINE-TOOLS\Maya\AnimX\src"
if animx_path not in sys.path:
    sys.path.insert(0, animx_path)

# Auto-load on Maya startup (optional)
try:
    from anim_pipeline.bootstrap import reload_all
    print("AnimX Animation Pipeline loaded successfully")
except ImportError as e:
    print(f"Failed to load AnimX: {e}")
```

### Method 2: Session Setup

Run in Maya Script Editor each session:
```python
import sys
sys.path.append('d:/Arumugam/ZebuFX/PIPELINE-TOOLS/Maya/AnimX/src')

from anim_pipeline.bootstrap import reload_all
reload_all()
```

## 🎯 Usage

### Animation Transfer Tool

Transfer animation from one object to another:

```python
from anim_pipeline.tools.ui.animx_transfer_anim_to_rig_ui import launch_transfer_ui
launch_transfer_ui()
```

**Or use the core function directly:**
```python
from anim_pipeline.tools.animx_transfer_anim_to_rig import transfer_animation_to_rig

# Transfer animation
transfer_animation_to_rig(
    source="helmet_match_geo",           # Source animated object
    target="global_CTRL",                # Target rig control
    frame_range=(101, 140),              # Frame range to transfer
    sample_rate=1,                       # Sample every frame
    constraint_type="parent",            # "parent", "pointorient", "point", "orient"
    keep_temp=False                      # Clean up temporary constraints
)
```

### Transfer Attributes Tool

Copy attributes between objects:

```python
from anim_pipeline.tools.ui.animx_transfer_attributes_ui import launch_transfer_attributes_ui
launch_transfer_attributes_ui()
```

### Camera Utilities

```python
from anim_pipeline.utils import animx_camera_utils as cam_utils

# Export camera to Alembic
cam_utils.export_camera_to_alembic(
    camera="persp",
    output_path="D:/cameras/shot01_cam.abc",
    start_frame=1,
    end_frame=100,
    sample_by=1
)

# Export camera attributes to JSON (for non-standard attributes)
cam_utils.export_camera_attributes(
    camera="persp",
    attributes=["focalLength", "focusDistance"],
    output_path="D:/cameras/shot01_attrs.json",
    start_frame=1,
    end_frame=100
)
```

### Cleanup Utilities

```python
from anim_pipeline.utils import animx_cleanup_utils as cleanup

# Access cleanup functions
# (Implementation depends on your specific cleanup needs)
```

## 🏗️ Project Structure

```
AnimX/
├── README.md                          # This file
├── src/
│   ├── version.py                    # Version information
│   └── anim_pipeline/
│       ├── __init__.py
│       ├── bootstrap.py              # Module reload system
│       ├── main.py                   # Main entry point
│       │
│       ├── io/                       # Input/Output operations
│       │   ├── __init__.py
│       │   ├── animx_theme.py       # UI theme/styling
│       │   └── animx_ui_banner.py   # UI banner component
│       │
│       ├── tools/                    # Animation tools
│       │   ├── __init__.py
│       │   ├── animx_transfer_anim_to_rig.py
│       │   └── ui/
│       │       ├── animx_transfer_anim_to_rig_ui.py
│       │       └── animx_transfer_attributes_ui.py
│       │
│       └── utils/                    # Utility functions
│           ├── animx_camera_utils.py
│           └── animx_cleanup_utils.py
```

## 📋 Common Workflows

### Workflow 1: Match Animation Between Rigs

Transfer animation from a reference rig to your production rig:

1. **Setup Scene**
   - Load your production rig
   - Reference the animated source rig

2. **Launch Transfer Tool**
   ```python
   from anim_pipeline import main
   main.transfer_anim_tool()
   ```

3. **Configure Transfer**
   - Select source object (from reference)
   - Select target control (on production rig)
   - Set frame range
   - Choose constraint type

4. **Execute Transfer**
   - Click "Transfer Animation"
   - Animation is baked to target control
   - Constraints are automatically cleaned up

5. **Verify and Cleanup**
   - Check animation curves
   - Remove reference if needed
   - Save your scene

### Workflow 2: Camera Export Pipeline

Export camera for external applications:

1. **Prepare Camera**
   ```python
   # Select your camera
   camera = "shot01_cam"
   ```

2. **Export Standard Attributes**
   ```python
   from anim_pipeline.utils import animx_camera_utils as cam_utils
   
   cam_utils.export_camera_to_alembic(
       camera=camera,
       output_path="D:/export/shot01_cam.abc",
       start_frame=101,
       end_frame=250
   )
   ```

3. **Export Custom Attributes** (if needed)
   ```python
   cam_utils.export_camera_attributes(
       camera=camera,
       attributes=["focalLength", "focusDistance", "fStop"],
       output_path="D:/export/shot01_cam_attrs.json",
       start_frame=101,
       end_frame=250
   )
   ```

### Workflow 3: Attribute Matching

Match custom attributes between character rigs:

1. **Open Both Rigs**
   - Source rig with attributes
   - Target rig to receive attributes

2. **Launch Attribute Transfer**
   ```python
   from anim_pipeline import main
   main.transfer_attributes_tool()
   ```

3. **Transfer Attributes**
   - Select source and target objects
   - Choose attributes to transfer
   - Execute transfer

## 🔧 API Reference

### Main Entry Points

```python
from anim_pipeline import main

# Reload all modules (for development)
main.reload_all()

# Launch animation transfer tool
main.transfer_anim_tool()

# Launch attribute transfer tool
main.transfer_attributes_tool()

# Access camera utilities
camera_utils = main.camera_utils()

# Access cleanup utilities
cleanup_utils = main.cleanup_utils()
```

### Core Functions

```python
from anim_pipeline.tools.animx_transfer_anim_to_rig import transfer_animation_to_rig

# Transfer animation with full control
result = transfer_animation_to_rig(
    source="source_object",
    target="target_control",
    frame_range=(1, 100),
    sample_rate=1,
    constraint_type="parent",  # "parent", "pointorient", "point", "orient"
    keep_temp=False
)

# Returns:
# {
#     "ok": True/False,
#     "errors": [...],
#     "constraint_nodes": [...]
# }
```

## 📋 Requirements

- **Maya**: 2020 or higher
- **Python**: 3.8+ (Python 2.7 for Maya 2018-2022)
- **OS**: Windows, macOS, or Linux
- **PySide2**: Included with Maya

## 🆘 Troubleshooting

### Animation Transfer Not Working?

**Issue**: Transfer fails or produces incorrect results
- ✅ Verify source and target objects exist
- ✅ Check frame range is valid
- ✅ Ensure objects are not locked
- ✅ Try different constraint types

**Issue**: Animation appears in wrong space
- ✅ Check parent hierarchies match
- ✅ Verify pivot points are correct
- ✅ Use "parent" constraint for full transforms

### Camera Export Issues?

**Issue**: Alembic export fails
- ✅ Verify output path is writable
- ✅ Check camera name is valid
- ✅ Ensure frame range is valid
- ✅ Check disk space

**Issue**: Custom attributes not exporting
- ✅ Use JSON export for non-standard attributes
- ✅ Verify attribute names are correct
- ✅ Check attributes are keyframed

### Import Errors?

**Issue**: `ImportError: No module named anim_pipeline`
- ✅ Add AnimX src path to `sys.path`
- ✅ Verify path is correct
- ✅ Check Python version compatibility

**Issue**: UI doesn't launch
- ✅ Check Maya Script Editor for errors
- ✅ Verify PySide2 is available
- ✅ Try reloading modules with `reload_all()`

## 🔄 Development

### Hot Reload

During development, reload all modules without restarting Maya:

```python
from anim_pipeline.bootstrap import reload_all
reload_all()
```

### Adding New Tools

1. Create tool module in `tools/` directory
2. Create UI module in `tools/ui/` directory (if needed)
3. Add entry point to `main.py`
4. Update this README

## 🤝 Support

- **Email**: arjunanil.online@gmail.com
- **Team**: ZebuFX Pipeline Development Team

## 📄 License

MIT License - see LICENSE file for details.

---

**🎬 Ready to animate!** AnimX provides all the tools you need for efficient animation workflows in Maya.

*Part of the ZebuFX Pipeline Tools collection*
