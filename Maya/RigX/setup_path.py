"""
Setup script to add rigX to Python path in Maya
Run this in Maya's Script Editor before importing rigging_pipeline modules
"""

import sys
import os

# Get the rigX src directory path
# This script should be in: .../PIPELINE-TOOLS/Maya/RigX/setup_path.py
# We need: .../PIPELINE-TOOLS/Maya/RigX/src
script_dir = os.path.dirname(os.path.abspath(__file__))
rigx_src = os.path.join(script_dir, "src")

# Add to Python path if not already there
if rigx_src not in sys.path:
    sys.path.insert(0, rigx_src)
    print(f"✅ Added rigX to Python path: {rigx_src}")
else:
    print(f"ℹ️ rigX already in Python path: {rigx_src}")

# Verify the path works
try:
    import rigging_pipeline
    print("✅ rigging_pipeline module found!")
    print(f"   Location: {rigging_pipeline.__file__}")
except ImportError as e:
    print(f"❌ Error importing rigging_pipeline: {e}")
    print(f"   Make sure the path is correct: {rigx_src}")
