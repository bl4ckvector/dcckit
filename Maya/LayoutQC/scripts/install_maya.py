#!/usr/bin/env python3
"""LayoutQC — Maya Installation Script."""

import os
import sys

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_MAYA_ROOT  = os.path.abspath(os.path.join(_SCRIPT_DIR, "..", "..", ".."))
if _MAYA_ROOT not in sys.path:
    sys.path.insert(0, _MAYA_ROOT)

os.environ["_INSTALL_CALLER_DIR"] = _SCRIPT_DIR

from common_utils.install_utils import run_package_install  # noqa: E402

if __name__ == "__main__":
    run_package_install(
        toolkit_name="LayoutQC — Layout Quality Checker",
        package_name="layoutqc_pipeline",
        icon_prefix="layoutQC_",
        src_subdir="layoutqc_pipeline",
        usage_msg="import layoutqc_pipeline\nlayoutqc_pipeline.show()",
    )
