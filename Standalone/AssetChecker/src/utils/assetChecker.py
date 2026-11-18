#!/usr/bin/env python3
"""
Asset Checker CLI Tool
Command line tool to automate Houdini asset checking workflow using Deadline.
"""

import argparse
import sys
import os
import subprocess
import time
from pathlib import Path

ROOT_PATH = Path(__file__).resolve(strict=True).parent

def parse_arguments():
    """Parse command line arguments based on the configuration from assetChecker.py"""
    parser = argparse.ArgumentParser(
        description="Asset Checker QC Tool - Automates Houdini workflow for asset checking",
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    
    parser.add_argument(
        "-m", "--master",
        required=True,
        help="Path to the USD master file"
    )

    parser.add_argument(
        "-asset", "--asset-name",
        required=True,
        help="Name of the asset (e.g., 'charRat', 'charDog', etc.)"
    )

    parser.add_argument(
        "-cam", "--camera",
        choices=["default", "custom"],
        default="default",
        help="Camera to use for rendering: 'default' or 'custom'"
    )

    parser.add_argument(
        "-campath", "--camera-path",
        default="Q:/METAL/assets/cameras/defaultCamera.usd",
        help="Path to the custom camera USD file (if using 'custom' option)"
    )
    
    parser.add_argument(
        "-trn", "--turntable",
        type=int,
        choices=[0, 1],
        default=1,
        help="Turntable rotation: 0=Default Rotation, 1=Disable rotation and override from explicit camera animation"
    )
    
    parser.add_argument(
        "-fpr", "--frames-per-rig",
        type=int,
        choices=[4, 8, 16, 32],
        default=8,
        help="Number of frames to render per rig"
    )
    
    parser.add_argument(
        "-hdr", "--hdri",
        choices=["sunny", "overcast", "custom", "sunnyOvercast", "sunnyOvercastCustom"],
        default="sunny",
        help="HDRI to use for lighting"
    )

    parser.add_argument(
        "-hdrpath", "--hdri-path",
        default="Q:/METAL/assets/hdri/customHdri.exr",
        help="Path to the custom HDRI file (if using 'custom' option)"
    )

    parser.add_argument(
        "-arot", "--asset-rotation",
        type=int,
        choices=[0, 1],
        default=1,
        help="Asset rotation: 0=Default Rotation, 1=off (no rotation applied)"
    )

    parser.add_argument(
        "-lrot", "--light-rotation",
        type=int,
        choices=[0, 1],
        default=1,
        help="Light rotation: 0=Default Rotation, 1=off (no rotation applied)"
    )
    
    parser.add_argument(
        "-res", "--resolution",
        choices=["3840x2160", "1920x1080", "1280x720"],
        default="1920x1080",
        help="Render resolution"
    )
    
    parser.add_argument(
        "-smin", "--samples-min",
        type=int,
        # choices=range(4, 17),
        default=4,
        help="Minimum number of samples per pixel (4-16)"
    )
    
    parser.add_argument(
        "-smax", "--samples-max",
        type=int,
        # choices=range(4, 17),
        default=16,
        help="Maximum number of samples per pixel (4-16)"
    )
    
    parser.add_argument(
        "-pass", "--render-pass",
        choices=["beauty", "grey", "texture", "beautyTexture"],
        default="beauty",
        help="Render pass to use"
    )
    
    parser.add_argument(
        "-out", "--output",
        required=True,
        help="Path to the output directory"
    )

    parser.add_argument(
        "-hw", "--hardware",
        choices=["cpu", "xpu"],
        default="cpu",
        help="Hardware to use for rendering: 'cpu' or 'xpu (gpu)'"
    )

    parser.add_argument(
        "-prune-grooms", "--prune-grooms",
        type=int,
        choices=[0, 1],
        default=1,
        help="Prune grooms: 0=Do not prune, 1=Prune grooms"
    )

    parser.add_argument(
        "-texture-path", "--texture-path",
        default="Q:/METAL/assets/textures",
        help="Path to the texture directory"
    )

    parser.add_argument(
        "-render-engine", "--render-engine",
        choices=["prman", "karma"],
        default="karma",
        help="Render engine to use: 'prman' or 'karma'"
    )

    #parser.add_argument(
    #   "-template", "--template",
    #    required=True,
    #    help="Path to the Houdini QC template file"
    #)

    parser.add_argument(
        "--deadline-bin",
        default="deadlinecommand",
        help="Path to Deadline command binary (default: deadlinecommand)"
    )
    
    parser.add_argument(
        "--houdini-bin",
        default="hython",
        help="Path to Houdini Python binary (default: hython)"
    )
    
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print commands without executing them"
    )
    
    return parser.parse_args()

