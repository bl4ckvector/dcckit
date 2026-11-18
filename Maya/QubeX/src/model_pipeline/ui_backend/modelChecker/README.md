# Model Checker - Maya Run Commands

This directory contains the Model Checker tool for Maya. Below are different ways to run it in Maya.

## Quick Start

### Method 1: One-liner Command (Recommended)

Copy and paste this into Maya's Script Editor (replace the path with your actual QubeX src directory):

```python
import sys; sys.path.insert(0, r'C:\Users\mohanraj.s\Documents\GitHub\PIPELINE-TOOLS\Maya\QubeX\src') if r'C:\Users\mohanraj.s\Documents\GitHub\PIPELINE-TOOLS\Maya\QubeX\src' not in sys.path else None; from model_pipeline.ui_backend.modelChecker.modelChecker_UI import UI; UI.show_UI()
```

### Method 2: Using the Run Script

In Maya's Script Editor, run:

```python
exec(open(r'path/to/run_modelChecker.py').read())
```

Or import and run directly:

```python
import sys
sys.path.insert(0, r'path/to/QubeX/src')
from model_pipeline.ui_backend.modelChecker.modelChecker_UI import UI
UI.show_UI()
```

### Method 3: If QubeX is Already in Python Path

If the QubeX src directory is already in your Python path (e.g., via PipelineTools.py), simply run:

```python
from model_pipeline.ui_backend.modelChecker.modelChecker_UI import UI
UI.show_UI()
```

## Adding to Maya Shelf

1. Open Maya Script Editor
2. Create a new Python tab
3. Paste one of the commands above (Method 1 or Method 3 recommended)
4. Select all the code
5. Drag and drop it onto a Maya shelf
6. Right-click the shelf button → Edit → Change the label to "Model Checker"

## Features

The Model Checker provides validation for:
- **Naming**: Trailing numbers, duplicated names, shape names, namespaces, pasted names
- **General**: Layers, history, shaders, unfrozen transforms, uncentered pivots, parent geometry, empty groups
- **Topology**: Triangles, ngons, open edges, poles, hard edges, lamina, zero area faces, zero length edges, non-manifold edges, starlike
- **UVs**: Self-penetrating UVs, missing UVs, UV range, cross border, on border

## Usage

1. Launch the Model Checker using one of the methods above
2. Select nodes in Maya or use the "Global" context to check all scene objects
3. Check the validation rules you want to run
4. Click "Run Checks on Selected / All" to validate
5. Review the report and use "Select Error Nodes" to fix issues


