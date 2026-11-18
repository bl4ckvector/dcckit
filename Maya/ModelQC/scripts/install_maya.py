#!/usr/bin/env python3
"""ModelQC — Maya Installation Script."""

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
        toolkit_name="ModelQC — Asset Quality Checker",
        package_name="modelqc_pipeline",
        icon_prefix="modelQC_",
        src_subdir="modelqc_pipeline",
        usage_msg="import modelqc_pipeline\nmodelqc_pipeline.show()",
    )