def validate_paths(args):
    """Validate that required files and directories exist"""
    errors = []
    
    # Check USD master file
    if not os.path.exists(args.master):
        errors.append(f"USD master file not found: {args.master}")

    # Check HDRI path if using custom HDRI
    if "custom" in args.hdri and not os.path.exists(args.hdri_path):
        errors.append(f"HDRI file not found: {args.hdri_path}")

    # Check camera path if using custom camera
    if args.camera == "custom" and not os.path.exists(args.camera_path):
        errors.append(f"Custom camera file not found: {args.camera_path}")
    
    #Check texture path
    if not os.path.exists(args.texture_path):
        errors.append(f"Texture path not found: {args.texture_path}")

    # Check output directory (create if it doesn't exist)
    output_dir = Path(args.output)
    if not output_dir.exists():
        try:
            output_dir.mkdir(parents=True, exist_ok=True)
            print(f"Created output directory: {args.output}")
        except Exception as e:
            errors.append(f"Cannot create output directory {args.output}: {e}")
    
    if errors:
        print("Validation errors:")
        for error in errors:
            print(f"  - {error}")
        return False
    
    return True
    
def create_houdini_script(args, script_path):
    """Create a Houdini Python script to execute the workflow"""
    script = ROOT_PATH / "houdiniCommand.py"
    if not script.exists():
        print(f"Error: Houdini QC template script not found at {script}")
        sys.exit(1)
    # open the script and read its content
    with open(script, 'r') as f:
        script_content = f.read()
    script_content = script_content.replace(
        "{ master }", args.master.replace("\\", "/")
    ).replace(
        "{ output }", args.output.replace("\\", "/")
    ).replace(
        "{ trn }", str(args.turntable)
    ).replace(
        "{ frames_per_rig }", str(args.frames_per_rig)
    ).replace(
        "{ render_pass }", args.render_pass
    ).replace(
        "{ samples_min }", str(args.samples_min)
    ).replace(
        "{ samples_max }", str(args.samples_max)
    ).replace(
        "{ resolution }", args.resolution
    ).replace(
        "{ hdri }", args.hdri
    ).replace(
        "{ hdri_path }", args.hdri_path.replace("\\", "/")
    ).replace(
        "{ asset_rotation }", str(args.asset_rotation)
    ).replace(
        "{ light_rotation }", str(args.light_rotation)
    ).replace(
        "{ camera }", args.camera
    ).replace(
        "{ camera_path }", args.camera_path.replace("\\", "/")
    ).replace(
        "{ hardware }", args.hardware
    ).replace(
        "{ prune_grooms }", str(args.prune_grooms)
    ).replace(
        "{ texture_path }", args.texture_path.replace("\\", "/")
    ).replace(
        "{ render_engine }", args.render_engine
    ).replace(
        "{ ASSET }", args.asset_name
    )

    with open(script_path, 'w') as f:
        f.write(script_content)
    
    print(f"Created Houdini script: {script_path}")

def run_with_deadline(args, houdini_script_path):
    """Submit the Houdini job to Deadline"""
    deadline_cmd = [
        args.deadline_bin,
        "-SubmitCommandLineJob",
        "-executable", args.houdini_bin,
        "-arguments", f'"{houdini_script_path}"',
        "-name", f"AssetChecker_{os.path.basename(args.master).split('.')[0]}",
        "-department", "QC",
        "-priority", "50",
        "-frames", "1",
        "-chunksize", "1",
        "-pool", "prman_zfx",
    ]
    
    # If you want to submit a dependent job, you can add job dependencies
    # First, submit the main job and get its ID, then submit the dependent job
    # You can add these parameters to make the second job wait for the first:
    # "-jobdependencies", job_id_from_first_job
    
    if args.dry_run:
        print("Would execute Deadline command:")
        print(" ".join(deadline_cmd))
        return True
    
    try:
        print("Submitting job to Deadline...")
        print("Deadline command:", " ".join(deadline_cmd))
        result = subprocess.run(deadline_cmd, capture_output=True, text=True, timeout=60)
        
        if result.returncode == 0:
            print("Job submitted successfully to Deadline!")
            print("Deadline output:")
            print(result.stdout)
            result = result.stdout.strip()
            # JobID=6852bb5b817f2419114df061
            if "JobID=" in result:
                job_id = result.split("JobID=")[-1].strip()
                # print(f"Submitted job ID: {job_id}")
                # Optionally, you can wait for the job to complete or check its status
                # For example, you can use:
                # deadline_cmd = [args.deadline_bin, "-GetJobStatus", job_id]
                # result = subprocess.run(deadline_cmd, capture_output=True, text=True)
                # print("Job status:", result.stdout.strip())
                # If you want to wait for the job to complete, you can implement that logic here
                # For now, we just return True to indicate success
                print("Job submitted successfully to Deadline with JobID:", job_id)
            else:
                print("No JobID returned from Deadline submission")
            return True
        else:
            print("Error submitting job to Deadline:")
            print(result.stderr)
            return False
            
    except subprocess.TimeoutExpired:
        print("Deadline submission timed out")
        return False
    except Exception as e:
        print(f"Error running Deadline command: {e}")
        return False

