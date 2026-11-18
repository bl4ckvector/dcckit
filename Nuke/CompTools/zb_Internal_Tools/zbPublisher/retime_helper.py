import nuke
import os
import getpass
import datetime
import json
import math
from bisect import bisect_right

try:
    from PySide6 import QtWidgets
except ImportError:
    try:
        from PySide2 import QtWidgets
    except ImportError:
        QtWidgets = None

# --- JSON Export Logic Helpers ---
def _check_increasing(values, label):
    for i in range(1, len(values)):
        if values[i] <= values[i - 1]:
            raise ValueError(f'{label} must be strictly increasing, but sample {i} goes {values[i - 1]} -> {values[i]}')

class LinearMap(object):
    def __init__(self, xs, ys):
        self.xs = list(xs)
        self.ys = list(ys)

    def __call__(self, x):
        xs, ys = self.xs, self.ys
        i = bisect_right(xs, x)
        i = max(1, min(i, len(xs) - 1))
        x0, x1 = xs[i - 1], xs[i]
        y0, y1 = ys[i - 1], ys[i]
        if x1 == x0:
            return y0
        return y0 + (x - x0) * (y1 - y0) / (x1 - x0)

def build_warp(retime, work):
    _check_increasing(retime['frames'], 'retime plate frames')
    _check_increasing(work['frames'], 'work plate frames')
    _check_increasing(work['sources'], 'work plate source times')

    retime_map = LinearMap(retime['frames'], retime['sources'])
    work_inverse = LinearMap(work['sources'], work['frames'])

    start = int(round(retime['frames'][0]))
    end = int(round(retime['frames'][-1]))

    warnings_list = []
    mapping = []
    mapping_original = []
    for frame in range(start, end + 1):
        original = retime_map(frame)
        work_frame = work_inverse(original)
        if original < work['sources'][0] - 1e-6 or original > work['sources'][-1] + 1e-6:
            warnings_list.append(
                f'final frame {frame} needs original frame {original:.3f}, outside the work plate '
                f'coverage ({work["sources"][0]:.0f}-{work["sources"][-1]:.0f}); extrapolated to work frame {work_frame:.4f}')
        mapping.append((frame, work_frame))
        mapping_original.append((frame, original))

    slopes = [mapping[i + 1][1] - mapping[i][1] for i in range(len(mapping) - 1)]
    holds = sum(1 for slope in slopes if abs(slope) < 1e-9)
    reverses = sum(1 for slope in slopes if slope < -1e-9)
    if holds:
        warnings_list.append(f'{holds} freeze-frame step(s) in the retime (flat holds in the warp)')
    if reverses:
        warnings_list.append(f'{reverses} reversed step(s) in the retime (animation plays backwards there)')
    segments = []
    seg_start = 0
    for i in range(1, len(slopes) + 1):
        if i == len(slopes) or abs(slopes[i] - slopes[seg_start]) > 1e-6:
            segments.append({
                'final': [mapping[seg_start][0], mapping[i][0]],
                'work': [round(mapping[seg_start][1], 6), round(mapping[i][1], 6)],
                'workFramesPerFinalFrame': round(slopes[seg_start], 6),
            })
            seg_start = i

    def _sample_step(per_frame_deltas):
        if not per_frame_deltas:
            return 1.0
        peak = max(abs(delta) for delta in per_frame_deltas)
        if peak <= 1.0 + 1e-9:
            return 1.0
        return max(0.25, 1.0 / int(math.ceil(peak)))

    max_speed = max([abs(slope) for slope in slopes]) if slopes else 0.0
    min_speed = min([slope for slope in slopes]) if slopes else 0.0
    sample_by = _sample_step(slopes)
    original_slopes = [mapping_original[i + 1][1] - mapping_original[i][1]
                       for i in range(len(mapping_original) - 1)]
    sample_by_original = _sample_step(original_slopes)

    return {
        'meta': {
            'retimeCurve': retime['path'],
            'retimeNode': retime['sourceNode'],
            '24fpsNode': work['sourceNode'],
            'warnings': warnings_list,
        },
        'fps': retime['fps'],
        'final': {'start': float(start), 'end': float(end), 'frames': len(mapping)},
        'work': {'start': work['frames'][0], 'end': work['frames'][-1]},
        'original': {
            'retimeRange': [retime['sources'][0], retime['sources'][-1]],
            'workRange': [work['sources'][0], work['sources'][-1]],
        },
        'speeds': {'min': round(min_speed, 6), 'max': round(max_speed, 6)},
        'recommendedSampleBy': sample_by,
        'recommendedSampleByOriginal': sample_by_original,
        'segments': segments,
        'mapping': [[frame, round(work_frame, 6)] for frame, work_frame in mapping],
        'mappingOriginal': [[frame, round(original, 6)] for frame, original in mapping_original],
    }
