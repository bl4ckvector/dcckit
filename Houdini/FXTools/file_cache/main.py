import hou
import os
import re
import shutil

from ..version_up import version_up


def set_stash_cache_path(node):
    """Evaluate sopoutput, replace frame number with `chs("framestr")`, set stash_cache_path parm."""
    sopoutput_parm = node.parm("sopoutput")
    stash_cache_path_parm = node.parm("stash_cache_path")

    if sopoutput_parm is None or stash_cache_path_parm is None:
        return

    sopoutput_parm.deleteAllKeyframes()
    sopoutput_parm.revertToDefaults()
    sopoutput_path = sopoutput_parm.evalAsString()
    stash_path = re.sub(r"\.\d+(\.[^.]+(?:\.[^.]+)*)$", r'`chs("framestr")`\1', sopoutput_path)
    stash_cache_path_parm.set(stash_path)


def load_stash_cache_path(node):
    """Set sopoutput parm from stash_cache_path parm."""
    stash_cache_path_parm = node.parm("stash_cache_path")
    sopoutput_parm = node.parm("sopoutput")

    if stash_cache_path_parm is None or sopoutput_parm is None:
        return

    try:
        already_stashed = 'chs("stash_cache_path")' in sopoutput_parm.unexpandedString()
    except hou.OperationFailed:
        already_stashed = sopoutput_parm.evalAsString() == stash_cache_path_parm.evalAsString()

    if already_stashed:
        hou.ui.displayMessage(
            "Cache is already loading from stash.",
            severity=hou.severityType.Message,
        )
        return

    sopoutput_parm.deleteAllKeyframes()
    sopoutput_parm.set('`chs("stash_cache_path")`')
    node.setColor(hou.Color(0.2, 0.4, 0.7))


def set_older_version_color(node):
    """Orange if older_versions toggle is on. Green + set latest version if off."""
    older_versions_parm = node.parm("older_versions")
    if older_versions_parm is None:
        return

    if older_versions_parm.eval():
        node.setColor(hou.Color(0.8, 0.5, 0.2))
    else:
        # Set version parm to latest available version in folder
        cachedir_parm = node.parm("cachedir")
        version_parm = node.parm("version")
        if cachedir_parm is not None and version_parm is not None:
            base_dir = os.path.dirname(cachedir_parm.evalAsString())

            def _has_cache_files(version_dir):
                return any(
                    name != "backup"
                    for name in os.listdir(version_dir)
                    if not name.startswith(".")
                )

            versions = [
                int(m.group(1))
                for name in os.listdir(base_dir)
                if os.path.isdir(os.path.join(base_dir, name))
                for m in [re.match(r"^v(\d+)$", name)]
                if m and _has_cache_files(os.path.join(base_dir, name))
            ] if os.path.isdir(base_dir) else []

            if versions:
                version_parm.set(max(versions))

        node.setColor(hou.Color(0.3, 0.6, 0.3))


def save_to_disk(kwargs=None, node=None):
    if node is None:
        node = hou.pwd()
    if node is None:
        hou.ui.displayMessage("No node context found.", severity=hou.severityType.Error)
        return

    # Check user — env uses "sudheer.c", parm uses "sudheer_c"
    env_user = (hou.getenv("USER") or "").replace(".", "_")
    user_name_parm = node.parm("user_name")
    if user_name_parm is not None:
        if user_name_parm.evalAsString() != env_user:
            user_name_parm.set(env_user)

    cachedir_parm = node.parm("cachedir")
    version_parm = node.parm("version")

    if cachedir_parm is None or version_parm is None:
        hou.ui.displayMessage(
            "Node is missing 'cachedir' or 'version' parm.",
            severity=hou.severityType.Error,
        )
        return

    # Step 1 — scan folder for latest existing version
    current_cache_dir = cachedir_parm.evalAsString()
    base_dir = os.path.dirname(current_cache_dir)

    def _has_cache_files(version_dir):
        return any(
            name != "backup"
            for name in os.listdir(version_dir)
            if not name.startswith(".")
        )

    versions = [
        int(m.group(1))
        for name in os.listdir(base_dir)
        if os.path.isdir(os.path.join(base_dir, name))
        for m in [re.match(r"^v(\d+)$", name)]
        if m and _has_cache_files(os.path.join(base_dir, name))
    ] if os.path.isdir(base_dir) else []

    latest_ver = max(versions) if versions else 0
    next_ver = latest_ver + 1

    # Step 2 — set version parm to next version
    version_parm.set(next_ver)

    # Step 3 — version up the hip file
    version_up()

    hip_path = hou.hipFile.path()
    if not hip_path or hou.hipFile.isNewFile():
        return

    # Step 4 — backup hip into new version folder
    new_cache_dir = cachedir_parm.evalAsString()
    backup_dir = os.path.join(new_cache_dir, "backup")
    os.makedirs(backup_dir, exist_ok=True)
    shutil.copy2(hip_path, os.path.join(backup_dir, os.path.basename(hip_path)))

    # Step 5 — set stash_cache_path
    set_stash_cache_path(node)

    older_version_parm = node.parm("older_versions")
    if older_version_parm is not None:
        older_version_parm.set(0)

    node.setColor(hou.Color(0.3, 0.6, 0.3))

    hou.ui.setStatusMessage(
        f"Cache → v{next_ver} | Hip backed up",
        severity=hou.severityType.ImportantMessage,
    )
    