def run_locally(args, houdini_script_path):
    """Run the Houdini script locally (fallback option)"""
    houdini_cmd = [args.houdini_bin, houdini_script_path]
    
    if args.dry_run:
        print("Would execute Houdini command:")
        print(" ".join(houdini_cmd))
        return True
    
    try:
        print("Running Houdini script locally...")
        custom_env = os.environ.copy()
        custom_env["ASSET"] = args.asset_name
        result = subprocess.run(houdini_cmd, capture_output=True, text=True, env=custom_env)

        if result.returncode == 0:
            print("Houdini script executed successfully!")
            print("Houdini output:")
            print(result.stdout)
            return True
        else:
            print("Error executing Houdini script:")
            print(result.stderr)
            return False
            
    except subprocess.TimeoutExpired:
        print("Houdini script execution timed out")
        return False
    except Exception as e:
        print(f"Error running Houdini command: {e}")
        return False

def main():
    """Main function"""
    print("Asset Checker CLI Tool")
    print("=" * 50)
    
    # Parse arguments
    args = parse_arguments()
    
    # Print configuration
    print(f"USD Master File: {args.master}")
    print(f"ASSET name: {args.asset_name}")
    #print(f"Template File: {args.template}")
    print(f"Output Directory: {args.output}")
    print(f"Camera Mode: {args.camera}")
    print(f"USD Camera Path: {args.camera_path}")
    print(f"Resolution: {args.resolution}")
    print(f"HDRI: {args.hdri}")
    print(f"Custom HDRI Path: {args.hdri_path}")
    print(f"Asset Rotation: {args.asset_rotation}")
    print(f"Light Rotation: {args.light_rotation}")
    print(f"Samples: {args.samples_min}-{args.samples_max}")
    print(f"Frames per Rig: {args.frames_per_rig}")
    print(f"Render Pass: {args.render_pass}")
    print(f"Turntable: {args.turntable}")
    print(f"Hardware: {args.hardware}")
    print(f"Prune Grooms: {args.prune_grooms}")
    print(f"Texture Path: {args.texture_path}")
    print(f"Render Engine: {args.render_engine}")
    
    if args.dry_run:
        print("\n*** DRY RUN MODE - No actual execution ***")
    
    print("-" * 50)
    
    # Validate paths
    if not validate_paths(args):
        sys.exit(1)
    
    # Create temporary Houdini script
    script_dir = Path(args.output) / "scripts"
    script_dir.mkdir(exist_ok=True)
    
    timestamp = time.strftime("%Y%m%d_%H%M%S")
    houdini_script_path = script_dir / f"asset_checker_{timestamp}.py"
    
    create_houdini_script(args, houdini_script_path)
    
    # Try to run with Deadline first, fallback to local execution
    success = False
    
    # Check if Deadline is available
    try:
        subprocess.run([args.deadline_bin, "-version"], 
                      capture_output=True, timeout=10, check=True)
        print("Deadline detected, submitting job...")
        success = run_with_deadline(args, houdini_script_path)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, FileNotFoundError):
        print("Deadline not available, running locally...")
        success = run_locally(args, houdini_script_path)
    
    if success:
        print("\nAsset Checker workflow completed successfully!")
        sys.exit(0)
    else:
        print("\nAsset Checker workflow failed!")
        sys.exit(1)

if __name__ == "__main__":
    main()
