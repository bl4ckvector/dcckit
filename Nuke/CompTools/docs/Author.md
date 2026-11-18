# Author: The Comprehensive Pipeline Guide

## 1. Executive Summary & Pipeline Philosophy

In a high-end visual effects pipeline, standardizing output is arguably as critical as the compositing work itself. If artists are allowed to manually dictate file paths, naming conventions, color spaces, and compression formats for their renders, the resulting chaos renders downstream automation impossible. The editorial department receives files they cannot ingest, rendering farms stall due to missing paths, and version control becomes a labyrinth of incorrectly labeled files (e.g., `final_v04_USE_THIS_ONE.exr`).

**Author** was engineered to eradicate this chaos within the ZebuFX pipeline. It is an intelligent, preset-driven output node (functioning as a wrapper for Nuke's native Write, DeepWrite, and WriteGeo nodes). The philosophy behind Author is absolute enforcement of pipeline standards through automation. Artists should focus purely on the visual output; they should never have to manually type a file path or remember whether the client requires ProRes 4444 or h.264, or if the ACEScg color space should be applied. 

By utilizing Author, the ZebuFX pipeline guarantees:
*   **Immutable Naming Conventions**: Every file adheres strictly to the `[Show]_[Seq]_[Shot]_[SubName]_[SubCategory]_[Version]` structure.
*   **Color Space Compliance**: Target color spaces and ODTs (Output Device Transforms) are locked to the specific output type, preventing "double LUT" errors in dailies.
*   **Format Standardization**: Compression, bit-depth, and metadata inclusion are automatically enforced, ensuring rendering efficiency and editorial compatibility.
*   **Version Integrity**: Author reads the disk to increment versions safely, preventing accidental overwrites of approved renders.

Author transforms the final step of compositing from a risky, manual data-entry task into a guaranteed, one-click automated process.

---

## 2. Core Concepts & Architecture

Author is not a monolithic script; it is a highly flexible, data-driven node that adapts its behavior based on a centralized JSON configuration file (`Author_Presets.json`). This architecture provides immense power and flexibility to the Pipeline TDs.

### 2.1 The Data-Driven Interface
When an artist creates an Author node, it parses the `Author_Presets.json` file to populate its UI. The interface consists of two primary dropdown menus:
1.  **Category**: The broad type of output being generated (e.g., `WORK/I (Input Plate)`, `PUBLISH/MatchMove`, `PRECOMP/E (Element)`).
2.  **Preset File Type**: The specific format within that category (e.g., `EXR`, `MOV (h264)`, `JPEG`).

### 2.2 Dynamic Node Morphing
Nuke handles 2D image data, deep data, and 3D geometry using entirely different nodes (`Write`, `DeepWrite`, and `WriteGeo`). Author abstracts this complexity. Based on the selected Category's "Global" settings in the JSON, Author can dynamically morph its underlying class. If an artist selects a "DeepPrecomp" preset, Author internally becomes a `DeepWrite` node, exposing deep-specific knobs. If they select a "Camera Export", it becomes a `WriteGeo` node. The node's icon changes dynamically to reflect its current state.

### 2.3 The Locking Mechanism
The most crucial architectural feature of Author is its ability to lock specific knobs. The JSON preset dictates which settings are applied. If a setting is prefixed with a hyphen in the JSON (e.g., `"-colorspace": "ACES - ACEScg"`), Author sets the value on the underlying node and then immediately disables (greys out) the knob in the UI. This prevents the artist from manually changing critical pipeline settings, ensuring absolute compliance.

### 2.4 Path Resolution (`zbPathResolver`)
Author does not generate file paths using simple string concatenation. It relies on the pipeline's backend utility, `zbPathResolver`. When a preset defines a destination like `{QBase}/{show}/{prod}/{seq}/{shot}/comp/nuke/precomps/`, Author passes this template to `zbPathResolver`. The resolver queries the environment variables (managed by `zshotContextUI`) to securely and accurately populate the tokens, guaranteeing the file lands in the correct server directory.

---

## 3. Comprehensive UI Breakdown

The Author node properties panel is cleanly divided into functional areas, guiding the user from selecting the preset to managing versions.

### 3.1 The Output Settings Section

#### The `Category` Dropdown
*   **Function**: The primary filter. It defines *what* you are rendering. Are you rendering a temporary work-in-progress plate? A publish for the matchmove department? A final beauty element? 
*   **Behavior**: Changing this dropdown immediately updates the `Preset File Type` dropdown, dynamically morphing the node's underlying class if required (e.g., switching from 2D Write to DeepWrite).

#### The `Preset File Type` Dropdown
*   **Function**: Defines the specific format and pipeline settings for the selected Category.
*   **Behavior**: Selecting an option here triggers a cascade of automated events. It applies compression, bit-depth, colorspace, and channels. It locks knobs defined by the pipeline. Crucially, it resolves the file path template for this specific format and updates the underlying `file` knob.

#### The `SubCategory` Text Input
*   **Function**: A customizable field allowing the artist to define the specific element being rendered (e.g., `MuzzleFlash`, `ForegroundMatte`, `Roto`).
*   **Behavior**: This field is only enabled if the selected preset utilizes the `{subCategory}` or `{subName}` tokens in its path template. As the artist types, the text is automatically sanitized (camelCased, special characters stripped) to ensure it remains pipeline-compliant. The resolved file path updates live as typing occurs.

### 3.2 The Version Management Section

Author provides a robust system for managing render iterations, ensuring data is never accidentally overwritten.

#### The `Version Sync` Dropdown
This controls how the Author node determines the version number applied to the file path.
1.  **Next Version**: The default and safest mode. When rendering, Author scans the target directory on disk. It identifies the highest existing version (e.g., `v005`) and automatically increments the node's internal version knob to the next available integer (`v006`).
2.  **Sync to Script**: Forces the render version to match the version of the Nuke script currently open. If the artist is working in `sh010_comp_v012.nk`, the render will be forced to `v012`. This tightly couples the script and the render.
3.  **Custom**: Unlocks the numerical integer knob, allowing the artist to manually type any version number. A red warning outline often appears to remind the artist they are taking manual control.

#### The `Version` Integer Box
*   **Function**: Displays the current version number that will be applied to the render (e.g., `5` becomes `v005`).
*   **Behavior**: Greyed out unless `Version Sync` is set to `Custom`.

### 3.3 The Utilities Section

#### The `R` (Refresh) Button
*   **Function**: Reloads the `Author_Presets.json` file from the server.
*   **Behavior**: If the Pipeline TDs push a hotfix to the JSON configuration (e.g., changing the default h.264 compression bitrate), clicking this button forces the Author node to re-read the configuration file and apply the new settings instantly without needing to restart Nuke.

#### The HTML Info Box
*   **Function**: A large, rich-text display area that provides immediate visual feedback to the artist.
*   **Behavior**: It displays the fully resolved path, the active show/sequence/shot, the node's function, and highlights any unresolved tokens in red to warn the artist before rendering.

---

## 4. Step-by-Step Masterclass Tutorials

### Tutorial A: Creating a Precomp Element (Junior Artist Level)

**Objective**: You have built a complex setup for a muzzle flash that is slowing down your script. You need to pre-render (precomp) it to a fast EXR sequence to optimize playback.

**Step 1: Node Creation**
1. Select the bottom node of your muzzle flash setup.
2. Press `Tab`, type `Author`, and hit `Enter`. 

**Step 2: Selecting the Preset**
1. Double-click the Author node to open its properties.
2. Click the `Category` dropdown. Select `PRECOMP/E (Element)`. This tells the pipeline you are creating an internal compositing element.
3. Click the `Preset File Type` dropdown. Select `EXR`. Notice how the `colorspace` knob below grays out and is locked to `ACES - ACES2065-1`, the studio standard for precomps.

**Step 3: Naming and Versioning**
1. In the `SubCategory` text field, type `Muzzle Flash`. Notice the UI automatically formats this to `MuzzleFlash`.
2. Look at the `Version Sync` dropdown. Ensure it is set to `Next Version`.
3. Look at the Info Box. It should display a path similar to: `.../comp/nuke/precomps/E_SQ01_SH010_MuzzleFlash_preComp_v001/E_SQ01_SH010_MuzzleFlash_preComp_v001.####.exr`.

**Step 4: Rendering and Ingestion**
1. Click the `Render` button at the bottom of the properties panel. Nuke will process the frames.
2. Once complete, select the Author node and press `Ctrl+R` (using the pipeline's ReadFromWrite utility). A Read node pointing perfectly to your new precomp will be generated instantly.

### Tutorial B: Exporting Geometry for FX (Senior Artist Level)

**Objective**: The FX department needs the specific animated camera you tracked in Nuke exported as an Alembic file.

**Step 1: Configuration**
1. Select your tracked Camera node.
2. Create an Author node below it.
3. In `Category`, select `3D/Camera`. Notice the Author node's icon changes from a 2D Write icon to a 3D WriteGeo icon.
4. The `Preset File Type` will automatically default to `abc` (Alembic).

**Step 2: Rendering the Geo**
1. The UI now displays a `WriteGeo` tab containing Alembic-specific settings. 
2. Set `Version Sync` to `Sync to Script` so FX knows exactly which Nuke script generated the camera.
3. Hit `Execute`. The Alembic file is perfectly named and deposited in the exact folder the FX department expects.

---

## 5. Real-World Scenarios & Case Studies

### Case Study 1: The Client Review H.264 Crisis
**The Situation**: A junior compositor finishes a shot right before dailies. They manually create a standard Nuke Write node, set it to `.mov`, select the `h264` codec, and hit render. During the screening, the director points out that the colors look washed out and the compression is muddy.

**The Investigation**: The Pipeline TD investigates and finds the junior compositor used the default `sRGB` color space instead of the required `Output - Rec.709` Display Transform. They also left the Nuke h.264 quality slider at its default "Medium", destroying the high-frequency detail. 

**The Resolution**: The TD mandates the use of Author. The junior compositor deletes the manual Write node and drops in an Author node. They select `PRECOMP/E (Element)` and `MOV (h264)`.
Immediately, Author intervenes:
1. It locks the codec profile to `High 4:2:0 8-bit`.
2. It locks the transform type to `display`.
3. It forces the output color space through the correct OCIO display transform.
The junior artist hits render again. The resulting QuickTime is perfectly color-matched to the EXRs and pristine in quality. Human error is removed from the equation.

### Case Study 2: The Matchmove Handoff
**The Situation**: The tracking department requests a retimed, undistorted plate to track a complex camera move. They explicitly require 24fps PNG files, raw data (no color space applied), to prevent tracking errors.

**The Author Workflow**: 
The compositor creates an Author node, selects `PUBLISH/MatchMove`, and chooses the `PNG 24FPS` preset. 
Author immediately locks the `raw` knob to `True` (bypassing all color management). It formats the filename specifically for the tracking department (e.g., `MM_SQ01_SH010_24FPS_v001.####.png`), completely distinct from the comp precomp naming convention. The handoff is flawless.

---

## 6. Integration Deep-Dive

Author is deeply intertwined with the broader ZebuFX pipeline infrastructure.

### 6.1 Synergy with zbPathResolver and zshotContextUI
Author is "dumb" regarding its environment. It relies entirely on `zshotContextUI` to define the context (`METAL_SHOW`, `METAL_SEQ`, `METAL_SHOT`). When Author reads a template from the JSON like `{QBase}/{show}/{prod}/{seq}/{shot}/`, it sends this string to `zbPathResolver`.
If `zshotContextUI` has not been initialized (e.g., Nuke was launched outside the pipeline), `zbPathResolver` returns unresolved tokens (e.g., `{show}`). Author detects this and highlights the tokens in bright red HTML in its Info Box, physically preventing the artist from rendering to an invalid path.

### 6.2 Synergy with ReadFromWrite
As detailed in the Utils documentation, `ReadFromWrite` is a hotkey-driven script that generates Read nodes. `ReadFromWrite` specifically looks for Author nodes. Because Author rigidly enforces file paths and extensions, `ReadFromWrite` can parse the Author node with 100% accuracy, generating a Read node that perfectly mimics the color space and padding defined by the Author JSON preset.

---

## 7. JSON Configuration Guide: `Author_Presets.json`

The heart of Author is its JSON configuration file. Pipeline TDs can alter the behavior of every Author node in the studio by modifying this single file.

### Structural Hierarchy
The JSON must adhere to a strict hierarchical format:
```json
{
  "Author_Presets": {
    "Category Name": {
      "Comments": {},
      "Global": {},
      "Preset Name 1": {},
      "Preset Name 2": {}
    }
  }
}
```

### The `Global` Block
Settings defined here apply to *all* presets within the category.
*   **`class`**: Critical. Defines the underlying Nuke node. Allowed values: `Write`, `DeepWrite`, `WriteGeo`.
*   **`icon`**: Defines the icon displayed in the DAG (e.g., `Write.png`, `aeTransform_Node.png`).
*   **`subCategory`**: If defined here, it provides a default, immutable string for the subCategory, preventing the artist from changing it.

### The `Preset` Block
This defines the exact knob values applied when a specific file format is chosen.
*   **Mapping Nuke Knobs**: The key must exactly match the internal scripting name of the Nuke knob. 
    *   Example: `"file_type": "exr"` sets the dropdown to EXR.
    *   Example: `"-compression": "Zip (16 scanline)"` sets the compression.
*   **The Locking Prefix (`-`)**: This is the most powerful feature. If a key begins with a hyphen (e.g., `"-datatype": "16 bit float"`), Author sets the value and then executes `node['datatype'].setEnabled(False)`, permanently locking the knob in the UI.

### Complex Example Breakdown
```json
"EXR        ": {
  "-file_type": "exr",
  "-write_ACES_comliant_EXR": false,
  "-colorspace": "ACES - ACES2065-1",
  "-datatype": "16 bit float",
  "autocrop": true,
  "raw": false,
  "-compression": "Zip (16 scanline)",
  "-transformType": "colorspace",
  "info": "<b>{show} / {seq} / {shot}</b><br>E_{seq}_{shot}_{subName}_{subCategory}_<b>{version}</b>.####.exr<br>",
  "file": "{QBase}/{show}/{prod}/{seq}/{shot}/comp/nuke/precomps/E_{seq}_{shot}_{subName}_{subCategory}_{version}/E_{seq}_{shot}_{subName}{subCategory}_{version}.####.exr"
}
```
In this example:
1.  The file type, ACES compliance, colorspace, datatype, compression, and transform type are heavily locked by the TD (`-` prefix).
2.  `autocrop` and `raw` are set, but the artist is free to change them if necessary (no `-` prefix).
3.  The `info` key utilizes HTML to construct a beautiful visual label on the node in the DAG.
4.  The `file` key utilizes tokens (`{show}`, `{version}`, `{subName}`) which are dynamically resolved by the pipeline.

### Show-Specific Overrides
Author supports show-specific configurations. While `zb_Internal_Tools/Author/Author_Presets.json` acts as the studio global default, a TD can place a modified `Author_Presets.json` inside `SHOW/{METAL_SHOW}/`. When an artist launches Nuke under that specific show context, Author will prioritize the show-specific JSON, allowing for bespoke client deliverables without polluting the global studio configuration.

---

## 8. Under-the-Hood Logic

Understanding Author's sequence of operations aids in advanced debugging.

### Initialization (On Node Creation)
1.  **JSON Load**: The Python script locates and parses the correct `Author_Presets.json` into a Python dictionary.
2.  **UI Population**: The `Category` dropdown is populated with the top-level keys of the JSON dictionary.
3.  **Callback Registration**: Python `knobChanged` callbacks are registered to listen for changes to the dropdown menus.

### Execution (On Dropdown Change)
1.  **Class Morphing**: If the `Global` key defines a new class (e.g., transitioning from `Write` to `DeepWrite`), a highly complex internal operation occurs. The script essentially creates a new underlying node of the correct class, copies necessary connections, and destroys the old one, all while maintaining the wrapper interface.
2.  **Knob Application**: The script iterates through the selected Preset dictionary.
    *   If the key starts with `-`, it strips the hyphen, uses `nuke.thisNode()[clean_key].setValue(val)`, and then `nuke.thisNode()[clean_key].setEnabled(False)`.
    *   If no hyphen, it sets the value and ensures `setEnabled(True)`.
3.  **Path Resolution**: The script captures the raw `file` string containing `{tokens}`. It passes this to `zbPathResolver.resolve_path()`. 
4.  **Version Checking**: If `Version Sync` is set to `Next Version`, the script isolates the directory portion of the resolved path. It uses `os.listdir()` to scan the network, identifies the highest matching version pattern, increments it, and injects the new version string back into the path.
5.  **Final Application**: The fully resolved, versioned, and validated absolute path is applied to the underlying `file` knob.

---

## 9. Extensive Troubleshooting & FAQ

### Problem 1: Red text in the Info Box saying `{show}` or `{shot}` is unresolved.
**Diagnosis**: Author tried to resolve the path, but the environment variables are missing. This happens if Nuke was launched directly from a desktop shortcut rather than through the pipeline launcher.
**Solution**: Navigate to the Nuke top menu bar, locate the pipeline context menu `[Context]`, and select `Metal JobIn` or `Switch JobIn` to force the environment variables to populate. Then, click the `R` (Refresh) button on the Author node.

### Problem 2: The "Next Version" is skipping numbers (e.g., jumps from v002 to v005).
**Diagnosis**: Someone manually created a `v004` folder on the network, or a render failed halfway through creating the folder. Author always looks for the *absolute highest* number on disk to prevent overwriting anything.
**Solution**: This is expected safety behavior. If you absolutely must render `v003`, change the `Version Sync` dropdown to `Custom`, type `3` into the version box, and render.

### Problem 3: I need to render a QuickTime, but the `codec profile` dropdown is greyed out.
**Diagnosis**: The Pipeline TD has locked this setting via the JSON preset (using the `-` prefix) to enforce a specific delivery standard.
**Solution**: You cannot change it. This is the pipeline functioning correctly. If you genuinely require a different codec for a specific edge case, you must contact a TD to create a new, temporary preset in the JSON file.

### Problem 4: I changed a setting in the JSON, but Author isn't updating.
**Diagnosis**: Nuke caches the JSON file upon node creation.
**Solution**: Click the `R` (Refresh) button located at the top right of the Author properties panel to force a re-read from the disk.

### FAQ
**Q: Can I use standard Nuke variables like `[python nuke.root().name()]` in the `file` path?**
A: No. Author relies strictly on its own `{token}` system managed by `zbPathResolver` to ensure cross-platform compatibility and strict pipeline enforcement.

**Q: What happens if the network drops while Author is checking for the next version?**
A: Author contains try/except blocks for OS operations. If the network drive is unreachable, it will fail gracefully and post a warning in the Info Box rather than crashing Nuke.

---

## 10. Glossary of Terms

*   **Knob Locking**: The UI feature where a setting is applied and immediately disabled (greyed out) to prevent user tampering.
*   **JSON (JavaScript Object Notation)**: The lightweight data-interchange format used by Author to store its preset configurations.
*   **ODT (Output Device Transform)**: A part of the ACES color management workflow that prepares the image for viewing on a specific display (e.g., sRGB monitor vs. Rec.709 TV).
*   **Precomp**: The act of rendering a heavy section of a Nuke script to a flattened image sequence (usually EXR) to speed up playback and interaction downstream.
*   **Regex (Regular Expression)**: A sequence of characters that specifies a search pattern, used internally by Author to find version numbers on disk.
*   **Token**: A placeholder string wrapped in curly braces (e.g., `{show}`) that is dynamically replaced with actual data during path resolution.
