#!/usr/bin/env python3
"""
AnimX Animation Pipeline - Launcher Script

This script launches the AnimX Animation Pipeline from within Maya.
"""

import sys
import os
from pathlib import Path

# Add the src directory to Python path
# Handle both script execution and Maya console execution
try:
    # When run as script
    current_dir = Path(__file__).parent.parent
except NameError:
    # When run in Maya console, try to detect AnimX directory
    # You may need to adjust this path to match your setup
    current_dir = Path(r"D:\ZBU_DEV\PIPELINETOOLS\Maya\AnimX")

src_dir = current_dir / "src"
if str(src_dir) not in sys.path:
    sys.path.insert(0, str(src_dir))

try:
    from anim_pipeline.main import transfer_anim_tool
    transfer_anim_tool()
    print("AnimX Animation Pipeline launched successfully!")
except ImportError as e:
    print(f"Error: Could not import AnimX Animation Pipeline: {e}")
    print("Make sure the toolkit is properly installed.")
    print(f"Current path: {current_dir}")
    print(f"Source directory: {src_dir}")
except Exception as e:
    print(f"Error launching AnimX Animation Pipeline: {e}")

