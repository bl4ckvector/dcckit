"""
Initialize rigX in Maya
This script sets up the Python path and loads rigX tools
Run this in Maya's Script Editor to set up rigX
"""

import sys
import os

# Get the rigX src directory path
script_dir = os.path.dirname(os.path.abspath(__file__))
rigx_src = os.path.join(script_dir, "src")

# Add to Python path if not already there
if rigx_src not in sys.path:
    sys.path.insert(0, rigx_src)
    print(f"✅ Added rigX to Python path: {rigx_src}")
else:
    print(f"ℹ️ rigX already in Python path: {rigx_src}")

# Now import and reload
try:
    from rigging_pipeline.bootstrap import reload_all
    print("✅ Imported bootstrap module")
    print("🔄 Reloading rigX pipeline...")
    reload_all()
    print("✅ rigX initialized successfully!")
except ImportError as e:
    print(f"❌ Error importing rigging_pipeline: {e}")
    print(f"   Make sure the path is correct: {rigx_src}")
    print(f"   Current sys.path entries:")
    for i, path in enumerate(sys.path[:10]):  # Show first 10 entries
        print(f"     {i}: {path}")
