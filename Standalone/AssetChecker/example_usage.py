#!/usr/bin/env python3
"""
Example usage of the Asset Checker CLI tool
This script demonstrates how to use the asset checker with the default arguments
"""

import subprocess
import sys
import os

def run_asset_checker_example():
    """Run the asset checker with example arguments"""
    usd_master = r"Q:\METAL\projects\Kantara\Production\Assets\charSlenderLoris\publish\master\charSlenderLoris_AvA_masterFix.usda" # gather the master file from metal
    # Example command using the default arguments from assetChecker.py
    cmd = [
        "python", "src/asset_checker_cli.py",
        "-m", usd_master,
        "-cam", "default", # use the default camera
        "-campath", r"Q:\public\Surjendu\abc\qc\testCamUsd.usda", # specify the custom camera usd
        "-trn", "0",
        "-fpr", "4",
        "-hdr", "sunnyOvercast",
        "-hdrpath", r"Q:\public\Dinu\kntr\charBoarPiglet\HDRI_Night\HDRI_GradedNight_4K_col.tex", # custom HDRI path
        "-arot", "1", # asset rotation
        "-lrot", "1", # light rotation
        "-res", "1280x720",
        "-smin", "4", # -smin for prman minimum samples, for karma this will specify only the CPU samples
        "-smax", "16", # -smax for prman maximum samples, for karma this will specify only the GPU samples
        "-pass", "texture",
        "-out", "C:/usd/output",
        "-hw", "cpu", # use CPU/XPU for rendering
        "-prune-grooms", "0",
        "-texture-path", r"Q:\METAL\projects\Kantara\Production\Assets\charSlenderLoris\publish\texture\AvA\v003",
        "-render-engine", "prman", # specify the render engine, can be 'prman' or 'karma'
        "--houdini-bin", "C:/Program Files/Side Effects Software/Houdini 20.5.445/bin/hython.exe",
    ]
    
    print("Running Asset Checker with example arguments:")
    print(" ".join(cmd))
    print("-" * 50)
    
    try:
        # Run the command
        result = subprocess.run(cmd, cwd=os.path.dirname(__file__))
        return result.returncode == 0
    except Exception as e:
        print(f"Error running asset checker: {e}")
        return False

if __name__ == "__main__":
    success = run_asset_checker_example()
    sys.exit(0 if success else 1)
