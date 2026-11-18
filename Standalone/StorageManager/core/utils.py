import sys
import os
import re


def _asset_path(rel: str) -> str:
    """Resolve a bundled-asset path for both dev and PyInstaller onedir runtime."""
    if hasattr(sys, "_MEIPASS"):
        return os.path.join(sys._MEIPASS, rel)
    # dev: resolve from v007/ package root
    here = os.path.dirname(os.path.abspath(__file__))        # core/
    pkg  = os.path.dirname(here)                             # v007/
    return os.path.join(pkg, rel)


def _folder_bytes(path: str) -> int:
    total = 0
    try:
        for entry in os.scandir(path):
            if entry.is_file(follow_symlinks=False):
                total += entry.stat().st_size
            elif entry.is_dir(follow_symlinks=False):
                total += _folder_bytes(entry.path)
    except PermissionError:
        pass
    return total


def _top_n_from_sorted_versions(versions: set, n: int) -> set:
    """Return the top N version names (by numeric value) from the given set."""
    if not versions or n <= 0:
        return set()
    matched = [v for v in versions if re.match(r'^v\d+$', v, re.IGNORECASE)]
    matched.sort(key=lambda v: int(re.match(r'^v(\d+)$', v, re.IGNORECASE).group(1)), reverse=True)
    return set(matched[:n])
