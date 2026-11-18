# Utils Directory

## Overview
The `zb_Internal_Tools/Utils` directory contains a collection of critical backend scripts, UI panels, and artist conveniences that power the ZebuFX Nuke pipeline. While some of these scripts run silently in the background, others provide direct productivity boosts to the compositing workflow.

Below is detailed documentation for the most prominent utilities in this folder.

## zbPathResolver
**zbPathResolver** is the core path generation engine for the entire pipeline. It is the backend script that powers tools like `Author`, `Ingester`, and `Hammer`.

### Features
* **Token Translation**: It translates human-readable pipeline tokens (e.g., `{show}`, `{shot}`, `{version}`) into actual file paths.
* **Context Awareness**: It resolves these tokens by pulling data from two primary sources:
  1. The active session environment variables (e.g., `METAL_SHOW`, `METAL_SEQ`).
  2. The name of the currently open Nuke script. By parsing the script name (`[Show]_[Seq]_[Shot]_[Task]_[Version].nk`), it can deduce the context even if the environment variables are missing.
* **Knob Fallbacks**: If a path contains a token that the resolver cannot identify, it searches the calling Nuke node for a knob with that exact name and injects its value.
* **Zero-Padding Standardization**: It automatically handles version strings, ensuring that integers are properly formatted with standard zero-padding (e.g., converting `1` to `v001`).

## zbShotInfo
**zbShotInfo** provides an interactive PySide panel that displays all the metadata associated with the current shot.

### Features
* **Metadata Parsing**: It reads the `shot_meta.usda` file stored in the shot's data directory. It intelligently parses this USD file, stripping out complex data types and raw namespaces to present human-readable property names.
* **Metal API Integration**: In addition to USD metadata, it queries the `metal_api` database to display backend IDs and status tags for the project, sequence, and shot.
* **Searchable Table**: All metadata is displayed in a neat, sortable table. You can easily search for specific attributes, double-click to copy values, or right-click to copy entire rows.
* **StickyNote Export**: You can select specific rows using the checkboxes and click "Export StickyNote". This automatically generates a formatted Nuke StickyNote in your Node Graph containing all the selected metadata, which is highly useful for documenting template scripts or handing off shots.

## zbAutoSave
**zbAutoSave** completely overrides Nuke's default, often messy, autosave behavior. 

### Features
* **Centralized Storage**: Instead of dropping `.autosave` files haphazardly alongside the main `.nk` script (which pollutes the server and confuses version control), `zbAutoSave` reroutes every autosave file to a centralized, local directory on the artist's machine (`Documents/nukeAutosave`).
* **Rolling Backups**: It implements a rolling backup system. Rather than constantly overwriting a single autosave file, it maintains up to 10 sequential backups per script. If an artist makes a catastrophic mistake and saves over it, they can dig into the autosave folder and step back through the last 10 versions.
* **Automated Cleanup**: To prevent the user's hard drive from filling up with thousands of obsolete autosaves, the script automatically purges any autosave file older than 5 days.

## ReadFromWrite
**ReadFromWrite** is a highly popular artist convenience script that eliminates the friction of rendering a precomp and then manually bringing it back into the script.

### Features
* **One-Click Read Generation**: An artist simply selects a `Write` node (or an `Author` node) and triggers the tool. The script analyzes the destination file path and instantly generates a perfectly configured `Read` node directly below it.
* **Intelligent Sequence Handling**: It parses the file path to determine if it is a single frame, an image sequence, or a movie file (e.g., `.mov`, `.mp4`). 
  * If it's a sequence, it reads Nuke's root frame range to configure the Read node. 
  * If it's a movie file, it automatically configures the Read node to start at frame 1000 (the pipeline standard).
* **Knob Synchronization**: It intelligently copies relevant metadata from the Write node to the Read node, such as ensuring the `colorspace` and `raw` data flags match perfectly, preventing double-LUT errors.

## zbScriptBackup
**zbScriptBackup** provides unified minimal and full Nuke script backup capabilities for pipeline submitters and render tools.

### Features
* **Dual Backups**: Automatically generates both a full script backup (saved to `script_full/<script_name>.nk`) and a lightweight dependency-pruned minimal script (saved to `script_minimal/<script_name>.nk`).
* **Minimal Tree Tracing**: Recursively traces all upstream dependencies for a target Write node (inputs, hidden pipes, expressions, and linked nodes) and preserves associated backdrops and sticky notes.
* **Metadata & Settings Injection**: Injects the 3 studio metadata keys (`exr/zebuFX/zbScript`, `exr/zebuFX/zbUser`, and dynamic TCL `[info hostname]` for `exr/zebuFX/zbHost`), and cleanly extracts Root script settings without polluting root name attributes.
* **Flexible API**: Can take a `nuke.Node` object or node name string, and an optional custom `backup_folder`. Returns a tuple of `(minimal_path, full_path)` for parent script flexibility.

