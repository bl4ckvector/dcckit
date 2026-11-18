#!/usr/bin/env python3
"""QubeX Model Toolkit - Maya Installation Script."""

import os
import sys

# Resolve Maya/ root so common_utils is importable
_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_MAYA_ROOT = os.path.abspath(os.path.join(_SCRIPT_DIR, "..", ".."))
if _MAYA_ROOT not in sys.path:
    sys.path.insert(0, _MAYA_ROOT)

os.environ["_INSTALL_CALLER_DIR"] = _SCRIPT_DIR

from common_utils.install_utils import run_package_install  # noqa: E402

if __name__ == "__main__":
    run_package_install(
        toolkit_name="QubeX Model Toolkit",
        package_name="model_pipeline",
        icon_prefix="qubeX_",
        src_subdir="model_pipeline",
        usage_msg="from model_pipeline import show_model_toolkit_window\nshow_model_toolkit_window()",
    )
