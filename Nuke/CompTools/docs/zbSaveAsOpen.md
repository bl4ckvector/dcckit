# zbSaveAsOpen

## Overview
**zbSaveAsOpen** completely replaces Nuke's native "Save As" and "Open" dialogs with a pipeline-aware context browser. It ensures that every Nuke script saved in the studio adheres strictly to the defined naming convention (`[Show]_[Sequence]_[Shot]_[Task]_[Version].nk`) and is deposited in the correct network directory.

This suite consists of two primary interfaces: **Save As** and **Open As**.

## Save As

The Save As dialog appears automatically when saving a new script or when invoking "Save As".

### Features
* **Context Awareness**: The top of the dialog features the standard ZebuFX Context Widget (Show, Sequence, Shot, Dept). It pre-fills these based on your current environment variables.
* **Intelligent Versioning**: 
  * The tool uses a `Major` and `Minor` versioning system (e.g., `v001.001`).
  * When you enter a **Task** (e.g., `comp`, `roto`), it automatically scans the server and increments the Major version to the next available slot, preventing accidental overwrites.
* **Subfolders**: You can optionally define a subfolder (e.g., `test`, `dev`) which organizes your script within your user directory.
* **Live Path Preview**: A text label dynamically updates to show the exact file path and file name that will be generated.
* **Safety Nets**:
  * **Overwrite Protection**: If you manually dial the version down to a file that already exists, the preview text turns red, and a warning prompt will intercept your save.
  * **Ownership Protection**: If you open another artist's script and hit `Ctrl+S` (Save), the tool detects that the script belongs to someone else and intercepts the save, forcing you into the Save As dialog to save a copy in your own directory.

## Open As

The Open As dialog is a robust, multi-threaded script browser tailored for finding and managing Nuke scripts across the entire show.

### Features
* **Background Scanning**: When you select a context, a background thread scans the network for all `.nk` files. This prevents the Nuke GUI from freezing while searching large directories.
* **Tree View Organization**: Scripts are logically grouped. The top level is the "Base Script Name". Expanding it reveals "Major Versions", and expanding those reveals "Minor Versions", ensuring you don't have to scroll through hundreds of iterations.
* **Smart Filters**:
  * **Search**: A text filter that instantly searches across file names, owners, subfolders, and version numbers.
  * **My Files Only**: Filters the entire tree to only show scripts located within your user folder or owned by your username.
  * **Nuke Autosave**: Checking this box completely bypasses the network server and scans your local machine's Nuke autosave directory, allowing you to quickly recover crashed scripts.
* **Right-Click Context Menu**: Right-clicking any script in the tree allows you to quickly **Duplicate Major** or **Duplicate Minor**, instantly creating a copy of the script on the server without needing to open it first.
* **Flexible Open Actions**:
  * **Open**: Opens the script in the current session.
  * **Clear and Open**: Wipes the current Nuke canvas clean before opening the selected script.
  * **Import**: Imports the selected script's nodes directly into your current composition.
  * **Open New**: Launches a completely separate Nuke application instance and opens the script there.

## Usage Guide

1. To **Save**, hit `Ctrl+Shift+S`. Fill out your Task (e.g., "comp"), verify the version, and hit Save.
2. To **Open**, invoke the custom Open menu.
3. Use the Context widget at the top to navigate to a specific Shot.
4. Wait a moment for the progress bar to finish scanning the directory.
5. Use the Search bar or "My Files Only" toggle to find your script.
6. Double-click the script in the tree, or select it and hit **Open**.
