import os
import re
import sys
import nuke

# Add ThirdParty_Tools to sys.path so we can import fileseq
# pipeline_root = r'D:\ZebuFX_TD\PIPELINETOOLS\Nuke\CompTools'
# third_party = os.path.join(pipeline_root, 'ThirdParty_Tools')
# if third_party not in sys.path:
#     sys.path.append(third_party)

try:
    import fileseq
except ImportError:
    fileseq = None
    print("[Hammer] Failed to import fileseq!")

# Ensure zb_Internal_Tools is in sys.path so we can import Utils
_zb_tools = os.path.dirname(os.path.dirname(__file__))
if _zb_tools not in sys.path:
    sys.path.append(_zb_tools)

try:
    from Utils import zbPathResolver
except ImportError as e:
    zbPathResolver = None
    print(f"[Hammer] Failed to import zbPathResolver: {e}")

COLOR_BLACK = int('0x000000ff', 16)
COLOR_RED = int('0xff0000ff', 16)
COLOR_LIGHT_BLUE = int('0x139fffff', 16)

ALLOWED_EXTS = ['.exr', '.png', '.jpg', '.jpeg', '.dpx', '.abc', '.obj', '.fbx', '.mov', '.mp4', '.usd', '.usda', '.usdc', '.usdz']

def get_base_dir(pattern):
    """Finds the longest static base directory from a regex pattern."""
    parts = pattern.split('/')
    base_parts = []
    regex_chars = set('*?[]()|^$+{}')
    for part in parts:
        if any(c in regex_chars for c in part) or '\\d' in part or '\\w' in part:
            break
        base_parts.append(part)
    return '/'.join(base_parts)

def find_sequences_in_directory(dir_path):
    """Uses fileseq to find all valid sequences/files in a directory."""
    if not fileseq:
        return []
    
    found_seqs = []
    try:
        seqs = fileseq.findSequencesOnDisk(dir_path)
        SINGLE_FILE_EXTS = ['.mov', '.mp4', '.usd', '.usda', '.usdc', '.usdz', '.abc', '.obj', '.fbx']
        
        for seq in seqs:
            # Check if extension is allowed
            ext = seq.extension()
            if ext.lower() in ALLOWED_EXTS or ext.lower() == '':
                if ext.lower() in SINGLE_FILE_EXTS:
                    # These are single files, so we expand the fileseq sequence and add each exact file path
                    for frame_path in seq:
                        found_seqs.append(frame_path.replace('\\', '/'))
                else:
                    # formatting the sequence to Nuke format, e.g. render.%04d.exr
                    # fileseq handles this via format()
                    formatted_path = seq.format('{dirname}{basename}{padding}{extension}')
                    # fileseq padding output might be like @ or #, we want %0Nd
                    # but seq.format() has specific tokens. Let's just use the seq attributes.
                    dirname = seq.dirname()
                    basename = seq.basename()
                    ext = seq.extension()
                    
                    # fileseq padding can be empty for single files
                    pad = seq.padding()
                    if pad:
                        # Nuke specifically wants #### for 4-digit padding, not #
                        pad_length = seq.zfill()
                        pad_str = '#' * pad_length if pad_length > 0 else '#'
                                
                        try:
                            start_frame = seq.start()
                            end_frame = seq.end()
                            frame_range = " {}-{}".format(start_frame, end_frame)
                        except Exception:
                            frame_range = ""
                            
                        final_path = "{}{}{}{}{}".format(dirname, basename, pad_str, ext, frame_range)
                    else:
                        final_path = "{}{}{}".format(dirname, basename, ext)
                    
                    found_seqs.append(final_path.replace('\\', '/'))
    except Exception as e:
        print("[Hammer] Error reading fileseq in {}: {}".format(dir_path, e))
        
    return found_seqs

