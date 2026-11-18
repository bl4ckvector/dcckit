import nuke
import os
import json
import shutil
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed

# Add path for zbPathResolver
utils_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'Utils')
if utils_path not in sys.path:
    sys.path.append(utils_path)

import zbPathResolver

def get_presets_file():
    return os.path.join(os.path.dirname(__file__), "Ingest_Presets.json")

def get_presets():
    presets_file = get_presets_file()
    if not os.path.exists(presets_file):
        return {}
    with open(presets_file, 'r') as f:
        try:
            data = json.load(f)
            return data.get("Ingest_Presets", {})
        except ValueError:
            print("[Ingest_Helper] Error parsing JSON")
            return {}

def load_presets():
    node = nuke.thisNode()
    presets = get_presets()
    preset_keys = list(presets.keys())
    if preset_keys:
        node['To'].setValues(preset_keys)
        current_val = node['To'].value()
        if not current_val or current_val not in preset_keys:
            node['To'].setValue(preset_keys[0])
            
        tooltip_lines = []
        for k, v in presets.items():
            comment = v.get('Comment', '')
            if comment:
                tooltip_lines.append(f"{k}:\n{comment}")
        if tooltip_lines:
            node['To'].setTooltip("\n\n".join(tooltip_lines))

def format_subname(text):
    text = re.sub(r'[^a-zA-Z_ ]', '', str(text))
    parts = re.split(r'[_ ]+', text)
    parts = [p for p in parts if p]
    if not parts: return ""
    return "".join(p.capitalize() for p in parts)

def format_sublayer(text):
    text = re.sub(r'[^0-9]', '', str(text))
    if not text: return ""
    return f"{int(text):03d}"

def knob_changed():
    knob = nuke.thisKnob()
    node = nuke.thisNode()
    
    if knob.name() == 'subName':
        val = knob.value()
        new_val = format_subname(val)
        if new_val != val:
            knob.setValue(new_val)
            
    elif knob.name() == 'subLayer':
        val = knob.value()
        new_val = format_sublayer(val)
        if new_val != val:
            knob.setValue(new_val)
            
    if knob.name() == 'To':
        fetch_presets(preset_changed=True)
    elif knob.name() in ['inputChange', 'subType', 'subName', 'subLayer', 'folder', 'showPanel']:
        fetch_presets(preset_changed=False)

def update_dynamic_knobs(node, preset_changed=False):
    presets = get_presets()
    preset_data = presets.get(node['To'].value(), {})
    
    if 'subType' in preset_data:
        node['subType'].setEnabled(True)
        values = preset_data['subType']
        if isinstance(values, list):
            current_val = node['subType'].value()
            node['subType'].setValues(values)
            if not preset_changed and current_val in values:
                node['subType'].setValue(current_val)
    else:
        node['subType'].setEnabled(False)
        
    if 'subName' in preset_data:
        node['subName'].setEnabled(True)
        if preset_changed:
            val = preset_data['subName']
            if isinstance(val, str):
                node['subName'].setValue(format_subname(val))
    else:
        node['subName'].setEnabled(False)
        
    if 'subLayer' in preset_data:
        node['subLayer'].setEnabled(True)
        if preset_changed:
            val = preset_data['subLayer']
            if not isinstance(val, bool):
                node['subLayer'].setValue(format_sublayer(val))
    else:
        node['subLayer'].setEnabled(False)

def fetch_presets(preset_changed=False):
    node = nuke.thisNode()
    
    # 1. Update preset list and tooltips
    load_presets()
    update_dynamic_knobs(node, preset_changed=preset_changed)
    
    # 2. Get filename from input Read node
    input_node = node.input(0)
    if input_node and 'file' in input_node.knobs():
        val = input_node['file'].value()
        if val:
            node['sourceFile'].setValue(val)
            
    # 3. Update info
    update_info(node)

