# animx_preview.py
# ---------------------------------
# Deterministic headless Maya playblast from AnimX animation releases.
# Integrates with AnimX animation manifest and release system.
# Maya: 2024+
# ---------------------------------

import os
import sys
from pathlib import Path

# Add AnimX src directory to sys.path when running as a standalone script.
# File is at: .../AnimX/src/anim_pipeline/utils/animx_preview.py
# Need: .../AnimX/src/ in sys.path (parent of anim_pipeline)
if __file__:
    _current_file = Path(__file__).resolve()
    _animx_src = _current_file.parent.parent.parent  # utils -> anim_pipeline -> src
    if str(_animx_src) not in sys.path:
        sys.path.insert(0, str(_animx_src))

import json
import traceback
from collections import OrderedDict

import maya.standalone
maya.standalone.initialize(name="python")

import maya.cmds as cmds
import maya.mel as mel

# Import manifest helper functions
from anim_pipeline.utils.animx_manifest import (
    get_manifest_value,
    get_asset_data,
    get_asset_files,
    list_assets,
    list_versions
)

# ------------------------------------------------------------
# CONFIG (OVERRIDE VIA ENV IF NEEDED)
# ------------------------------------------------------------

# AnimX paths - can be overridden via environment variables
JOB_PATH = Path(os.environ.get("JOB_PATH", ""))
ANIMATION_RELEASE_PATH = JOB_PATH / "release" if JOB_PATH else None
SHOT_PUBLISH_PATH = JOB_PATH.parent / "publish" if JOB_PATH else None

# Shot-level publish root (for shot-level playblasts)
SHOT_PUBLISH_ROOT = os.environ.get(
    "SHOT_PUBLISH_PATH",
    str(SHOT_PUBLISH_PATH) if SHOT_PUBLISH_PATH else ""
)

# Output configuration
OUTPUT_DIR = os.environ.get(
    "ANIM_PREVIEW_OUTPUT_DIR",
    os.path.join(SHOT_PUBLISH_ROOT, "playblast") if SHOT_PUBLISH_ROOT else ""
)
OUTPUT_NAME = os.environ.get(
    "ANIM_PREVIEW_NAME",
    "anim_preview"
)

# Playblast settings
PLAYBLAST_FORMAT = os.environ.get("ANIM_PREVIEW_FORMAT", "qt")
PLAYBLAST_COMPRESSION = os.environ.get("ANIM_PREVIEW_COMPRESSION", "H.264")
PLAYBLAST_QUALITY = int(os.environ.get("ANIM_PREVIEW_QUALITY", "90"))

# Manifest path (for asset discovery)
MANIFEST_PATH = os.environ.get(
    "ANIM_MANIFEST_PATH",
    str(ANIMATION_RELEASE_PATH / "animation_manifest.json") if ANIMATION_RELEASE_PATH else ""
)

# ------------------------------------------------------------
# UTILS
# ------------------------------------------------------------

def log(msg):
    print("[AnimX Anim Preview]", msg)

def fail(msg):
    log("ERROR: " + msg)
    raise RuntimeError(msg)

# ------------------------------------------------------------
# LOAD METADATA & MANIFEST
# ------------------------------------------------------------

def load_shot_metadata(shot_publish_root):
    """Load shot-level metadata.json if it exists."""
    meta_path = os.path.join(shot_publish_root, "metadata.json")
    if os.path.exists(meta_path):
        with open(meta_path, "r") as f:
            return json.load(f)
    return None

def load_animation_manifest(manifest_path=None):
    """Load AnimX animation manifest for asset discovery."""
    if manifest_path is None:
        manifest_path = MANIFEST_PATH

    if not manifest_path or not os.path.exists(manifest_path):
        log("WARNING: Animation manifest not found. Will attempt to discover assets from release directory.")
        return None

    # Load manifest file
    try:
        with open(manifest_path, "r") as f:
            manifest = json.load(f)

        # Use helper function to get total assets count
        total_assets = get_manifest_value(manifest, "summary.totalAssets", default=0)
        log(f"Loaded animation manifest: {total_assets} assets")
        return manifest
    except Exception as e:
        log(f"WARNING: Failed to load manifest: {e}")
        return None

