import json
import os
import re

# pyrefly: ignore [missing-import]
import nuke

#Write knobdefault
nuke.knobDefault("Write.mov.mov64_quality", "Best")


from zbPathResolver import format_version_string, resolve_path

# --- Global State ---
_PRESETS_CACHE = {}

def _get_preset_file_path():
    """Determines the preset file path dynamically based on the current show."""
    import os
    import nuke
    
    fallback_file = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "Author_Presets.json")
    )
    
    show_name = os.environ.get("METAL_SHOW")
                
    if show_name:
        show_preset_file = os.path.join(r"Q:\METAL\projects", show_name, r"meta\nukeCompData\Author_Presets.json")
        
        if os.path.exists(show_preset_file):
            return show_preset_file
            
    return fallback_file


def _load_presets(force_reload=True):
    """Loads presets from JSON. Caches result unless force_reload is True."""
    global _PRESETS_CACHE

    if not force_reload and _PRESETS_CACHE:
        return _PRESETS_CACHE

    preset_file = _get_preset_file_path()

    try:
        with open(preset_file, "r") as f:
            _PRESETS_CACHE = json.load(f)
        return _PRESETS_CACHE
    except Exception as e:
        nuke.message(f"Failed to load presets from:\n{preset_file}\n\n{e}")
        return {}


def refresh_menus(node, force_reload=True, apply_preset=False):
    """(R Button) Reloads JSON and repopulates all menus on the node."""
    _load_presets(force_reload=force_reload)

    preset_data = _PRESETS_CACHE.get("Author_Presets", {})
    
    # Map the current node's class to the preset config class
    node_class = node.Class()
    if "DeepWrite" in node_class:
        target_class = "DeepWrite"
    elif "WriteGeo" in node_class:
        target_class = "WriteGeo"
    else:
        target_class = "Write"

    categories = []
    for k, v in preset_data.items():
        if not k.strip():
            categories.append(k)
            continue
        global_settings = v.get("Global", {})
        preset_class = global_settings.get("class", "Write")
        if preset_class.lower() == target_class.lower():
            categories.append(k)

    node["category"].setValues(categories)
    
    # Update filetypes list silently
    cat = node["category"].value()
    update_filetypes_for_category(node, cat)
    
    if apply_preset:
        filetype = node["preset_file_type"].value()
        apply_preset_from_gizmo(node, cat, filetype, mode="category")


def update_filetypes_for_category(node, category):
    """Updates the preset_file_type dropdown menu based on the selected category."""
    preset_data = _load_presets(force_reload=False).get("Author_Presets", {})
    
    # Handle case where category is an index (int/float) or a stringified index
    if category not in preset_data:
        categories = list(preset_data.keys())
        try:
            idx = int(float(category))
            if 0 <= idx < len(categories):
                category = categories[idx]
        except (ValueError, TypeError):
            pass

    data = preset_data.get(category, {})

    # Get keys that are NOT "Global" (these represent specific filetypes)
    valid_filetypes = [str(k) for k in data.keys() if k not in ["Global", "Comments"]]
    #print(f"[Author] Category: {category}, Valid filetypes: {valid_filetypes}")

    current_val = node.knob("preset_file_type").value()
    node.knob("preset_file_type").setValues(valid_filetypes)
    if valid_filetypes:
        if current_val not in valid_filetypes or str(current_val).strip() == "":
            node.knob("preset_file_type").setValue(valid_filetypes[0])
        else:
            # Nuke sometimes loses the value during setValues, ensure it stays
            node.knob("preset_file_type").setValue(current_val)


