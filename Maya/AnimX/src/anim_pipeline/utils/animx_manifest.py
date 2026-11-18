import json
import re
from collections import OrderedDict
from datetime import datetime
from pathlib import Path


def create_animation_manifest(publish_path, output_path=None, include_metadata=True, frame_range=None, fps=None):
    """
    Creates an animation manifest/registry JSON file containing the latest published animation data.

    This function scans the animation publish directory structure and collects information
    about the latest published animation files (USD, Maya, animation curves, transforms, etc.)
    organized by asset (only latest version per asset is included).

    Args:
        publish_path (str or Path): Path to the animation publish directory.
            Expected structure: publish_path/{asset_name}/{version}/ or
            publish_path/{asset_name}/{variant}/{version}/
        output_path (str or Path, optional): Path where the manifest JSON file will be saved.
            If None, saves to publish_path/animation_manifest.json
        include_metadata (bool, optional): If True, includes file metadata (size, modification time).
            Defaults to True.
        frame_range (list or tuple, optional): Global frame range [start, end] to set in manifest.
            If provided, this will be used instead of extracting from JSON files.
        fps (int or float, optional): Global FPS value to set in manifest.
            If provided, this will be used instead of extracting from JSON files.

    Returns:
        dict: The manifest dictionary containing all collected animation data.

    Example structure of manifest:
        {
            "schema": "AnimationManifest",
            "schemaVersion": "1.0",
            "createdAt": "2024-01-01T00:00:00Z",
            "publishPath": "...",
            "frameRange": [1001, 1100],  # Global frame range across all assets
            "fps": 24,  # Global FPS (most common value across all assets)
            "assets": {
                "asset_name": {
                    "latestVersion": {
                        "v003": {  # Only latest version is stored
                            "version": "v003",
                            "publishedAt": "...",
                            "files": {
                                "usd": [...],
                                "maya": [...],
                                "animCurves": [...],
                                "transforms": [...],
                                "alembic": [...],
                                "fbx": [...]
                            },
                            "metadata": {...}
                        }
                    },
                }
            },
            "summary": {
                "totalAssets": 0
            }
        }
    """
    publish_path = Path(publish_path)
    if not publish_path.exists():
        raise ValueError(f"Publish path does not exist: {publish_path}")

    # Set default output path if not provided
    if output_path is None:
        output_path = publish_path / "animation_manifest.json"
    else:
        output_path = Path(output_path)

    # File extensions to categorize
    USD_EXTENSIONS = {'.usd', '.usda', '.usdc'}
    MAYA_EXTENSIONS = {'.ma', '.mb'}
    ALEMBIC_EXTENSIONS = {'.abc'}
    FBX_EXTENSIONS = {'.fbx'}

    def should_include_file(file_path):
        """Check if a file should be included in the manifest."""
        ext = file_path.suffix.lower()
        name_lower = file_path.name.lower()

        # USD files
        if ext in USD_EXTENSIONS:
            return True
        # Maya files
        if ext in MAYA_EXTENSIONS:
            return True
        # Alembic files
        if ext in ALEMBIC_EXTENSIONS:
            return True
        # FBX files
        if ext in FBX_EXTENSIONS:
            return True
        # Animation curve JSON files (must end with _animCurves.json)
        if ext == '.json' and name_lower.endswith('_animcurves.json'):
            return True
        # Transform JSON files (must end with _transform.json)
        if ext == '.json' and name_lower.endswith('_transforms.json'):
            return True

        return False

    def get_file_info(file_path):
        """Get metadata for a file."""
        info = {
            "name": file_path.name,
            "path": str(file_path)

        }

        if include_metadata:
            try:
                stat = file_path.stat()
                info["modifiedAt"] = datetime.fromtimestamp(stat.st_mtime).strftime("%d-%m-%Y %H:%M:%S")
                info["createdAt"] = datetime.fromtimestamp(stat.st_ctime).strftime("%d-%m-%Y %H:%M:%S")
            except Exception as e:
                info["error"] = str(e)

        return info

    def categorize_file(file_path):
        """Categorize a file based on extension and name."""
        ext = file_path.suffix.lower()
        name_lower = file_path.name.lower()

        if ext in USD_EXTENSIONS:
            return "usd"
        elif ext in MAYA_EXTENSIONS:
            return "maya"
        elif ext in ALEMBIC_EXTENSIONS:
            return "alembic"
        elif ext in FBX_EXTENSIONS:
            return "fbx"
        elif ext == '.json':
            # Check if it's animation curves or transforms
            if name_lower.endswith('_animcurves.json'):
                return "animCurves"
            elif name_lower.endswith('_transforms.json'):
                return "transforms"

        return None  # Should not happen if should_include_file is used

    def parse_version_folder(version_path, asset_name, variant_name=None):
        """Parse a version folder and collect all files."""
        version_data = {
            "version": version_path.name,
            "path": str(version_path),
            "publishedAt": None,
            "files": {
                "usd": [],
                "maya": [],
                "animCurves": [],
                "transforms": [],
                "alembic": [],
                "fbx": []
            },
            "metadata": {}
        }

        # Get version folder modification time as publish time
        try:
            stat = version_path.stat()
            version_data["publishedAt"] = datetime.fromtimestamp(stat.st_mtime).strftime("%d-%m-%Y %H:%M:%S")
        except:
            pass

        # Scan all files in version folder (only include allowed file types)
        for item in version_path.rglob('*'):
            if item.is_file() and should_include_file(item):
                file_info = get_file_info(item)
                category = categorize_file(item)
                if category:  # Safety check
                    version_data["files"][category].append(file_info)

        # If variant is provided, add it to metadata
        if variant_name:
            version_data["metadata"]["variant"] = variant_name

        # Extract additional metadata from JSON files if available
        frame_range = None
        fps = None
        for json_file_info in version_data["files"]["animCurves"] + version_data["files"]["transforms"]:
            json_path = Path(json_file_info["path"])
            if json_path.exists():
                try:
                    with open(json_path, 'r') as f:
                        json_data = json.load(f)
                        # Extract useful metadata from animation curve packages
                        if isinstance(json_data, dict):
                            if "schema" in json_data and "AnimCurvePackage" in json_data.get("schema", ""):
                                version_data["metadata"]["hasAnimCurves"] = True
                                if "time" in json_data:
                                    frame_range = json_data["time"].get("frameRange")
                                    fps = json_data["time"].get("fps")
                                    #version_data["metadata"]["frameRange"] = frame_range
                                    version_data["metadata"]["fps"] = fps
                                if "controls" in json_data:
                                    version_data["metadata"]["controlCount"] = len(json_data["controls"])
                except:
                    pass  # Skip if JSON can't be read

        return version_data

    # Initialize manifest structure
    manifest = OrderedDict({
        "schema": "AnimationManifest",
        "schemaVersion": "1.0",
        "createdAt": datetime.now().strftime("%d-%m-%Y %H:%M:%S"),
        "publishPath": str(publish_path),
        "assets": OrderedDict(),
        "summary": {
            "totalAssets": 0
        },
        "frameRange": frame_range if frame_range else None,
        "fps": fps if fps else None
    })

    # Pattern to match version folders (v001, v002, etc.)
    version_pattern = re.compile(r'^v\d+$', re.IGNORECASE)

    # Scan publish directory structure
    # Structure can be:
    #   1. publish_path/{asset_name}/{version}/
    #   2. publish_path/{asset_name}/{variant}/{version}/
    #   3. publish_path/{variant}/{asset_name}/{version}/

    for asset_or_variant_item in publish_path.iterdir():
        if not asset_or_variant_item.is_dir():
            continue

        asset_or_variant_name = asset_or_variant_item.name

        # Check if this is a version folder (directly under publish_path)
        if version_pattern.match(asset_or_variant_name):
            # This is likely a flat structure - skip or handle differently
            continue

        # Check subdirectories to determine structure
        subdirs = [d for d in asset_or_variant_item.iterdir() if d.is_dir()]
        version_folders = [d for d in subdirs if version_pattern.match(d.name)]

        if version_folders:
            # Structure: publish_path/{asset_name}/{version}/
            asset_name = asset_or_variant_name
            variant_name = None

            if asset_name not in manifest["assets"]:
                manifest["assets"][asset_name] = OrderedDict({
                    "assetName": asset_name,
                    "variants": OrderedDict(),
                    "latestVersion": OrderedDict()
                })

            # Only process the latest version
            if version_folders:
                latest_version_folder = max(version_folders, key=lambda x: x.name)
                version_data = parse_version_folder(latest_version_folder, asset_name, variant_name)
                manifest["assets"][asset_name]["latestVersion"][latest_version_folder.name] = version_data
        else:
            # Check if subdirectories might be variants
            for variant_item in subdirs:
                variant_name = variant_item.name
                variant_version_folders = [d for d in variant_item.iterdir() if d.is_dir() and version_pattern.match(d.name)]

                if variant_version_folders:
                    # Structure: publish_path/{asset_name}/{variant}/{version}/
                    asset_name = asset_or_variant_name

                    if asset_name not in manifest["assets"]:
                        manifest["assets"][asset_name] = OrderedDict({
                            "assetName": asset_name,
                            "variants": OrderedDict(),
                            "latestVersion": OrderedDict()
                        })

                    if variant_name not in manifest["assets"][asset_name]["variants"]:
                        manifest["assets"][asset_name]["variants"][variant_name] = OrderedDict({
                            "variantName": variant_name,
                            "latestVersion": OrderedDict()
                        })

                    # Only process the latest version for this variant
                    if variant_version_folders:
                        latest_version_folder = max(variant_version_folders, key=lambda x: x.name)
                        version_data = parse_version_folder(latest_version_folder, asset_name, variant_name)
                        manifest["assets"][asset_name]["variants"][variant_name]["latestVersion"][latest_version_folder.name] = version_data

    # Calculate summary statistics
    manifest["summary"]["totalAssets"] = len(manifest["assets"])

    # Set frame range and fps if provided (already set in manifest initialization)
    # Convert frame_range to list format if it's a tuple
    if manifest["frameRange"] and isinstance(manifest["frameRange"], tuple):
        manifest["frameRange"] = list(manifest["frameRange"])

    # Write manifest to file
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, 'w') as f:
        json.dump(manifest, f, indent=2)

    print(f"[✓] Animation manifest created: {output_path}")
    print(f"    Assets: {manifest['summary']['totalAssets']}")

    return manifest


