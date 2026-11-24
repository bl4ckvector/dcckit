"""Shared rez build helper: stage a DCCKIT package's payload into its install.

Each package.py has ``build_command = ["python", "{root}/../_rezbuild.py"]``; rez runs it
with REZ_BUILD_SOURCE_PATH (the package dir) and REZ_BUILD_INSTALL_PATH set. The
package's _payload.txt lists source subpaths (relative to the DCCKIT repo root, two
levels up from the package dir); each is copied into the install under its basename.
"""
import os
import shutil
import sys
from pathlib import Path

_IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo", ".git")


def main():
    src = Path(os.environ["REZ_BUILD_SOURCE_PATH"])      # rez/<pkg>/
    install = Path(os.environ["REZ_BUILD_INSTALL_PATH"])
    repo = src.parents[1]                                # rez/<pkg> -> rez -> repo root
    for line in (src / "_payload.txt").read_text().splitlines():
        line = line.strip()
        if not line:
            continue
        s = repo / line
        d = install / s.name
        if s.is_dir():
            shutil.copytree(s, d, dirs_exist_ok=True, ignore=_IGNORE)
        elif s.is_file():
            d.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(s, d)
        else:
            sys.stderr.write("DCCKIT rez build: payload not found: %s\n" % s)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
