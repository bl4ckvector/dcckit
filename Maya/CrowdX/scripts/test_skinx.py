"""
CrowdX Test Script
Quick test for skin transfer functionality without the UI.
"""

import sys
from pathlib import Path

# Setup path
script_dir = Path(__file__).parent
sys.path.insert(0, str(script_dir / "src"))

from skin_pipeline.skin_transfer import SkinTransfer, SkinTransferError


def test_parse_mapping():
    """Test loading mapping file."""
    print("Testing mapping file parsing...")
    transfer = SkinTransfer()
    
    mapping_file = script_dir / "example_mapping.txt"
    try:
        mapping = transfer.parse_mapping_file(str(mapping_file))
        print(f"✓ Loaded {len(mapping)} mappings:")
        for source, target in list(mapping.items())[:3]:
            print(f"  {source} -> {target}")
        if len(mapping) > 3:
            print(f"  ... and {len(mapping) - 3} more")
    except SkinTransferError as e:
        print(f"✗ Error: {e}")


def test_with_maya():
    """Test with actual Maya objects (requires Maya session)."""
    print("\nTesting with Maya...")
    try:
        import maya.cmds as cmds
    except ImportError:
        print("⚠ Maya not available in this context")
        return
    
    transfer = SkinTransfer()
    
    # Get selected meshes
    selection = cmds.ls(selection=True, shapes=True, type="mesh")
    if not selection:
        print("⚠ No meshes selected in Maya")
        return
    
    print(f"Found {len(selection)} selected mesh(es)")
    
    # Try to load mapping and transfer
    mapping_file = script_dir / "example_mapping.txt"
    try:
        mapping = transfer.parse_mapping_file(str(mapping_file))
        transfer.load_mapping(mapping)
        
        for mesh in selection:
            try:
                successful, failed = transfer.transfer_skin(mesh)
                print(f"✓ {mesh}: {successful} transfers, {failed} failures")
            except SkinTransferError as e:
                print(f"✗ {mesh}: {e}")
    except SkinTransferError as e:
        print(f"✗ Error: {e}")


if __name__ == "__main__":
    test_parse_mapping()
    test_with_maya()
