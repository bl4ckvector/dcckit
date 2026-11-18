# Hammer: The Comprehensive Pipeline Guide

## 1. Executive Summary & Pipeline Philosophy

In visual effects production, an artist's Nuke script is rarely static. Assets are constantly iterating. The FX department simulates a new explosion (`v012`), the lighting department tweaks the rim light (`v005`), and the matchmove department refines the camera track (`v008`). A primary cause of compounding errors in compositing is artists working with outdated renders simply because they forgot, or were unaware, that a newer version was published to the server. 

**Hammer** was developed to bridge the gap between the Nuke script and the studio file system. It acts as an intelligent, regex-driven asset management tool embedded directly into the Node Graph. The core philosophy of Hammer is absolute situational awareness. Artists should never have to open a file browser to check if a new render exists; the Nuke script itself should actively monitor the network and alert the artist visually.

By utilizing Hammer, the ZebuFX pipeline achieves:
*   **Visual Confidence**: Nodes color-code themselves based on version status, providing an instant dashboard of asset health.
*   **Rapid Iteration**: Updating an asset from `v001` to `v015` takes a single click, completely bypassing manual file browsing.
*   **Template Automation**: When a master script is populated with Hammer nodes attached to placeholders, executing "Update All" instantly conforms the template to the current, live state of the shot on disk.

Hammer transforms the passive `Read` node into an active, pipeline-aware entity.

---

## 2. Core Concepts & Architecture

Understanding Hammer requires understanding how it interacts with Nuke's architecture and the underlying file system.

### 2.1 The Wrapper Concept
Hammer itself does not process image data. It is a custom Python-driven node that acts as a *controller* or *wrapper* for an input node. You connect an existing `Read`, `ReadGeo`, or `Camera` node into Hammer's input pipe. Hammer then manipulates the knobs (specifically the `file` knob) of that connected input node.

### 2.2 Regular Expressions (RegX) as the Source of Truth
Unlike tools that rely on a single file path, Hammer relies on a search pattern defined by a Regular Expression (`regX`). 
A standard file path points to one specific thing: `Q:/show/renders/explosion_v001.exr`.
A regex pattern points to a *potential* set of things: `Q:/show/renders/explosion_v\d{3}\.exr`.
By using regex, Hammer can decouple itself from a specific version and ask the file system, "Show me every file that matches this general structure."

### 2.3 The "Fetch and Evaluate" Cycle
Hammer's architecture is built on a two-step cycle:
1.  **Fetch**: When triggered, Hammer resolves pipeline tokens in its `regX` string, isolates the static base directory, and utilizes `os.walk` to traverse the network drive. It compares every file/folder it finds against the regex pattern. It extracts all the `vNNN` tags from successful matches and stores them in memory.
2.  **Evaluate**: Hammer then looks at the `file` knob of the node connected to its input. It extracts the version number currently loaded in Nuke. It compares this loaded version against the list of versions it just fetched from the server to determine the asset's health status.

---

## 3. Comprehensive UI Breakdown

The Hammer properties panel is highly focused, designed to facilitate rapid version switching without clutter.

### 3.1 The Search Parameters

#### The `regX` Text Field
*   **Function**: The core configuration field. This defines the search pattern Hammer will use on the network.
*   **Behavior**: It accepts standard Python Regular Expressions mixed with pipeline `{tokens}`. For example: `{shotPath}/lgt/release/.*v\d{3}.*`. 
*   **Pipeline Injection**: Typically, artists never write these regex strings manually. Pipeline ingestion tools (like `zbPublisher`) or script generation utilities inject perfectly formatted regex strings into Hammer nodes automatically when building templates.

### 3.2 The Fetch Mechanics

#### The `Fetch` Button
*   **Function**: Triggers the file system traversal and evaluation cycle.
*   **Behavior**: 
    1. The script resolves the `{shotPath}` token into a real network path (e.g., `Q:/.../SH010/`).
    2. It strips the dynamic regex portion to find the absolute deepest static folder (to optimize the search).
    3. It scans the disk, finding all matching versions.
    4. It populates the `verList` dropdown.
    5. It evaluates the connected Read node and updates the visual node color (Black, Light Blue, or Red).

