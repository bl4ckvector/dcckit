#!/usr/bin/env python
# -*- coding: utf-8 -*-
# vibecoded by Prasannakumar T Bhat, for zebuFX
# Shared helper utilities for zbSaveAs and zbOpenAs
import os
import re
import math
import getpass
import threading
import datetime
import shutil

try:
    import pwd
except ImportError:
    pwd = None

import nuke

try:
    from PySide6 import QtWidgets, QtCore, QtGui
    PYSIDE_AVAILABLE = True
except ImportError:
    try:
        from PySide2 import QtWidgets, QtCore, QtGui
        PYSIDE_AVAILABLE = True
    except ImportError:
        try:
            from nuke.Qt import QtWidgets, QtCore, QtGui
            PYSIDE_AVAILABLE = True
        except ImportError:
            PYSIDE_AVAILABLE = False

QAction = getattr(QtGui, "QAction", getattr(QtWidgets, "QAction", None))

# Thread-safe Windows ctypes setup for file owner resolution
_owner_cache = {}
_owner_lock = threading.Lock()
_win_security_initialized = False
_GetNamedSecurityInfoW = None
_LookupAccountSidW = None
_LocalFree = None


def _init_win_security():
    global _win_security_initialized, _GetNamedSecurityInfoW, _LookupAccountSidW, _LocalFree
    if _win_security_initialized:
        return
    _win_security_initialized = True
    try:
        import ctypes
        from ctypes import wintypes
        advapi32 = ctypes.WinDLL('advapi32', use_last_error=True)
        kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)

        _GetNamedSecurityInfoW = advapi32.GetNamedSecurityInfoW
        _GetNamedSecurityInfoW.argtypes = [
            wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
            ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_void_p),
            ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_void_p),
            ctypes.POINTER(ctypes.c_void_p)
        ]
        _GetNamedSecurityInfoW.restype = wintypes.DWORD

        _LookupAccountSidW = advapi32.LookupAccountSidW
        _LookupAccountSidW.argtypes = [
            wintypes.LPCWSTR, ctypes.c_void_p,
            wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD),
            wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD),
            ctypes.POINTER(wintypes.DWORD)
        ]
        _LookupAccountSidW.restype = wintypes.BOOL

        _LocalFree = kernel32.LocalFree
        _LocalFree.argtypes = [ctypes.c_void_p]
        _LocalFree.restype = ctypes.c_void_p
    except Exception:
        pass


def get_file_owner(path, st=None):
    """Get file owner with caching and cross-platform fallbacks."""
    if not path:
        return "unknown"
        
    with _owner_lock:
        if path in _owner_cache:
            return _owner_cache[path]
            
    owner = None
    
    # 1. Try Windows ctypes implementation first if on Windows
    if os.name == 'nt':
        try:
            _init_win_security()
            if _GetNamedSecurityInfoW:
                import ctypes
                from ctypes import wintypes
                
                ppsid_owner = ctypes.c_void_p()
                pp_sec_desc = ctypes.c_void_p()
                win_path = os.path.normpath(path)
                
                SE_FILE_OBJECT = 1
                OWNER_SECURITY_INFORMATION = 1
                
                result = _GetNamedSecurityInfoW(
                    win_path, SE_FILE_OBJECT, OWNER_SECURITY_INFORMATION,
                    ctypes.byref(ppsid_owner), None, None, None, ctypes.byref(pp_sec_desc)
                )
                
                if result == 0:
                    try:
                        name = ctypes.create_unicode_buffer(256)
                        domain = ctypes.create_unicode_buffer(256)
                        cch_name = wintypes.DWORD(256)
                        cch_domain = wintypes.DWORD(256)
                        pe_use = wintypes.DWORD()
                        
                        success = _LookupAccountSidW(
                            None, ppsid_owner, name, ctypes.byref(cch_name),
                            domain, ctypes.byref(cch_domain), ctypes.byref(pe_use)
                        )
                        if success and name.value and not name.value.lower().startswith("administrators"):
                            owner = name.value
                    finally:
                        if pp_sec_desc and _LocalFree:
                            _LocalFree(pp_sec_desc)
        except Exception:
            pass

    # 2. Try Unix pwd if available and not on Windows
    if not owner and pwd and st:
        try:
            owner = pwd.getpwuid(st.st_uid).pw_name
        except (KeyError, AttributeError, NameError):
            owner = str(st.st_uid)

    if not owner or owner == "unknown" or "administrators" in owner.lower():
        owner = "--"

    with _owner_lock:
        _owner_cache[path] = owner

    return owner


