"""
Mapping Loader Module
Handles loading and managing joint mapping files (JSON and text formats).
"""

import json
from pathlib import Path
from typing import Dict, List, Optional, Tuple


class MappingLoader:
    """Loads and manages joint mappings from JSON or text files."""
    
    def __init__(self, config_path: Path):
        """
        Initialize mapping loader with config directory.

        Args:
            config_path: Path to CrowdX config directory (contains mappings/ subfolder)
        """
        self.config_path = Path(config_path)
        self.mappings_path = self.config_path / "mappings"
        self.available_mappings = {}
        self._scan_mappings()

    def _mapping_search_paths(self):
        """Return directories to scan for mapping files (new layout, then legacy)."""
        paths = []
        if self.mappings_path.exists():
            paths.append(self.mappings_path)
        if self.config_path.exists() and self.config_path not in paths:
            paths.append(self.config_path)
        return paths

    def _scan_mappings(self):
        """Scan mappings directory for available mapping JSON/text files."""
        self.available_mappings = {}
        used_labels = set()

        for search_path in self._mapping_search_paths():
            for json_file in sorted(search_path.glob("*.json")):
                try:
                    with open(json_file, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    if "mappings" not in data:
                        continue

                    display_name = json_file.stem
                    if display_name in used_labels:
                        display_name = json_file.name
                    if display_name in used_labels:
                        continue

                    used_labels.add(display_name)
                    self.available_mappings[display_name] = str(json_file.resolve())
                except (json.JSONDecodeError, IOError):
                    continue

            for txt_file in sorted(search_path.glob("*.txt")):
                display_name = txt_file.stem
                if display_name in used_labels:
                    display_name = txt_file.name
                if display_name in used_labels:
                    continue
                used_labels.add(display_name)
                self.available_mappings[display_name] = str(txt_file.resolve())

    def refresh(self):
        """Rescan config directory for mapping files."""
        self._scan_mappings()

    def get_available_mappings(self) -> List[str]:
        """Get sorted list of available mapping display names."""
        return sorted(self.available_mappings.keys())

    def get_default_mapping_name(self) -> Optional[str]:
        """Return the default mapping name (biped if present)."""
        for name, path in self.available_mappings.items():
            if Path(path).stem in ("biped", "biped_map"):
                return name
        available = self.get_available_mappings()
        return available[0] if available else None

    def load_mapping(self, mapping_name: str) -> Optional[Dict[str, str]]:
        """
        Load joint mapping by name.
        
        Args:
            mapping_name: Name of the mapping to load
            
        Returns:
            Dictionary of mappings or None if not found
        """
        if mapping_name not in self.available_mappings:
            return None
        
        file_path = self.available_mappings[mapping_name]
        
        try:
            with open(file_path, 'r') as f:
                data = json.load(f)
                # Convert JSON format to internal format
                return self._parse_json_mappings_for_snap(data.get("mappings", {}))
        except (json.JSONDecodeError, IOError) as e:
            print(f"Error loading mapping from {file_path}: {e}")
            return None

    def load_for_snap(self, file_path: str) -> Optional[Dict[str, str]]:
        """Load mapping for skeleton snap: {imported_joint: scene_target}."""
        file_path = Path(file_path)

        if not file_path.exists():
            print(f"Mapping file not found: {file_path}")
            return None

        try:
            if file_path.suffix.lower() == ".json":
                with open(file_path, "r") as f:
                    data = json.load(f)
                return self._parse_json_mappings_for_snap(data.get("mappings", {}))
            return self._load_text_mappings_for_snap(file_path)
        except Exception as e:
            print(f"Error loading snap mapping: {e}")
            return None

    def load_for_skin_transfer(self, file_path: str) -> Optional[Dict[str, List[str]]]:
        """Load mapping in skin-transfer format: {target_joint: [source_joints]}."""
        file_path = Path(file_path)

        if not file_path.exists():
            print(f"Mapping file not found: {file_path}")
            return None

        try:
            if file_path.suffix.lower() == ".json":
                with open(file_path, "r") as f:
                    data = json.load(f)
                return self._parse_json_mappings_for_skin_transfer(data.get("mappings", {}))
            return self._load_text_mappings_for_skin_transfer(file_path)
        except Exception as e:
            print(f"Error loading mapping: {e}")
            return None
    
    @staticmethod
    def _parse_json_mappings_for_snap(mappings: Dict) -> Dict[str, str]:
        """
        Parse JSON mappings for skeleton snap.

        JSON is stored in skin-transfer convention: {"SceneJoint(s)": "ImportedJoint"}
        Snap needs {imported_joint: scene_target}, i.e. the inverse.
        """
        result = {}
        for scene_joints_str, imported_joint in mappings.items():
            scene_joints = [s.strip() for s in scene_joints_str.split(",") if s.strip()]
            imported_joint = str(imported_joint).strip()
            if imported_joint and scene_joints:
                result[imported_joint] = scene_joints[0]
        return result

    @staticmethod
    def _parse_json_mappings_for_skin_transfer(mappings: Dict) -> Dict[str, List[str]]:
        """
        Parse JSON mappings for skin transfer.

        Format in JSON: {"Source1,Source2": "Target"}
        Returns: {"Target": ["Source1", "Source2"]}
        """
        result: Dict[str, List[str]] = {}
        for sources_str, target in mappings.items():
            sources = [s.strip() for s in sources_str.split(",") if s.strip()]
            target = str(target).strip()
            if target and sources:
                if target not in result:
                    result[target] = []
                result[target].extend(sources)
        return result

    def load_from_file(self, file_path: str) -> Optional[Dict[str, str]]:
        """Load snap mapping from file path (JSON or text)."""
        return self.load_for_snap(file_path)

    @staticmethod
    def _load_text_mappings_for_snap(file_path: Path) -> Optional[Dict[str, str]]:
        """
        Load snap mappings from text file.
        Format: Target=Source or Target1,Target2=Source
        """
        mapping = {}
        with open(file_path, "r") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if "=" not in line:
                    continue

                targets_part, imported_part = line.split("=", 1)
                imported_joint = imported_part.strip()
                targets = [t.strip() for t in targets_part.split(",") if t.strip()]

                if imported_joint and targets:
                    mapping[imported_joint] = targets[0]

        return mapping if mapping else None

    @staticmethod
    def _load_text_mappings(file_path: Path) -> Dict[str, str]:
        """Backward-compatible alias for snap text parsing."""
        return MappingLoader._load_text_mappings_for_snap(file_path)

    @staticmethod
    def _load_text_mappings_for_skin_transfer(file_path: Path) -> Optional[Dict[str, List[str]]]:
        """Load text mappings in skin-transfer format: Source(s)=Target."""
        mapping: Dict[str, List[str]] = {}
        with open(file_path, "r") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if "=" not in line:
                    continue

                sources_part, target = line.split("=", 1)
                target = target.strip()
                sources = [s.strip() for s in sources_part.split(",") if s.strip()]
                if target and sources:
                    if target not in mapping:
                        mapping[target] = []
                    mapping[target].extend(sources)

        return mapping if mapping else None