# --- End JSON Export Logic ---

def get_top_node(node):
    """
    Recursively find the top node.
    """
    if node is None:
        return None
    
    current = node
    while current.inputs() > 0 and current.input(0) is not None:
        current = current.input(0)
    return current

def get_all_upstream_timewarps(node, found=None):
    """
    Find all TimeWarp nodes in the upstream tree.
    """
    if found is None:
        found = []
    if node is None:
        return found
        
    if node.Class() == "TimeWarp":
        if node not in found:
            found.append(node)
            
    for i in range(node.inputs()):
        in_node = node.input(i)
        if in_node is not None:
            get_all_upstream_timewarps(in_node, found)
    return found

def get_export_context():
    """Returns show, sequence, shot from environment variables or Nuke context."""
    show = os.environ.get("METAL_SHOW", "")
    seq = os.environ.get("METAL_SEQ", "")
    shot = os.environ.get("METAL_SHOT", "")
    
    if not (show and seq and shot):
        nuke_context = os.environ.get("NUKE_SHOT_CONTEXT", "")
        parts = [p for p in nuke_context.split("/") if p]
        if len(parts) >= 3:
            show = show or parts[0]
            seq = seq or parts[1]
            shot = shot or parts[2]
            
    show = show or os.environ.get("SHOW", "") or os.environ.get("PROJECT", "unknown_show")
    seq = seq or os.environ.get("SEQ", "") or os.environ.get("SEQUENCE", "unknown_seq")
    shot = shot or os.environ.get("SHOT", "") or "unknown_shot"
    
    return show, seq, shot

def get_retime_publish_path(version_num):
    """Returns the formatted export path for a specific version number."""
    show, seq, shot = get_export_context()
    return f"Q:/METAL/projects/{show}/Production/Shots/{seq}/{shot}/comp/release/retime_data/{seq}_{shot}_v{version_num:03d}.json"

def get_latest_publish(max_versions=9):
    """
    Checks versions from v001 to v005 and returns (latest_version_num, latest_path).
    If no file exists, returns (0, None).
    """
    latest_ver = 0
    latest_path = None
    for v in range(1, max_versions + 1):
        path = get_retime_publish_path(v)
        if os.path.exists(path):
            latest_ver = v
            latest_path = path
    return latest_ver, latest_path

def compare_retime_curve_with_json(json_path, tw_node, first_frame, last_frame):
    """
    Compares the lookup curve of tw_node against the retimeCurve in json_path.
    Returns True if the curve data is identical, False otherwise.
    """
    try:
        if not os.path.exists(json_path):
            return False
            
        with open(json_path, 'r') as f:
            data = json.load(f)
            
        json_first = int(data['final']['start'])
        json_last = int(data['final']['end'])
        
        if json_first != first_frame or json_last != last_frame:
            return False
            
        mapping_original = data.get('mappingOriginal', [])
        mapping_dict = {int(item[0]): item[1] for item in mapping_original}
        
        for f in range(first_frame, last_frame + 1):
            val_json = mapping_dict.get(f)
            val_tw = tw_node["lookup"].getValueAt(f)
            if val_json is None or abs(float(val_json) - float(val_tw)) > 1e-4:
                return False
                
        return True
    except Exception as e:
        print(f"[retime_helper] Error comparing curve with JSON: {e}")
        return False

