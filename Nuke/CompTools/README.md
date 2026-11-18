# ZebuFX Nuke Compositing Pipeline

Welcome to the **ZebuFX Nuke Compositing Pipeline** repository! This repository contains the central configuration, custom tools, and scripts to standardize and streamline the Nuke compositing workflow at ZebuFX. 

## 📁 Repository Structure

* **`Compiled_Plugins/`** - Custom compiled Nuke plugins (e.g., DLLs, LDs).
* **`icons/`** - Custom UI icons used across Nuke menus and toolbars.
* **`SHOW/`** - Show-specific scripts, gizmos, and overrides. Loaded dynamically based on your current `METAL_SHOW` environment variable.
* **`zb_Internal_Tools/`** - ZebuFX custom internal Python tools and modules. Detailed documentation for these tools can be found below:
  * [AOV_Alloy](docs/AOV_Alloy.md)
  * [Author](docs/Author.md)
  * [Hammer](docs/Hammer.md)
  * [LumaForge](docs/LumaForge.md)
  * [RetimeMatcher](docs/RetimeMatcher.md) - Retime matching utilities.
  * [zbPublisher](docs/zbPublisher.md) - Publishing tools.
  * [zbSaveAsOpen](docs/zbSaveAsOpen.md) - Custom Save/Open handlers.
  * [zshotContextUI](docs/zshotContextUI.md) - Metal API context management and UI overlay.
  * [Utils](docs/Utils.md) - Pipeline utilities and conveniences.
* **`zb_internal_Gizmos/`** - Internal ZebuFX gizmos and node assemblies.
* **`init.py`** - Central Nuke initialization script. Sets up plugin paths, handles environment variable-based context (Metal API), and configures non-GUI application settings.
* **`menu.py`** - Central Nuke menu script. Responsible for building the Nuke UI, registering custom menus (like "Z Tools"), toolbars, hotkeys, and node callbacks.

> **Note:** Third-party tools, gizmos, and local backups are excluded from this documentation as they are managed externally or ignored by version control.

## ✨ Key Features & Enhancements

### Pipeline Context (Metal API)
The pipeline automatically initializes the **Metal Context** on startup via `zshotContextUI`. It sets up tools and context dynamically based on environment variables:
- `METAL_SHOW`
- `METAL_SEQ`
- `METAL_SHOT`
- `METAL_DEPT`

### Custom Nuke Hotkeys & Menus
We have added several custom commands to speed up your daily compositing tasks:

* **Open Read Node Folder (`E`)**: Select any Read node and press `E` to instantly open its source directory in Windows Explorer.
* **Read from Write (`Ctrl+R`)**: Select a Write node and press `Ctrl+R` to automatically generate a Read node perfectly matching the Write node's file path, frame range, and color space settings.
* **Launch in RV (`U`)**: Launch the current Viewer session directly in RV.
* **ZB ShotGrid Panel**: Access the custom ZebuFX ShotGrid integration panel.
* **Quick Merges**: Access specific merge operations (Minus, Divide, Exclusion, Stencil, Mask, etc.) directly from the `Merge/Merges` menu.

### Smart Read Nodes
* **Source Script Path Extractor**: Read nodes now feature a custom **Source Script** tab. If the rendered EXR contains the Nuke script path metadata (`exr/nuke/nuke/script_path`), you can click **🚀 Save a copy of Source Script and Launch in NukeX** to instantly duplicate and open the original `.nk` script that generated that render.

## 🚀 Getting Started

1. Ensure the pipeline root directory (`zb_compNuke_Pipeline`) is added to your `NUKE_PATH` environment variable.
2. Launch Nuke. The pipeline's `init.py` and `menu.py` will automatically bootstrap the tools, gizmos, and environment configurations.

---
*Maintained by the ZebuFX Pipeline Team.*
