"""
launch_ui.py
------------
Entry-point shim for the Asset Delivery Packager UI.

Mirrors ``run.py`` for the CLI: the embedded Metal Python is an *embeddable*
distribution whose ``._pth`` suppresses the implicit current-dir / PYTHONPATH
entries, so ``-m src.ui`` cannot find the package. Putting this file's own
directory on ``sys.path`` makes the launch work under any Python (embedded,
hython, or system).
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.ui import launch_standalone  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(launch_standalone())