#### The Node Color Logic (Visual Feedback)
Upon hitting Fetch, Hammer forces Nuke to change the physical tile color of the *connected input node* in the Node Graph:
*   **Light Blue (`0x55aaffff`)**: **LATEST**. The input node is currently using the absolute highest version found on the disk. The asset is up-to-date.
*   **Red (`0xff0000ff`)**: **OUTDATED**. Hammer found a higher version on the disk than what is currently loaded in the input node.
*   **Black (`0x00000000`)**: **DISCONNECTED / INVALID**. The input node has no file path, the path doesn't match the regex, or the version currently loaded doesn't exist in the fetched list (perhaps it was deleted from the server).

### 3.3 The Update Mechanics

#### The `verList` Dropdown
*   **Function**: Displays the sorted list of all versions found during the `Fetch` operation (e.g., `v001`, `v002`, `v005`).
*   **Behavior**: The artist uses this to select which version they wish to apply to the input node.

#### The `Update` Button
*   **Function**: Applies the version selected in the `verList` to the script.
*   **Behavior**: 
    1. It retrieves the file path associated with the selected version.
    2. It intelligently parses the path to determine if it is a single file (like an `.abc` cache) or a sequence of images.
    3. If it's a sequence, it formats the path with standard Nuke padding (e.g., `%04d.exr`).
    4. It injects this new path into the `file` knob of the connected input node.
    5. **Node Creation**: If the user clicks `Update` but Hammer has *no input node connected*, Hammer analyzes the file extension (e.g., `.exr`, `.abc`, `.fbx`) and automatically spawns the correct node class (`Read`, `ReadGeo`, `Camera`) above itself and wires it up.

---

## 4. Step-by-Step Masterclass Tutorials

### Tutorial A: The Daily Sync (Junior Artist Workflow)

**Objective**: Start your day by ensuring your compositing script is using the absolute latest renders from all upstream departments.

**Step 1: The Visual Check**
1. Open your Nuke script.
2. Pan through your Node Graph. Locate all the Hammer nodes connected below your primary Read nodes.

**Step 2: Fetching Server Data**
1. Select a Hammer node connected to your character lighting pass.
2. Open its properties panel.
3. Click `Fetch`.
4. Observe the color of the Read node above it. If it turns **Light Blue**, you are using the latest version. No action is required.
5. If it turns **Red**, lighting published a new version overnight.

**Step 3: Updating the Asset**
1. Look at the `verList` dropdown in the Hammer UI. It will be pre-populated with the latest version found (e.g., `v012`).
2. Click `Update`.
3. The Read node's file path instantly updates to point to `v012`.
4. Click `Fetch` again to verify. The node should now turn Light Blue.

### Tutorial B: Template Population (Senior Artist Workflow)

**Objective**: You are a sequence lead. You have built a master template script containing complex edge-blend setups for an FX explosion. You need to apply this template to 50 different shots.

**Step 1: Building the Template**
1. In your master script, create a Hammer node.
2. Do *not* connect it to a Read node. Leave the input empty.
3. In the `regX` field, input a relative pipeline path: `{shotPath}/fx/release/explosion_main_v\d{3}.*`

**Step 2: Shot Execution**
1. A junior artist opens this template script in Shot 050.
2. They select the unconnected Hammer node.
3. They hit `Fetch`. Hammer resolves `{shotPath}` to Shot 050, scans the FX folder, and finds `v001` through `v004` of the explosion.
4. The artist clicks `Update`.
5. Because there is no input node, Hammer analyzes the `.exr` extension, creates a new Nuke `Read` node, populates it with the `v004` sequence path, and connects it automatically. The complex edge-blend setup is now live with Shot 050's specific data in exactly two clicks.

---

## 5. Real-World Scenarios & Case Studies

### Case Study 1: The "Silent Re-Render" Disaster
**The Situation**: The lighting department discovers a minor shadow artifact in `v006` of a render. To save time, instead of publishing `v007`, a lighter quietly overwrites the `v006` files directly on the server without telling anyone. 
The compositor opens their script. The `Read` node still points to `v006`. Nuke loads the files. The compositor has no idea the underlying data changed, and a mask they drew specifically to fix a highlight now looks misaligned.

