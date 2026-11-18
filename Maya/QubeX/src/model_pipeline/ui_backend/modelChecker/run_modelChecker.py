"""
Maya Run Command for Model Checker

Usage in Maya Script Editor:
    exec(open(r'path/to/run_modelChecker.py').read())

Or add to shelf:
    import sys
    import os
    sys.path.insert(0, r'path/to/QubeX/src')
    from model_pipeline.ui_backend.modelChecker.modelChecker_UI import UI
    UI.show_UI()
"""

import sys
import os
from pathlib import Path

# Get the path to the QubeX src directory
try:
    # Try to get the path relative to this file
    current_file = Path(__file__)
    src_dir = current_file.parent.parent.parent.parent
    if str(src_dir) not in sys.path:
        sys.path.insert(0, str(src_dir))
except NameError:
    # If __file__ is not available (e.g., when pasted into Maya), try common paths
    common_paths = [
        r"Q:\METAL\tools\PIPELINETOOLS\Maya\QubeX\src",
        r"C:\Users\mohanraj.s\Documents\GitHub\PIPELINE-TOOLS\Maya\QubeX\src",
    ]
    for path in common_paths:
        if os.path.exists(path) and path not in sys.path:
            sys.path.insert(0, path)
            break

try:
    from model_pipeline.ui_backend.modelChecker.modelChecker_UI import UI
    UI.show_UI()
    print("Model Checker launched successfully!")
except ImportError as e:
    import maya.cmds as cmds
    cmds.error("Failed to import Model Checker: {}\nMake sure the QubeX src directory is in your Python path.".format(e))
except Exception as e:
    import maya.cmds as cmds
    cmds.error("Error launching Model Checker: {}".format(e))