def show_version_dialog(latest_ver, next_ver):
    """
    Shows a dialog with options: Version Up, Overwrite, and Cancel.
    Returns: 'version_up', 'overwrite', or 'cancel'
    """
    if QtWidgets and nuke.GUI:
        parent = QtWidgets.QApplication.activeWindow()
        msg_box = QtWidgets.QMessageBox(parent)
        msg_box.setWindowTitle("Publish Retime")
        msg_box.setIcon(QtWidgets.QMessageBox.Question)
        msg_box.setText(f"The retime curve has changed compared to v{latest_ver:03d}.\n\nWhat would you like to do?")
        
        version_up_btn = msg_box.addButton(f"Version Up (v{next_ver:03d})", QtWidgets.QMessageBox.ActionRole)
        overwrite_btn = msg_box.addButton(f"Overwrite (v{latest_ver:03d})", QtWidgets.QMessageBox.ActionRole)
        cancel_btn = msg_box.addButton("Cancel", QtWidgets.QMessageBox.RejectRole)
        
        msg_box.exec_()
        
        clicked = msg_box.clickedButton()
        if clicked == version_up_btn:
            return "version_up"
        elif clicked == overwrite_btn:
            return "overwrite"
        else:
            return "cancel"
    else:
        res = nuke.ask(f"Curve changed from v{latest_ver:03d}.\nClick 'Yes' to Version Up (v{next_ver:03d})\nClick 'No' to Overwrite (v{latest_ver:03d})")
        return "version_up" if res else "overwrite"

