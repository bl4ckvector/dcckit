# -*- coding: utf-8 -*-
"""
zbScriptBackup.py - Nuke Script Backup Utility
Extracts and creates minimal and full Nuke script backups.

Features:
- Full Script Backup: Copies the entire active Nuke script into a `script_full` directory.
- Minimal Script Backup: Analyzes upstream node dependencies from a given Write node,
  preserves Root settings, injects render metadata, and exports only the required
  dependency tree into a `script_minimal` directory.
- Always generates both backups and returns (minimal_path, full_path).
- Standalone and reusable across pipeline tools (Deadline submitter, Juicer, publish tools, etc.).
"""

from __future__ import print_function
import io
import os
import re
import shutil
import tempfile

import nuke


# Flag to control inclusion of Backdrop and StickyNote nodes by default
MINIMAL_BACKUP_INCLUDE_ANNOTATIONS = True


def resolve_node(node_input):
    """
    Resolve a node input (nuke.Node or str) to a valid nuke.Node object.
    If None, attempts to find the currently selected Write node, or any active Write node.
    """
    if isinstance(node_input, str):
        node = nuke.toNode(node_input)
        if node:
            return node
        print("WARNING [zbScriptBackup]: Node named '{}' not found in script.".format(node_input))
        return None

    if node_input is not None:
        return node_input

    # Auto-detect selected write node
    write_classes = ("Write", "DeepWrite", "WriteGeo")
    for n in nuke.allNodes():
        if n.Class() in write_classes:
            try:
                if n['selected'].value() and not n['disable'].value():
                    return n
            except Exception:
                pass

    # Fallback to any enabled write node
    for n in nuke.allNodes():
        if n.Class() in write_classes:
            try:
                if not n['disable'].value():
                    return n
            except Exception:
                pass

    return None


def resolve_backup_base_dir(node=None, backup_folder=None):
    """
    Determine the base backup directory.
    If backup_folder is explicitly provided, it is returned.
    Otherwise, extracts the render directory from the provided Write node.
    Falls back to the current script directory if no render path is found.
    """
    if backup_folder:
        return os.path.abspath(backup_folder)

    # Try to extract render directory from node
    if node:
        try:
            render_filepath = nuke.filename(node)
            if render_filepath:
                render_dir = os.path.dirname(render_filepath)
                if render_dir:
                    return os.path.abspath(render_dir)
        except Exception as e:
            print("DEBUG [zbScriptBackup]: Could not get render path from node: {}".format(e))

    # Fallback to script directory
    orig_script = nuke.scriptName()
    if orig_script:
        return os.path.abspath(os.path.dirname(orig_script))

    return None


def get_node_dependencies(target_node):
    """
    Get all nodes that are upstream dependencies of the given node.
    Recursively traces inputs, hidden pipes, expressions, and link inputs.
    """
    dependencies = set()
    to_process = [target_node]

    dep_flags = nuke.INPUTS | nuke.HIDDEN_INPUTS | nuke.EXPRESSIONS | nuke.LINKNODE_INPUTS | nuke.LINKINPUTS

    while to_process:
        current = to_process.pop(0)
        if current in dependencies:
            continue

        dependencies.add(current)

        try:
            # Native Nuke dependency tracking with flags
            try:
                upstream_deps = current.dependencies(dep_flags)
            except TypeError:
                upstream_deps = current.dependencies()

            for dep in upstream_deps:
                if dep and dep not in dependencies:
                    to_process.append(dep)
        except Exception as e:
            print("WARNING [zbScriptBackup]: Error getting dependencies for {}: {}".format(current.name(), e))

    return dependencies


def get_annotation_nodes(dependency_nodes):
    """
    Return BackdropNode and StickyNote nodes relevant to the given dependency set.
    - BackdropNodes: Included only if at least one dependency node lies within its bounding box.
    - StickyNotes: Included as informational script elements.
    """
    annotations = set()

    # BackdropNodes - spatially filtered
    for backdrop in nuke.allNodes('BackdropNode'):
        try:
            bx = backdrop.xpos()
            by = backdrop.ypos()
            bw = int(backdrop['bdwidth'].value())
            bh = int(backdrop['bdheight'].value())
            for node in dependency_nodes:
                nx = node.xpos()
                ny = node.ypos()
                if bx <= nx <= (bx + bw) and by <= ny <= (by + bh):
                    annotations.add(backdrop)
                    break
        except Exception:
            pass

    # StickyNotes - informational
    for note in nuke.allNodes('StickyNote'):
        annotations.add(note)

    return annotations