def apply_preset_from_gizmo(node, category, filetype, mode="category", _is_deferred=False):
    """
    Applies the merged settings to the Write node itself.
    
    Args:
        node (nuke.Node): The Author (Write) node to apply settings to. 
            Example: nuke.thisNode()
        category (str): The primary preset category chosen by the user. 
            Example: "Comp", "Precomp", "Roto"
        filetype (str): The specific file type preset to use within the category. 
            Example: "exr", "jpeg", "png"
        mode (str, optional): Dictates the scope of the update. 
            - "category": updates category settings and resets manual tweaks.
            - "filetype": only updates filetype specific knobs and resets tweaks.
            - "none": soft-refresh (e.g. only paths).
            Example: "none"
        _is_deferred (bool, optional): Internal flag used to prevent infinite recursion 
            when delaying the execution of this function until Nuke is idle. 
            Example: True (when called via nuke.executeInMainThread)
    """
    if not nuke.GUI:
        return

    try:
        # Check if node still exists (important for deferred execution)
        node.name()
    except ValueError:
        return

    write_node = node

    # Get the full preset block using the selected category
    preset_data = _load_presets(force_reload=False).get("Author_Presets", {})
    cat_data = preset_data.get(category, {})

    global_settings = cat_data.get("Global", {})
    filetype_settings = cat_data.get(filetype, {}) if filetype.upper() != "CUSTOM" else {}

    if category == "CUSTOM":
        return

    # Merge global and filetype settings for path/info resolution
    resolved_settings = global_settings.copy()
    resolved_settings.update(filetype_settings)

    # Determine what settings to apply dynamically to other knobs
    settings_to_apply = {}
    if mode == "category":
        # Apply both Global and Filetype settings
        settings_to_apply = resolved_settings.copy()
    elif mode == "filetype":
        # Apply ONLY Filetype settings
        settings_to_apply = filetype_settings.copy()

    if mode in ["category", "filetype"]:
        unlock_exclusion_list = ["ver", "first", "last", "first_1", "last_1", "use_limit", "use_limit_1"]
        if mode == "category":
            for i in range(write_node.numKnobs()):
                knob = write_node.knob(i)
                if knob and knob.name() not in unlock_exclusion_list:
                    knob.setEnabled(True)
                    try:
                        knob.clearFlag(0x0000000010000000)
                    except Exception:
                        pass

        excluded_keys = [
            "label",
            "file",
            "-file",
            "info",
            "-info",
        ]

        knobs_to_disable = []
        for key in settings_to_apply.keys():
            if key in excluded_keys:
                continue

            val = settings_to_apply[key]
            is_disabled = key.startswith("-")
            knob_name = key[1:] if is_disabled else key
            actual_knob_name = knob_name

            k_obj = write_node.knob(actual_knob_name)
            if not k_obj:
                continue

            try:
                if k_obj.name() == "subCategory":
                    current_val = k_obj.value()
                    if current_val and str(current_val).strip() != "":
                        if is_disabled and k_obj not in knobs_to_disable:
                            knobs_to_disable.append(k_obj)
                        continue

                # Handle tile_color integer conversion
                if k_obj.name() == "tile_color":
                    if isinstance(val, str) and val.startswith("0x"):
                        val = int(val, 16)
                    else:
                        val = int(val)

                # Handle linked _1 knobs (e.g. channels_1 for channels)
                linked_knob = write_node.knob(actual_knob_name + "_1")

                # Redundant if mode == 'category' since we already cleared all knobs
                if mode != "category":
                    k_obj.setEnabled(True)
                    k_obj.clearFlag(0x0000000010000000)
                    if linked_knob:
                        linked_knob.setEnabled(True)
                        linked_knob.clearFlag(0x0000000010000000)
                
                if val or val in [False, 0]:
                    if k_obj.value() != val:
                        k_obj.setValue(val)
                
                if is_disabled:
                    if k_obj not in knobs_to_disable:
                        knobs_to_disable.append(k_obj)
                    if linked_knob and linked_knob not in knobs_to_disable:
                        knobs_to_disable.append(linked_knob)
            except Exception as e:
                print(f"[Author] Error setting dynamic knob '{k_obj.name()}': {e}")

        for k_obj in knobs_to_disable:
            try:
                k_obj.setEnabled(False)
            except Exception:
                pass

    # Handle File Path (using zbPathResolver)
    template = resolved_settings.get("file") or resolved_settings.get("-file") or ""
    disable_file = "-file" in resolved_settings
    
    ver_knob = write_node.knob("ver")
    sub_category_knob = write_node.knob("subCategory")

    if isinstance(ver_knob, nuke.Knob) and isinstance(sub_category_knob, nuke.Knob):
        # Show/hide subCategory knob based on whether it is defined in the preset
        has_sub = "subCategory" in resolved_settings or "-subCategory" in resolved_settings
        sub_category_knob.setVisible(has_sub)

        # Clear value if subCategory is not needed
        if not has_sub:
            sub_category_knob.setValue("")

        raw_ver = int(ver_knob.value())
        
        # Track missing tokens across BOTH the file path and the info path
        missing_tokens = []
        
        resolved_path = resolve_path(
            template,
            version=format_version_string(raw_ver),
            subcategory=sub_category_knob.value(),
            missing_out=missing_tokens,
        )
        write_node.knob("file").setValue(resolved_path)
        write_node.knob("file").setEnabled(not disable_file)
        
        if write_node.knob("filePath"):
            try:
                evaluated_path = write_node.knob("file").evaluate()
                if not evaluated_path:
                    evaluated_path = resolved_path
            except Exception:
                evaluated_path = resolved_path

            write_node.knob("filePath").setValue(evaluated_path)
            # Make sure it's never disabled (greyed out) so it can always be copied.
            # Instead, set READ_ONLY flag if it shouldn't be edited.
            write_node.knob("filePath").setEnabled(True)
            if disable_file:
                write_node.knob("filePath").setFlag(0x0000000010000000)
            else:
                write_node.knob("filePath").clearFlag(0x0000000010000000)

        # Update info display knob resolved from preset config key 'info'
        info_template = resolved_settings.get("info") or resolved_settings.get("-info") or ""
        info_knob = write_node.knob("info")
        if info_knob:
            if info_template:
                resolved_info = resolve_path(
                    info_template,
                    version=format_version_string(raw_ver),
                    subcategory=sub_category_knob.value(),
                    is_info=True,
                    missing_out=missing_tokens,
                )
                
                if missing_tokens:
                    # If there are ANY unresolved tokens from path OR info, turn the whole info string red!
                    warning_msg = ", ".join(missing_tokens)
                    resolved_info = f"<font color='red'>{resolved_info}<br>Missing tokens/context: {warning_msg}</font>"
                    
                info_knob.setValue(resolved_info)
            else:
                # Fallback to relative path if info is not defined in preset config
                rel_path = resolved_path
                for prefix in ["Q:/METAL/projects/", "//zasbgrstr005/tcstorage1/METAL/projects/", "C:/STUDIO/PROJECTS/"]:
                    if rel_path.lower().startswith(prefix.lower()):
                        rel_path = rel_path[len(prefix):]
                        break
                
                if missing_tokens:
                    warning_msg = ", ".join(missing_tokens)
                    rel_path = f"<font color='red'>{rel_path}<br>Missing tokens/context: {warning_msg}</font>"
                    
                info_knob.setValue(rel_path)

        # Disable the node and lock the disable knob if there are unresolved tokens
        disable_knob = write_node.knob("disable")
        if disable_knob:
            if missing_tokens:
                disable_knob.setValue(True)
                disable_knob.setEnabled(False)
            else:
                disable_knob.setEnabled(True)

        # Update node icon dynamically based on preset selection
        preset_icon = resolved_settings.get("icon") or resolved_settings.get("image") or ""
        icon_knob = write_node.knob("icon")
        if icon_knob:
            try:
                icon_knob.setValue(preset_icon)
            except Exception as e:
                print(f"[Author] Failed to set icon: {e}")

        # Auto-populate first and last frame range if they are at default (1)
        first_knob = write_node.knob("first")
        last_knob = write_node.knob("last")
        try:
            if first_knob and int(first_knob.value()) == 1:
                first_knob.setValue(int(nuke.root().firstFrame()))
            if last_knob and int(last_knob.value()) == 1:
                last_knob.setValue(int(nuke.root().lastFrame()))
        except Exception as e:
            pass

    if not _is_deferred:
        # Schedule a deferred run to ensure dynamically created knobs (like mov64_quality)
        # and their disabled states are properly applied after Nuke rebuilds the UI
        nuke.executeInMainThread(apply_preset_from_gizmo, args=(node, category, filetype, mode, True))


