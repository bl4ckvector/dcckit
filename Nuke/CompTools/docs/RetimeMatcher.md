# RetimeMatcher: The Comprehensive Pipeline Guide

## 1. Executive Summary & Pipeline Philosophy

In visual effects, retiming (speeding up or slowing down footage) is a notoriously painful process when matching physical camera plates to visual effects renders. If the editorial department applies a complex, non-linear speed ramp (e.g., a fluid slow-motion effect that speeds back up) to a background plate, the compositor must manually replicate that exact time-warping math onto all the CG elements rendered for the shot. Manually keyframing `Retime`, `TimeWarp`, or `Kronos` nodes by eye to match the original plate is incredibly tedious, mathematically imprecise, and prone to sub-frame slipping, which destroys the illusion of integration.

**RetimeMatcher** was developed to eliminate the guesswork from temporal manipulation within the ZebuFX pipeline. It is an automated, algorithmic solving engine. 

The philosophy behind RetimeMatcher is that computers are vastly superior to the human eye at detecting pixel variance. Instead of an artist trying to match keyframes manually, RetimeMatcher analyzes the pixels of the two moving image sequences. It measures the differences, mathematically hunts for the optimal frame matches, and dynamically generates a perfectly synchronized Nuke `TimeWarp` node.

By utilizing RetimeMatcher, the ZebuFX pipeline achieves:
*   **Sub-Frame Accuracy**: It generates time warps that match the reference footage to the fractional frame level (e.g., matching frame 10.453 to frame 12.0), ensuring flawless motion tracking and integration.
*   **Massive Time Savings**: A complex, fluctuating speed ramp that might take an artist four hours to manually keyframe is solved algorithmically in less than three minutes.
*   **Algorithmic Flexibility**: It provides different mathematical solving approaches (Linear vs. Bisection) to handle various types of footage motion.

RetimeMatcher transforms a subjective, manual art form into an objective, automated mathematical process.

---

## 2. Core Concepts & Architecture

To utilize RetimeMatcher effectively, an artist must understand how it actually "sees" and compares footage.

### 2.1 The Two Inputs
RetimeMatcher requires two distinct image streams to perform its analysis:
1.  **The Reference (A)**: This is the ground truth. This is usually the retimed plate from editorial. The goal of the tool is to bend the target footage to match the timing of this reference.
2.  **The Target (B)**: This is the raw, un-retimed footage (e.g., the raw plate scan or the raw CG render). This is the sequence that needs to have a TimeWarp applied to it.

### 2.2 Pixel Difference Analysis (`CurveTool`)
How does a script know if two frames match? It subtracts one image from the other. If the two images are identical, the mathematical result is zero (a perfectly black image). If the images are different, the pixels do not cancel out, resulting in a brighter image.
RetimeMatcher utilizes Nuke's native `CurveTool (Avg Intensities)` node under the hood. It connects a `Merge (Difference)` node between the Reference and Target, and then uses the CurveTool to measure the overall brightness of the difference. The darker the result, the closer the frames are to matching perfectly.

### 2.3 The Algorithmic Solvers
Finding the perfect match across hundreds of frames requires intelligent searching. Checking every possible sub-frame of the Target against every frame of the Reference would take hours. RetimeMatcher uses specialized search algorithms to optimize this:
*   **The Linear Solver**: Good for simple, steady motion. It steps through the target frames sequentially, checking local neighbors to find the "valley" of least difference.
*   **The Bisection Solver**: A complex, highly efficient search algorithm. If it knows the match must exist between frame 10 and 20, it tests frame 15. Based on the result, it immediately halves the search area (to 10-15 or 15-20), rapidly drilling down to sub-frame precision.

### 2.4 The Output: A TimeWarp Node
RetimeMatcher does not output an image sequence directly. Its final product is a newly generated Nuke `TimeWarp` node. This node is completely decoupled from the tool itself. The `TimeWarp` node contains an automatically generated animation curve (`lookup` knob) containing the results of the solve. The artist then connects this generated TimeWarp node to their CG renders or un-retimed plates.

---

## 3. Comprehensive UI Breakdown

The RetimeMatcher UI is designed to give the artist control over the algorithmic parameters before hitting the "Solve" button.

### 3.1 The Input Configurations

#### The `A` and `B` Input Pipes
*   **Function**: The physical connections on the node in the Node Graph.
*   **Behavior**: You must connect the Reference to A, and the Target to B. If they are disconnected, the tool will refuse to run.