def get_latest_version(node, dest_template, folder_name_tmpl, file_name_tmpl):
    """Finds the latest existing version on disk or returns v001."""
    if 'version' in node.knobs():
        v = str(node['version'].value())
        if v:
            return zbPathResolver.format_version_string(v)
            
    latest_v = 0
    for v in range(1, 999):
        v_str = f"v{v:03d}"
        res_dest = zbPathResolver.resolve_path(dest_template, version=v_str)
        res_folder = zbPathResolver.resolve_path(folder_name_tmpl, version=v_str) if folder_name_tmpl else ""
        res_file = zbPathResolver.resolve_path(file_name_tmpl, version=v_str) if file_name_tmpl else ""
        
        t_dir = os.path.join(res_dest, res_folder) if res_folder else res_dest
        
        # Check if version exists in folder name
        if folder_name_tmpl and '{version}' in folder_name_tmpl:
            if os.path.exists(t_dir):
                latest_v = v
                continue
            else:
                break
                
        # Check if version exists in file name
        if file_name_tmpl and '{version}' in file_name_tmpl:
            if os.path.exists(t_dir):
                found = False
                for f in os.listdir(t_dir):
                    if f.startswith(res_file):
                        found = True
                        break
                if found:
                    latest_v = v
                    continue
                else:
                    break
            else:
                break
                
        # Check if version exists in destination path
        if '{version}' in dest_template:
            if os.path.exists(res_dest):
                latest_v = v
                continue
            else:
                break
                
        # If no version token is used anywhere, break to avoid infinite loop
        break

    if latest_v == 0:
        return "v001"
    else:
        return f"v{latest_v:03d}"

def update_info(node=None):
    if node is None:
        node = nuke.thisNode()
        
    # Get jobin context
    jobin = ""
    script_info = zbPathResolver.get_script_info()
    if script_info:
        jobin = script_info.get('fseq_fshot', '')
        
    if not jobin:
        show = os.environ.get('METAL_SHOW', '')
        seq = os.environ.get('METAL_SEQ', '')
        shot = os.environ.get('METAL_SHOT', '')
        if show and seq and shot:
            jobin = f"{show}_{seq}_{shot}"
            
    preset_name = node['To'].value()
    presets = get_presets()
    preset_data = presets.get(preset_name, {})
    
    dest = preset_data.get('destination', '')
    is_folder = bool(node['folder'].value())
    folder_name_tmpl = preset_data.get('foldName', '')
    file_name_tmpl = preset_data.get('fileName', '')
    
    if not dest:
        node['info'].setValue(f"Jobin: {jobin}\nDest: Not Defined")
        return
        
    # Relative destination
    rel_dest = dest.replace('{shotPath}', '')
    if rel_dest.startswith('/'):
        rel_dest = rel_dest[1:]
        
    # Get Original Info
    source_file = node['sourceFile'].value()
    source_file = source_file.replace('\\', '/').rstrip('/')
    
    src_dir, src_prefix, src_padding, src_ext = _parse_nuke_sequence(source_file)
    
    orig_name = ""
    if source_file:
        if is_folder:
            orig_name = os.path.basename(src_dir)
        else:
            orig_name = os.path.basename(source_file)
            
    # Resolve version
    version_str = get_latest_version(node, dest, folder_name_tmpl, file_name_tmpl)
        
    resolved_folder = ""
    if folder_name_tmpl:
        resolved_folder = zbPathResolver.resolve_path(folder_name_tmpl, version=version_str)
        
    resolved_file = ""
    if file_name_tmpl:
        resolved_file = zbPathResolver.resolve_path(file_name_tmpl, version=version_str)
        
    resolved_dest = zbPathResolver.resolve_path(dest, version=version_str)
        
    info_lines = []
    info_lines.append(f"Jobin: {jobin}")
    info_lines.append(f"Dest: {rel_dest}")
    
    # Check for unresolved tokens
    unresolved = set(re.findall(r'\{[^}]+\}', resolved_dest + resolved_folder + resolved_file))
    if unresolved:
        info_lines.append(f"WARNING: Unresolved tokens: {', '.join(unresolved)}")
    
    if orig_name:
        info_lines.append(f"Original: {orig_name}")
        
        if is_folder:
            orig_parent = orig_name
        else:
            orig_parent = os.path.basename(os.path.dirname(source_file)) if os.path.dirname(source_file) else ""
            
        target_folder = resolved_folder if resolved_folder else orig_parent
        
        full_target_dir = os.path.join(resolved_dest, target_folder).replace('\\', '/')
        exists_text = ' (Exists!)' if os.path.exists(full_target_dir) else ''
        
        folder_display = f"*{target_folder}*" if resolved_folder else target_folder
        
        if is_folder:
            info_lines.append(f"Target: {folder_display}{exists_text}")
            node['file'].setValue(full_target_dir)
        else:
            # Reconstruct sequence filename if needed
            target_file = os.path.basename(source_file)
            if resolved_file:
                if src_padding:
                    target_file = f"{resolved_file}.{src_padding}{src_ext}"
                else:
                    target_file = f"{resolved_file}{src_ext}"
            
            file_display = f"*{target_file}*" if resolved_file else target_file
            info_lines.append(f"Target: {folder_display}{exists_text} / {file_display}")
            
            node['file'].setValue(os.path.join(full_target_dir, target_file).replace('\\', '/'))
            
    node['info'].setValue("\n".join(info_lines))