def scan_next_version_from_disk(node):
    """Scans the render directory for the highest version folder and returns next version integer."""
    write_node = node
    current_path = write_node.knob("file").value()
    if not current_path:
        return 1

    # Match version strings like _v006 or /v006
    match = re.search(r'([/_])v(\d+)\b', current_path)
    if not match:
        return 1

    current_version_str = match.group(2)
    padding = len(current_version_str)
    version_part = f"v{current_version_str}"

    parts = current_path.split(version_part)
    base_part = parts[0]

    # Fast path: check existence directly to avoid slow os.listdir on network drives
    max_ver = 0
    test_ver = 1
    misses = 0
    max_misses = 50  # Check up to 50 versions ahead to account for gaps
    found_any = False
    
    while misses < max_misses:
        test_str = str(test_ver).zfill(padding)
        # folder_path predicts the folder name (e.g. .../CS_SPG_SPG_0190_retime_v001)
        folder_path = base_part + f"v{test_str}"
        # file_path predicts the exact file path
        file_path = current_path.replace(version_part, f"v{test_str}")
        
        if os.path.exists(folder_path) or os.path.exists(file_path):
            max_ver = test_ver
            misses = 0
            found_any = True
        else:
            misses += 1
            
        test_ver += 1

    if found_any:
        return max_ver + 1

    # Fallback to listdir if the fast path didn't find anything
    if base_part.endswith('/') or base_part.endswith('\\'):
        scan_dir = base_part.rstrip('/\\')
        basename_prefix = ""
    else:
        scan_dir = os.path.dirname(base_part.rstrip('/\\'))
        basename_prefix = os.path.basename(base_part)

    if not scan_dir or not os.path.exists(scan_dir):
        return 1

    if basename_prefix:
        version_pattern = re.compile(re.escape(basename_prefix) + r'v(\d+)')
    else:
        # Looking for version folders like v001, v002
        version_pattern = re.compile(r'^v(\d+)')

    try:
        for item in os.listdir(scan_dir):
            m = version_pattern.search(item)
            if m:
                ver_num = int(m.group(1))
                if ver_num > max_ver:
                    max_ver = ver_num
    except Exception as e:
        print(f"[Author] Error scanning versions: {e}")

    return max_ver + 1


