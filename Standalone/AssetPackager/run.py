"""
run.py
------
Entry-point shim for the Asset Delivery Packager.

The embedded Metal Python is an *embeddable* distribution: its ``._pth`` file
suppresses the implicit current-directory / PYTHONPATH entries, so ``-m src.cli``
cannot find the package. Inserting this file's own directory onto ``sys.path``
explicitly makes the launch work under any Python (embedded, hython, or system).
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
