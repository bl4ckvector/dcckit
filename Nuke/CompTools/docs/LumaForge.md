# LumaForge: The Comprehensive Pipeline Guide

## 1. Executive Summary & Pipeline Philosophy

In modern compositing workflows, the days of tweaking a single master "Beauty" pass with a solitary ColorCorrect node are long gone. Photorealistic integration requires granular control. Compositors must isolate and independently grade the diffuse light, the specular reflections, the subsurface scattering, and the global illumination. However, manually building the nodal architecture required to separate these passes, grade them, and mathematically rebuild them perfectly back into a beauty image is tedious, visually messy, and fraught with algebraic errors (e.g., misapplying premultiplication or utilizing incorrect merge operations).

**LumaForge** is the ZebuFX pipeline's definitive answer to this complexity. It is an automated, procedural grading engine specifically designed for CG Multi-Pass compositing. 

The philosophy behind LumaForge is to completely remove the mechanical burden of AOV (Arbitrary Output Variable) math from the artist. Artists should be evaluating color, contrast, and integration, not diagnosing why their specular pass is double-premultiplied. By analyzing the incoming multi-channel stream, LumaForge dynamically spawns a perfectly structured, mathematically sound grading tree.

By utilizing LumaForge, the ZebuFX pipeline guarantees:
*   **Mathematical Accuracy**: Passes are split, unpremultiplied, graded, multiplied, and rebuilt using the exact addition/screen logic required by the rendering engine's light transport mathematics.
*   **Script Cleanliness**: What would normally be a chaotic spaghetti web of 50+ nodes is contained and organized into a neat, easily readable stack.
*   **Dynamic Scalability**: If the lighting department renders 4 passes or 40 passes, LumaForge scales instantly to accommodate the data stream without manual rewiring.

LumaForge transforms AOV compositing from an engineering task into a purely creative one.

---

## 2. Core Concepts & Architecture

To utilize LumaForge effectively, an artist must understand the theoretical mechanics of multi-pass reconstruction.

