"""hda_install.py — install the lighting HDAs in a hython that METAL did not launch.

A GUI Houdini launched by METAL runs ``456.py``, which installs ZHDA's
``general`` and department HDAs from the active release. A farm ``hython`` runs
none of that, so a lighting hip would load with unknown node types. The export
calls ``install_lighting_hdas`` first to mirror what ``456.py`` does for the
lighting department.

Mirrors METAL ``integrations/houdini/scripts/456.py`` (``resolve_zhda_root`` and
the lighting branch of the startup block). One difference: this skips
``backup/`` folders, which ZHDA's ``docs/houdini-traps.md`` documents as a
correctness hazard. 456.py's walk still installs them.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

ZHDA_BASE = Path("Q:/METAL/tools/zhda")
LIGHTING_FOLDERS = ("general", "lighting")
DEPRECATED_TEMPLATES = Path("Q:/METAL/templates/HDA")
_SKIP_DIRS = {"backup", "__pycache__"}
SCANNED_LIBRARIES = "Scanned Asset Library Directories"


def resolve_zhda_root(environ: dict | None = None, base: Path = ZHDA_BASE) -> Path:
    """Same order as 456.py: DEV_ZHDA_PATH under ENVIRONMENT=dev, then current.json, then base."""
    env = os.environ if environ is None else environ
    if str(env.get("ENVIRONMENT", "rel")).lower() == "dev":
        dev_root = env.get("DEV_ZHDA_PATH")
        if dev_root and Path(dev_root).is_dir():
            return Path(dev_root)
    try:
        data = json.loads((base / "current.json").read_text(encoding="utf-8"))
        release = data.get("path")
        if release and Path(release).is_dir():
            return Path(release)
    except (OSError, ValueError):
        pass
    return base


def hda_files(directory: Path) -> list[Path]:
    """Every .hda/.otl file under ``directory``, skipping backup folders. Sorted."""
    found = []
    for root, dirs, files in os.walk(directory):
        dirs[:] = [d for d in dirs if d.lower() not in _SKIP_DIRS]
        found.extend(Path(root) / f for f in files if f.lower().endswith((".hda", ".otl")))
    return sorted(found)


_DEFAULT = object()


def lighting_hda_files(zhda_root: Path, templates=_DEFAULT) -> list[Path]:
    """general + lighting from the release, then 456.py's deprecated templates folder.

    ``templates=None`` skips the templates folder. The default is read at call time.
    """
    if templates is _DEFAULT:
        templates = DEPRECATED_TEMPLATES
    files = []
    for folder in LIGHTING_FOLDERS:
        files.extend(hda_files(zhda_root / folder))
    if templates is not None and templates.is_dir():
        files.extend(hda_files(templates))
    return files


def install_lighting_hdas(hou_module, environ: dict | None = None) -> tuple[list[Path], list[str]]:
    """Install every lighting HDA. Returns (installed, failures). Never raises per file."""
    root = resolve_zhda_root(environ)
    installed, failures = [], []
    for path in lighting_hda_files(root):
        try:
            # Not "Current HIP File" (the default): hipFile.load() and clear() drop those,
            # and the export installs BEFORE loading the hip so its nodes bind.
            hou_module.hda.installFile(str(path).replace("\\", "/"), oplibraries_file=SCANNED_LIBRARIES)
            installed.append(path)
        except Exception as exc:  # noqa: BLE001 - one bad library must not stop the rest
            failures.append(f"{path.name}: {exc}")
    return installed, failures
