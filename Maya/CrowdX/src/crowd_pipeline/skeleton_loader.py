"""
Skeleton Loader Module
Handles discovering Maya skeleton files in CrowdX/config/skeletons/.
"""

from pathlib import Path
from typing import Dict, List, Optional


class SkeletonLoader:
    """Loads and manages skeleton .ma/.mb files from the skeletons config folder."""

    DEFAULT_FILENAME = "biped-default.ma"

    def __init__(self, config_path: Path):
        self.config_path = Path(config_path)
        self.skeletons_path = self.config_path / "skeletons"
        self.available_skeletons: Dict[str, str] = {}
        self._scan_skeletons()

    def _skeleton_search_paths(self):
        """Return directories to scan (skeletons/ subfolder, then legacy config root)."""
        paths = []
        if self.skeletons_path.exists():
            paths.append(self.skeletons_path)
        if self.config_path.exists() and self.config_path not in paths:
            paths.append(self.config_path)
        return paths

    def _scan_skeletons(self):
        """Scan skeleton directories for available Maya skeleton files."""
        self.available_skeletons = {}
        used_labels = set()

        for search_path in self._skeleton_search_paths():
            skeleton_files = sorted(search_path.glob("*.ma")) + sorted(search_path.glob("*.mb"))

            for skel_file in skeleton_files:
                display_name = skel_file.stem.replace("_", " ").title()
                if display_name in used_labels:
                    display_name = skel_file.stem
                if display_name in used_labels:
                    display_name = skel_file.name
                if display_name in used_labels:
                    continue

                used_labels.add(display_name)
                self.available_skeletons[display_name] = str(skel_file.resolve())

    def refresh(self):
        """Rescan skeletons directory."""
        self._scan_skeletons()

    def get_available_skeletons(self) -> List[str]:
        """Get sorted list of available skeleton display names."""
        return sorted(self.available_skeletons.keys())

    def get_default_skeleton_name(self) -> Optional[str]:
        """Return the default skeleton (biped-default.ma if present)."""
        for name, path in self.available_skeletons.items():
            if Path(path).stem in ("biped-default", "crowd_Jnt"):
                return name
        available = self.get_available_skeletons()
        return available[0] if available else None