def _export_script_with_metadata(filepath, nodes_to_export, write_node=None):
    """
    Internal helper to serialize nodes to a .nk script, injecting RenderMetaData
    ONLY upstream of the specified write_node, and preserving Root block settings.
    """
    meta_node = None
    original_input = None

    if write_node:
        try:
            original_input = write_node.input(0)
            parent_context = write_node.parent() if (write_node.parent() and write_node.parent() != nuke.root()) else nuke.root()
            with parent_context:
                meta_node = nuke.nodes.ModifyMetaData(name="RenderMetaData")
                username = os.getenv('USERNAME', os.getenv('USER', 'unknown'))
                orig_script_name = nuke.root().name() or ""
                script_path = orig_script_name.replace('\\', '/')

                # Exactly 3 studio metadata keys:
                # - exr/zebuFX/zbScript: Script path
                # - exr/zebuFX/zbUser: Username
                # - exr/zebuFX/zbHost: Dynamic TCL script for host name
                meta_script = (
                    '{{set exr/zebuFX/zbScript "{script}"}}\n'
                    '{{set exr/zebuFX/zbUser "{user}"}}\n'
                    '{{set exr/zebuFX/zbHost "[info hostname]"}}'
                ).format(script=script_path, user=username)

                meta_node['metadata'].fromScript(meta_script)

                # Position directly above the Write node
                meta_node.setXYpos(write_node.xpos(), write_node.ypos() - 50)

                # Re-connect: Original Input -> RenderMetaData -> Write Node
                meta_node.setInput(0, original_input)
                write_node.setInput(0, meta_node)

                # If meta_node is in root context, ensure it is added to the export set
                if parent_context == nuke.root():
                    nodes_to_export.add(meta_node)
        except Exception as e:
            print("DEBUG [zbScriptBackup]: Could not inject RenderMetaData: {}".format(e))
            meta_node = None

    temp_nodes = tempfile.mktemp(suffix='.nk')

    try:
        # Step 1: Export nodes via native nodeCopy
        for n in nuke.allNodes():
            n['selected'].setValue(False)

        for node in nodes_to_export:
            try:
                node['selected'].setValue(True)
            except Exception as e:
                print("DEBUG [zbScriptBackup]: Could not select node {}: {}".format(node.name(), e))

        try:
            nuke.nodeCopy(temp_nodes)
        finally:
            for n in nuke.allNodes():
                n['selected'].setValue(False)

        # Step 2: Extract exact Root block from the saved script on disk
        orig_script_path = nuke.scriptName()
        root_block = ""

        try:
            if orig_script_path and os.path.exists(orig_script_path):
                with io.open(orig_script_path, 'r', encoding='utf-8', errors='ignore') as f:
                    content = f.read()

                root_match = re.search(r'^Root\s*\{', content, flags=re.MULTILINE)
                if root_match:
                    start_idx = root_match.start()
                    brace_count = 0
                    in_string = False
                    escape = False
                    for i in range(start_idx, len(content)):
                        char = content[i]
                        if in_string:
                            if escape:
                                escape = False
                            elif char == '\\':
                                escape = True
                            elif char == '"':
                                in_string = False
                        else:
                            if char == '"':
                                in_string = True
                            elif char == '{':
                                brace_count += 1
                            elif char == '}':
                                brace_count -= 1
                                if brace_count == 0:
                                    root_block = content[start_idx:i+1] + "\n\n"
                                    break

                    if root_block:
                        root_block = re.sub(r'^\s*name\s+.*$', '', root_block, flags=re.MULTILINE)
                        orig_dir = os.path.dirname(orig_script_path).replace('\\', '/')
                        root_block = re.sub(r'^\s*project_directory\s+.*$', '', root_block, flags=re.MULTILINE)
                        root_block = root_block.rstrip()[:-1] + ' project_directory "{}"\n}}\n\n'.format(orig_dir)
        except Exception as e:
            print("DEBUG [zbScriptBackup]: Failed to parse Root block from disk: {}".format(e))
            root_block = ""

        # Fallback to writeKnobs if parsing failed
        if not root_block:
            root = nuke.root()
            flags = nuke.TO_SCRIPT | getattr(nuke, 'WRITE_USER_KNOB_DEFS', 4)
            root_knobs = root.writeKnobs(flags)
            root_knobs = re.sub(r'^\s*name\s+.*$', '', root_knobs, flags=re.MULTILINE)
            orig_dir = os.path.dirname(orig_script_path).replace('\\', '/') if orig_script_path else ""
            root_knobs = re.sub(r'^\s*project_directory\s+.*$', '', root_knobs, flags=re.MULTILINE)
            root_knobs += '\n project_directory "{}"\n'.format(orig_dir)
            root_block = "Root {{\n inputs 0\n{}\n}}\n\n".format(root_knobs)

        # Step 3: Assemble final script (Root + nodes)
        with io.open(temp_nodes, 'r', encoding='utf-8', errors='replace') as f:
            nodes_content = f.read()

        with io.open(filepath, 'w', encoding='utf-8') as f:
            f.write(root_block)
            f.write(nodes_content)

        return True

    finally:
        # Step 4: Cleanup temp file and RenderMetaData node
        if os.path.exists(temp_nodes):
            try:
                os.remove(temp_nodes)
            except Exception:
                pass

        if meta_node and write_node:
            try:
                write_node.setInput(0, original_input)
                nuke.delete(meta_node)
            except Exception as e:
                print("DEBUG [zbScriptBackup]: Error cleaning up RenderMetaData: {}".format(e))


