"""
animx_studio_library.py

AnimX bridge to the Studio Library plugin (pose / animation clip library).

Studio Library is a third-party plugin that lives on the studio share rather
than being vendored into PIPELINETOOLS, so this module locates it at runtime,
puts its ``src`` on ``sys.path`` and opens the library rooted at the animation
curves released by the anim team.

Library roots are per project::

    {library root}/{project}        e.g. Q:/METAL/library/animation/studioLibrary/Kantara

The project comes from ``JOB_PATH`` (set when METAL launches Maya). When the
project has no library of its own the shared ``default`` root is used.

Both locations can be overridden with environment variables:
    STUDIOLIBRARY_PATH          plugin root (the folder containing ``src``)
    ANIMX_STUDIOLIBRARY_ROOT    folder containing the per-project library roots
"""

import os
import sys


# Studio Library plugin root — the folder containing ``src`` and ``install.py``.
STUDIO_LIBRARY_PLUGIN_ROOT = "Q:/METAL/plugins/Maya/studiolibrary"

# Parent of the per-project library roots released by the animation team.
STUDIO_LIBRARY_ROOT = "Q:/METAL/library/animation/studioLibrary"

# Used when the current project has no library folder of its own.
FALLBACK_LIBRARY_NAME = "default"

ENV_PLUGIN_ROOT = "STUDIOLIBRARY_PATH"
ENV_LIBRARY_ROOT = "ANIMX_STUDIOLIBRARY_ROOT"


# ---------------------------------------------------------------------------
# Path resolution
# ---------------------------------------------------------------------------

def get_plugin_src():
    """Return the Studio Library ``src`` directory, or None if not found.

    Returns:
        str | None: Absolute path to the plugin's ``src`` folder.
    """
    root = os.environ.get(ENV_PLUGIN_ROOT, "").strip() or STUDIO_LIBRARY_PLUGIN_ROOT
    root = root.rstrip("/\\")

    # Tolerate the env var pointing straight at ``src``.
    candidates = [os.path.join(root, "src"), root]
    for candidate in candidates:
        if os.path.isdir(os.path.join(candidate, "studiolibrary")):
            return os.path.normpath(candidate)

    return None


def get_library_root():
    """Return the folder holding the per-project Studio Library roots."""
    root = os.environ.get(ENV_LIBRARY_ROOT, "").strip() or STUDIO_LIBRARY_ROOT
    return os.path.normpath(root.rstrip("/\\"))


def get_current_project():
    """Return the current project name from JOB_PATH, or an empty string."""
    try:
        from anim_pipeline.utils.animx_pipeline_utils import get_job_info
        return (get_job_info().get("project") or "").strip()
    except Exception as exc:
        print(f"[AnimX Studio Library] Could not resolve project from JOB_PATH: {exc}")
        return ""


def resolve_library(project=None):
    """Resolve the Studio Library name and root path for a project.

    Args:
        project (str | None): Project name. Resolved from JOB_PATH when None.

    Returns:
        tuple[str, str] | tuple[None, None]: ``(name, path)`` of an existing
            library root, or ``(None, None)`` when neither the project library
            nor the fallback exists.
    """
    library_root = get_library_root()
    if project is None:
        project = get_current_project()

    for name in (project, FALLBACK_LIBRARY_NAME):
        if not name:
            continue
        path = os.path.join(library_root, name)
        if os.path.isdir(path):
            return name, os.path.normpath(path)

    return None, None


# ---------------------------------------------------------------------------
# Launch
# ---------------------------------------------------------------------------

def show_studio_library(project=None):
    """Open Studio Library pointed at the current project's animation library.

    Args:
        project (str | None): Override the project name. Resolved from JOB_PATH
            when None.

    Returns:
        The Studio Library window, or None when the plugin or library is missing.
    """
    import maya.cmds as cmds  # type: ignore

    src_path = get_plugin_src()
    if not src_path:
        cmds.warning(
            "AnimX Studio Library: plugin not found at "
            f"'{os.environ.get(ENV_PLUGIN_ROOT) or STUDIO_LIBRARY_PLUGIN_ROOT}'. "
            f"Set {ENV_PLUGIN_ROOT} to the plugin root."
        )
        return None

    if src_path not in sys.path:
        sys.path.insert(0, src_path)

    name, path = resolve_library(project)
    if not path:
        cmds.warning(
            "AnimX Studio Library: no library found under "
            f"'{get_library_root()}' for project "
            f"'{project if project is not None else get_current_project() or '<unknown>'}' "
            f"and no '{FALLBACK_LIBRARY_NAME}' library exists."
        )
        return None

    import studiolibrary  # type: ignore

    # Studio Library phones home on start-up by default; the studio share is
    # version-pinned so there is nothing useful to update to.
    try:
        studiolibrary.config.set("checkForUpdatesEnabled", False)
    except Exception as exc:
        print(f"[AnimX Studio Library] Could not disable update check: {exc}")

    print(f"[AnimX Studio Library] Opening library '{name}' from {path}")
    return studiolibrary.main(name=name, path=path)