#### The `Frame Range` Controls
*   **Function**: Defines the temporal scope of the analysis.
*   **Behavior**: It defaults to the Nuke script's global root range. However, for a 500-frame shot where the speed ramp only happens between frames 200 and 300, the artist can constrain the analysis range to save immense processing time.

### 3.2 The Solving Parameters

#### The `Algorithm` Dropdown
*   **Function**: Determines the mathematical approach the tool will use to search for matching frames.
*   **Behavior**: 
    *   **Bisection (Default)**: The fastest and most accurate for complex speed ramps. Highly recommended for 90% of use cases.
    *   **Linear Search**: A brute-force approach. Slower, but sometimes necessary if the footage contains severe motion blur or repeating patterns (like a spinning wheel) that confuse the bisection logic.

#### The `Sub-Frame Precision` Integer
*   **Function**: Defines the mathematical depth of the search.
*   **Behavior**: An integer value (e.g., `3`). A precision of 3 means the tool will search down to 3 decimal places (e.g., it will test frame `12.345`). Higher precision yields smoother retimes but exponentially increases the solving time. A value of 2 or 3 is usually optimal.

#### The `Tolerance` Slider
*   **Function**: A safety threshold to prevent the tool from locking onto "bad" matches.
*   **Behavior**: It defines an acceptable level of pixel difference. If the algorithmic search finishes, but the difference between the two frames is still higher than this tolerance value, the tool flags that frame as a "Failed Match" (usually caused by heavy motion blur mismatch between the plates) and interpolates the curve across it.

### 3.3 The Execution

#### The `Execute Solve` Button
*   **Function**: Triggers the Python analysis engine.
*   **Behavior**: The UI freezes, and a `ProgressTask` bar appears. The tool begins aggressively evaluating the CurveTool across the specified frame range. Depending on the length of the shot and the precision settings, this can take anywhere from 10 seconds to 5 minutes.

---

## 4. Step-by-Step Masterclass Tutorials

### Tutorial A: Matching a CG Render to an Editorial Plate (Junior Workflow)

**Objective**: Editorial has provided a beautifully retimed background plate for a slow-motion explosion. You have the raw, un-retimed 24fps CG render of the explosion. You must match the CG to the plate perfectly.

**Step 1: Preparation**
1. Import the retimed plate from editorial (Reference).
2. Import your raw CG explosion render (Target).
3. Ensure both sequences are aligned at their starting frame. If the explosion starts at frame 100 in the plate, slide your CG Read node so it also starts at frame 100.

**Step 2: Connecting the Matcher**
1. Create a `RetimeMatcher` node.
2. Connect input `A` to the retimed editorial plate.
3. Connect input `B` to the raw CG render.

**Step 3: Configuration and Execution**
1. Open the RetimeMatcher properties.
2. Ensure the `Algorithm` is set to `Bisection`.
3. Set `Sub-Frame Precision` to `2` (a good balance of speed and accuracy).
4. Click `Execute Solve`.
5. Wait for the progress bar to complete. 

**Step 4: Application**
1. Upon completion, a new node named `Generated_TimeWarp` will appear next to the RetimeMatcher node.
2. Disconnect RetimeMatcher (you can delete it if you wish; its job is done).
3. Connect the new `Generated_TimeWarp` node directly *below* your raw CG explosion render.
4. View the result. The CG explosion is now perfectly time-warped to match the non-linear speed ramp of the editorial plate.

### Tutorial B: Utilizing Cropping for Difficult Solves (Senior Workflow)

**Objective**: You are matching a plate of a car driving past. The background is panning wildly, but the car is relatively stable in the frame. The algorithmic solver is getting confused by the motion blur of the background and outputting a jittery curve.

**Step 1: Isolation**
1. The solver analyzes the *entire* image. If 90% of the image is motion-blurred garbage, the math fails. You must guide the tool's eye.
2. Create a standard Nuke `Crop` node.
3. Draw a tight crop box purely around the front wheel or the logo of the car—something with high contrast and clear, traceable details.
4. Copy this `Crop` node.

**Step 2: The Constrained Solve**
1. Insert one Crop node directly below your Reference plate.
2. Insert the copied Crop node directly below your Target plate.
3. Connect the RetimeMatcher to the outputs of the Crop nodes.
4. Execute the solve.

**Step 3: The Result**
1. Because the solver is now only analyzing the pixels within the tight crop box (the high-contrast wheel hub), it ignores the confusing background motion blur.
2. The resulting `Generated_TimeWarp` curve will be perfectly smooth and accurate.
3. You apply this generated node to the full, uncropped plate.

---

## 5. Real-World Scenarios & Case Studies