def find_matching_paths(base_dir, pattern, task=None, ignore_case=True):
    """Walks the base directory and returns paths matching the regex pattern."""
    matched_paths = []
    
    print("[Hammer] Compiling Regex:", pattern)
    try:
        flags = re.IGNORECASE if ignore_case else 0
        regex = re.compile(pattern, flags)
    except Exception as e:
        print("[Hammer] Invalid regex:", e)
        return []

    if not os.path.exists(base_dir):
        print("[Hammer] Base directory does not exist:", base_dir)
        return []

    print("[Hammer] Walking Base Dir:", base_dir)
    # We will collect all directories that match the regex or contain files that match
    matching_dirs = set()
    
    for root, dirs, files in os.walk(base_dir):
        if task and task.isCancelled():
            break
        root_normalized = root.replace('\\', '/')
        if task:
            task.setMessage("Scanning:\n" + root_normalized)
        
        
        # Check if directory path matches
        if regex.search(root_normalized):
            matching_dirs.add(root_normalized)
            
        # Check if any file matches (which means its parent dir is a target)
        for f in files:
            file_path = root_normalized + '/' + f
            if regex.search(file_path):
                matching_dirs.add(root_normalized)
                break

    print("[Hammer] Matching Directories Found:", len(matching_dirs))
    for d in matching_dirs:
        print("[Hammer] Matched Dir:", d)

    # Now use fileseq on matching directories
    total_dirs = len(matching_dirs)
    for i, d in enumerate(matching_dirs):
        if task and task.isCancelled():
            break
        if task:
            task.setProgress(int((float(i) / max(1, total_dirs)) * 100))
            task.setMessage("Parsing Sequences:\n" + d)
            
        seqs = find_sequences_in_directory(d)
        for seq in seqs:
            # Re-check the full sequence path against the regex to ensure we don't pick up siblings
            if regex.search(seq):
                matched_paths.append(seq)
            
    print("[Hammer] Total Sequences Found:", len(matched_paths))
    for p in matched_paths:
        print("[Hammer] Seq:", p)

    return matched_paths

def extract_versions(paths, node=None):
    """Extracts either the filename (if versioned) or the folder path up to the version."""
    versions = set()
    dir_v_regex = re.compile(r'(.*v\d+)', re.IGNORECASE)
    
    is_aov = False
    if node and 'nodeType' in node.knobs():
        is_aov = (node['nodeType'].value() == 'AOV')
    
    for p in paths:
        clean_p = p.split(' ')[0]
        if is_aov:
            # Version is only in folder path, list last two folders
            dir_path = os.path.dirname(clean_p)
            match = dir_v_regex.search(dir_path)
            if match:
                full_v_path = match.group(1) + '/'
                parts = [x for x in full_v_path.split('/') if x]
                if len(parts) >= 2:
                    short_path = parts[-2] + '/' + parts[-1] + '/'
                else:
                    short_path = full_v_path
                versions.add(short_path)
            else:
                # Fallback: If there is no version tag, just return the last two folders anyway
                parts = [x for x in dir_path.replace('\\', '/').split('/') if x]
                if len(parts) >= 2:
                    versions.add(parts[-2] + '/' + parts[-1] + '/')
                elif len(parts) == 1:
                    versions.add(parts[-1] + '/')
        else:
            basename = os.path.basename(clean_p)
            # Add all found files (this safely allows unversioned plates to be loaded)
            versions.add(basename)
                
    return sorted(list(versions), reverse=True)


def resolve_all_tokens(pattern, node):
    """Helper to resolve tokens including node knobs robustly."""
    if zbPathResolver:
        resolved = zbPathResolver.resolve_path(pattern)
    else:
        resolved = pattern
        
    for t in re.findall(r'\{([^}]+)\}', resolved):
        if t in node.knobs():
            resolved = resolved.replace('{' + t + '}', str(node[t].value()))
            
    return re.sub(r'/+', '/', resolved)