def format_filesize(size_bytes):
    """Convert raw size in bytes to human-readable string."""
    if size_bytes == 0:
        return "0 B"
    units = ["B", "KB", "MB", "GB", "TB"]
    i = int(math.floor(math.log(size_bytes, 1024)))
    i = min(i, len(units) - 1)
    val = round(size_bytes / (1024 ** i), 2)
    return f"{val} {units[i]}"


def get_script_comment(filepath):
    """
    Retrieve associated comments or notes for a Nuke script.
    Checks companion metadata files (.comment, .txt, .json, .note) and scans
    the header and Root node of the .nk script itself.
    """
    try:
        base_path = os.path.splitext(filepath)[0]
        # 1. Check companion comment/txt files
        for ext in ['.comment', '.txt', '.note']:
            meta_path = base_path + ext
            if os.path.exists(meta_path):
                with open(meta_path, 'r', encoding='utf-8', errors='ignore') as f:
                    text = f.read().strip()
                    if text:
                        return text.split('\n')[0]

        # 2. Check json metadata file if present
        json_path = base_path + ".json"
        if os.path.exists(json_path):
            try:
                import json
                with open(json_path, 'r', encoding='utf-8', errors='ignore') as f:
                    data = json.load(f)
                    if isinstance(data, dict):
                        for k in ["comment", "Comment", "note", "Note", "description"]:
                            if k in data and data[k]:
                                return str(data[k]).strip()
            except Exception:
                pass

        # 3. Inspect the .nk file directly (first 250 lines for Root block)
        if os.path.exists(filepath):
            with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
                lines = [f.readline() for _ in range(250)]
                in_root = False
                for line in lines:
                    line_str = line.strip()
                    if line_str.startswith("Root {"):
                        in_root = True
                    elif in_root and line_str == "}":
                        in_root = False
                        
                    if in_root and (line_str.startswith("label ") or line_str.startswith("comment ")):
                        match = re.search(r'["\'](.*?)["\']', line_str)
                        if match and match.group(1):
                            return match.group(1)
                        elif " " in line_str:
                            # Fallback if not quoted
                            return line_str.split(" ", 1)[1].strip()
    except Exception:
        pass
    return ""


def parse_script_name(filename):
    """
    Extracts base script name without major/minor version tags, version string, version sorting tuple, and major version integer.
    Example: 'bpa_bpa_1520_comp_v022.001.nk' -> ('bpa_bpa_1520_comp', 'v022.001', (22, 1, 0), 22)
    """
    # Strip trailing .autosave<number> suffix if present
    clean_name = re.sub(r'\.autosave\d*$', '', filename, flags=re.IGNORECASE)
    name_no_ext = os.path.splitext(clean_name)[0]
    
    # Look for standard version pattern starting with _v or .v at the very tail of the filename
    match = re.search(r'([._]v(\d+)(?:\.(\d+))?(?:\.(\d+))?[a-zA-Z0-9_-]*)$', name_no_ext, re.IGNORECASE)
    
    # If no 'v' prefix, check for purely numerical versioning at the very end of string (e.g. _001.001)
    if not match:
        match = re.search(r'([._](\d+)(?:\.(\d+))?(?:\.(\d+))?)$', name_no_ext)
        
    if match and match.group(2):
        base_name = name_no_ext[:match.start()]
        major_int = int(match.group(2))
        version_str = match.group(1).lstrip('._')
        v_parts = [major_int]
        v_parts.append(int(match.group(3)) if match.group(3) else 0)
        v_parts.append(int(match.group(4)) if match.group(4) else 0)
        return base_name.lower(), match.group(0), tuple(v_parts), major_int
    else:
        return name_no_ext.lower(), "", (0, 0, 0), 0