def handle_version_sync(node):
    """Handles the logic for the versionSync menu."""
    write_node = node
    ver_knob = write_node.knob("ver")
    sync_mode = write_node.knob("versionSync").value()

    if not nuke.GUI or not isinstance(ver_knob, nuke.Knob):
        return

    # Disable version input if the mode is not Custom
    if "custom" in sync_mode.lower():
        ver_knob.setEnabled(True)
    else:
        ver_knob.setEnabled(False)

    if sync_mode == "Next Version":
        next_ver = scan_next_version_from_disk(node)
        ver_knob.setValue(next_ver)
    elif sync_mode == "Sync to Script":
        from zbPathResolver import get_script_info
        script_info = get_script_info()
        version_found = False
        
        if script_info and "vmajor" in script_info:
            try:
                # e.g., 'v006' -> 6
                ver_num = int(script_info["vmajor"].replace("v", ""))
                ver_knob.setValue(ver_num)
                version_found = True
            except ValueError:
                pass
                
        if not version_found:
            try:
                script_name = nuke.root().name().replace(".nk", "")
                match = re.search(r"_v(\d+)", script_name)
                if match:
                    ver_knob.setValue(int(match.group(1)))
                    version_found = True
            except ValueError:
                # Nuke root is not attached yet (likely loading script)
                return
                
        if not version_found:
            ver_knob.setValue(999)


def _restore_tab_focus(node, current_knob):
    """Attempt to keep the properties panel focused on the tab containing the triggered knob."""
    if not current_knob:
        return
    
    last_tab = None
    try:
        for i in range(node.numKnobs()):
            k = node.knob(i)
            if k.Class() == "Tab_Knob":
                last_tab = k
            if k.name() == current_knob.name():
                if last_tab:
                    # Setting flag to 0 on a Tab_Knob forces Nuke's property panel to switch to it
                    last_tab.setFlag(0)
                break
    except Exception as e:
        print(f"[Author] Failed to restore tab focus: {e}")


def on_create(node=None):
    """Callback triggered when the node is created or the script is opened."""
    if not nuke.GUI:
        return

    try:
        if not nuke.root() or not nuke.root().name():
            return
    except Exception:
        return

    if node is None:
        node = nuke.thisNode()
    
    # Populate the menus without applying preset values, avoiding overwriting custom edits on reopen
    refresh_menus(node, force_reload=False, apply_preset=False)
    
    # Update filepath on script open/paste to ensure it matches current script context
    try:
        handle_version_sync(node)
        cat = node.knob("category").value()
        filetype = node.knob("preset_file_type").value()
        apply_preset_from_gizmo(node, cat, filetype, mode="none")
    except Exception as e:
        print(f"[Author] Failed to update filepath on create: {e}")