**The Hammer Resolution**: 
While Hammer tracks versions by directory naming conventions, pipeline TDs can configure Hammer's `Fetch` logic to also check timestamps. However, in standard operation, Hammer relies on strict pipeline adherence (never overwrite files, always version up). 
If the studio pipeline forces the lighter to publish `v007`, the compositor opens the script, hits a global "Fetch All Hammers" hotkey, and instantly sees a sea of Red nodes alerting them to the new data. Hammer prevents silent data shifts by forcing explicit version tracking.

### Case Study 2: Rolling Back a Client Rejection
**The Situation**: The Director reviews `v020` of a composite and hates the new massive muzzle flash. They explicitly request reverting the muzzle flash element to how it looked in `v014`.

**The Manual Nightmare**: The compositor has to open a file browser, navigate through 6 levels of server directories, find the `v014` folder, verify the padding, drag it into Nuke, and reconnect the pipes.

**The Hammer Solution**: 
1. The compositor selects the Hammer node under the muzzle flash Read.
2. They click the `verList` dropdown.
3. They scroll down and select `v014`.
4. They hit `Update`. 
Total time: 4 seconds. The compositor's flow state is entirely uninterrupted.

---

## 6. Integration Deep-Dive

Hammer relies on several backend utilities to function.

### 6.1 Dependency: `zbPathResolver`
Hammer's `regX` field almost always utilizes `{tokens}` to keep the regex dynamic across different shots. 
Example: `{show}/{seq}/{shot}/fx/`
When `Fetch` is clicked, Hammer immediately calls `zbPathResolver.py` (documented in the Utils guide) to translate `{show}` into `DEMO`. Without this utility, Hammer would require artists to manually type hard-coded regex strings for every shot, rendering it useless as a templating tool.

### 6.2 Dependency: `zshotContextUI`
Because `zbPathResolver` relies on environment variables, Hammer relies on `zshotContextUI` to maintain the correct state. If an artist uses `zshotContextUI` to switch their session from `SH010` to `SH020`, Hammer automatically inherits this new context. Clicking `Fetch` on a Hammer node will now instantly search `SH020`'s directories instead of `SH010`'s, without the artist having to change a single letter in the `regX` field.

---

## 7. Regex Configuration Guide

To fully utilize Hammer in templates, Pipeline TDs must understand how to construct the `regX` strings.

### The Regex Engine
Hammer uses standard Python `re` module logic.

### Structure of a Pipeline Regex
A robust pipeline regex string is composed of three parts:
1.  **The Context Base**: The static, tokenized path leading to the department folder. (e.g., `{shotPath}/fx/release/`)
2.  **The Asset Name**: The specific name of the element. (e.g., `muzzle_flash_main_`)
3.  **The Version & Extension Matcher**: The dynamic regex logic that captures versions. (e.g., `v\d{3}.*\.exr$`)

### Examples
*   **Strict Match EXR Sequence**: 
    `{shotPath}/lgt/release/char_main_v\d{3}/char_main_v\d{3}\.\d{4}\.exr$`
    *This explicitly looks for a 3-digit version folder containing a 3-digit version file with 4-digit padding.*
*   **Loose Match Any Version**: 
    `{shotPath}/fx/release/fire_.*v\d+.*`
    *This looks for any file/folder containing "fire_", followed by a "v" and any number of digits.*
*   **Match Specific Extensions**:
    `{shotPath}/track/.*v\d{3}\.(abc|fbx)$`
    *This looks for camera tracks, capturing only Alembic or FBX files, ignoring proxy renders.*

---

## 8. Under-the-Hood Logic

What exactly happens when a user clicks the **Fetch** button?