def get_manifest_value(manifest, key_path, default=None):
    """
    Helper function to access key values inside the animation manifest.

    Args:
        manifest (dict or str/Path): The manifest dictionary or path to manifest JSON file.
        key_path (str or list): Dot-separated string or list of keys.
        default: Value to return if the key path doesn't exist.

    Returns:
        The value at the specified key path, or the default value if not found.
    """
    # Load manifest from file if path is provided
    if isinstance(manifest, (str, Path)):
        manifest_path = Path(manifest)
        if not manifest_path.exists():
            raise FileNotFoundError(f"Manifest file not found: {manifest_path}")
        with open(manifest_path, 'r') as f:
            manifest = json.load(f)

    # Convert key_path to list if it's a string
    if isinstance(key_path, str):
        keys = key_path.split('.')
    elif isinstance(key_path, list):
        keys = key_path
    else:
        raise TypeError(f"key_path must be a string or list, got {type(key_path)}")

    # Navigate through the nested structure
    current = manifest
    for key in keys:
        if isinstance(current, dict):
            if key not in current:
                return default
            current = current[key]
        else:
            return default

    return current


def get_asset_data(manifest, asset_name, default=None):
    """Return all data for a specific asset."""
    return get_manifest_value(manifest, ["assets", asset_name], default=default)