def format_mod_time(timestamp):
    """Convert raw timestamp to formatted string: DD-mmm-YY HH:MM AM/PM."""
    if not timestamp or timestamp == 0:
        return "--"
    try:
        dt = datetime.datetime.fromtimestamp(timestamp)
        date_part = dt.strftime("%d-%b-%y").lower()
        time_part = dt.strftime("%I:%M %p").upper()
        return f"{date_part} {time_part}"
    except Exception:
        return "--"


def get_tasks():
    """Get available tasks."""
    return ["roto", "prep", "PreComp", "track", "comp", "keying", "cleanup", "test", "matchMove", "IDN", "EMATTE", "IM", "dmp", "env", "ContactSheet"]


def get_subfolders():
    """Get common subfolders."""
    return ["dmp", "preComp", "Env", "LightComp", "FXComp", "ContactSheet"]


def get_sanitized_username():
    """Get username from environment and replace dots with underscores.
    Example: prasannakumar.t -> prasannakumar_t
    """
    username = os.getenv('USERNAME', 'default')
    username = username.replace(".", "_")
    return username


def get_next_version(show, sequence, shot, task, dept, root=None, use_env=False):
    """Check for existing files across all subfolders and return the next major version.
    If files exist, returns v{major+1}.001
    Otherwise returns v001.001
    """
    if use_env:
        shot_path = os.environ.get("METAL_SHOTPATH", "")
    else:
        shot_path = f"Q:/METAL/projects/{show}/Production/Shots/{sequence}/{shot}"
    base_path_root = f"{shot_path}/{dept}/nuke/scripts/"
    
    pattern_prefix_with_show = f"{show}_{sequence}_{shot}_{task}_v".lower()
    pattern_prefix_no_show = f"{sequence}_{shot}_{task}_v".lower()
    pattern_suffix_lower = ".nk"
    
    max_major = 0
    file_found = False

    try:
        if os.path.exists(base_path_root):
             for root_dir, dirs, files in os.walk(base_path_root):
                for filename in files:
                    filename_lower = filename.lower()
                    if filename_lower.endswith(pattern_suffix_lower):
                         if filename_lower.startswith(pattern_prefix_with_show):
                             safe_slice_start = len(pattern_prefix_with_show)
                         elif filename_lower.startswith(pattern_prefix_no_show):
                             safe_slice_start = len(pattern_prefix_no_show)
                         else:
                             continue

                         file_found = True
                         safe_slice_end = len(pattern_suffix_lower)
                         if len(filename) > safe_slice_start + safe_slice_end:
                             version_part = filename[safe_slice_start:-safe_slice_end]
                             try:
                                 major_str = version_part.split('.')[0]
                                 major_int = int(major_str)
                                 if major_int > max_major:
                                     max_major = major_int
                             except (ValueError, AttributeError, IndexError):
                                 continue
        
        if file_found:
             next_major = max_major + 1
             return f"v{next_major:03d}.001"
        else:
             return "v001.001"
    except Exception:
        return "v001.001"


def file_exists(show, sequence, shot, task, version, subfolder, dept):
    """Check if a file with the given parameters already exists (strict path check)."""
    username = get_sanitized_username()
    filename = f"{show}_{sequence}_{shot}_{task}_{version}.nk"
    shot_path = f"Q:/METAL/projects/{show}/Production/Shots/{sequence}/{shot}"
    if subfolder:
        base_path = f"{shot_path}/{dept}/nuke/scripts/{username}/{subfolder}/"
    else:
        base_path = f"{shot_path}/{dept}/nuke/scripts/{username}/"
    filepath = os.path.join(base_path, filename).replace("\\", "/")
    
    return os.path.exists(filepath)


def check_file_exists_anywhere(show, sequence, shot, task, version, dept):
    """Check if the filename exists anywhere in the script directory structure (across all users)."""
    shot_path = f"Q:/METAL/projects/{show}/Production/Shots/{sequence}/{shot}"
    base_path_root = f"{shot_path}/{dept}/nuke/scripts/"
    filename_to_find_lower = f"{show}_{sequence}_{shot}_{task}_{version}.nk".lower()

    try:
        if os.path.exists(base_path_root):
            for root_dir, dirs, files in os.walk(base_path_root):
                if any(f.lower() == filename_to_find_lower for f in files):
                    return True
    except Exception:
        pass
    
    return False