def fetch_versions(node):
    """Called by 'Fetch' button."""
    regx_val = node['regX'].value()
    if not regx_val:
        nuke.message("Please enter a regX pattern.")
        return
        
    task = nuke.ProgressTask("Hammer Fetch")
    task.setMessage("Initializing...")
    task.setProgress(0)

    print("--- Hammer Fetch Started ---")
    print("[Hammer] Original regX input:", regx_val)

    # Resolve tokens
    resolved_pattern = resolve_all_tokens(regx_val, node)

    print("[Hammer] Resolved Pattern:", resolved_pattern)

    base_dir = get_base_dir(resolved_pattern)
    print("[Hammer] Detected Base Dir:", base_dir)
    
    node_type = node['nodeType'].value() if 'nodeType' in node.knobs() else 'Read'
    
    ignore_case = True
    if 'ignoreCase' in node.knobs():
        ignore_case = node['ignoreCase'].value()
    
    task.setMessage("Finding matches on disk...")
    paths = find_matching_paths(base_dir, resolved_pattern, task, ignore_case)
    if task.isCancelled():
        return
        
    task.setMessage("Filtering by node type...")
    paths = filter_paths_by_type(paths, node_type)
    
    if node_type == 'AOV':
        aov_dirs = set()
        dir_v_regex = re.compile(r'(.*v\d+)', re.IGNORECASE)
        for p in paths:
            clean_p = p.split(' ')[0]
            dir_path = os.path.dirname(clean_p)
            match = dir_v_regex.search(dir_path)
            if match:
                aov_dirs.add(match.group(1) + '/')
        paths = list(aov_dirs)
    
    # Cache paths in a hidden knob to avoid rescanning disk during update
    if 'pathMap' in node.knobs():
        node['pathMap'].setValue(';;'.join(paths))
    
    task.setMessage("Extracting versions...")
    versions = extract_versions(paths, node)
    
    task.setProgress(100)

    print("[Hammer] Extracted Versions:", versions)

    current_val = node['verList'].value()

    if not versions:
        node['verList'].setValues(["------------------------------------------------------------------------------------------"])
        node['verList'].setValue("------------------------------------------------------------------------------------------")
        print("[Hammer] No versions found.")
    else:
        node['verList'].setValues(versions)
        if current_val in versions:
            node['verList'].setValue(current_val)
        else:
            # Try to select the latest by default if current selection is empty or invalid
            node['verList'].setValue(versions[0])

    # Update hammer node color
    input_node = node.input(0)
    if input_node:
        input_file = ""
        if 'file' in input_node.knobs():
            input_file = input_node['file'].value()
        
        if not input_file:
            node['tile_color'].setValue(COLOR_BLACK)
        else:
            v_regex = re.compile(r'(v\d+)')
            match = v_regex.search(input_file)
            if match and versions:
                current_v = match.group(1)
                
                # Extract bare vNNN strings from the complex dropdown items
                bare_versions = []
                for v in versions:
                    v_m = v_regex.search(v)
                    if v_m:
                        bare_versions.append(v_m.group(1))
                        
                if not bare_versions:
                    node['tile_color'].setValue(COLOR_BLACK)
                elif current_v not in bare_versions:
                    node['tile_color'].setValue(COLOR_BLACK)
                elif current_v == bare_versions[0]:
                    node['tile_color'].setValue(COLOR_LIGHT_BLUE)
                else:
                    node['tile_color'].setValue(COLOR_RED)
            else:
                node['tile_color'].setValue(COLOR_BLACK)
    else:
        node['tile_color'].setValue(COLOR_BLACK)

def filter_paths_by_type(paths, node_type):
    filtered = []
    usd_groups = {}
    usd_pref = {'.usd': 1, '.usda': 2, '.usdc': 3, '.usdz': 4}

    for p in paths:
        ext = os.path.splitext(p.split(' ')[0])[1].lower()
        if node_type == 'Retime':
            if ext == '.usda':
                filtered.append(p)
        elif node_type.lower() == 'usd':
            if ext in usd_pref:
                base = os.path.splitext(p.split(' ')[0])[0]
                if base not in usd_groups or usd_pref[ext] < usd_pref[os.path.splitext(usd_groups[base].split(' ')[0])[1].lower()]:
                    usd_groups[base] = p
        elif node_type in ['Cam', 'Geo']:
            if ext in ['.abc', '.fbx', '.obj']:
                filtered.append(p)
        elif node_type == 'AOV':
            # Must match prefix and strict 4-word descriptor where last word is a number
            pattern = r'(publish/lighting/renders|renders/preview|publish/lighting|renders/final)/[a-zA-Z0-9]+_[a-zA-Z0-9]+_[a-zA-Z0-9]+_\d+/[vV]\d+/?'
            if re.search(pattern, p, re.IGNORECASE):
                filtered.append(p)
        else: # Read
            if ext in ['.exr', '.png', '.jpg', '.jpeg', '.dpx', '.mov', '.mp4']:
                filtered.append(p)
                
    if node_type.lower() == 'usd':
        filtered.extend(usd_groups.values())
        
    return filtered

