# zshotContextUI

## Overview
**zshotContextUI** is the central nervous system of the ZebuFX Nuke pipeline. It manages the active "Context" (Project, Sequence, Shot, Department) for the current Nuke session. 

By linking Nuke directly to the studio's production database (`metal_api`), zshotContextUI ensures that artists are always working in the correct environment, with the correct frame ranges, and with instantaneous access to the correct folders.

## Features

### 1. The Context Menu
Upon launching Nuke, zshotContextUI queries the environment variables (or the database) and injects a dynamic menu at the top of the Nuke UI (e.g., `[ProjectName : SeqName : ShotName : comp]`). This gives artists immediate, constant visual feedback on their current job context.

This menu contains several utilities:
* **Metal JobIn**: Forces a hard re-sync from the database.
* **Switch JobIn**: Opens a dialog to manually override the context without needing to close and relaunch Nuke.
* **reSync Frame Range**: Forces Nuke to update its project settings based on the database.
* **Set Cut Range (Viewer)**: Trims the active Viewer's timeline to match the exact cut-in/cut-out of the shot.
* **Open Shot Folder**: Instantly opens Windows Explorer to the current shot's root directory.

### 2. Automated Pipeline Syncing
When a context is established, the tool automatically performs several background tasks to configure Nuke:
* **Frame Range & FPS**: It reads the `shot_meta.usda` file associated with the shot and automatically locks Nuke's `first_frame`, `last_frame`, and `fps` project settings.
* **Favorite Directories**: It injects dynamic shortcuts (`[ Shot ]`, `[ Script ]`, `[ Publish ]`) into the left-hand sidebar of Nuke's native file browser. This means artists never have to manually click through `Q:/METAL/projects/...` to find their files.

### 3. ZShotContextWidget (For Pipeline TDs)
For pipeline developers, this module provides the `ZShotContextWidget` class. This is a pre-built PySide UI component (featuring four searchable dropdown menus for Show, Seq, Shot, and Dept).

Other ZebuFX tools (like `zbSaveAsOpen` and `Hammer`) import and embed this widget into their own interfaces to ensure consistent context-selection behavior across the entire pipeline.

## Usage Guide

1. When you launch Nuke via the pipeline launcher, your context is set automatically. Check the top menu bar to verify your job.
2. If you need to switch to a different shot, click the **[Context]** menu and select **Switch JobIn**.
3. Use the searchable dropdowns to find your new Project, Sequence, and Shot.
4. Click **Switch**. Nuke's environment variables, favorite directories, and frame ranges will update instantly.
5. If the editorial department updates a shot's length, click **reSync Frame Range** from the menu to pull the latest timeline data into your Nuke script.