def get_next_available_version(show, sequence, shot, task, requested_version, subfolder, dept):
    """Return requested_version if it doesn't exist anywhere, otherwise return next available major version."""
    try:
        if not check_file_exists_anywhere(show, sequence, shot, task, requested_version, dept):
             if not file_exists(show, sequence, shot, task, requested_version, subfolder, dept):
                return requested_version, False
    except Exception:
        return requested_version, False

    next_version = get_next_version(show, sequence, shot, task, dept)
    return next_version, True


def get_current_info(filepath=None):
    """Extract context info from current script path or provided filepath."""
    path = filepath if filepath else nuke.root().name()
    if path == 'Root' or not path:
        return None
        
    path = path.replace('\\\\', '/')
    parts = path.split('/')
    parts_lower = [p.lower() for p in parts]
    
    if "shots" not in parts_lower:
        return None
        
    s_idx = parts_lower.index("shots")
    try:
        if "projects" in parts_lower:
            pr_idx = parts_lower.index("projects")
            project_root = "/".join(parts[:pr_idx+2])
        else:
            project_root = "/".join(parts[:s_idx-1]) 
        
        show = parts[s_idx - 2]
        seq = parts[s_idx + 1]
        shot = parts[s_idx + 2]
        
        if "scripts" not in parts_lower:
            return None
        idx = parts_lower.index("scripts")
        dept = parts[idx - 2]
        filename = parts[-1]
        
        subfolder = None
        if len(parts) > idx + 3:
            subfolder = "/".join(parts[idx + 2:-1])
            
        # Pattern: {show}_{seq}_{shot}_{task}_vXXX.YYY.nk (with show prefix optional for legacy compatibility)
        pattern = rf"^(?:{re.escape(show)}_)?{re.escape(seq)}_{re.escape(shot)}_([a-zA-Z0-9_\-]+)_v(\d{{3}})\.(\d{{3}})\.nk$"
        match = re.search(pattern, filename, re.IGNORECASE)
        if match:
            return {
                'show': show,
                'seq': seq,
                'shot': shot,
                'task': match.group(1),
                'major': int(match.group(2)),
                'minor': int(match.group(3)),
                'subfolder': subfolder,
                'dept': dept,
                'root': project_root
            }
    except Exception:
        pass
    return None


def get_next_minor_version(show, sequence, shot, task, major, dept, root=None):
    """Check for existing files across all folders and return the next minor version for the given major."""
    if root:
        shot_path = f"{root}/Production/Shots/{sequence}/{shot}"
    else:
        shot_path = f"Q:/METAL/projects/{show}/Production/Shots/{sequence}/{shot}"
    base_path_root = f"{shot_path}/{dept}/nuke/scripts/"
    pattern_prefix_with_show = f"{show}_{sequence}_{shot}_{task}_v{major:03d}.".lower()
    pattern_prefix_no_show = f"{sequence}_{shot}_{task}_v{major:03d}.".lower()
    pattern_suffix = ".nk"
    
    max_minor = 0
    file_found = False

    try:
        if os.path.exists(base_path_root):
             for root_dir, dirs, files in os.walk(base_path_root):
                for filename in files:
                    filename_lower = filename.lower()
                    if (filename_lower.startswith(pattern_prefix_with_show) or filename_lower.startswith(pattern_prefix_no_show)) and filename_lower.endswith(pattern_suffix):
                         file_found = True
                         try:
                             v_part = filename_lower[:-3]
                             minor_str = v_part.split('.')[-1]
                             minor_int = int(minor_str)
                             if minor_int > max_minor:
                                 max_minor = minor_int
                         except (ValueError, IndexError):
                             continue
        
        if file_found:
             return max_minor + 1
        else:
             return 1
    except Exception:
        return 1