### Phase 1: Resolution and Path Optimization
1.  Hammer reads the `regX` knob.
2.  It sends the string to `zbPathResolver` to swap `{shotPath}` with `Q:/.../SH010/`.
3.  **Crucial Optimization**: If Hammer used `os.walk` on the entire `Q:/` drive based on a regex, it would take hours. The script analyzes the resolved string from left to right. It finds the deepest possible directory path *before* encountering the first regex wildcard (like `.*` or `\d`). 
    If the string is `Q:/demo/SH010/lgt/.*v\d{3}`, Hammer sets its static search base to `Q:/demo/SH010/lgt/`.

### Phase 2: File System Traversal
1.  Hammer executes `os.walk()` starting from the optimized base directory.
2.  For every file and folder it encounters, it compares the absolute path against the full regex pattern using `re.search()`.

### Phase 3: Version Extraction and Sorting
1.  If a path matches, Hammer uses another regex (`v\d+`) to extract the version string from the path (e.g., `v012`).
2.  It stores this version and the absolute path in a Python dictionary.
3.  Once the traversal is complete, it sorts the keys of the dictionary alphabetically (which numerically sorts `v001`, `v002`, etc.) and populates the `verList` UI dropdown.

### Phase 4: Node Evaluation
1.  Hammer checks its input pipe `nuke.thisNode().input(0)`.
2.  If a node exists, it attempts to read its `file` knob.
3.  It extracts the `vNNN` string from the currently loaded file.
4.  It compares this loaded string against the last element in the sorted `verList` (the highest version).
5.  It executes `node['tile_color'].setValue(color_hex)` based on the match result.

---

## 9. Extensive Troubleshooting & FAQ

### Problem 1: I click Fetch, and the UI hangs for several minutes.
**Diagnosis**: The `regX` string is poorly optimized. The static base directory portion is too short, forcing Hammer to traverse an enormous network tree. 
*Example Error*: `regX` is set to `{show}/.*v\d{3}.*`. Hammer is searching the entire show directory.
**Solution**: Refine the regex to be as specific as possible. Add department and release folders to the static portion: `{shotPath}/comp/nuke/precomps/.*v\d{3}.*`

### Problem 2: Fetch finds versions, but the Read node turns Black instead of Blue/Red.
**Diagnosis**: The version loaded in the Read node does not exist in the list of versions Hammer just fetched from the server.
**Solution**: This happens if the file path in the Read node was manually typed incorrectly by an artist, or if the Pipeline TDs explicitly deleted the version from the server to save space. Click `Update` to force the node to sync with a valid path from the dropdown.

### Problem 3: I click Update with an empty input, and it spawns a `Camera` node instead of a `ReadGeo`.
**Diagnosis**: Hammer guesses the node class based on file extensions. `fbx` and `abc` can be either geometry or cameras. Hammer has a hardcoded priority list or relies on specific naming conventions (e.g., files named `cam_v001.abc`) to differentiate.
**Solution**: If Hammer spawns the wrong node class, manually create the correct node (e.g., ReadGeo), connect Hammer to it, and hit Update. Hammer will respect the existing node and just inject the path.

### FAQ
**Q: Can Hammer update sequences inside Precomp nodes or Groups?**
A: No. Hammer only manipulates the node directly connected to its `input(0)`. It cannot dive inside closed group nodes.

**Q: Does Hammer work on Mac/Linux?**
A: Yes. Hammer utilizes standard Python `os` modules. As long as `zbPathResolver` successfully formats the network paths with standard forward slashes, the regex evaluations work cross-platform.

---

## 10. Glossary of Terms

*   **File Traversal**: The programmatic process of moving through a computer's directory structure (folders within folders) to locate files.
*   **Frame Padding**: The Nuke syntax (like `%04d` or `####`) used to represent sequential numbers in an image sequence (e.g., `0001`, `0002`).
*   **Node Color Coding**: Altering the physical `tile_color` of a Nuke node in the DAG to communicate status to the user visually.
*   **Regular Expression (Regex)**: A powerful, standardized text-matching language. Used by Hammer to find dynamic file names on disk.
*   **Template Script**: A pre-built Nuke script containing complex setups and placeholder nodes, designed to be deployed across dozens of similar shots to save time.
*   **Wrapper Node**: A custom tool that doesn't process pixels itself but instead controls and manipulates the properties of another node connected to it.