### Case Study 1: The "Jittering TimeWarp" Disaster
**The Situation**: A compositor is working on a shot where a character swings a sword. Editorial applied a severe "300 style" speed ramp (fast, slow, fast). The compositor manually keyframed a TimeWarp. In dailies, the VFX Supervisor points out that during the slow-motion portion, the sword appears to jitter back and forth erratically.

**The Diagnosis**: The compositor only keyframed whole integer frames (e.g., frame 50 maps to frame 120). Between keyframes, Nuke's internal cubic interpolation guessed the curve. The guess was wrong, causing the time to briefly flow backward and forward sub-frame, creating a jittering artifact.

**The RetimeMatcher Solution**: 
The compositor deletes their manual keyframes and runs RetimeMatcher with a Sub-Frame Precision of `3`. The tool evaluates the pixels and generates a dense, perfectly smooth curve where every single frame is explicitly defined (e.g., frame 50 maps to 120.142, frame 51 maps to 120.331). The mathematical precision ensures the TimeWarp only flows forward, completely eliminating the jittering artifact in the sword swing.

### Case Study 2: The Non-Matching Source Mismatch
**The Situation**: A junior artist attempts to run RetimeMatcher to sync a CG monster to a live-action plate. The tool runs for 10 minutes and outputs a completely flat, broken curve.

**The Diagnosis**: The artist connected the live-action plate (a forest) to input A, and the raw CG render (a grey monster on a black background) to input B. The tool subtracted the images, found zero matching pixels (because one is a forest and one is a monster), and failed completely.

**The Resolution**: RetimeMatcher must compare *like to like*. 
1. The artist must ask production for the un-retimed, raw camera scan of the forest.
2. They connect the Retime(A) forest plate to input A, and the Un-Retime(B) forest plate to input B.
3. They run the solver to generate the curve based on the forest imagery.
4. They take the resulting `Generated_TimeWarp` node and apply it to their CG monster.

---

## 6. Integration Deep-Dive

RetimeMatcher is a standalone analytical tool, but its outputs flow into other critical areas of the pipeline.

### 6.1 Synergy with Optical Flow (Kronos)
RetimeMatcher generates a `TimeWarp` node. A `TimeWarp` node does not generate new pixels; it simply blends existing frames together (if filtering is enabled), which can result in ghosting artifacts during extreme slow-motion.
However, the *animation curve* generated by RetimeMatcher is mathematically pure. A senior compositor can open the generated `TimeWarp` node, copy the animation curve from the `lookup` knob, and paste it directly into the `timing` knob of a `Kronos` or `Ocula` node. This allows the compositor to use the mathematically perfect sub-frame timing generated by the matcher, but leverage the advanced vector-based pixel generation of optical flow tools for pristine image quality.

---

## 7. The Mathematical Algorithms Explained

How exactly do the underlying Python solvers hunt for the matching frame?

### The Linear Search
The simplest approach. Let's say we are evaluating Frame 10 of the Reference. 
1. The tool tests Frame 10 of the Target. It gets a difference score of 500.
2. It tests Frame 10.1. The score drops to 400. (Getting closer).
3. It tests Frame 10.2. The score drops to 100.
4. It tests Frame 10.3. The score rises to 300. (Passed the optimal point).
5. The solver identifies 10.2 as the "valley" (the lowest difference score) and logs it. It then moves to evaluate Frame 11 of the Reference.
*Pros*: Highly reliable. *Cons*: Extremely slow, requiring hundreds of CurveTool evaluations per frame.

### The Bisection Search
A highly optimized "divide and conquer" algorithm, relying on the assumption that time flows linearly forward.
1. The solver knows Frame 10 mapped to Frame 20, and Frame 20 mapped to Frame 40.
2. It needs to solve Frame 15. The answer *must* lie somewhere between Frame 20 and Frame 40 of the target.
3. It tests the exact midpoint: Frame 30.
4. It analyzes the "slope" of the difference around Frame 30. Is the difference increasing or decreasing?
5. If the difference is decreasing towards the lower frames, it cuts the search area in half, discarding 30-40, and now only searches between 20 and 30.
6. It repeats this halving process rapidly until it zeroes in on the exact sub-frame.
*Pros*: Exponentially faster than Linear. *Cons*: Can fail if the footage contains severe strobing, heavy motion blur, or repetitive geometric patterns (like a picket fence panning past), which creates false "valleys" that trick the slope analysis.

---

## 8. Under-the-Hood Logic

Understanding the Python execution sequence aids in debugging failed solves.