def get_user_script_dir(filepath):
    """
    Given a script filepath, returns the target directory under the current user's folder,
    preserving any subfolder structure that exists in the original path.
    """
    username = get_sanitized_username()
    norm_path = filepath.replace('\\\\', '/')
    info = get_current_info(norm_path)
    if info:
        if info.get('root'):
            shot_path = f"{info['root']}/Production/Shots/{info['seq']}/{info['shot']}"
        else:
            shot_path = f"Q:/METAL/projects/{info['show']}/Production/Shots/{info['seq']}/{info['shot']}"
        dept = info.get('dept')
        if info.get('subfolder'):
            return f"{shot_path}/{dept}/nuke/scripts/{username}/{info['subfolder']}"
        else:
            return f"{shot_path}/{dept}/nuke/scripts/{username}"
    else:
        # Fallback if get_current_info cannot parse exact pattern:
        # Reconstruct path by replacing whatever folder is immediately after 'scripts/' with the current username
        parts = norm_path.split('/')
        parts_lower = [p.lower() for p in parts]
        if "scripts" in parts_lower:
            idx = parts_lower.index("scripts")
            if len(parts) > idx + 1:
                parts[idx + 1] = username
                return "/".join(parts[:-1])
        return os.path.dirname(norm_path)


def save_version_up(info, version_str):
    """Helper to construct the path and save the script in the current user's folder."""
    dept = info.get('dept')
    if not dept:
        nuke.message("Could not determine department.")
        return
    root = info.get('root') or os.environ.get("METAL_SHOTPATH", "").split("/Production")[0] if os.environ.get("METAL_SHOTPATH") else f"Q:/METAL/projects/{info['show']}"
    filename = f"{info['show']}_{info['seq']}_{info['shot']}_{info['task']}_{version_str}.nk"
    
    if info.get('root'):
        shot_path = f"{info['root']}/Production/Shots/{info['seq']}/{info['shot']}"
    else:
        shot_path = f"Q:/METAL/projects/{info['show']}/Production/Shots/{info['seq']}/{info['shot']}"
        
    username = get_sanitized_username()
    if info.get('subfolder'):
        base_path = f"{shot_path}/{dept}/nuke/scripts/{username}/{info['subfolder']}/"
    else:
        base_path = f"{shot_path}/{dept}/nuke/scripts/{username}/"
        
    filepath = os.path.join(base_path, filename).replace("\\", "/")
    
    try:
        os.makedirs(base_path, exist_ok=True)
        nuke.scriptSaveAs(filepath)
        print(f"Script versioned up and saved to: {filepath}")
    except Exception as e:
        nuke.message(f"Error saving version up:\n{str(e)}")


def major_v_up():
    """Perform a major version up by preserving path up to department, changing username, and scanning for max major."""
    filepath = nuke.root().name()
    if filepath == 'Root' or not filepath:
        print("Cannot perform major version up: Script is not saved. Falling back to Save As dialogue.")
        try:
            from zbSaveAs import show_save_dialog
            show_save_dialog()
        except Exception:
            pass
        return

    norm_path = filepath.replace('\\\\', '/').replace('\\', '/')
    if '/nuke/scripts/' not in norm_path.lower():
        print("Cannot perform major version up: Path does not contain '/nuke/scripts/'. Falling back to Save As dialogue.")
        try:
            from zbSaveAs import show_save_dialog
            show_save_dialog()
        except Exception:
            pass
        return

    # Split path around 'nuke/scripts/'
    idx = norm_path.lower().find('/nuke/scripts/')
    left_part = norm_path[:idx + 14] # includes '/nuke/scripts/'
    right_part = norm_path[idx + 14:]

    parts = right_part.split('/')
    if len(parts) < 2:
        print("Cannot perform major version up: Invalid path structure after 'nuke/scripts/'. Falling back to Save As dialogue.")
        try:
            from zbSaveAs import show_save_dialog
            show_save_dialog()
        except Exception:
            pass
        return

    # parts[0] is original username, parts[-1] is filename, anything between is subfolder
    filename = parts[-1]
    subfolder = "/".join(parts[1:-1])

    # Extract version info from filename
    match = re.search(r'^(.*_v)(\d{3})\.(\d{3})\.nk$', filename, re.IGNORECASE)
    if not match:
        print("Cannot perform major version up: Filename does not match version pattern '..._v###.###.nk'. Falling back to Save As dialogue.")
        try:
            from zbSaveAs import show_save_dialog
            show_save_dialog()
        except Exception:
            pass
        return

    prefix = match.group(1)
    current_major = int(match.group(2))

    # Construct target directory
    target_username = get_sanitized_username()
    target_dir = left_part + target_username
    if subfolder:
        target_dir += "/" + subfolder

    max_major = current_major

    # Scan entire nuke/scripts directory for max major version across all users
    if os.path.exists(left_part):
        for root_dir, dirs, files in os.walk(left_part):
            for f in files:
                f_lower = f.lower()
                if f_lower.startswith(prefix.lower()) and f_lower.endswith(".nk"):
                    v_match = re.search(r'_v(\d{3})\.\d{3}\.nk$', f_lower, re.IGNORECASE)
                    if v_match:
                        found_major = int(v_match.group(1))
                        if found_major > max_major:
                            max_major = found_major

    next_major = max_major + 1
    next_filename = f"{prefix}{next_major:03d}.001.nk"
    target_filepath = os.path.join(target_dir, next_filename).replace('\\', '/')

    try:
        os.makedirs(target_dir, exist_ok=True)
        nuke.scriptSaveAs(target_filepath)
        print(f"Script major versioned up and saved to: {target_filepath}")
    except Exception as e:
        print(f"Error saving version up: {e}")


