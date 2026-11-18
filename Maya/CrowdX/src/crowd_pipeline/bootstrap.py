"""
CrowdX Bootstrap Module
Initializes paths and provides reload functionality for the CrowdX tool.
"""

import sys
import os
from pathlib import Path


def _add_path(path):
    """Insert an existing directory at the front of sys.path (no duplicates)."""
    path = str(path)
    if os.path.isdir(path) and path not in sys.path:
        sys.path.insert(0, path)


def _setup_paths():
    """Put CrowdX/src and the Maya/ tool root on sys.path.

    Only paths that actually exist are added, so a stale CROWDX_PATH cannot
    shadow a working checkout.
    """
    candidates = []

    # Environment variable may point at the tool root or at its src/ dir
    env_root = os.environ.get("CROWDX_PATH", "").strip()
    if env_root:
        env_path = Path(env_root)
        candidates.append(env_path if env_path.name == "src" else env_path / "src")

    # Derived from this file's location — CrowdX/src/crowd_pipeline/bootstrap.py
    try:
        candidates.append(Path(__file__).resolve().parent.parent)
    except Exception:
        pass

    candidates.append(Path("Q:/METAL/tools/PIPELINETOOLS/MAYA/CrowdX/src"))

    for src_path in candidates:
        if (src_path / "crowd_pipeline").is_dir():
            _add_path(src_path)
            # Maya/ root, so `common_utils.<module>` imports resolve too.
            # src -> CrowdX -> Maya
            _add_path(src_path.parent.parent)
            return src_path

    raise RuntimeError(
        "Could not find CrowdX installation path. Checked: "
        + "; ".join(str(c) for c in candidates)
    )


_crowdx_src = _setup_paths()

# common_utils lives at Maya/common_utils, i.e. two levels above CrowdX/src.
_common_utils = _crowdx_src.parent.parent / "common_utils"
_add_path(_common_utils)

try:
    from bootstrap_utils import reload_package, purge_modules  # noqa: E402
except ImportError as exc:  # pragma: no cover - environment problem, not logic
    raise ImportError(
        "CrowdX could not import common_utils.bootstrap_utils from "
        f"{_common_utils}. Check that Maya/common_utils is present alongside "
        "Maya/CrowdX in the deployed tool tree."
    ) from exc


def reload_all():
    """Reload all CrowdX modules - called by shelf button during development."""
    purge_modules("crowd_pipeline")
    # Import the package after purging to get a fresh import
    import crowd_pipeline
    reload_package(crowd_pipeline)
    print("CrowdX reloaded successfully")