def fetch_info():
    """
    Collects information from input connections and displays as text in the info knob.
    Autofills frame range and fps, validates the timewarp curve, checks for blockers/moderates.
    """
    node = nuke.thisNode()
    
    # disable publish button by default on every fetch
    node["publishRetime"].setEnabled(False)
    
    try:
        first = int(nuke.root()["first_frame"].value())
        last  = int(nuke.root()["last_frame"].value())
        fps   = nuke.root()["fps"].value()
        
        node["first"].setValue(first)
        node["last"].setValue(last)
        node["fps"].setValue(fps)
    except Exception:
        # Default fallbacks if root doesn't have these knobs
        first = int(node["first"].value())
        last  = int(node["last"].value())
        fps   = node["fps"].value()
    
    info_lines = []
    blockers = []
    moderates = []
    
    # The gizmo has 4 inputs: TimeWarp (0), TimeWarp_24fps (1), Retimed_Plate (2), EditRef (3)
    input_names = ["TimeWarp", "TimeWarp_24fps", "Retimed_Plate", "EditRef"]
    
    # Check if script is saved
    script_path = nuke.root().name()
    if not script_path or script_path == 'Root':
        blockers.append("Script is not saved.")
    
    for i in range(4):
        try:
            in_node = node.input(i)
        except ValueError:
            in_node = None
            
        input_name = input_names[i]
        
        if in_node is None:
            if i == 0 or i == 1:
                blockers.append(f"Input '{input_name}' is not connected.")
            else:
                moderates.append(f"Input '{input_name}' is not connected.")
            info_lines.append(f"<b>{input_name}</b>: Not connected")
            continue
            
        top_node = get_top_node(in_node)
        top_filename = ""
        top_basename = ""
        is_top_read = False
        
        if top_node and top_node.Class() == "Read":
            top_filename = top_node["file"].getValue()
            top_basename = os.path.basename(top_filename)
            is_top_read = True
        else:
            top_basename = top_node.name() if top_node else "Unknown"
            
        if i == 0:
            if not is_top_read:
                blockers.append("Retime input top node is not a Read node.")
                
            timewarps = get_all_upstream_timewarps(in_node)
            tw_name = ""
            
            if len(timewarps) == 0:
                blockers.append("No TimeWarp node found in upstream of retime input.")
                tw_name = "Not Found"
            elif len(timewarps) > 1:
                blockers.append(f"Found {len(timewarps)} TimeWarp nodes. Only one is allowed.")
                tw_name = ", ".join([tw.name() for tw in timewarps])
            else:
                tw_name = timewarps[0].name()
                
            info_lines.append(f"<b>{input_name}</b>: {tw_name}")
            info_lines.append(f"  {top_basename}")
            
            if len(timewarps) == 1:
                tw = timewarps[0]
                
                with node:
                    text_node = nuke.toNode("TextOriginal")
                    if text_node:
                        text_node["message"].setValue(f"Original: [value {tw.name()}.lookup]")
                        
                if tw["lookup"].isAnimated():
                    anim = tw["lookup"].animation(0)
                    if anim:
                        missing_keys = 0
                        is_ascending = True
                        prev_val = None
                        
                        for f in range(first, last + 1):
                            if not tw["lookup"].isKeyAt(f):
                                missing_keys += 1
                                
                            val = tw["lookup"].getValueAt(f)
                            if prev_val is not None and val < prev_val:
                                is_ascending = False
                            prev_val = val
                            
                        if missing_keys > 0:
                            blockers.append(f"Missing keyframes on {missing_keys} frame(s) inside range.")
                        
                        if not is_ascending:
                            blockers.append("Retime curve is not strictly ascending.")
                else:
                    blockers.append("No animation found on TimeWarp lookup knob.")
        elif i == 1:
            if not is_top_read:
                moderates.append(f"Top node for '{input_name}' is not a Read node.")
            tw24_nodes = get_all_upstream_timewarps(in_node)
            tw_name = ""
            if len(tw24_nodes) == 0:
                blockers.append("No TimeWarp node found in upstream of 24fps input.")
                tw_name = "Not Found"
            elif len(tw24_nodes) > 1:
                blockers.append(f"Found {len(tw24_nodes)} TimeWarp nodes in 24fps input. Only one is allowed.")
                tw_name = ", ".join([tw.name() for tw in tw24_nodes])
            else:
                tw24 = tw24_nodes[0]
                tw_name = tw24.name()
                anim24 = tw24["lookup"].animation(0)
                if anim24:
                    keys24 = anim24.keys()
                    if len(keys24) < 3:
                        blockers.append("24fps input must have a minimum of 3 keyframes.")
                    else:
                        if int(keys24[0].x) != first:
                            blockers.append(f"24fps keyframes must start from the first frame ({first}).")
                        
                        consecutive = True
                        for k_idx in range(1, len(keys24)):
                            if int(keys24[k_idx].x) != int(keys24[k_idx-1].x) + 1:
                                consecutive = False
                                break
                        if not consecutive:
                            blockers.append("24fps keyframes must have no gaps between them.")
                else:
                    blockers.append("No animation found on 24fps TimeWarp lookup knob.")
            
            info_lines.append(f"<b>{input_name}</b>: {tw_name}")
            info_lines.append(f"  {top_basename}")
        else:
            if not is_top_read:
                moderates.append(f"Top node for '{input_name}' is not a Read node.")
            
            info_lines.append(f"<b>{input_name}</b>:")
            info_lines.append(f"  {top_basename}")
            
    # Format the final text
    final_text = "<br>".join(info_lines) + "<br><br>"
    
    if blockers:
        final_text += "<font color='red'><b>--- BLOCKERS ---</b></font><br>"
        for b in blockers:
            final_text += f"<font color='red'>• {b}</font><br>"
        final_text += "<br>"
        
    if moderates:
        final_text += "<font color='orange'><b>--- MODERATE ---</b></font><br>"
        for m in moderates:
            final_text += f"<font color='orange'>• {m}</font><br>"
        final_text += "<br>"
        
    if not blockers:
        show, seq, shot = get_export_context()
        context_str = f"{show}-{seq}-{shot}" if show and seq and shot else "Unknown"
        
        latest_ver = 0
        target_ver = 1
        is_same = False
        try:
            latest_ver, latest_path = get_latest_publish(max_versions=9)
            if latest_path and os.path.exists(latest_path):
                tw_nodes = get_all_upstream_timewarps(node.input(0))
                if len(tw_nodes) == 1:
                    tw = tw_nodes[0]
                    is_same = compare_retime_curve_with_json(latest_path, tw, first, last)
                    if is_same:
                        final_text += f"<font color='orange'><b>File exists with same retime data (v{latest_ver:03d})</b></font><br>"
                    else:
                        final_text += f"<font color='#00ffff'><b>Retime curve modified from existing v{latest_ver:03d}</b></font><br>"
        except Exception as e:
            print(f"[retime_helper] Error checking publish status: {e}")
            
        if latest_ver > 0:
            if is_same or latest_ver >= 5:
                target_ver = latest_ver
            else:
                target_ver = latest_ver + 1
                
        json_filename = f"{seq}_{shot}_v{target_ver:03d}.json"
        
        final_text += f"<b>Context:</b> {context_str}<br>"
        final_text += f"<b>File:</b> {json_filename}<br><br>"
        final_text += "<font color='#00ff00'><b>Ready to Publish</b></font>"
        # Unlock publish button
        node["publishRetime"].setEnabled(True)
        
    node["info"].setValue(final_text)