def get_frame_range_from_metadata(metadata=None, manifest=None):
    """Extract frame range from metadata, manifest, or use defaults."""
    # First check manifest root level (highest priority) using helper function
    if manifest:
        fr = get_manifest_value(manifest, "frameRange", default=None)
        if fr and isinstance(fr, (list, tuple)) and len(fr) >= 2:
            try:
                return (int(fr[0]), int(fr[1]))
            except (ValueError, TypeError):
                pass

    # Then check metadata
    if metadata:
        # Try various metadata formats
        if "frameRange" in metadata:
            fr = metadata["frameRange"]
            if isinstance(fr, (list, tuple)) and len(fr) >= 2:
                try:
                    return (int(fr[0]), int(fr[1]))
                except (ValueError, TypeError):
                    pass

        # Check for shot-level frame range
        if "cut_in" in metadata and "cut_out" in metadata:
            try:
                return (int(metadata["cut_in"]), int(metadata["cut_out"]))
            except (ValueError, TypeError):
                pass

    return (1001, 1100)  # Default fallback

# ------------------------------------------------------------
# SCENE SETUP
# ------------------------------------------------------------

def new_scene():
    cmds.file(new=True, force=True)
    log("New Maya scene created")

def set_frame_range(start, end):
    cmds.playbackOptions(min=start, max=end)
    cmds.currentTime(start)
    log(f"Frame range set: {start}–{end}")

# ------------------------------------------------------------
# CAMERA
# ------------------------------------------------------------

def find_camera_in_manifest(manifest):
    """
    Find camera USD file from animation manifest.
    Looks for assets with names ending with '_cam' or containing 'camera'.

    Args:
        manifest: Animation manifest dictionary

    Returns:
        str: Path to camera USD file, or None if not found
    """
    if not manifest:
        return None

    # Get list of all assets
    asset_names = list_assets(manifest)
    if not asset_names:
        return None

    # Find camera assets (names ending with "_cam" or containing "camera")
    camera_assets = [
        name for name in asset_names
        if name.lower().endswith("_cam") or "camera" in name.lower()
    ]
    if not camera_assets:
        return None

    # Use the first camera asset found
    camera_asset_name = camera_assets[0]

    # Get versions for this camera asset
    versions_list = list_versions(manifest, camera_asset_name)
    if not versions_list:
        return None

    # Get the version (should only be one)
    version = versions_list[0]

    # Get USD files for the camera asset
    usd_files = get_asset_files(manifest, camera_asset_name, version=version, file_type="usd", default=[])
    if not usd_files:
        return None

    # Get the first USD file path
    usd_file_info = usd_files[0]
    camera_usd_path = usd_file_info.get("path") if isinstance(usd_file_info, dict) else usd_file_info

    if camera_usd_path and os.path.exists(camera_usd_path):
        log(f"Found camera in manifest: {camera_asset_name} (v{version})")
        return camera_usd_path

    return None

def find_camera_in_shot_publish(shot_publish_root):
    """Find camera USD file in shot publish structure (fallback method)."""
    # Check common camera locations
    camera_locations = [
        os.path.join(shot_publish_root, "camera"),
        os.path.join(shot_publish_root, "publish", "layout", "camera", "usd"),
        os.path.join(shot_publish_root, "publish", "animation", "camera", "usd"),
    ]

    for location in camera_locations:
        if not os.path.exists(location):
            continue

        # Look for USD files
        for ext in [".usd", ".usda", ".usdc"]:
            for root, dirs, files in os.walk(location):
                for f in files:
                    if f.endswith(ext):
                        return os.path.join(root, f)

    return None