def on_gizmo_knob_changed(node=None):
    """Callback triggered when a knob on the Write node changes."""
    if not nuke.GUI:
        return

    try:
        if not nuke.root() or not nuke.root().name():
            return
    except Exception:
        return

    if node is None:
        node = nuke.thisNode()
    
    knob = nuke.thisKnob()
    if not knob:
        return

    k_name = knob.name()
    # Make knobChanged very light for frequent Nuke updates and break the loop
    if k_name in ["xpos", "ypos", "info", "inputChange", "hidePanel", "label", "icon", "file", "filePath"]:
        return

    # Debug print to verify which knobs are triggering the callback
    print(f"[Author] knobChanged triggered on: {k_name}")



    if k_name == "subCategory":
        val = knob.value()
        
        # Split by any non-alphanumeric characters
        parts = re.split(r'[^a-zA-Z0-9]+', val)
        parts = [p for p in parts if p]
        
        clean_val = ""
        if parts:
            # Preserve the case of the first part, capitalize the rest for camelCase
            clean_val = parts[0] + "".join(p.capitalize() for p in parts[1:])
            
        if clean_val != val:
            knob.setValue(clean_val)


    if k_name in ["showPanel", "selected", "subCategory", "ver", "versionSync"]:
        #refresh_menus(node, force_reload=False, apply_preset=False)
        # Force sync version and update file path when panel opens (e.g. after version up)
        try:
            handle_version_sync(node)
            cat = node.knob("category").value()
            filetype = node.knob("preset_file_type").value()
            apply_preset_from_gizmo(node, cat, filetype, mode="none")
        except Exception:
            pass
            
        _restore_tab_focus(node, node.knob("category"))
        return


    if k_name in ["category", "preset_file_type", "versionSync", "disable"]:
        category = node["category"].value()
        
        # Determine the update mode
        if k_name == "category":
            mode = "category"
        elif k_name == "preset_file_type":
            mode = "filetype"
        else:
            mode = "none"

        # Update preset_file_type list if category changes
        if k_name == "category":
            update_filetypes_for_category(node, category)
            
        # ALWAYS check and enforce version sync for any of these knobs
        handle_version_sync(node)
        
        filetype = node["preset_file_type"].value()
        
        apply_preset_from_gizmo(node, category, filetype, mode=mode)
        
        # Restore focus to the tab where the user was interacting
        _restore_tab_focus(node, node.knob("category"))


def export_normal_write(node):
    """Exports a clean Nuke Write node from the current Author node."""
    
    # Deselect all
    for n in nuke.selectedNodes():
        n.setSelected(False)
        
    # Create fresh clean Write node
    dst = nuke.nodes.Write()
    dst.setSelected(True)
    
    # Copy base knobs only from the Write class
    for k in list(dst.knobs().keys()):
        if k in ['xpos', 'ypos', 'name', 'label', 'icon', 'onCreate', 'knobChanged', 'onDestroy', 'updateUI', 'autolabel', 'selected']: 
            continue
            
        try:
            if node.knob(k):
                val = node.knob(k).value()
                
                # Only bake the actual file paths; copy other string/TCL knobs raw to avoid evaluation errors
                if k in ['file', 'proxy'] and node.knob(k).Class() in ['String_Knob', 'File_Knob']:
                    try:
                        eval_val = node.knob(k).evaluate()
                        if eval_val:
                            val = eval_val
                    except Exception:
                        pass
                        
                dst.knob(k).clearAnimated()
                dst.knob(k).setValue(val)
                dst.knob(k).setEnabled(True)
        except Exception:
            pass

    # Set position (xpos + 100, ypos - 100)
    try:
        x = int(node.xpos() + 100)
        y = int(node.ypos() - 100)
        dst.setXYpos(x, y)
    except Exception:
        pass
        
    # Connect input
    try:
        if node.inputs() > 0 and node.input(0):
            dst.setInput(0, node.input(0))
    except Exception:
        pass