def write_minimal_script(filepath, dependencies, write_node):
    """
    Write a minimal Nuke script containing only the dependency nodes,
    injecting RenderMetaData ONLY before the specified write_node,
    and serializing Root settings.
    """
    nodes_to_export = set(dependencies)
    return _export_script_with_metadata(filepath, nodes_to_export, write_node)


def write_full_script(filepath, write_node=None):
    """
    Write a full Nuke script containing all nodes in the current script,
    injecting RenderMetaData ONLY before the specified write_node,
    and serializing Root settings.
    """
    nodes_to_export = set(nuke.allNodes(recurseGroups=False))
    return _export_script_with_metadata(filepath, nodes_to_export, write_node)


def create_full_script_backup(node=None, backup_folder=None, clean_folder=True):
    """
    Create a full copy of the current Nuke script in the `script_full` directory,
    injecting a RenderMetaData node ONLY for the selected/specified Write node.

    Args:
        node (nuke.Node or str, optional): Write node or node name to derive destination from
                                          and to inject metadata into.
        backup_folder (str, optional): Target base directory. If None, derived from node render path.
        clean_folder (bool): If True, removes existing script_full directory before copying.

    Returns:
        str: Absolute path to the backed up full script, or None on failure.
    """
    orig_script = nuke.scriptName()
    if not orig_script or not os.path.exists(orig_script):
        print("ERROR [zbScriptBackup]: Active script is not saved to disk.")
        return None

    resolved_node = resolve_node(node)
    base_dir = resolve_backup_base_dir(node=resolved_node, backup_folder=backup_folder)

    if not base_dir:
        print("ERROR [zbScriptBackup]: Could not determine backup destination directory.")
        return None

    full_dir = os.path.join(base_dir, "script_full")

    try:
        if clean_folder and os.path.exists(full_dir):
            try:
                shutil.rmtree(full_dir)
            except Exception as e:
                print("WARNING [zbScriptBackup]: Could not remove existing script_full directory: {}".format(e))

        if not os.path.exists(full_dir):
            os.makedirs(full_dir)

        script_basename = os.path.basename(orig_script)
        backup_script_path = os.path.join(full_dir, script_basename)

        if os.path.exists(backup_script_path):
            try:
                os.remove(backup_script_path)
            except Exception:
                pass

        # Export full script with RenderMetaData injected ONLY for resolved_node
        exported = False
        try:
            exported = write_full_script(backup_script_path, write_node=resolved_node)
        except Exception as export_err:
            print("WARNING [zbScriptBackup]: Export full script with metadata failed: {}. Falling back to file copy.".format(export_err))
            exported = False

        if not exported or not os.path.exists(backup_script_path):
            shutil.copy2(orig_script, backup_script_path)
            print("INFO [zbScriptBackup]: Full script backed up (fallback direct copy) to: {}".format(backup_script_path))
        else:
            node_desc = resolved_node.name() if resolved_node else "no write node"
            print("INFO [zbScriptBackup]: Full script backed up to: {} (RenderMetaData injected for {})".format(backup_script_path, node_desc))

        return backup_script_path

    except Exception as e:
        print("ERROR [zbScriptBackup]: Error creating full script backup: {}".format(e))
        return None