def load_camera(camera_usd=None, shot_publish_root=None, manifest=None):
    """
    Load camera from USD file, manifest, or discover from shot publish.

    Args:
        camera_usd: Direct path to camera USD file (optional)
        shot_publish_root: Path to shot publish directory (optional, for fallback)
        manifest: Animation manifest dictionary (optional, preferred source)
    """
    # Priority 1: Use provided camera path
    if camera_usd and os.path.exists(camera_usd):
        pass  # Use as-is
    # Priority 2: Find camera in manifest
    elif manifest:
        camera_usd = find_camera_in_manifest(manifest)
    # Priority 3: Fallback to shot publish structure
    elif shot_publish_root:
        camera_usd = find_camera_in_shot_publish(shot_publish_root)

    if not camera_usd or not os.path.exists(camera_usd):
        log("WARNING: No camera found. Using default perspective camera.")
        # Use default camera
        panel = cmds.getPanel(withFocus=True)
        if not panel or not panel.startswith("modelPanel"):
            panel = cmds.getPanel(type="modelPanel")[0] if cmds.getPanel(type="modelPanel") else None
        if panel:
            cmds.lookThru(panel, "persp")
        return None

    # Load mayaUsdPlugin if not already loaded
    if not cmds.pluginInfo('mayaUsdPlugin', query=True, loaded=True):
        try:
            cmds.loadPlugin('mayaUsdPlugin')
        except Exception as e:
            log(f"WARNING: Could not load mayaUsdPlugin: {e}")
            return None

    # Import USD file using mayaUSDImport command
    try:
        cmds.mayaUSDImport(
            file=camera_usd,
            primPath="/",
            shadingMode=("none", "none"),
            readAnimData=True,
            importInstances=True
        )
    except Exception as e:
        log(f"WARNING: Failed to import USD camera using mayaUsdImport: {e}")
        return None

    cams = cmds.ls(type="camera")
    if not cams:
        log("WARNING: No camera found after import. Using default.")
        return None

    cam_shape = cams[0]

    cmds.setAttr(cam_shape + ".renderable", 1)

    # Only set lookThru if there's an active view (not available in headless mode)
    try:
        panel = cmds.getPanel(withFocus=True)
        if panel and cmds.modelPanel(panel, exists=True):
            cmds.lookThru(panel, cam_shape)
        else:
            # Try to find any model panel
            model_panels = cmds.getPanel(type="modelPanel")
            if model_panels:
                cmds.lookThru(model_panels[0], cam_shape)
    except Exception as e:
        # In headless mode, there's no view, so this is expected
        log(f"Note: Could not set camera view (headless mode): {e}")

    log(f"Camera loaded: {cam_shape}")
    return cam_shape

# ------------------------------------------------------------
# GEOMETRY CACHE (FROM RELEASES)
# ------------------------------------------------------------

def discover_assets_from_manifest(manifest):
    """
    Discover assets from manifest using helper functions.
    Note: Manifest only contains the latest version per asset, so no version comparison needed.

    Returns list of asset dicts with:
    - name: Asset name
    - version: Version string (e.g., "v013")
    - usd_path: Path to USD file
    - version_path: Path to version folder
    - transform_json: Path to transform JSON file (if available)
    - is_camera: Boolean indicating if this is a camera asset
    """
    if not manifest:
        return []

    # Get list of all assets using helper function
    asset_names = list_assets(manifest)
    if not asset_names:
        return []

    assets = []
    for asset_name in asset_names:
        # Get asset data using helper function
        asset_data = get_asset_data(manifest, asset_name)
        if not asset_data:
            continue

        # Get list of versions for this asset
        # Note: Manifest only contains the latest version, so there should only be one
        versions_list = list_versions(manifest, asset_name)
        if not versions_list:
            continue

        # Since manifest only contains latest version, just get the first (and only) one
        version = versions_list[0]

        # Get USD files using helper function
        usd_files = get_asset_files(manifest, asset_name, version=version, file_type="usd", default=[])
        if not usd_files:
            continue

        # Use the first USD file
        usd_file_info = usd_files[0]
        usd_path = usd_file_info.get("path") if isinstance(usd_file_info, dict) else usd_file_info

        # Get transform files using helper function
        transform_files = get_asset_files(manifest, asset_name, version=version, file_type="transforms", default=[])
        transform_json = None
        if transform_files:
            transform_file_info = transform_files[0]
            transform_path = transform_file_info.get("path") if isinstance(transform_file_info, dict) else transform_file_info
            if transform_path and os.path.exists(transform_path):
                transform_json = transform_path

        # Get version path using helper function
        version_data = get_manifest_value(manifest, ["assets", asset_name, "versions", version], default={})
        version_path = version_data.get("path") if isinstance(version_data, dict) else None

        # Check if this is a camera asset (name ends with "_cam" or contains "camera")
        is_camera = asset_name.lower().endswith("_cam") or "camera" in asset_name.lower()

        asset_info = {
            "name": asset_name,
            "version": version,
            "usd_path": usd_path,
            "version_path": version_path,
            "transform_json": transform_json,
            "is_camera": is_camera
        }

        assets.append(asset_info)

    return assets