def update_asset(node):
    """Called by 'Update' button."""
    load_all = False
    if 'loadAll' in node.knobs():
        load_all = node['loadAll'].value()

    latest_only = False
    if 'latestOnly' in node.knobs():
        latest_only = node['latestOnly'].value()

    selected_ver = node['verList'].value()
    if not load_all:
        if not selected_ver or selected_ver == "------------------------------------------------------------------------------------------":
            return
        versions_to_load = [selected_ver]
    else:
        versions_to_load = [v for v in node['verList'].values() if v != "------------------------------------------------------------------------------------------"]
        if not versions_to_load:
            return

    if latest_only:
        groups = {}
        v_regex = re.compile(r'(?<![a-zA-Z])v\d+(?![a-zA-Z])', re.IGNORECASE)
        for v in versions_to_load:
            group_key = v_regex.sub('{V}', v)
            if group_key not in groups:
                groups[group_key] = []
            groups[group_key].append(v)
            
        filtered_versions = []
        def get_version_number(ver_str):
            matches = v_regex.findall(ver_str)
            if matches:
                return int(matches[-1][1:])
            return -1
            
        for key, v_list in groups.items():
            if '{V}' in key:
                latest = max(v_list, key=get_version_number)
                filtered_versions.append(latest)
            else:
                filtered_versions.append(v_list[0])
        versions_to_load = filtered_versions

    if load_all and len(versions_to_load) > 10:
        if not nuke.ask(f"Warning: Tool is attempting to create {len(versions_to_load)} imports.\n\nDo you want to continue?"):
            return

    node_type = node['nodeType'].value() if 'nodeType' in node.knobs() else 'Read'
    is_aov = (node_type == 'AOV')
    
    # Read cached paths from hidden knob to bypass slow disk scanning
    if 'pathMap' in node.knobs() and node['pathMap'].value():
        paths = node['pathMap'].value().split(';;')
    else:
        # Fallback if not fetched yet
        regx_val = node['regX'].value()
        resolved_pattern = resolve_all_tokens(regx_val, node)
        
        ignore_case = True
        if 'ignoreCase' in node.knobs():
            ignore_case = node['ignoreCase'].value()
        
        base_dir = get_base_dir(resolved_pattern)
        paths = find_matching_paths(base_dir, resolved_pattern, ignore_case=ignore_case)
        paths = filter_paths_by_type(paths, node_type)
        if node_type == 'AOV':
            aov_dirs = set()
            dir_v_regex = re.compile(r'(.*v\d+)', re.IGNORECASE)
            for p in paths:
                clean_p = p.split(' ')[0]
                dir_path = os.path.dirname(clean_p)
                match = dir_v_regex.search(dir_path)
                if match:
                    aov_dirs.add(match.group(1) + '/')
            paths = list(aov_dirs)
        
    parent_group = node.parent() if node.parent() else nuke.root()
    
    if is_aov:
        target_class = 'AOV_Alloy'
    elif node_type == 'Retime':
        target_class = 'Retime_Loader'
    elif node_type == 'Geo':
        target_class = 'ReadGeo2'
    elif node_type.lower() == 'usd':
        target_class = 'GeoImport'
    elif node_type == 'Cam':
        target_class = 'Camera3'
    else:
        target_class = 'Read'
    
    input_node = node.input(0)
    
    if load_all:
        node.setInput(0, None)
        base_x = node.xpos()
        base_y = node.ypos() - 150
    else:
        # Check if we need to replace the node entirely due to class mismatch
        if input_node and input_node.Class() != target_class:
            x_pos = input_node.xpos()
            y_pos = input_node.ypos()
            nuke.delete(input_node)
            input_node = None
        else:
            if input_node:
                x_pos = input_node.xpos()
                y_pos = input_node.ypos()
            else:
                x_pos = node.xpos()
                y_pos = node.ypos() - 150

    for i, ver in enumerate(versions_to_load):
        target_path = None
        for p in paths:
            if is_aov:
                parts = [x for x in p.split('/') if x]
                if len(parts) >= 2:
                    short_path = parts[-2] + '/' + parts[-1] + '/'
                else:
                    short_path = p
                    
                if short_path == ver:
                    target_path = p
                    break
            else:
                clean_p = p.split(' ')[0]
                regex = re.compile(r'[^/]+\.[a-zA-Z0-9]+$')
                match = regex.search(clean_p)
                if match and match.group(0) == ver:
                    target_path = p
                    break
                
        if not target_path:
            print("[Hammer] Could not find a path for version:", ver)
            continue
        
        target_path = target_path.replace('\\', '/')

        if not load_all and input_node:
            if 'file' in input_node.knobs():
                if is_aov:
                    input_node['file'].setValue(target_path)
                    if 'aovBuild' in input_node.knobs():
                        input_node['aovBuild'].execute()
                elif node_type == 'Retime':
                    input_node['file'].setValue(target_path.split(' ')[0])
                    if 'LoadRetime' in input_node.knobs():
                        input_node['LoadRetime'].execute()
                elif node_type == 'Geo':
                    if 'suppress_dialog' in input_node.knobs():
                        input_node['suppress_dialog'].setValue(True)
                    if 'read_from_file' in input_node.knobs():
                        input_node['read_from_file'].setValue(True)
                    input_node['file'].setValue(target_path.split(' ')[0])
                    if 'read_from_file' in input_node.knobs():
                        input_node['read_from_file'].setValue(False)
                elif node_type == 'Cam':
                    if 'suppress_dialog' in input_node.knobs():
                        input_node['suppress_dialog'].setValue(True)
                    if 'read_from_file' in input_node.knobs():
                        input_node['read_from_file'].setValue(True)
                    input_node['file'].setValue(target_path.split(' ')[0])
                    if 'read_from_file' in input_node.knobs():
                        input_node['read_from_file'].setValue(False)
                elif node_type.lower() == 'usd':
                    if 'suppress_dialog' in input_node.knobs():
                        input_node['suppress_dialog'].setValue(True)
                    if 'read_from_file' in input_node.knobs():
                        input_node['read_from_file'].setValue(True)
                    input_node['file'].setValue(target_path.split(' ')[0])
                    if 'read_from_file' in input_node.knobs():
                        input_node['read_from_file'].setValue(False)
                else: # Read
                    input_node['file'].fromUserText(target_path)
                print("[Hammer] Updated {} to {}".format(input_node.name(), target_path))
        else:
            with parent_group:
                for n in nuke.selectedNodes():
                    n['selected'].setValue(False)
                    
                try:
                    new_node = nuke.createNode(target_class, inpanel=False)
                except RuntimeError:
                    print("[Hammer] Warning: Could not create node class '{}'".format(target_class))
                    new_node = nuke.createNode("Read", inpanel=False)
                
                if load_all:
                    new_node.setXYpos(base_x + (i * 120), base_y)
                else:
                    new_node.setXYpos(x_pos, y_pos)
                    node.setInput(0, new_node)
                
                if 'file' in new_node.knobs():
                    if is_aov:
                        new_node['file'].setValue(target_path)
                        if 'aovBuild' in new_node.knobs():
                            new_node['aovBuild'].execute()
                    elif node_type == 'Retime':
                        new_node['file'].setValue(target_path)
                        if 'LoadRetime' in new_node.knobs():
                            new_node['LoadRetime'].execute()
                    elif node_type == 'Cam':
                        if 'suppress_dialog' in new_node.knobs():
                            new_node['suppress_dialog'].setValue(True)
                        if 'read_from_file' in new_node.knobs():
                            new_node['read_from_file'].setValue(True)
                        new_node['file'].setValue(target_path)
                        if 'read_from_file' in new_node.knobs():
                            new_node['read_from_file'].setValue(False)
                    elif node_type.lower() == 'usd':
                        if 'suppress_dialog' in new_node.knobs():
                            new_node['suppress_dialog'].setValue(True)
                        if 'read_from_file' in new_node.knobs():
                            new_node['read_from_file'].setValue(True)
                        new_node['file'].setValue(target_path)
                        if 'read_from_file' in new_node.knobs():
                            new_node['read_from_file'].setValue(False)
                    else:
                        new_node['file'].fromUserText(target_path)
                
                print("[Hammer] Created {} with {}".format(new_node.name(), target_path))
    
    # Update color without rescanning
    all_versions = node['verList'].values()
    if load_all:
        node['tile_color'].setValue(COLOR_BLACK)
    elif all_versions and selected_ver == all_versions[0]:
        node['tile_color'].setValue(COLOR_LIGHT_BLUE)
    else:
        node['tile_color'].setValue(COLOR_RED)

def fetch_and_update(node=None):
    if node is None:
        nodes = nuke.selectedNodes('Hammer')
        if not nodes:
            return
        node = nodes[0]
    fetch_versions(node)
    update_asset(node)