def create_minimal_script_backup(node=None, backup_folder=None, include_annotations=MINIMAL_BACKUP_INCLUDE_ANNOTATIONS, clean_folder=True):
    """
    Create a minimal script backup containing only nodes that are dependencies
    of the specified Write node in the `script_minimal` directory.

    Args:
        node (nuke.Node or str, optional): Write node or node name. If None, auto-selects.
        backup_folder (str, optional): Target base directory. If None, derived from node render path.
        include_annotations (bool): Whether to include related BackdropNodes and StickyNotes.
        clean_folder (bool): If True, removes existing script_minimal directory before writing.

    Returns:
        str: Absolute path to the backed up minimal script, or None on failure.
    """
    orig_script = nuke.scriptName()
    if not orig_script or not os.path.exists(orig_script):
        print("ERROR [zbScriptBackup]: Active script is not saved to disk.")
        return None

    resolved_node = resolve_node(node)
    if not resolved_node:
        print("ERROR [zbScriptBackup]: No valid Write node provided or found for minimal backup.")
        return None

    base_dir = resolve_backup_base_dir(node=resolved_node, backup_folder=backup_folder)
    if not base_dir:
        print("ERROR [zbScriptBackup]: Could not determine backup destination directory.")
        return None

    minimal_dir = os.path.join(base_dir, "script_minimal")

    try:
        if clean_folder and os.path.exists(minimal_dir):
            try:
                shutil.rmtree(minimal_dir)
            except Exception as e:
                print("WARNING [zbScriptBackup]: Could not remove existing script_minimal directory: {}".format(e))

        if not os.path.exists(minimal_dir):
            os.makedirs(minimal_dir)

        # Handle nodes nested inside groups - find root-level ancestor
        root_ancestor = resolved_node
        while root_ancestor.parent() != nuke.root() and root_ancestor.parent() is not None:
            root_ancestor = root_ancestor.parent()

        # Collect dependencies
        dependencies = get_node_dependencies(root_ancestor)
        dependencies.add(root_ancestor)

        # Include annotations if requested
        if include_annotations:
            annotations = get_annotation_nodes(dependencies)
            dependencies = dependencies | annotations

        script_basename = os.path.basename(orig_script)
        backup_script_path = os.path.join(minimal_dir, script_basename)

        if os.path.exists(backup_script_path):
            try:
                os.remove(backup_script_path)
            except Exception:
                pass

        write_minimal_script(backup_script_path, dependencies, resolved_node)
        print("INFO [zbScriptBackup]: Minimal script backed up to: {} ({} nodes)".format(backup_script_path, len(dependencies)))
        return backup_script_path

    except Exception as e:
        print("ERROR [zbScriptBackup]: Error creating minimal script backup: {}".format(e))
        return None


def create_script_backups(node=None, backup_folder=None, include_annotations=MINIMAL_BACKUP_INCLUDE_ANNOTATIONS, clean_folder=True):
    """
    Always creates BOTH minimal and full script backups.
    - Minimal backup is saved to: `<backup_base>/script_minimal/<script_name>.nk`
    - Full backup is saved to:    `<backup_base>/script_full/<script_name>.nk`

    Args:
        node (nuke.Node or str, optional): Write node or node name. If None, auto-detects.
        backup_folder (str, optional): Target base directory. If None, auto-detected from node.
        include_annotations (bool): Whether to include BackdropNodes / StickyNotes in minimal backup.
        clean_folder (bool): If True, cleans existing script_minimal / script_full folders before saving.

    Returns:
        tuple: (minimal_script_path, full_script_path)
               Either value may be None if its specific backup failed.
    """
    resolved_node = resolve_node(node)

    # 1. Full script backup
    full_path = create_full_script_backup(
        node=resolved_node,
        backup_folder=backup_folder,
        clean_folder=clean_folder
    )

    # 2. Minimal script backup
    minimal_path = create_minimal_script_backup(
        node=resolved_node,
        backup_folder=backup_folder,
        include_annotations=include_annotations,
        clean_folder=clean_folder
    )

    return (minimal_path, full_path)