def discover_assets_from_release_dir(release_dir):
    """Fallback: discover assets directly from release directory structure."""
    if not release_dir or not os.path.exists(release_dir):
        return []

    assets = []
    # Structure: release/{variant}/v###/
    for variant_dir in os.listdir(release_dir):
        variant_path = os.path.join(release_dir, variant_dir)
        if not os.path.isdir(variant_path):
            continue

        # Find version folders
        for version_dir in os.listdir(variant_path):
            if not version_dir.startswith("v") or not version_dir[1:].isdigit():
                continue

            version_path = os.path.join(variant_path, version_dir)

            # Look for USD files
            for root, dirs, files in os.walk(version_path):
                for f in files:
                    if f.endswith((".usd", ".usda", ".usdc")):
                        usd_path = os.path.join(root, f)
                        asset_name = os.path.splitext(f)[0].split("_")[0]  # Extract asset name
                        assets.append({
                            "name": asset_name,
                            "version": version_dir,
                            "usd_path": usd_path,
                            "version_path": version_path,
                            "transform_json": None
                        })
                        break

    return assets

def load_geometry_from_assets(assets):
    """Load geometry USD files from discovered assets."""
    if not assets:
        log("WARNING: No assets found to load")
        return []

    imported_roots = []

    for asset in assets:
        usd_path = asset["usd_path"]
        if not os.path.exists(usd_path):
            log(f"WARNING: USD file not found: {usd_path}")
            continue

        namespace = asset["name"].replace(" ", "_")
        try:
            # Load mayaUsdPlugin if not already loaded
            if not cmds.pluginInfo('mayaUsdPlugin', query=True, loaded=True):
                try:
                    cmds.loadPlugin('mayaUsdPlugin')
                except Exception as plugin_error:
                    log(f"WARNING: Could not load mayaUsdPlugin: {plugin_error}")
                    continue

            # Import USD file using mayaUSDImport command
            try:
                cmds.mayaUSDImport(
                    file=usd_path,
                    primPath="/",
                    shadingMode=("none", "none"),
                    readAnimData=True,
                    importInstances=True
                )
            except Exception as import_error:
                log(f"WARNING: Failed to import USD using mayaUSDImport: {import_error}")
                continue
            imported_roots.append(usd_path)
            log(f"Loaded asset: {asset['name']} (v{asset['version']})")
        except Exception as e:
            log(f"WARNING: Failed to load {usd_path}: {e}")

    return imported_roots

# ------------------------------------------------------------
# TRANSFORM REAPPLICATION
# ------------------------------------------------------------

def find_transform_json_for_asset(asset_name, manifest=None, version=None):
    """
    Find transform JSON file for an asset from the animation manifest.

    Args:
        asset_name: Name of the asset
        manifest: Animation manifest dictionary (required)
        version: Version string (e.g., "v013"). If None, uses the only version in manifest.

    Returns:
        str: Path to transform JSON file, or None if not found
    """
    if not manifest:
        return None

    # Get transform files using helper function
    transform_files = get_asset_files(manifest, asset_name, version=version, file_type="transforms", default=[])

    if not transform_files:
        return None

    # Use the first transform file found
    transform_file_info = transform_files[0]
    transform_path = transform_file_info.get("path") if isinstance(transform_file_info, dict) else transform_file_info

    # Verify the file exists
    if transform_path and os.path.exists(transform_path):
        return transform_path

    return None