def publish_retime():
    """
    Collects upstream nodes on retime inputs, gets timewarps and topnode file paths,
    writes a custom JSON warp file.
    """
    node = nuke.thisNode()
    
    in_node = node.input(0)
    if in_node is None:
        raise RuntimeError("Retime input is not connected.")
        
    timewarps = get_all_upstream_timewarps(in_node)
    if len(timewarps) != 1:
        raise RuntimeError("Must have exactly one TimeWarp node.")
    tw = timewarps[0]
        
    try:
        first = int(node["first"].value())
        last  = int(node["last"].value())
        fps   = node["fps"].value()
    except Exception:
        first = 1
        last = 100
        fps = 24.0

    latest_ver, latest_path = get_latest_publish(max_versions=9)
    
    if latest_ver == 0 or latest_path is None:
        target_ver = 1
    else:
        is_same = compare_retime_curve_with_json(latest_path, tw, first, last)
        if is_same:
            if not nuke.ask(f"File v{latest_ver:03d} already exists with the exact same retime data.\n\nDo you want to overwrite v{latest_ver:03d}?"):
                return
            target_ver = latest_ver
        else:
            if latest_ver < 5:
                next_ver = latest_ver + 1
                action = show_version_dialog(latest_ver, next_ver)
                if action == "version_up":
                    target_ver = next_ver
                elif action == "overwrite":
                    target_ver = latest_ver
                else:
                    return
            else:
                if not nuke.ask("The retime curve has changed, but the maximum prepared version (v005) exists.\n\nDo you want to OVERWRITE v005?"):
                    return
                target_ver = latest_ver

    out_path = get_retime_publish_path(target_ver)
    out_dir = os.path.dirname(out_path)
    if not os.path.exists(out_dir):
        try:
            os.makedirs(out_dir)
        except Exception as e:
            raise RuntimeError(f"Failed to create directory: {out_dir}\nError: {e}")
            
    if os.path.exists(out_path):
        try:
            os.remove(out_path)
        except OSError:
            pass
            
    # --- Generate JSON directly ---
    retime_frames = []
    retime_sources = []
    for f in range(first, last + 1):
        retime_frames.append(float(f))
        retime_sources.append(tw["lookup"].getValueAt(f))
    retime_data = {
        'path': out_path,
        'start': float(first),
        'end': float(last),
        'fps': float(fps),
        'sourceNode': tw.name(),
        'frames': retime_frames,
        'sources': retime_sources,
    }
    
    tw24_node = node.input(1)
    if tw24_node is None:
        raise RuntimeError("TimeWarp_24fps input is not connected.")
    tw24_list = get_all_upstream_timewarps(tw24_node)
    if not tw24_list:
        raise RuntimeError("No TimeWarp node found in upstream of 24fps input.")
    tw24 = tw24_list[0]
    
    work_frames = []
    work_sources = []
    anim = tw24["lookup"].animation(0)
    keys24 = anim.keys()
    work_first = int(keys24[0].x)
    work_last = int(keys24[-1].x)
    for f in range(work_first, work_last + 1):
        work_frames.append(float(f))
        work_sources.append(tw24["lookup"].getValueAt(f))
        
    work = {
        'path': 'TimeWarp_24fps',
        'start': work_frames[0],
        'end': work_frames[-1],
        'fps': float(fps),
        'sourceNode': tw24.name(),
        'frames': work_frames,
        'sources': work_sources,
    }
        
    try:
        json_data = build_warp(retime_data, work)
        

        script_path = nuke.root().name()
        if not script_path or script_path == 'Root':
            script_path = "unsaved"
        json_data['meta']['scriptPath'] = script_path
        
        try:
            current_user = getpass.getuser()
        except Exception:
            current_user = os.environ.get("USERNAME", "unknown")
        json_data['meta']['username'] = current_user
        json_data['meta']['publishTime'] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        for i in range(4):
            try:
                cur_in_node = node.input(i)
            except ValueError:
                cur_in_node = None
                
            top_filename = ""
            if cur_in_node is not None:
                top_node = get_top_node(cur_in_node)
                if top_node and top_node.Class() == "Read":
                    top_filename = top_node["file"].getValue()
                    
            if i == 0:
                if top_filename: json_data['meta']['sourceFile'] = top_filename
            elif i == 2:
                json_data['meta']['retimedPlateFile'] = top_filename
            elif i == 3:
                json_data['meta']['editRefFile'] = top_filename
                
        if "firstFrame" in tw24.knobs():
            json_data['meta']['info24fps_firstFrame'] = tw24["firstFrame"].value()
        if "lastFrame" in tw24.knobs():
            json_data['meta']['info24fps_lastFrame'] = tw24["lastFrame"].value()
        if "InputFPS" in tw24.knobs():
            json_data['meta']['info24fps_inputFPS'] = tw24["InputFPS"].value()
        if "speed" in tw24.knobs():
            json_data['meta']['info24fps_speed'] = tw24["speed"].value()
                
        with open(out_path, 'w') as handle:
            json.dump(json_data, handle, indent=2)
        print("Written to:", out_path)
        
        # --- TEMP BACKWARD COMPATIBILITY: export to <shot>/retime/retime_warp.json ---
        try:
            show, seq, shot = get_export_context()
            temp_path = f"Q:/METAL/projects/{show}/Production/Shots/{seq}/{shot}/retime/retime_warp.json"
            temp_dir = os.path.dirname(temp_path)
            if not os.path.exists(temp_dir):
                os.makedirs(temp_dir)
            with open(temp_path, 'w') as handle:
                json.dump(json_data, handle, indent=2)
            print("Written temp JSON to:", temp_path)
        except Exception as e:
            print(f"Backward compatibility export failed: {e}")
        # -----------------------------------------------------------------------------
    except Exception as e:
        raise RuntimeError(f"Error generating JSON: {e}")
    
    # Update info text
    current_info = node["info"].value()
    ready_text = "<font color='#00ff00'><b>Ready to Publish</b></font>"
    published_text = f"<font color='#00ff00'><b>Published</b></font><br>{out_path}"
    
    if ready_text in current_info:
        node["info"].setValue(current_info.replace(ready_text, published_text))
    else:
        node["info"].setValue(current_info + f"<br><br>{published_text}")