### Phase 1: Pre-Flight Checks
When `Execute Solve` is clicked, the tool validates its inputs. Are both A and B connected? Do they have valid image data? Are they the same resolution? If any check fails, it aborts immediately to prevent Nuke crashes.

### Phase 2: The Evaluation Graph Construction
The Python script temporarily builds a hidden nodal network in the background to perform the math.
1.  It spawns a `Merge` node set to `Difference`.
2.  It spawns a `CurveTool` node below it, set to output Average Intensities.
3.  It spawns a `FrameHold` node on the Target pipe, allowing the Python script to freeze the target on specific sub-frames (e.g., 12.3) using Nuke's sub-frame interpolation.

### Phase 3: The Execution Loop
The script enters a `while` loop, stepping through the user-defined `Frame Range`. For every frame, it executes the chosen algorithmic search (Linear or Bisection). It uses `nuke.execute(CurveTool)` to force Nuke to render the frame internally and measure the brightness. It stores the winning target frame value in a Python dictionary array.

### Phase 4: Output Generation and Cleanup
1.  Once the loop completes, it creates a new `TimeWarp` node in the DAG.
2.  It uses `node['lookup'].setAnimated()` to initialize the animation curve.
3.  It iterates through the stored Python dictionary, using `node['lookup'].setValueAt(target_val, reference_frame)` to plot every single keyframe onto the curve.
4.  It deletes the hidden, temporary Merge, CurveTool, and FrameHold nodes it created in Phase 2, leaving the script perfectly clean.

---

## 9. Extensive Troubleshooting & FAQ

### Problem 1: The solve takes 30 minutes, and the UI is locked up.
**Diagnosis**: The `Sub-Frame Precision` is set too high (e.g., 5 or 6), forcing the tool to evaluate thousands of micro-frames. Alternatively, the image resolution is massive (e.g., 8K EXRs), meaning the `CurveTool` takes several seconds to process a single difference comparison.
**Solution**: 
1. Lower the precision to 2.
2. Optimize the imagery *before* plugging it into RetimeMatcher. Insert `Reformat` nodes to downres both the Reference and Target to 1K proxy resolutions. The pixel math will still hold true, but the `CurveTool` evaluations will process 10x faster. You can delete the proxy Reformat nodes after the TimeWarp is generated.

### Problem 2: The generated TimeWarp curve has wild spikes and dips.
**Diagnosis**: The Bisection algorithm was confused by repetitive patterns in the footage (like a chain-link fence or ocean waves), or a massive flash of light (like a muzzle flash) ruined the difference math for a specific frame.
**Solution**: Switch the `Algorithm` from `Bisection` to `Linear`. It is slower but far less prone to being confused by local anomalies. Alternatively, use tight `Crop` nodes (as detailed in Tutorial B) to force the solver to look at a high-contrast, non-repetitive part of the image.

### Problem 3: I hit Execute, and an error says "Inputs must match in resolution."
**Diagnosis**: Your editorial plate is 1920x1080, but your raw scan is 4096x2160. A `Difference` merge between two different resolutions produces mathematically invalid garbage, so the tool aborts to protect you.
**Solution**: Add a `Reformat` node to one of the pipes to ensure they are mathematically identical in pixel dimensions before running the matcher.

### FAQ
**Q: Can it solve footage that plays backward?**
A: Yes. If the editorial plate reverses time (a boomerang effect), the difference math still functions perfectly, and the generated TimeWarp curve will accurately slope downward, playing the footage in reverse.

**Q: Does it process color or just luminance?**
A: The internal `CurveTool` evaluates Average Intensities, which means it fundamentally relies on luminance (brightness) differences rather than chrominance (color) shifts.

---

## 10. Glossary of Terms

*   **Bisection Algorithm**: A "divide and conquer" search method that rapidly finds a target by repeatedly halving the search area.
*   **CurveTool**: A native Nuke node used to analyze image data (like average brightness or bounding box sizing) and output that data as numerical values.
*   **Difference Merge**: A mathematical operation (`A - B` or `B - A`, whichever is greater) that highlights the dissimilarities between two images. Perfect matches result in black (0 value) pixels.
*   **Interpolation**: The mathematical estimation of values that fall between known data points (e.g., guessing what frame 10.5 looks like based on frame 10 and 11).
*   **Reference Plate (A)**: The ground-truth sequence whose timing must be matched.
*   **Target Sequence (B)**: The raw, un-retimed sequence that requires modification.
*   **TimeWarp**: A native Nuke node that retimes footage based on an explicit frame-mapping animation curve (`lookup` knob).