def apply_world_transform(node, transform_json):
    """Apply world transform data from JSON to a node."""
    if not os.path.exists(transform_json):
        log(f"WARNING: Missing transform data: {transform_json}")
        return False

    try:
        with open(transform_json, "r") as f:
            data = json.load(f)
    except Exception as e:
        log(f"WARNING: Failed to load transform JSON {transform_json}: {e}")
        return False

    # Handle different JSON formats
    translate_data = data.get("translate", {})
    rotate_data = data.get("rotate", {})

    # If data is structured differently, try to adapt
    if not translate_data and "transforms" in data:
        # Alternative format
        transforms = data["transforms"]
        if isinstance(transforms, dict):
            for frame_str, transform in transforms.items():
                frame = int(frame_str)
                if "position" in transform:
                    pos = transform["position"]
                    cmds.setKeyframe(node, time=frame, attribute="translateX", value=pos.get("x", 0))
                    cmds.setKeyframe(node, time=frame, attribute="translateY", value=pos.get("y", 0))
                    cmds.setKeyframe(node, time=frame, attribute="translateZ", value=pos.get("z", 0))
                if "rotation" in transform:
                    rot = transform["rotation"]
                    cmds.setKeyframe(node, time=frame, attribute="rotateX", value=rot.get("x", 0))
                    cmds.setKeyframe(node, time=frame, attribute="rotateY", value=rot.get("y", 0))
                    cmds.setKeyframe(node, time=frame, attribute="rotateZ", value=rot.get("z", 0))
            log(f"Applied transforms to {node} (alternative format)")
            return True

    # Standard format: {frame: [x, y, z]}
    applied = False
    if translate_data:
        for frame_str, t in translate_data.items():
            try:
                frame = int(frame_str)
                if isinstance(t, (list, tuple)) and len(t) >= 3:
                    cmds.setKeyframe(node, time=frame, attribute="translateX", value=t[0])
                    cmds.setKeyframe(node, time=frame, attribute="translateY", value=t[1])
                    cmds.setKeyframe(node, time=frame, attribute="translateZ", value=t[2])
                    applied = True
            except (ValueError, TypeError) as e:
                log(f"WARNING: Skipping invalid translate frame {frame_str}: {e}")

    if rotate_data:
        for frame_str, r in rotate_data.items():
            try:
                frame = int(frame_str)
                if isinstance(r, (list, tuple)) and len(r) >= 3:
                    cmds.setKeyframe(node, time=frame, attribute="rotateX", value=r[0])
                    cmds.setKeyframe(node, time=frame, attribute="rotateY", value=r[1])
                    cmds.setKeyframe(node, time=frame, attribute="rotateZ", value=r[2])
                    applied = True
            except (ValueError, TypeError) as e:
                log(f"WARNING: Skipping invalid rotate frame {frame_str}: {e}")

    if applied:
        log(f"Applied transforms to {node}")
    else:
        log(f"WARNING: No valid transform data found for {node}")

    return applied

def apply_transforms_to_assets(assets, manifest=None):
    """
    Apply transforms to all discovered assets.

    Args:
        assets: List of asset dictionaries
        manifest: Animation manifest dictionary (optional, used for finding transform files)
    """
    applied_count = 0

    for asset in assets:
        # Get transform JSON (prefer from asset dict, fallback to manifest lookup)
        transform_json = asset.get("transform_json")
        if not transform_json and manifest:
            # Fallback: get from manifest using helper function
            transform_json = find_transform_json_for_asset(asset["name"], manifest=manifest, version=asset.get("version"))
            if transform_json:
                asset["transform_json"] = transform_json

        if not transform_json:
            log(f"WARNING: No transform JSON found for {asset['name']}")
            continue

        # Find the root node (try various naming conventions)
        asset_name = asset["name"]
        namespace = asset_name.replace(" ", "_")

        # Try to find the root node
        node = None
        candidates = [
            asset_name,
            f"{namespace}:{asset_name}",
            f"{namespace}:root",
            f"{namespace}:{asset_name}_root"
        ]

        for candidate in candidates:
            if cmds.objExists(candidate):
                node = candidate
                break

        if not node:
            # Try to find any node with the asset name
            all_nodes = cmds.ls(f"*{asset_name}*", type="transform")
            if all_nodes:
                node = all_nodes[0]

        if not node:
            log(f"WARNING: Could not find root node for asset {asset_name}")
            continue

        if apply_world_transform(node, transform_json):
            applied_count += 1

    log(f"Applied transforms to {applied_count} asset(s)")
    return applied_count