### 2.1 The Multi-Pass Reconstruction Math
Render engines (like Arnold, V-Ray, or Renderman) split the final image into additive components. The fundamental mathematical equation LumaForge automates is:
`Beauty = Diffuse + Specular + Reflection + Refraction + Emission + ...`
(Note: Depending on the specific render engine configuration, some passes might be screened rather than added. LumaForge's internal logic accommodates these pipeline-specific variations.)

### 2.2 The "Split, Grade, Rebuild" Paradigm
LumaForge operates on a strict three-phase internal architecture:
1.  **Split (The Un-Alloy)**: It takes the multi-channel stream (usually provided upstream by `AOV_Alloy`), extracts each recognized AOV layer, and diverts it into its own independent pipe. Crucially, it applies an `Unpremult` node to each stream, dividing the color data by the alpha channel to ensure accurate color grading at the edges of objects.
2.  **Grade**: It inserts a placeholder grading node (typically a `Grade` or `ColorCorrect` node) into each independent stream. This is where the artist will perform their creative tweaks.
3.  **Rebuild**: It takes all the independent streams, applies a `Premult` node to each (multiplying the alpha back in), and uses a cascading chain of `Merge (Plus)` nodes to mathematically reassemble the streams back into the final Beauty image.

### 2.3 The Passthrough Architecture
What happens to AOVs that are *not* light passes (e.g., Depth, CryptoMatte, Normals, UVs)? LumaForge is intelligent enough to identify utility passes based on naming conventions. It routes these passes down a "Passthrough" pipe, ensuring they bypass the additive grading math entirely and are safely merged back into the final output stream, completely untouched and mathematically pristine.

---

## 3. Comprehensive UI Breakdown

The LumaForge UI is designed to be minimal. The complexity is entirely managed via the Python logic triggered by its primary buttons.

### 3.1 The Generation Controls

#### The `Build LumaForge` Button
*   **Function**: The core execution trigger. Analyzes the incoming stream and generates the entire grading tree below itself.
*   **Behavior**: 
    1. It queries the input pipe to determine all available channel layers.
    2. It compares these layers against a hardcoded pipeline dictionary of recognized light passes.
    3. It spawns the intricate web of Shuffles, Unpremults, Grades, and Merges.
    4. It neatly organizes these nodes visually in the Node Graph, using specific colors and layouts for readability.
*   **Edge Cases**: If no light passes are found in the incoming stream, it displays a warning and aborts the build to prevent creating broken networks.

#### The `Update / Rebuild` Button
*   **Function**: Safely updates an existing LumaForge setup if the upstream renders change.
*   **Behavior**: This is a highly complex operation. If the lighting department adds a new pass (e.g., `transmission`) overnight, clicking this button tells LumaForge to:
    1. Analyze the new stream.
    2. Identify the new `transmission` pass.
    3. Inject a new grading branch specifically for `transmission` into the *existing* network.
    4. **Crucial Safety**: It does *not* destroy the existing grades. If the artist spent hours tweaking the `diffuse` Grade node, LumaForge leaves that specific node untouched during the rebuild process.

### 3.2 The Advanced Options

#### The `Isolate Math` Checkbox
*   **Function**: A debugging tool used to verify mathematical accuracy.
*   **Behavior**: When checked, it compares the LumaForge reconstructed beauty pass against the original master beauty pass provided by the renderer. It uses a `Merge (Difference)` operation. If LumaForge's math is perfect, the resulting image in the Viewer will be completely black. If pixels appear, it indicates an AOV is missing or the renderer's math is non-standard.

#### The `Grade Node Type` Dropdown
*   **Function**: Allows the artist to choose their preferred color manipulation tool.
*   **Behavior**: Before hitting `Build`, the artist can select `Grade`, `ColorCorrect`, or `Exposure`. LumaForge will use this selected node class when populating the grading branches.

---

## 4. Step-by-Step Masterclass Tutorials

### Tutorial A: Standard Grading Workflow (Junior Artist Level)

**Objective**: Take a newly ingested multi-channel CG character and grade the specular highlights to be slightly cooler (bluer) without affecting the diffuse skin tones.

**Prerequisites**: You have an `AOV_Alloy` node in your script that has successfully ingested the character passes (`diffuse`, `specular`, `sss`).

**Step 1: Initiation**
1. Select the `AOV_Alloy` node.
2. Press `Tab`, type `LumaForge`, and press `Enter`. The LumaForge node is connected below AOV_Alloy.

**Step 2: Building the Forge**
1. Double-click LumaForge.
2. Click the `Build LumaForge` button.
3. Instantly, a large structured tree of nodes appears below LumaForge. You will see branches clearly labeled `diffuse`, `specular`, and `sss`.

**Step 3: Executing the Grade**
1. Connect your Viewer to the very bottom node of the LumaForge tree (usually a `Copy` node that restores the alpha channel).
2. Locate the branch labeled `specular`.
3. Open the properties of the `Grade` node inside that branch.
4. Adjust the `gain` color wheel, pushing it slightly toward blue.
5. In the Viewer, observe that only the shiny specular highlights of the character turn blue, while the underlying diffuse skin color remains mathematically untouched.

### Tutorial B: Handling Upstream Changes (Senior Artist Level)

**Objective**: The lighting department publishes a new version of the render. They removed the `sss` pass and combined it into a new pass called `scatter_diffuse`. You need to update your extensive comp without losing your existing specular tweaks.

**Step 1: Upstream Sync**
1. Update your upstream `AOV_Alloy` node (or `Read` node via `Hammer`) to the new render version.
2. View the output of the LumaForge tree. It likely looks incorrect because it is trying to process an `sss` pass that no longer exists in the stream.

**Step 2: The Safe Rebuild**
1. Open the LumaForge properties panel.
2. Click `Update / Rebuild`.

**Step 3: The Result**
1. LumaForge analyzes the new stream.
2. It detects that `sss` is gone. It safely deletes the `sss` branch from the Node Graph.
3. It detects the new `scatter_diffuse` pass. It generates a new branch, complete with Unpremult, Grade, and Merge, and integrates it mathematically into the tree.
4. It detects the existing `specular` pass. It identifies the Grade node you previously tweaked (the blue gain adjustment) and leaves it exactly as is.
5. Your comp is instantly synced to the new rendering architecture without losing creative progress.

---

## 5. Real-World Scenarios & Case Studies

### Case Study 1: The "Black Edges" Problem
**The Situation**: A junior compositor is manually comping a CG car. They extract the specular pass, grade it, and plus it back over the diffuse pass. When the car is placed over a bright background, severe dark, black edges appear around the anti-aliased rim of the car. The compositor spends hours trying to erode the alpha channel to fix the fringing.

**The Diagnosis**: The compositor failed to unpremultiply the passes before grading them. When they adjusted the gamma on the premultiplied specular pass, they mathematically destroyed the sub-pixel anti-aliasing data at the edges of the alpha channel.

**The LumaForge Solution**: The Lead compositor deletes the junior's manual setup and clicks `Build` on LumaForge. LumaForge automatically inserts the `Unpremult` nodes before the grades, and `Premult` nodes after the grades. The junior artist reapplies their grade inside the LumaForge tree. The dark fringing instantly vanishes because the color math is now being applied to raw color data *independent* of the alpha transparency. LumaForge enforced correct compositing mathematics without requiring the junior artist to understand the underlying algebra.

### Case Study 2: The Global Illumination Tint
**The Situation**: A massive interior environment shot requires an overall mood change. The client wants the bounce light in the shadows to feel warmer (more orange/red) without affecting the direct sunlight hitting the floor.

**The Workflow**: 
1. The compositor uses LumaForge to break out the environment passes.
2. They locate the branch labeled `indirect_diffuse` (Global Illumination).
3. They open the Grade node and push the `gamma` and `gain` towards orange.
4. The shadows and bounced light of the entire room instantly warm up, while the `direct_diffuse` pass remains unaffected. 
5. Because LumaForge structured the script so cleanly, the supervisor reviewing the script can instantly see exactly what operation is causing the warm shadows just by glancing at the labeled branches.

---

## 6. Integration Deep-Dive

LumaForge operates in tight synergy with data-gathering nodes.

### 6.1 Synergy with AOV_Alloy
LumaForge is the direct downstream consumer of AOV_Alloy. 
AOV_Alloy is essentially an "ingester and layer creator." It reads files from disk and packs them into Nuke's internal channel layers.
LumaForge is an "extractor and manipulator." It unpacks those Nuke channel layers, spreads them across the 2D Node Graph for visual manipulation, and repacks them.
If AOV_Alloy fails to name a layer correctly based on pipeline conventions, LumaForge will fail to recognize it as a valid light pass and route it to the Passthrough pipe, preventing it from being graded. Therefore, strict adherence to naming conventions in AOV_Alloy is mandatory for LumaForge to function.

---

## 7. The Dictionary Mapping Guide

How does LumaForge know which channels are light passes (to be added together) and which are data passes (to be ignored)? It relies on a highly maintained internal Python dictionary.

### The Pipeline Keyword Dictionary
Within the LumaForge python script, there is a list of approved keywords.
*   **Additive Passes (Light):** `diffuse`, `specular`, `reflection`, `refraction`, `emission`, `sss`, `gi`, `indirect`, `direct`, `transmission`, `volume`.
*   **Passthrough Passes (Data):** `depth`, `Z`, `normal`, `uv`, `crypto`, `position`, `P`, `motion`, `velocity`.

### Evaluation Logic
When LumaForge scans the incoming stream, it looks at the name of every channel layer (e.g., `char_specular_direct`). It uses regex to search the name for any of the Additive keywords. 
Because `specular` is in the name, LumaForge identifies it as a light pass, routes it to the split tree, adds an Unpremult, and wires it into the additive Merge chain.
If it finds a layer named `crypto_obj`, it finds no additive keywords, flags it as data, and routes it directly to the end of the chain, untouched.

---

## 8. Under-the-Hood Logic

For TDs, understanding the exact build sequence of LumaForge is critical for debugging complex script errors.

### Phase 1: Stream Analysis
When `Build` is clicked, LumaForge executes `nuke.thisNode().input(0).channels()`.
It parses this raw list of individual channels (e.g., `diffuse.red`, `diffuse.green`) and collapses them into a list of unique Layers (e.g., `diffuse`).

### Phase 2: Categorization
It iterates through the Layer list, comparing each layer name against the internal Pipeline Keyword Dictionary. It creates two new lists in memory: `light_passes` and `data_passes`.

### Phase 3: Nodal Generation (The Loop)
LumaForge begins spawning nodes inside the DAG using positional math to ensure the tree looks neat.
For each layer in `light_passes`:
1.  **Shuffle Node**: Spawns a Shuffle. Sets `in` to the layer name (e.g., `specular`). Sets `out` to `rgba`.
2.  **Unpremult Node**: Spawns an Unpremult.
3.  **Grade Node**: Spawns the selected grading node. Dynamically sets the node's label to the layer name for artist clarity.
4.  **Premult Node**: Spawns a Premult.
5.  **Merge Node**: Spawns a Merge. Sets operation to `plus` (or `screen` based on specific pipeline overrides). Connects the B-pipe to the accumulating main stream, and the A-pipe to the Premult node.

### Phase 4: Final Reassembly
Once all light passes are added together, LumaForge must restore the alpha channel and the data passes.
1.  It spawns a `Copy` node. It connects the B-pipe to the top of the additive chain (the reconstructed RGB), and the A-pipe back to the original input stream to perfectly restore the original Alpha channel.
2.  The data passes (e.g., Depth, Crypto) remain safely in the original stream, passing through the Copy node untouched.

---

## 9. Extensive Troubleshooting & FAQ

### Problem 1: I hit Build, but only a few passes are separated. Some are missing.
**Diagnosis**: The naming convention of the rendered AOV does not match the LumaForge internal dictionary.
*Example*: The lighting department rendered a pass and named it `shiny_bounces`. LumaForge looks at that name, finds no approved keywords (like `specular` or `reflection`), assumes it is a data pass, and routes it to the passthrough pipe.
**Solution**: This is a pipeline violation by the lighting department. You must either ask lighting to rename the pass and re-render, or use a manual Nuke `Shuffle` node upstream of LumaForge to rename the channel layer from `shiny_bounces` to `specular_indirect` so LumaForge can recognize it.

### Problem 2: The reconstructed image looks brighter or different than the original Beauty pass.
**Diagnosis**: The render engine used to generate the AOVs does not use purely additive math for its light transport. 
*Example*: Some older renderers require specific passes to be *multiplied* over the diffuse, or the overall result must be divided by an albedo pass.
**Solution**: LumaForge assumes standard additive reconstruction (A + B + C). If your specific render engine uses non-standard math, you must check the `Isolate Math` box to diagnose the discrepancy, and then manually adjust the Merge operations inside the LumaForge tree from `plus` to whatever the specific renderer requires (e.g., `multiply`).

### Problem 3: I hit Update, and it deleted my custom node!
**Diagnosis**: You placed a custom node (e.g., a `Defocus` or `Transform` node) inside the LumaForge tree between the Unpremult and the Merge. When LumaForge ran its Update routine, it deleted the branch and rebuilt it, destroying your custom node.
**Solution**: LumaForge's update logic only protects recognized color correction nodes (`Grade`, `ColorCorrect`, `Exposure`). If you insert structural nodes, the Python script views them as foreign anomalies and purges them to maintain structural integrity. Always place heavy structural nodes downstream of the entire LumaForge assembly.

### FAQ
**Q: Can I use LumaForge on deep data?**
A: No. Deep data compositing relies on spatial merging (`DeepMerge`) based on Z-depth samples, not additive 2D color math. LumaForge is strictly a 2D tool.

**Q: Does LumaForge slow down my script?**
A: LumaForge spawns standard, native Nuke nodes. It does not introduce any custom, heavy processing. However, splitting a 50-channel stream into 50 separate branches does increase the memory footprint of the Nuke script. Use the `Remove` node upstream to delete passes you don't intend to grade before building the Forge.

---

## 10. Glossary of Terms

*   **Alpha Channel**: The channel in an image sequence that dictates transparency.
*   **Global Illumination (GI)**: Bounced, indirect light calculated by a 3D renderer.
*   **Premultiplication**: The mathematical process of multiplying the RGB color channels by the Alpha channel. Required for accurate merging of CG elements over backgrounds.
*   **Procedural Generation**: Creating complex structures (like nodal networks) automatically via algorithmic scripts rather than manual human placement.
*   **Unpremultiplication**: Dividing the RGB color channels by the Alpha channel. Crucial to perform *before* color grading to prevent dark fringing at the edges of semi-transparent objects.
*   **Utility Pass**: An AOV that contains math or coordinate data rather than light/color data (e.g., Z-Depth, Normals, UVs, Motion Vectors).