def _parse_nuke_sequence(filepath):
    filepath = filepath.replace('\\', '/').rstrip('/')
    directory = os.path.dirname(filepath)
    filename = os.path.basename(filepath)
    
    match = re.search(r'(%0\dd)', filename)
    if match:
        padding_str = match.group(1)
        parts = filename.split(padding_str)
        return directory, parts[0], padding_str, parts[1] if len(parts)>1 else ""
        
    match = re.search(r'(#+)', filename)
    if match:
        padding_str = match.group(1)
        parts = filename.split(padding_str)
        return directory, parts[0], padding_str, parts[1] if len(parts)>1 else ""
        
    return directory, filename, "", ""

def _get_frame_range_from_dir(directory, prefix, ext):
    frames = []
    if not os.path.exists(directory):
        return frames
        
    for f in os.listdir(directory):
        if f.startswith(prefix) and f.endswith(ext):
            core = f[len(prefix):len(f)-len(ext)]
            if re.sub(r'\D', '', core): # Has digits
                frames.append(f)
    return frames

def ingest_files():
    node = nuke.thisNode()
    
    preset_name = node['To'].value()
    presets = get_presets()
    if preset_name not in presets:
        nuke.message("Invalid preset selected.")
        return
        
    preset_data = presets[preset_name]
    
    dest_template = preset_data.get('destination', '')
    folder_name_tmpl = preset_data.get('foldName', '')
    file_name_tmpl = preset_data.get('fileName', '')
    process_type = preset_data.get('type', 'copy')
    is_folder = bool(node['folder'].value())
    
    source_file = node['sourceFile'].value()
    source_file = source_file.replace('\\', '/').rstrip('/')
    
    if not source_file:
        nuke.message("No input file found! Please connect a Read node and hit Fetch.")
        return
        
    files_to_process = []
    src_dir, src_prefix, src_padding, src_ext = _parse_nuke_sequence(source_file)
    if not os.path.exists(src_dir):
        nuke.message(f"Source directory does not exist:\n{src_dir}")
        return
        
    if is_folder:
        for f in os.listdir(src_dir):
            if os.path.isfile(os.path.join(src_dir, f)):
                files_to_process.append(f)
    else:
        if src_padding:
            frames = _get_frame_range_from_dir(src_dir, src_prefix, src_ext)
            if not frames:
                nuke.message(f"No frames found matching sequence:\n{source_file}")
                return
            files_to_process = frames
        else:
            files_to_process = [src_prefix]
            
    # Resolve initial version
    version_str = get_latest_version(node, dest_template, folder_name_tmpl, file_name_tmpl)
            
    def get_tasks_for_version(v_str):
        res_dest = zbPathResolver.resolve_path(dest_template, version=v_str)
        res_folder = ""
        if folder_name_tmpl:
            res_folder = zbPathResolver.resolve_path(folder_name_tmpl, version=v_str)
        res_file = ""
        if file_name_tmpl:
            res_file = zbPathResolver.resolve_path(file_name_tmpl, version=v_str)
            
        if res_folder:
            t_dir = os.path.join(res_dest, res_folder)
        else:
            parent_folder = os.path.basename(src_dir)
            t_dir = os.path.join(res_dest, parent_folder)
            
        t_dir = t_dir.replace('\\', '/')
        
        tasks = []
        for f in files_to_process:
            src_p = os.path.join(src_dir, f).replace('\\', '/')
            t_name = f
            if res_file and f.startswith(src_prefix) and f.endswith(src_ext):
                core = f[len(src_prefix):len(f)-len(src_ext)]
                if src_padding:
                    t_name = f"{res_file}.{core}{src_ext}"
                else:
                    t_name = f"{res_file}{src_ext}"
            t_p = os.path.join(t_dir, t_name).replace('\\', '/')
            tasks.append((src_p, t_p))
        return tasks, t_dir
        
    process_tasks, target_dir = get_tasks_for_version(version_str)
    
    # Check for unresolved tokens before attempting to write!
    unresolved = set(re.findall(r'\{[^}]+\}', target_dir + (process_tasks[0][1] if process_tasks else "")))
    if unresolved:
        nuke.message(f"Cannot ingest! Unresolved tokens found in path: {', '.join(unresolved)}")
        return
    
    # Check for existing files
    existing_files = [tgt for src, tgt in process_tasks if os.path.exists(tgt)]
    if existing_files:
        if not nuke.ask(f"{len(existing_files)} files already exist in destination.\\nOverwrite?"):
            return
                
    if not os.path.exists(target_dir):
        try:
            os.makedirs(target_dir)
        except Exception as e:
            nuke.message(f"Failed to create target directory:\n{target_dir}\n{str(e)}")
            return
            
    # Prepare FileScript task
    file_script = node['fileScript'].value()
    if file_script and os.path.exists(file_script):
        try:
            script_dest = os.path.join(target_dir, os.path.basename(file_script)).replace('\\', '/')
            if os.path.exists(script_dest):
                os.remove(script_dest)
            shutil.copy2(file_script, script_dest)
        except Exception as e:
            print(f"[Ingest_Helper] Failed to copy fileScript: {e}")

    task = nuke.ProgressTask("Ingesting Files")
    task.setMessage("Starting...")
    
    total_files = len(process_tasks)
    success_count = 0
    fail_count = 0
    CREATE_NO_WINDOW = 0x08000000
    
    cancel_flag = False
    
    def process_file_task(src, tgt, ptype):
        if cancel_flag: return False
        try:
            if os.path.exists(tgt):
                os.remove(tgt)
                
            if ptype == "move":
                shutil.move(src, tgt)
            elif ptype == "hardLink":
                cmd = f'cmd.exe /c mklink /H "{os.path.normpath(tgt)}" "{os.path.normpath(src)}"'
                subprocess.check_call(cmd, shell=True, creationflags=CREATE_NO_WINDOW)
            else:
                shutil.copy2(src, tgt)
            return True
        except Exception as e:
            print(f"[Ingest_Helper] Error processing {src}: {e}")
            return False

    with ThreadPoolExecutor(max_workers=8) as executor:
        futures = {executor.submit(process_file_task, src, tgt, process_type): src for src, tgt in process_tasks}
        
        for i, future in enumerate(as_completed(futures)):
            if task.isCancelled():
                cancel_flag = True
                break
                
            res = future.result()
            if res:
                success_count += 1
            else:
                fail_count += 1
                
            task.setProgress(int(float(i + 1) / total_files * 100))
            task.setMessage(f"Processed {i + 1} of {total_files}")
            
    task.setProgress(100)
    
    if cancel_flag:
        nuke.message(f"Ingest cancelled!\nSuccess: {success_count} | Failed: {fail_count} | Skipped: {total_files - success_count - fail_count}")
    elif fail_count > 0:
        nuke.message(f"Ingest completed with errors.\nSuccessfully processed {success_count} files.\nFailed to process {fail_count} files.\nCheck script editor for details.")
    else:
        nuke.message(f"Ingest complete!\nSuccessfully processed {success_count} files.")