def load_retime():
    node = nuke.thisNode()
    file_path = node['file'].value()
    
    if not file_path:
        nuke.message("Please select a JSON file first.")
        return
        
    if not os.path.exists(file_path):
        nuke.message(f"File does not exist: {file_path}")
        return
        
    meta = {}
    if file_path.endswith('.usda'):
        try:
            import re
            with open(file_path, 'r') as f:
                text = f.read()
            match = re.search(r'sourceTime\.timeSamples\s*=\s*\{(.*?)\}', text, re.S)
            if not match:
                raise ValueError("No sourceTime.timeSamples block found in USDA")
                
            _FLOAT = r'[-+]?[0-9]*\.?[0-9]+(?:[eE][-+]?[0-9]+)?'
            samples = []
            for frame_str, source_str in re.findall(rf'({_FLOAT})\s*:\s*({_FLOAT})', match.group(1)):
                samples.append((float(frame_str), float(source_str)))
            samples.sort(key=lambda pair: pair[0])
            
            first = int(samples[0][0])
            last = int(samples[-1][0])
            fps_match = re.search(rf'\bframesPerSecond\s*=\s*({_FLOAT})', text)
            fps = float(fps_match.group(1)) if fps_match else 24.0
            
            frames = [item[0] for item in samples]
            sources = [item[1] for item in samples]
            
            pt_match = re.search(r'string\s+publishTime\s*=\s*"([^"]*)"', text)
            if pt_match: meta["publishTime"] = pt_match.group(1)
            un_match = re.search(r'string\s+username\s*=\s*"([^"]*)"', text)
            if un_match: meta["username"] = un_match.group(1)
            meta["sourceFile"] = os.path.basename(file_path)
            
        except Exception as e:
            nuke.message(f"Failed to parse USDA file:\n{e}")
            return
    else:
        try:
            with open(file_path, 'r') as f:
                data = json.load(f)
        except Exception as e:
            nuke.message(f"Failed to open JSON file:\n{e}")
            return
            
        first = int(data['final']['start'])
        last = int(data['final']['end'])
        fps = float(data['fps'])
        
        mapping_original = data.get('mappingOriginal', [])
        if not mapping_original:
            nuke.message("No mappingOriginal data found in JSON.")
            return
            
        frames = [item[0] for item in mapping_original]
        sources = [item[1] for item in mapping_original]
        meta = data.get("meta", {})
    
    lookup_knob = node['LookUp']
    lookup_knob.clearAnimated()
    lookup_knob.setAnimated()
    
    reverse_lookup_knob = node['reverseLookup']
    reverse_lookup_knob.clearAnimated()
    reverse_lookup_knob.setAnimated()
    
    has_float = False
    for f, val in zip(frames, sources):
        if val is not None:
            lookup_knob.setValueAt(val, int(f))
            reverse_lookup_knob.setValueAt(int(f), val)
            if abs(float(val) - round(float(val))) > 1e-4:
                has_float = True
                
    node['exportTimewarp'].setEnabled(not has_float)
            
    # Set key interpolation
    lookup_anim = lookup_knob.animation(0)
    if lookup_anim:
        for key in lookup_anim.keys():
            key.interpolation = nuke.LINEAR
            
    reverse_anim = reverse_lookup_knob.animation(0)
    if reverse_anim:
        for key in reverse_anim.keys():
            key.interpolation = nuke.CONSTANT

    lookup_knob.setRange(first, last)
    reverse_lookup_knob.setRange(first, last)
        
    publish_time = meta.get("publishTime", "Unknown")
    username = meta.get("username", "Unknown")

    info_lines = []
    info_lines.append("")
    info_lines.append(f"<b>Frame Range</b>: {first} - {last}          |          <b>FPS</b>: {fps}")
    info_lines.append(f"<b>Published by : </b>: {username} on {publish_time}")
    info_lines.append("")
    info_lines.append("<b>Inputs:</b>")
    
    for key in ["sourceFile", "retimedPlateFile", "editRefFile"]:
        path = meta.get(key, "")
        if path:
            basename = os.path.basename(path)
            display_name = key.replace("File", "").capitalize()
            if key == "sourceFile": display_name = "TimeWarp Input"
            elif key == "editRefFile": display_name = "EditRef"
            elif key == "retimedPlateFile": display_name = "Retimed Plate"
            info_lines.append(f"  <b>{display_name}</b>: {basename}")
            
    node['info'].setValue("<br>".join(info_lines))
    
    clean_name = os.path.splitext(os.path.basename(file_path))[0]
    new_autolabel = f"'\\n'.join([nuke.thisNode().name(), '{clean_name}'])"
    node['autolabel'].setValue(new_autolabel)