def minor_v_up():
    """Perform a minor version up by preserving path up to department, changing username, and scanning for max minor."""
    filepath = nuke.root().name()
    if filepath == 'Root' or not filepath:
        print("Cannot perform minor version up: Script is not saved. Falling back to Save As dialogue.")
        try:
            from zbSaveAs import show_save_dialog
            show_save_dialog()
        except Exception:
            pass
        return

    norm_path = filepath.replace('\\\\', '/').replace('\\', '/')
    if '/nuke/scripts/' not in norm_path.lower():
        print("Cannot perform minor version up: Path does not contain '/nuke/scripts/'. Falling back to Save As dialogue.")
        try:
            from zbSaveAs import show_save_dialog
            show_save_dialog()
        except Exception:
            pass
        return

    idx = norm_path.lower().find('/nuke/scripts/')
    left_part = norm_path[:idx + 14]
    right_part = norm_path[idx + 14:]

    parts = right_part.split('/')
    if len(parts) < 2:
        print("Cannot perform minor version up: Invalid path structure after 'nuke/scripts/'. Falling back to Save As dialogue.")
        try:
            from zbSaveAs import show_save_dialog
            show_save_dialog()
        except Exception:
            pass
        return

    filename = parts[-1]
    subfolder = "/".join(parts[1:-1])

    match = re.search(r'^(.*_v)(\d{3})\.(\d{3})\.nk$', filename, re.IGNORECASE)
    if not match:
        print("Cannot perform minor version up: Filename does not match version pattern '..._v###.###.nk'. Falling back to Save As dialogue.")
        try:
            from zbSaveAs import show_save_dialog
            show_save_dialog()
        except Exception:
            pass
        return

    prefix = match.group(1)
    current_major = int(match.group(2))
    current_minor = int(match.group(3))

    target_username = get_sanitized_username()
    target_dir = left_part + target_username
    if subfolder:
        target_dir += "/" + subfolder

    max_minor = current_minor

    # Scan entire nuke/scripts directory for max minor version OF THE CURRENT MAJOR across all users
    if os.path.exists(left_part):
        for root_dir, dirs, files in os.walk(left_part):
            for f in files:
                f_lower = f.lower()
                if f_lower.startswith(f"{prefix}{current_major:03d}.".lower()) and f_lower.endswith(".nk"):
                    v_match = re.search(r'_v\d{3}\.(\d{3})\.nk$', f_lower, re.IGNORECASE)
                    if v_match:
                        found_minor = int(v_match.group(1))
                        if found_minor > max_minor:
                            max_minor = found_minor

    next_minor = max_minor + 1
    next_filename = f"{prefix}{current_major:03d}.{next_minor:03d}.nk"
    target_filepath = os.path.join(target_dir, next_filename).replace('\\', '/')

    try:
        os.makedirs(target_dir, exist_ok=True)
        nuke.scriptSaveAs(target_filepath)
        print(f"Script minor versioned up and saved to: {target_filepath}")
    except Exception as e:
        print(f"Error saving version up: {e}")