def run_hw_render_sequence(start, end, camera):
    """
    Deterministic HW 2.0 render to image sequence.
    Windows-safe. No viewport. No playblast.
    """

    if not os.path.exists(OUTPUT_DIR):
        os.makedirs(OUTPUT_DIR)

    # Force hardware renderer
    mel.eval("setCurrentRenderer hardwareRenderer")
    cmds.setAttr("defaultRenderGlobals.currentRenderer",
                 "hardwareRenderer", type="string")

    # Resolution
    width = cmds.getAttr("defaultResolution.width")
    height = cmds.getAttr("defaultResolution.height")

    # Image format (PNG)
    cmds.setAttr("defaultRenderGlobals.imageFormat", 16)

    # Ensure camera is renderable
    cam_shape = cmds.listRelatives(camera, shapes=True)[0]
    cmds.setAttr(cam_shape + ".renderable", 1)

    log(f"HW rendering frames {start}–{end} from camera: {camera}")

    for frame in range(start, end + 1):
        cmds.currentTime(frame)

        out_file = os.path.join(
            OUTPUT_DIR,
            f"{OUTPUT_NAME}_{frame:04d}.png"
        ).replace("\\", "/")

        cmds.hwRender(
            camera=camera,
            startFrame=frame,
            endFrame=frame,
            width=width,
            height=height,
            output=out_file
        )

        if frame % 10 == 0 or frame == end:
            log(f"Rendered frame {frame}/{end}")

    log("HW render sequence complete")


# ------------------------------------------------------------
# MAIN ENTRY
# ------------------------------------------------------------

def run(shot_publish_root=None, manifest_path=None, release_dir=None):
    """
    Main entry point for headless playblast generation.

    Args:
        shot_publish_root: Path to shot-level publish directory (optional)
        manifest_path: Path to animation manifest JSON (optional)
        release_dir: Path to animation release directory (optional)
    """
    try:
        log("Starting AnimX animation preview playblast")

        # Determine paths
        if shot_publish_root is None:
            shot_publish_root = SHOT_PUBLISH_ROOT if SHOT_PUBLISH_ROOT else None

        if release_dir is None:
            release_dir = str(ANIMATION_RELEASE_PATH) if ANIMATION_RELEASE_PATH else None

        # Load shot metadata if available
        shot_metadata = None
        if shot_publish_root:
            shot_metadata = load_shot_metadata(shot_publish_root)
            if shot_metadata:
                log("Loaded shot-level metadata")

        # Load animation manifest
        manifest = load_animation_manifest(manifest_path)

        # Discover assets
        assets = []
        camera_assets = []
        if manifest:
            assets = discover_assets_from_manifest(manifest)
            # Separate camera assets from geometry assets
            camera_assets = [a for a in assets if a.get("is_camera", False)]
            assets = [a for a in assets if not a.get("is_camera", False)]
        elif release_dir:
            assets = discover_assets_from_release_dir(release_dir)

        if not assets and not camera_assets:
            log("WARNING: No assets discovered. Playblast will be empty.")

        # Create new scene
        new_scene()

        # Set frame range (check manifest first, then metadata)
        frame_range = get_frame_range_from_metadata(shot_metadata, manifest)
        set_frame_range(frame_range[0], frame_range[1])
        log(f"Frame range: {frame_range[0]}-{frame_range[1]}")

        # Load camera (prefer camera from manifest, then shot publish)
        camera = load_camera(shot_publish_root=shot_publish_root, manifest=manifest)

        # Load geometry from assets
        if assets:
            load_geometry_from_assets(assets)

            # Apply transforms
            apply_transforms_to_assets(assets, manifest=manifest)
        else:
            log("WARNING: No geometry loaded")

        run_hw_render_sequence(
            frame_range[0],
            frame_range[1],
            camera=camera
        )

        log("Playblast job completed successfully")

    except Exception as e:
        log("Playblast job FAILED")
        traceback.print_exc()
        sys.exit(1)

    finally:
        cmds.quit(force=True)


# ------------------------------------------------------------
# ENTRY GUARD
# ------------------------------------------------------------

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="AnimX Animation Preview Playblast")
    parser.add_argument(
        "--shot-publish",
        type=str,
        help="Path to shot-level publish directory"
    )
    parser.add_argument(
        "--manifest",
        type=str,
        help="Path to animation manifest JSON file"
    )
    parser.add_argument(
        "--release-dir",
        type=str,
        help="Path to animation release directory"
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        help="Output directory for playblast"
    )
    parser.add_argument(
        "--output-name",
        type=str,
        help="Output filename (without extension)"
    )

    args = parser.parse_args()

    # Override config from args by updating module-level variables
    if args.output_dir:
        globals()["OUTPUT_DIR"] = args.output_dir
    if args.output_name:
        globals()["OUTPUT_NAME"] = args.output_name

    run(
        shot_publish_root=args.shot_publish,
        manifest_path=args.manifest,
        release_dir=args.release_dir
    )