def autoload_retime():
    node = nuke.thisNode()
    latest_ver, latest_path = get_latest_publish(max_versions=9)
    
    if latest_path and os.path.exists(latest_path):
        node['file'].setValue(latest_path)
        load_retime()
    else:
        # --- TEMP BACKWARD COMPATIBILITY: fallback to USDA ---
        show, seq, shot = get_export_context()
        usda_latest = None
        for v in range(1, 15):
            usda_path = f"Q:/METAL/projects/{show}/Production/Shots/{seq}/{shot}/publish/comp/Retime/{seq}_{shot}_v{v:03d}.usda"
            if os.path.exists(usda_path):
                usda_latest = usda_path
                
        if usda_latest:
            node['file'].setValue(usda_latest)
            load_retime()
            return
        # -----------------------------------------------------

        node['info'].setValue("<font color='red'><b>No published retime found for current context.</b></font>")
        print("[retime_helper] Autoload: No published retime found for current context.")

def export_node(node_type):
    loader_node = nuke.thisNode()
    
    try:
        is_reverse = loader_node['reverse'].value()
    except NameError:
        is_reverse = False
        
    knob_name = 'reverseLookup' if is_reverse else 'LookUp'
    lookup_knob = loader_node[knob_name]
    
    if not lookup_knob.isAnimated():
        nuke.message(f"No animation found on {knob_name} knob. Please Load a file first.")
        return
        
    parent_graph = loader_node.parent() or nuke.root()
    
    with parent_graph:
        # Deselect all nodes to create the new node cleanly
        for n in nuke.allNodes():
            n['selected'].setValue(False)
            
        # Select loader node so the new node connects to it automatically
        loader_node['selected'].setValue(True)
        
        if node_type == "Kronos":
            new_node = nuke.createNode("Kronos")
            new_node['timing2'].setValue("Frame")
            timing_knob = new_node['timingFrame2']
        elif node_type == "OFlow":
            new_node = nuke.createNode("OFlow2")
            new_node['timing2'].setValue("Frame")
            timing_knob = new_node['timingFrame2']
        elif node_type == "RIFE":
            new_node = nuke.createNode("RIFE")
            new_node['timing'].setValue("Frame")
            timing_knob = new_node['timingFrame']
        elif node_type == "TimeWarp":
            new_node = nuke.createNode("TimeWarp")
            timing_knob = new_node['lookup']
        else:
            return
            
        is_linked = loader_node['link'].value()
        
        if is_linked:
            timing_knob.setExpression(f"{loader_node.name()}.{knob_name}")
            if node_type in ["Kronos", "OFlow"]:
                new_node['timing2'].setEnabled(False)
                new_node['timingFrame2'].setEnabled(False)
            elif node_type == "RIFE":
                new_node['timing'].setEnabled(False)
                new_node['timingFrame'].setEnabled(False)
            elif node_type == "TimeWarp":
                new_node['lookup'].setEnabled(False)
        else:
            timing_knob.fromScript(lookup_knob.toScript())