def get_asset_version(manifest, asset_name, version, default=None):
    """Return version data for a specific asset."""
    return get_manifest_value(manifest, ["assets", asset_name, "latestVersion", version], default=default)


def get_asset_files(manifest, asset_name, version=None, file_type=None, default=None):
    """
    Return files for a specific asset.

    Args:
        manifest: Manifest dict or path.
        asset_name (str): Asset name.
        version (str, optional): Version string. If None, uses the only version in manifest.
        file_type (str, optional): "usd", "maya", "animCurves", "transforms", "alembic", or "fbx".
        default: Fallback if not found.
    """
    if version is None:
        asset_data = get_asset_data(manifest, asset_name)
        if not asset_data or "latestVersion" not in asset_data:
            return default
        versions = asset_data.get("latestVersion", {})
        if not versions:
            return default
        version = next(iter(versions.keys()))

    if file_type:
        return get_manifest_value(
            manifest,
            ["assets", asset_name, "latestVersion", version, "files", file_type],
            default=default
        )
    else:
        return get_manifest_value(
            manifest,
            ["assets", asset_name, "latestVersion", version, "files"],
            default=default
        )


def get_variant_version(manifest, asset_name, variant_name, version, default=None):
    """Return version data for a specific asset variant."""
    return get_manifest_value(
        manifest,
        ["assets", asset_name, "variants", variant_name, "latestVersion", version],
        default=default
    )


def list_assets(manifest):
    """Return a list of all asset names in the manifest."""
    assets = get_manifest_value(manifest, "assets", default={})
    return list(assets.keys()) if isinstance(assets, dict) else []


def list_versions(manifest, asset_name, variant_name=None):
    """Return a list of versions for an asset (or variant)."""
    if variant_name:
        variant_data = get_manifest_value(manifest, ["assets", asset_name, "variants", variant_name], default={})
        versions = variant_data.get("latestVersion", {}) if isinstance(variant_data, dict) else {}
    else:
        asset_data = get_asset_data(manifest, asset_name, default={})
        versions = asset_data.get("latestVersion", {}) if isinstance(asset_data, dict) else {}

    return list(versions.keys()) if isinstance(versions, dict) else []
