import importlib.util
import os
import threading

# ── CA bundle (must run before `import shotgun_api3` anywhere) ───────────────
# shotgun_api3's vendored httplib2 computes its module-level CA_CERTS constant
# via certs.where() the instant httplib2.python3 is first imported — so this
# has to happen before that import (the `from shotgun_api3 import Shotgun`
# below), not lazily inside a connection function; by then it's already too
# late to change anything.
#
# where() picks, in order: HTTPLIB2_CA_CERTS env var -> certifi.where() (if
# certifi is importable) -> shotgun_api3's own bundled cacerts.txt. In the
# Nuitka onefile build, certifi's Python code gets pulled in by --follow-imports
# (so certifi becomes importable there too) but its cacert.pem data file is NOT
# bundled — so certifi.where() resolves to a path that only exists on the build
# machine, and every live SG connection then fails with an SSL FileNotFoundError
# inside the compiled exe (this never shows up running from source, where
# certifi is a normal installed package with a real file on disk).
#
# Force HTTPLIB2_CA_CERTS to shotgun_api3's own cacerts.txt — which build.bat
# does correctly bundle — found via find_spec so locating it doesn't itself
# trigger the very import we're trying to get ahead of.
if not os.environ.get("HTTPLIB2_CA_CERTS"):
    try:
        _sg_spec = importlib.util.find_spec("shotgun_api3")
        if _sg_spec and _sg_spec.origin:
            _sg_cacerts = os.path.join(
                os.path.dirname(_sg_spec.origin), "lib", "httplib2", "python3", "cacerts.txt"
            )
            if os.path.isfile(_sg_cacerts):
                os.environ["HTTPLIB2_CA_CERTS"] = _sg_cacerts
    except Exception:
        pass  # fall through to whatever shotgun_api3 would have picked anyway

from pathlib import Path
from shotgun_api3 import Shotgun
from datetime import datetime
from PySide6.QtWidgets import QInputDialog
import re
try:
    from metal.utils import general  # available when running inside METAL
except ImportError:
    general = None  # standalone context — functions that use general are not called
import json
from PySide6.QtWidgets import QProgressDialog, QApplication
from PySide6.QtCore import QThread, Signal, Qt

# ── Credentials ──────────────────────────────────────────────────────────
# Resolution order:
#   1. METAL_SG_SCRIPT_KEY environment variable (CI / power users / local dev)
#   2. {METAL_DATA_ROOT or Q:/METAL/data}/credentials/shotgrid.json (studio
#      deployment; keep the credentials folder ACL-restricted to read-only
#      for artists)
#
# There is deliberately NO compiled-in key: credentials must never live in
# source again. When credentials cannot be resolved, _get_sg() raises and the
# existing try/except around every SG call drops the tool into offline mode.
_CREDENTIALS_FILE = Path(os.environ.get("METAL_DATA_ROOT", "Q:/METAL/data")) / "credentials" / "shotgrid.json"

_DEFAULT_URL         = "https://zebu.shotgrid.autodesk.com/"
_DEFAULT_SCRIPT_NAME = "PrismBrowser"

SHOTGRID_URL = _DEFAULT_URL          # kept as module attrs — external callers
SCRIPT_NAME  = _DEFAULT_SCRIPT_NAME  # may reference them for display/logging


def _load_credentials() -> dict | None:
    """Return {url, script_name, script_key} or None when unavailable."""
    key = os.environ.get("METAL_SG_SCRIPT_KEY")
    if key:
        return {"url": _DEFAULT_URL, "script_name": _DEFAULT_SCRIPT_NAME, "script_key": key}
    try:
        # utf-8-sig: tolerate the BOM that Notepad / PowerShell add on edit
        with open(_CREDENTIALS_FILE, "r", encoding="utf-8-sig") as f:
            data = json.load(f)
        if not data.get("script_key"):
            print(f"[shotgun] credentials file has no script_key: {_CREDENTIALS_FILE}")
            return None
        return {
            "url":         data.get("url") or _DEFAULT_URL,
            "script_name": data.get("script_name") or _DEFAULT_SCRIPT_NAME,
            "script_key":  data["script_key"],
        }
    except Exception as exc:
        print(f"[shotgun] could not read credentials ({_CREDENTIALS_FILE}): {exc}")
        return None


# ── Lazy connection — created on first use, not on import ────────────────
# Guarded by a lock: the METAL shot-init auto-stamp hook can call _get_sg()
# from a background QThread while the interactive tool uses it on the main
# thread, so the lazy init must be race-free (double-checked locking).
_sg_instance = None
_sg_lock = threading.Lock()

def _get_sg():
    global _sg_instance
    if _sg_instance is None:
        with _sg_lock:
            if _sg_instance is None:
                creds = _load_credentials()
                if creds is None:
                    raise RuntimeError(
                        "ShotGrid credentials unavailable — set METAL_SG_SCRIPT_KEY "
                        f"or provide {_CREDENTIALS_FILE}"
                    )
                _sg_instance = Shotgun(creds["url"], creds["script_name"], creds["script_key"])
    return _sg_instance

def get_user_name_from_machine():
    """
    Retrieves the username from the machine's environment variables.
    """
    user_name = os.getenv("USER") or os.getenv("USERNAME")
    if not user_name:
        raise EnvironmentError("Unable to retrieve username from environment variables.")
    formatted_name = ''.join(char if char.isalnum() else '.' for char in user_name)
    return formatted_name


class FetchUserTasksThread(QThread):
    progress_changed = Signal(int)
    status_changed = Signal(str)
    finished_signal = Signal(list)

    def __init__(self, user_name, parent=None):
        super().__init__(parent)
        self.user_name = user_name
        self.tasks = []

    def run(self):
        try:
            self.status_changed.emit("Fetching tasks...")
            self.progress_changed.emit(10)
            filters = [["task_assignees.Group.code", "is", self.user_name]]
            fields = [
                "id",
                "project",
                "entity",
                "content",
                "sg_status_list",
                "start_date",
                "due_date",
                "user",
                "task_assignees",  # List of assigned users (HumanUser)
                "task_assignees.HumanUser.login",
                "task_assignees.HumanUser.name",
                "task_assignees.HumanUser.email",
                "task_assignees.HumanUser.id",
                "task_assignees.Group.code",
                "task_assignees.Group.id",
                "task_assignees.Group.users",  # Users in the group
                "task_assignees.Group.users.HumanUser.login",
                "task_assignees.Group.users.HumanUser.name",
                "task_assignees.Group.users.HumanUser.email",
                "task_assignees.Group.users.HumanUser.id"
            ]
            tasks = _get_sg().find("Task", filters, fields)
            print("Raw Tasks:::::::", tasks)
            if not tasks:
                self.status_changed.emit(f"No tasks found for user: {self.user_name}")
                self.progress_changed.emit(100)
                self.finished_signal.emit([])
                return

            total = len(tasks)
            for idx, task in enumerate(tasks):
                self.status_changed.emit(f"Processing task {idx+1}/{total}...")
                timelog_filters = [
                    ["user.HumanUser.login", "is", self.user_name],
                    ["entity", "is", {'type': 'Task', 'id': task['id']}]
                ]
                timelog_fields = ['duration']
                timelogs = _get_sg().find("TimeLog", timelog_filters, timelog_fields)
                total_duration = sum(tl.get('duration', 0) or 0 for tl in timelogs)
                task['time_logged'] = total_duration
                self.progress_changed.emit(10 + int(80 * (idx+1) / total))
            self.status_changed.emit("Tasks fetched successfully.")
            self.progress_changed.emit(100)
            self.finished_signal.emit(tasks)
        except Exception as e:
            self.status_changed.emit(f"Error: {e}")
            self.progress_changed.emit(100)
            self.finished_signal.emit([])

def get_user_tasks_from_shotgrid_with_progress(user_name="suresh.p"):
    progress_dialog = QProgressDialog("Fetching user tasks...", "Cancel", 0, 100)
    progress_dialog.setWindowTitle(f"Fetching {user_name} Tasks")
    progress_dialog.setWindowIcon(general.get_icon('logos/flow.png'))
    progress_dialog.setWindowModality(Qt.WindowModal)
    progress_dialog.setMinimumDuration(0)
    progress_dialog.show()

    fetch_thread = FetchUserTasksThread(user_name)
    fetch_thread.progress_changed.connect(progress_dialog.setValue)
    fetch_thread.status_changed.connect(progress_dialog.setLabelText)

    result = {"tasks": None}

    def on_finished(tasks):
        progress_dialog.close()
        result["tasks"] = tasks
        print("The tasks Result is :", result)


    def on_canceled():
        if fetch_thread.isRunning():
            fetch_thread.terminate()
            fetch_thread.wait()

    fetch_thread.finished_signal.connect(on_finished)
    progress_dialog.canceled.connect(on_canceled)

    fetch_thread.start()

    while fetch_thread.isRunning():
        QApplication.processEvents()
        if progress_dialog.wasCanceled():
            break
    
    retry_count = 0
    while not result["tasks"] and retry_count < 3:
        print("Retrying to fetch tasks...")
        # Create a new thread for each retry
        fetch_thread = FetchUserTasksThread(user_name)
        fetch_thread.progress_changed.connect(progress_dialog.setValue)
        fetch_thread.status_changed.connect(progress_dialog.setLabelText)
        fetch_thread.finished_signal.connect(on_finished)
        progress_dialog.canceled.connect(on_canceled)
        fetch_thread.start()
        while fetch_thread.isRunning():
            QApplication.processEvents()
            if progress_dialog.wasCanceled():
                break
        retry_count += 1

    if not result["tasks"] and retry_count >= 3:
        print("Failed to fetch tasks after retries.")
        return []
    if not result["tasks"]:
        print(f"No tasks found for user: {user_name}")
        return []
    return result["tasks"]
    

def get_user_tasks_from_shotgrid(user_name="suresh.p"):
    """
    Fetches tasks assigned to a user (by group code) from ShotGrid, including time logged.
    Optimized for speed: single query, minimal UI, no retries.
    """
    filters = [["task_assignees.Group.code", "is", user_name]]
    fields = [
        "id", "project", "entity", "content", "sg_status_list", "start_date", "due_date", "sg_level"
    ]
    try:
        tasks = _get_sg().find("Task", filters, fields)
        if not tasks:
            print(f"No tasks found for user: {user_name}")
            return []

        # Fetch all timelogs for these tasks in one query
        task_ids = [task['id'] for task in tasks]
        timelog_filters = [
            ["user.HumanUser.login", "is", user_name],
            ["entity", "in", [{"type": "Task", "id": tid} for tid in task_ids]]
        ]
        timelog_fields = ['entity', 'duration']
        timelogs = _get_sg().find("TimeLog", timelog_filters, timelog_fields)

        # Map task_id to total duration
        time_logged_map = {}
        for tl in timelogs:
            tid = tl['entity']['id']
            time_logged_map[tid] = time_logged_map.get(tid, 0) + (tl.get('duration', 0) or 0)

        # Attach time_logged to each task
        for task in tasks:
            task['time_logged'] = time_logged_map.get(task['id'], 0)

        print(task)
        # Return only the tasks with "Task" in sg_level
        return [task for task in tasks if task.get("sg_level") == "Task"]
    except Exception as e:
        print(f"Error fetching user tasks: {e}")
        return []

def convert_time_to_hours(time_str):
    """
    Converts a time string in format "HH:MM:SS" to hours as a float.
    """
    try:
        # Split the time string into hours, minutes, seconds
        hours, minutes, seconds = map(int, time_str.split(':'))
        # Convert to hours as a float
        final_log = str(hours + minutes/60 + seconds/3600)
        return hours + minutes/60 + seconds/3600 #f"{final_log} hours"
    except (ValueError, AttributeError):
        # If the input is already a number, return it as is
        if isinstance(time_str, (int, float)):
            return time_str #f"{time_str} hours"
        # If conversion fails, print warning and return 0
        print(f"Warning: Could not convert '{time_str}' to hours. Using 0 instead.")
        return 0
    
def convert_hours_to_days(hours):
    """
    Converts hours (int or float) to days as a string in the format "X Days".
    Assumes 1 day = 8 hours (standard work day).
    """
    try:
        days = float(hours) / 8
        if days.is_integer():
            return f"{int(days) / 60} Days"
        else:
            return f"{days/60:.2f} Days"
    except (ValueError, TypeError):
        return "0 Days"

def update_timelog_for_task(task_id, user_name, duration, date=None):
    """
    Updates the time logged for a specific task in ShotGrid. WORKING
    """
    try:
        # Fetch the task to ensure it exists, including project information
        task = _get_sg().find_one("Task", [["id", "is", task_id]], ["id", "project"])
        if not task:
            print(f"Task with ID {task_id} not found.")
            return False
        
        # # Find the user by group name to get the user(s) in that group
        # group = _get_sg().find_one("Group", [["code", "is", user_name]], ["id", "users"])
        # if not group or not group.get("users"):
        #     print(f"Group with code {user_name} not found or has no users.")
        #     return False
        # # Use the first user in the group for the timelog
        # user = group["users"][0]
        # if not user:
        #     print(f"No users found in group {user_name}.")
        #     return False
        
        # Convert duration to hours if it's a time string
        duration_hours = convert_time_to_hours(duration)
        
        # Create a new TimeLog entry
        data = {
            "project": task["project"],
            # "task_assignees": {"type": "Group", "code": str(user_name)}, #task_assignees.Group.code
            "entity": {"type": "Task", "id": task_id},
            "duration": duration_hours * 60,
            "date": date if date else datetime.now().strftime("%Y-%m-%d")
        }
        
        # Create the TimeLog entry
        _get_sg().create("TimeLog", data)
        print(f"Successfully updated time log for Task ID {task_id} by {user_name}.")
        print("Timelog", data)
        return True
    except Exception as e:
        print(f"Error updating time log for Task ID {task_id}: {e}")
        return False
    
def update_timelog_for_task_id(task_id, user_name, duration, date=None):
    """
    Updates the time log for a specific task by task_id and time (in hours or HH:MM:SS).
    Uses the current machine user as the user_name.
    """
    try:
        # Fetch the task to ensure it exists, including project information
        task = _get_sg().find_one("Task", [["id", "is", task_id]], ["id", "project"])
        if not task:
            print(f"Task with ID {task_id} not found.")
            return False

        # Try to find the user by login name
        user = _get_sg().find_one("HumanUser", [["login", "is", user_name]], ["id"])
        if not user:
            # If not found, try to find by group code and use the first user in the group
            group = _get_sg().find_one("Group", [["code", "is", user_name]], ["id", "users"])
        if not group or not group.get("users"):
            print(f"User with login '{user_name}' not found, and group with code '{user_name}' not found or has no users.")
            return False
            user = group["users"][0]
        if not user:
            print(f"No users found in group {user_name}.")
            return False

        # Convert duration to hours if it's a time string
        duration_hours = convert_time_to_hours(duration)

        # Create a new TimeLog entry
        data = {
            "project": task["project"],
            "user": {"type": "HumanUser", "id": user["id"]},
            "entity": {"type": "Task", "id": task_id},
            "duration": duration_hours * 60,
            "date": date if date else datetime.now().strftime("%Y-%m-%d")
        }

        _get_sg().create("TimeLog", data)
        print(f"Successfully updated time log for Task ID {task_id} by {user_name}.")
        print("Timelog", data)
        return True
    except Exception as e:
        print(f"Error updating time log for Task ID {task_id}: {e}")
        return False

def get_sample_user_tasks():
    """
    Returns a sample list of user tasks.
    This is a placeholder function to simulate fetching tasks from ShotGrid.
    """
    test_content =  [{'content': 'Animation', 'due_date': '2025-05-16', 'entity': {'id': 6791, 'name': 'charBoarPiglet', 'type': 'Asset'}, 'id': 36122, 'project': {'id': 485, 'name': 'Kantara', 'type': 'Project'}, 'sg_status_list': 'apr', 'start_date': '2025-04-08', 'time_logged': 0, 'type': 'Task'}, {'content': 'Walk Cyce', 'due_date': '2025-04-11', 'entity': {'id': 6791, 'name': 'charBoarPiglet', 'type': 'Asset'}, 'id': 36123, 'project': {'id': 485, 'name': 'Kantara', 'type': 'Project'}, 'sg_status_list': 'apr', 'start_date': '2025-04-08', 'time_logged': 0, 'type': 'Task'}, {'content': 'Run Cycle', 'due_date': '2025-05-13', 'entity': {'id': 6791, 'name': 'charBoarPiglet', 'type': 'Asset'}, 'id': 36124, 'project': {'id': 485, 'name': 'Kantara', 'type': 'Project'}, 'sg_status_list': 'apr', 'start_date': '2025-04-11', 'time_logged': 0, 'type': 'Task'}, {'content': 'Animation', 'due_date': '2025-04-16', 'entity': {'id': 6794, 'name': 'charTiger', 'type': 'Asset'}, 'id': 36126, 'project': {'id': 485, 'name': 'Kantara', 'type': 'Project'}, 'sg_status_list': 'apr', 'start_date': '2025-04-09', 'time_logged': 0, 'type': 'Task'}, {'content': 'Walk and Run Cycle', 'due_date': '2025-04-16', 'entity': {'id': 6794, 'name': 'charTiger', 'type': 'Asset'}, 'id': 36127, 'project': {'id': 485, 'name': 'Kantara', 'type': 'Project'}, 'sg_status_list': 'apr', 'start_date': '2025-04-09', 'time_logged': 0, 'type': 'Task'}, {'content': 'Facial Anim', 'due_date': '2025-04-14', 'entity': {'id': 6793, 'name': 'charSlenderLoris', 'type': 'Asset'}, 'id': 36149, 'project': {'id': 485, 'name': 'Kantara', 'type': 'Project'}, 'sg_status_list': 'apr', 'start_date': '2025-04-14', 'time_logged': 0, 'type': 'Task'}, {'content': 'Anim Blocking', 'due_date': '2025-06-16', 'entity': {'id': 3500, 'name': 'SC_111A_TA_0010', 'type': 'Shot'}, 'id': 36187, 'project': {'id': 485, 'name': 'Kantara', 'type': 'Project'}, 'sg_status_list': 'apr', 'start_date': '2025-06-09', 'time_logged': 0, 'type': 'Task'}, {'content': 'Anim Blocking', 'due_date': '2025-06-16', 'entity': {'id': 3501, 'name': 'SC_111A_TA_0020', 'type': 'Shot'}, 'id': 36195, 'project': {'id': 485, 'name': 'Kantara', 'type': 'Project'}, 'sg_status_list': 'apr', 'start_date': '2025-06-09', 'time_logged': 0, 'type': 'Task'}, {'content': 'Anim Blocking', 'due_date': '2025-06-05', 'entity': {'id': 3502, 'name': 'SC_111A_TA_0030', 'type': 'Shot'}, 'id': 36203, 'project': {'id': 485, 'name': 'Kantara', 'type': 'Project'}, 'sg_status_list': 'apr', 'start_date': '2025-06-02', 'time_logged': 0, 'type': 'Task'}, {'content': 'Anim Blocking', 'due_date': '2025-06-05', 'entity': {'id': 3503, 'name': 'SC_111A_TA_0040', 'type': 'Shot'}, 'id': 36211, 'project': {'id': 485, 'name': 'Kantara', 'type': 'Project'}, 'sg_status_list': 'apr', 'start_date': '2025-06-02', 'time_logged': 0, 'type': 'Task'}, {'content': 'Anim Blocking', 'due_date': '2025-05-21', 'entity': {'id': 3504, 'name': 'SC_93_DL_0010', 'type': 'Shot'}, 'id': 36219, 'project': {'id': 485, 'name': 'Kantara', 'type': 'Project'}, 'sg_status_list': 'apr', 'start_date': '2025-05-07', 'time_logged': 0, 'type': 'Task'}, {'content': 'Anim Blocking', 'due_date': '2025-05-30', 'entity': {'id': 3510, 'name': 'SC_209_PG_0030', 'type': 'Shot'}, 'id': 36228, 'project': {'id': 485, 'name': 'Kantara', 'type': 'Project'}, 'sg_status_list': 'apr', 'start_date': '2025-05-26', 'time_logged': 0, 'type': 'Task'}, {'content': 'Anim Blocking', 'due_date': '2025-05-30', 'entity': {'id': 3511, 'name': 'SC_209_PG_0050', 'type': 'Shot'}, 'id': 36234, 'project': {'id': 485, 'name': 'Kantara', 'type': 'Project'}, 'sg_status_list': 'apr', 'start_date': '2025-05-14', 'time_logged': 0, 'type': 'Task'}, {'content': 'Anim Blocking', 'due_date': '2025-05-30', 'entity': {'id': 3507, 'name': 'SC_93_DL_0040', 'type': 'Shot'}, 'id': 36330, 'project': {'id': 485, 'name': 'Kantara', 'type': 'Project'}, 'sg_status_list': 'apr', 'start_date': '2025-04-15', 'time_logged': 0, 'type': 'Task'}, {'content': 'Anim Final', 'due_date': '2025-06-27', 'entity': {'id': 3500, 'name': 'SC_111A_TA_0010', 'type': 'Shot'}, 'id': 36372, 'project': {'id': 485, 'name': 'Kantara', 'type': 'Project'}, 'sg_status_list': 'ip', 'start_date': '2025-06-23', 'time_logged': 0, 'type': 'Task'}, {'content': 'Anim Final', 'due_date': '2025-07-04', 'entity': {'id': 3501, 'name': 'SC_111A_TA_0020', 'type': 'Shot'}, 'id': 36373, 'project': {'id': 485, 'name': 'Kantara', 'type': 'Project'}, 'sg_status_list': 'ip', 'start_date': '2025-06-23', 'time_logged': 0, 'type': 'Task'}, {'content': 'Anim Final', 'due_date': '2025-06-27', 'entity': {'id': 3502, 'name': 'SC_111A_TA_0030', 'type': 'Shot'}, 'id': 36374, 'project': {'id': 485, 'name': 'Kantara', 'type': 'Project'}, 'sg_status_list': 'ip', 'start_date': '2025-06-16', 'time_logged': 0, 'type': 'Task'}, {'content': 'Anim Final', 'due_date': '2025-06-27', 'entity': {'id': 3503, 'name': 'SC_111A_TA_0040', 'type': 'Shot'}, 'id': 36375, 'project': {'id': 485, 'name': 'Kantara', 'type': 'Project'}, 'sg_status_list': 'ip', 'start_date': '2025-06-16', 'time_logged': 0, 'type': 'Task'}, {'content': 'Anim Final', 'due_date': '2025-05-30', 'entity': {'id': 3504, 'name': 'SC_93_DL_0010', 'type': 'Shot'}, 'id': 36376, 'project': {'id': 485, 'name': 'Kantara', 'type': 'Project'}, 'sg_status_list': 'apr', 'start_date': '2025-04-17', 'time_logged': 0, 'type': 'Task'}, {'content': 'Anim Final', 'due_date': '2025-05-30', 'entity': {'id': 3510, 'name': 'SC_209_PG_0030', 'type': 'Shot'}, 'id': 36377, 'project': {'id': 485, 'name': 'Kantara', 'type': 'Project'}, 'sg_status_list': 'apr', 'start_date': '2025-05-29', 'time_logged': 0, 'type': 'Task'}, {'content': 'Anim Final', 'due_date': '2025-06-16', 'entity': {'id': 3511, 'name': 'SC_209_PG_0050', 'type': 'Shot'}, 'id': 36378, 'project': {'id': 485, 'name': 'Kantara', 'type': 'Project'}, 'sg_status_list': 'apr', 'start_date': '2025-05-30', 'time_logged': 0, 'type': 'Task'}, {'content': 'Anim Final', 'due_date': '2025-05-30', 'entity': {'id': 3507, 'name': 'SC_93_DL_0040', 'type': 'Shot'}, 'id': 36390, 'project': {'id': 485, 'name': 'Kantara', 'type': 'Project'}, 'sg_status_list': 'apr', 'start_date': '2025-04-21', 'time_logged': 0, 'type': 'Task'}, {'content': 'Animation', 'due_date': '2025-05-05', 'entity': {'id': 3847, 'name': 'TAFR_0273', 'type': 'Shot'}, 'id': 37200, 'project': {'id': 617, 'name': 'OSS', 'type': 'Project'}, 'sg_status_list': 'apr', 'start_date': '2025-04-28', 'time_logged': 0, 'type': 'Task'}, {'content': 'Animation', 'due_date': '2025-05-05', 'entity': {'id': 3848, 'name': 'TAFR_0279', 'type': 'Shot'}, 'id': 37201, 'project': {'id': 617, 'name': 'OSS', 'type': 'Project'}, 'sg_status_list': 'apr', 'start_date': '2025-04-28', 'time_logged': 0, 'type': 'Task'}, {'content': 'Animation', 'due_date': '2025-05-07', 'entity': {'id': 3849, 'name': 'TAFR_0170', 'type': 'Shot'}, 'id': 37202, 'project': {'id': 617, 'name': 'OSS', 'type': 'Project'}, 'sg_status_list': 'apr', 'start_date': '2025-04-30', 'time_logged': 0, 'type': 'Task'}, {'content': 'Animation', 'due_date': '2025-06-27', 'entity': {'id': 7567, 'name': 'charBison', 'type': 'Asset'}, 'id': 43249, 'project': {'id': 485, 'name': 'Kantara', 'type': 'Project'}, 'sg_status_list': 'ip', 'start_date': '2025-05-30', 'time_logged': 0, 'type': 'Task'}]
    
    # for task in test_content:
    #     print(task)

    return test_content

def get_projects_from_shotgrid():
    """
    Fetches the list of projects from ShotGrid, including their thumbnail images.
    """

    projects_list = []
    try:
        # Define the fields to retrieve
        fields = ["id", "name", "image"]

        # Only projects tagged "vfx" in ShotGrid — this instance is shared
        # with the Animation business unit, and this tool only serves VFX.
        # (Previously hardcoded to one specific person's ShotGrid membership,
        # which silently hid every project that person wasn't a member of
        # from every user of this tool — that filter is gone; this is its
        # replacement, using ShotGrid's own Tag entity instead of a person.)
        projects = _get_sg().find("Project", [["tags.Tag.name", "is", "vfx"]], fields)
        
        if not projects:
            print("No projects found.")
            return None
        
        # Display the list of projects
        for idx, project in enumerate(projects, start=1):
            project_name = project['name']
            project_id = project['id']
            project_image = project.get('image', None)

            projects_list.append({'name': project_name, 'id': project_id, 'thumbnail': project_image})

        # Sort projects alphabetically by name
        projects_list.sort(key=lambda x: x['name'].lower())

        return projects_list
        
    except Exception as e:
        print(f"Error fetching projects: {e}")
        return None

def get_assets_from_shotgrid(project_id):
    """
    Fetches the list of assets and their details from ShotGrid for a specific project.
    """

    assets_list = []
    try:
        # Define the fields to retrieve
        fields = ["id", "code", "description", "sg_status_list","sg_asset_type", "created_at", "updated_at"]
        
        # Fetch assets for the selected project
        filters = [["project", "is", {"type": "Project", "id": project_id}]]
        assets = _get_sg().find("Asset", filters, fields)
        
        if not assets:
            print("No assets found.")
            return None
        
        # Display the list of assets
        for idx, asset in enumerate(assets, start=1):
            asset_name = asset['code']
            asset_id = asset['id']
            asset_status = asset.get('sg_status_list', 'Undefined')
            # print(asset_status) wtg,omt,ip
            asset_description = asset.get('description', 'No description')
            created_at = asset['created_at']
            updated_at = asset['updated_at']
            asset_type = asset.get('sg_asset_type', 'Undefined')

            if not asset_status == "omt": #and not asset_status == "wtg":
                assets_list.append({'name': asset_name, 'id': asset_id, 'status': asset_status, 'description': asset_description, 'created_at': created_at, 'updated_at': updated_at, 'asset_type': asset_type})

        # Scan the local directory for local assets
        local_assets = []
        local_assets_path = Path(general.get_env("PRODUCTION_PATH")) / "Assets" # Adjust this path as needed
        if local_assets_path.exists() and local_assets_path.is_dir():
            for item in local_assets_path.iterdir():
                if item.is_dir() and not item.name.startswith("."):
                    local_assets.append(item.name)

        # Remove or add local assets to the list
        for local_asset in local_assets:
            # Check if the local asset is already in the ShotGrid assets list
            if not any(asset['name'] == local_asset for asset in assets_list):
                # If not, add it to the list with a placeholder ID and status
                assets_list.append({'name': local_asset, 'id': None, 'status': None, 'description': None, 'created_at': None, 'updated_at': None, 'asset_type': None})

        def get_element_sort_key(asset):
            """
            Returns a sort key tuple: (element_type_order, asset_name)
            Element type is extracted from asset name prefix or asset_type field.
            """
            asset_name = asset.get('name', '')
            asset_type = asset.get('asset_type', '')
            
            # Element type mapping for sorting order: char, prop, env, vhcl, then unrecognized assets
            element_order = {'char': 0, 'prop': 1, 'env': 2, 'vhcl': 3}
            
            # Try to extract element type from asset name prefix (only lowercase prefixes)
            element_type = None
            name_lower = asset_name.lower()
            
            # Extract the alphabetic prefix (stop at uppercase letter, underscore, or first non-letter)
            # This handles camelCase like "charAbc" -> "char", and stops at "PRP_" -> ""
            prefix_letters = ''
            for char in asset_name:
                if char.isalpha() and char.islower():
                    prefix_letters += char
                else:
                    break
            
            # Only recognize lowercase prefixes - capitalized prefixes go to the end
            if prefix_letters:
                prefix_lower = prefix_letters.lower()
                # Check for prefixes (check longer prefixes first to avoid false matches)
                if len(prefix_letters) >= 4:
                    if prefix_lower.startswith('char'):
                        element_type = 'char'
                    elif prefix_lower.startswith('prop'):
                        element_type = 'prop'
                    elif prefix_lower.startswith('vhcl'):
                        element_type = 'vhcl'
                if element_type is None and len(prefix_letters) >= 3:
                    if prefix_lower.startswith('chr'):
                        element_type = 'char'
                    elif prefix_lower.startswith('prp'):
                        element_type = 'prop'
                    elif prefix_lower.startswith('env'):
                        element_type = 'env'
            else:
                # Fallback to asset_type field if prefix not found
                asset_type_lower = str(asset_type).lower() if asset_type else ''
                if 'character' in asset_type_lower or 'char' in asset_type_lower:
                    element_type = 'char'
                elif 'prop' in asset_type_lower:
                    element_type = 'prop'
                elif 'vehicle' in asset_type_lower or 'vhcl' in asset_type_lower:
                    element_type = 'vhcl'
                elif 'environment' in asset_type_lower or 'env' in asset_type_lower:
                    element_type = 'env'
            
            # Get sort order (default to 999 if element type not found)
            element_sort_order = element_order.get(element_type, 999)
            
            # Return tuple for sorting: (element_order, asset_name)
            # asset_name is used as-is for case-sensitive sorting (preserves camelCase)
            return (element_sort_order, asset_name)
        
        # Sort the assets list
        assets_list.sort(key=get_element_sort_key)
        return assets_list
        
    except Exception as e:
        print(f"Error fetching assets: {e}")
        return None
    
def get_asset_departments_from_shotgrid(project_id):
    """
    Fetches the list of departments for a specific asset from ShotGrid.
    """

    departments = []

    if project_id is None:
        return

    fields = ["code", "list_order"]
    filters = [
        ["entity_type", "is", "Asset"],
    ]
    sgDeps = _get_sg().find("Step", filters, fields)
    data = _get_sg().schema_field_read("Asset", None)
    visDeps = [v['name']['value'] for k, v in data.items() if k.startswith('step_') and v["visible"]["value"]]
    sgDeps = [sgDep for sgDep in sgDeps if sgDep["code"] in visDeps]

    # Sort departments alphabetically by code
    for sgDep in sorted(sgDeps, key=lambda x: x["code"].lower()):
        code = sgDep["code"]
        depData = {"name": code, "abbreviation": code, "defaultTasks": [code]}
        departments.append(depData)

    return departments

def get_shot_departments_from_shotgrid(project_id):
    """
    Fetches the list of departments for a specific shot from ShotGrid.
    """

    departments = []

    if project_id is None:
        return

    fields = ["code", "list_order"]
    filters = [
        ["entity_type", "is", "Shot"],
    ]
    sgDeps = _get_sg().find("Step", filters, fields)
    data = _get_sg().schema_field_read("Shot", None)
    visDeps = [v['name']['value'] for k, v in data.items() if k.startswith('step_') and v["visible"]["value"]]
    sgDeps = [sgDep for sgDep in sgDeps if sgDep["code"] in visDeps]

    # Sort departments alphabetically by code
    for sgDep in sorted(sgDeps, key=lambda x: x["code"].lower()):
        code = sgDep["code"]
        depData = {"name": code, "abbreviation": code, "defaultTasks": [code]}
        departments.append(depData)

    return departments
    


def get_sequences_from_shotgrid(project_id):
    """
    Fetches the list of sequences and their details from ShotGrid for a specific project.
    """

    sequences_list = []
    try:
        # Define the fields to retrieve
        fields = ["id", "code", "description", "sg_status_list","created_at", "updated_at"]
        
        # Fetch sequences for the selected project
        filters = [["project", "is", {"type": "Project", "id": project_id}]]
        sequences = _get_sg().find("Sequence", filters, fields)
        
        if not sequences:
            print("No sequences found for project:", project_id)
            return None
        
        # Display the list of sequences
        for idx, sequence in enumerate(sequences, start=1):
            sequence_name = sequence['code']
            sequence_id = sequence['id']
            sequence_status = sequence.get('sg_status_list', 'Undefined')
            sequence_description = sequence.get('description', 'No description')
            created_at = sequence['created_at']
            updated_at = sequence['updated_at']

            sequences_list.append({'name': sequence_name, 'id': sequence_id, 'status': sequence_status, 'description': sequence_description, 'created_at': created_at, 'updated_at': updated_at})

        # Sort sequences alphabetically by name
        sequences_list.sort(key=lambda x: x['name'].lower())

        return sequences_list
        
    except Exception as e:
        print(f"Error fetching sequences: {e}")
        return None
    
def get_shots_from_shotgrid(project_id, sequence_id):
    """
    Fetches the list of shots and their details from ShotGrid for a specific project.
    """

    shots_list = []
    try:
        # Define the fields to retrieve
        fields = [
            "id", "code", "description", "sg_status_list", "created_at", "updated_at",
            "sg_fps", "sg_status_list", "sg_cut_in", "sg_cut_out", "sg_type", "sg_resolution"
        ]
        
        # Fetch shots for the selected project and sequence
        filters = [
            ["project", "is", {"type": "Project", "id": project_id}],
            ["sg_sequence", "is", {"type": "Sequence", "id": sequence_id}]
        ]
        shots = _get_sg().find("Shot", filters, fields)
        
        if not shots:
            print("No shots found for:", sequence_id)
            return None
        
        # Display the list of shots
        for idx, shot in enumerate(shots, start=1):
            shot_name = shot['code']
            shot_id = shot['id']
            shot_status = shot.get('sg_status_list', 'Undefined')
            # print(shot_status)
            shot_description = shot.get('description', 'No description')
            created_at = shot['created_at']
            updated_at = shot['updated_at']
            frame_rate = shot.get('sg_fps', 'Undefined')
            shot_type = shot.get('sg_type', 'Undefined')
            cut_in = shot.get('sg_cut_in', 'Undefined')
            cut_out = shot.get('sg_cut_out', 'Undefined')
            resolution = shot.get('sg_resolution', 'Undefined')

            # Convert updated_at to local time and format it as HH:MM D/MM/YYYY
            if updated_at and isinstance(updated_at, datetime):
                updated_at = updated_at.astimezone().strftime("%H:%M %d/%m/%Y")

            if not shot_status == "omt":
                shots_list.append({
                    'name': shot_name,
                    'id': shot_id,
                    'status': shot_status,
                    'description': shot_description,
                    'created_at': created_at,
                    'updated_at': str(updated_at),
                    'fps': frame_rate,
                    'type': shot_type,
                    'cut_in': cut_in,
                    'cut_out': cut_out,
                    'resolution': resolution
                })

        # Sort shots by name with numeric-aware sorting (e.g., sh001, sh002, sh010)
        def shot_sort_key(shot):
            """Sort shot names with numeric awareness (e.g., sh001 < sh010)."""
            name = shot.get('name', '')
            # Extract all numbers from the shot name
            numbers = re.findall(r'\d+', name)
            if numbers:
                # Use the first number found for primary sorting, then the full name
                return (int(numbers[0]), name)
            # If no numbers found, sort alphabetically
            return (float('inf'), name)
        
        shots_list.sort(key=shot_sort_key)
        return shots_list
        
    except Exception as e:
        print(f"Error fetching shots: {e}")
        return None
    

def create_new_local_element(view, current_path):
    """
    Creates a new local element.
    """
    # Logic to create a new folder
    folder_name, ok = QInputDialog.getText(view, "New Local Element", "Enter Element name:")
    if ok and folder_name:
        new_folder_path = os.path.join(current_path, folder_name)
        try:
            os.makedirs(new_folder_path)
            print(f"Created new element: {new_folder_path}")
            return str(folder_name)
        except Exception as e:
            print(f"Failed to create element: {e}")
            return False
        

class SyncDataThread(QThread):
    progress_changed = Signal(int)
    status_changed = Signal(str)
    finished_signal = Signal(bool)
    
    def run(self):
        """
        Syncs data from ShotGrid to the local file system as local_data.json.
        """
        local_data_path = Path("Q:/METAL/data/")
        try:
            self.status_changed.emit("Initializing sync...")
            self.progress_changed.emit(5)
            
            # Initialize the data structure
            local_data = {
                "projects": [],
                "assets": [],
                "sequences": [],
                "shots": [],
                "asset_departments": [],
                "shot_departments": []
            }
            
            # Get projects
            self.status_changed.emit("Fetching projects...")
            self.progress_changed.emit(10)
            projects = get_projects_from_shotgrid()
            
            if projects:
                total_projects = len(projects)
                for i, project in enumerate(projects):
                    self.status_changed.emit(f"Processing project: {project['name']}")
                    progress = 10 + (i * 20 // total_projects)
                    self.progress_changed.emit(progress)
                    
                    # Download and save thumbnail locally
                    thumbnail_path = None
                    if project["thumbnail"]:
                        try:
                            # Create thumbnails directory
                            thumbnails_dir = local_data_path / "thumbnails"
                            thumbnails_dir.mkdir(parents=True, exist_ok=True)
                            
                            # Generate filename from project name and thumbnail URL
                            import urllib.parse
                            parsed_url = urllib.parse.urlparse(project["thumbnail"])
                            file_extension = Path(parsed_url.path).suffix or '.jpg'
                            safe_name = "".join(c for c in project["name"] if c.isalnum() or c in (' ', '-', '_')).rstrip()
                            thumbnail_filename = f"{safe_name}_{project['id']}{file_extension}"
                            thumbnail_local_path = thumbnails_dir / thumbnail_filename
                            
                            # Download thumbnail
                            import urllib.request
                            urllib.request.urlretrieve(project["thumbnail"], thumbnail_local_path)
                            thumbnail_path = str(thumbnail_local_path)
                            print(f"Downloaded thumbnail for {project['name']}: {thumbnail_path}")
                        except Exception as e:
                            print(f"Failed to download thumbnail for {project['name']}: {e}")
                    
                    local_data["projects"].append({
                        "id": project["id"],
                        "name": project["name"],
                        "thumbnail": thumbnail_path,
                    })
            
            self.progress_changed.emit(30)
            
            # For each project, get assets, sequences, and shots
            total_projects = len(local_data["projects"])
            for proj_idx, project in enumerate(local_data["projects"]):
                project_id = project["id"]
                base_progress = 30 + (proj_idx * 60 // total_projects)
                
                # Get assets for this project
                self.status_changed.emit(f"Fetching assets for {project['name']}...")
                self.progress_changed.emit(base_progress + 5)
                assets = get_assets_from_shotgrid(project_id)
                if assets:
                    for asset in assets:
                        # Convert datetime objects to strings if they exist
                        created_at = asset["created_at"].strftime("%Y-%m-%d") if asset["created_at"] else None
                        updated_at = asset["updated_at"].strftime("%Y-%m-%d") if asset["updated_at"] else None
                        
                        local_data["assets"].append({
                            "id": asset["id"],
                            "name": asset["name"],
                            "project_id": project_id,
                            "status": asset["status"],
                            "description": asset["description"],
                            "created_at": created_at,
                            "updated_at": updated_at,
                            "asset_type": asset["asset_type"]
                        })
                
                # Get sequences for this project
                self.status_changed.emit(f"Fetching sequences for {project['name']}...")
                self.progress_changed.emit(base_progress + 10)
                sequences = get_sequences_from_shotgrid(project_id)
                if sequences:
                    for sequence in sequences:
                        created_at = sequence["created_at"].strftime("%Y-%m-%d") if sequence["created_at"] else None
                        updated_at = sequence["updated_at"].strftime("%Y-%m-%d") if sequence["updated_at"] else None
                        
                        local_data["sequences"].append({
                            "id": sequence["id"],
                            "name": sequence["name"],
                            "project_id": project_id,
                            "status": sequence["status"],
                            "description": sequence["description"],
                            "created_at": created_at,
                            "updated_at": updated_at
                        })
                        
                        # Get shots for each sequence
                        self.status_changed.emit(f"Fetching shots for {sequence['name']}...")
                        shots = get_shots_from_shotgrid(project_id, sequence["id"])
                        if shots:
                            for shot in shots:
                                created_at = shot["created_at"].strftime("%Y-%m-%d") if shot["created_at"] else None
                                
                                local_data["shots"].append({
                                    "id": shot["id"],
                                    "name": shot["name"],
                                    "project_id": project_id,
                                    "sequence_id": sequence["id"],
                                    "status": shot["status"],
                                    "description": shot["description"],
                                    "created_at": created_at,
                                    "updated_at": shot["updated_at"],
                                    "fps": shot["fps"],
                                    "type": shot["type"],
                                    "cut_in": shot["cut_in"],
                                    "cut_out": shot["cut_out"],
                                    "resolution": shot["resolution"]
                                })
                
                # Get departments (only need to do this once per project type)
                if not local_data["asset_departments"]:
                    self.status_changed.emit("Fetching asset departments...")
                    asset_deps = get_asset_departments_from_shotgrid(project_id)
                    if asset_deps:
                        local_data["asset_departments"] = asset_deps
                
                if not local_data["shot_departments"]:
                    self.status_changed.emit("Fetching shot departments...")
                    shot_deps = get_shot_departments_from_shotgrid(project_id)
                    if shot_deps:
                        local_data["shot_departments"] = shot_deps
            
            # Ensure the Q:/pipeline directory exists
            self.status_changed.emit("Saving data to file...")
            self.progress_changed.emit(90)
            pipeline_dir = local_data_path
            pipeline_dir.mkdir(parents=True, exist_ok=True)
            
            # Save to JSON file
            json_file_path = pipeline_dir / "local_data.json"
            with open(json_file_path, 'w', encoding='utf-8') as f:
                json.dump(local_data, f, indent=4, ensure_ascii=False)
            
            self.status_changed.emit("Sync completed successfully!")
            self.progress_changed.emit(100)
            print(f"Successfully synced data to {json_file_path}")
            self.finished_signal.emit(True)
            
        except Exception as e:
            self.status_changed.emit(f"Error: {str(e)}")
            print(f"Error syncing data to local: {e}")
            self.finished_signal.emit(False)

def sync_to_local_data():
    """
    Shows a progress dialog and syncs data from ShotGrid to the local file system.
    """
    # Create progress dialog
    progress_dialog = QProgressDialog("Syncing data from ShotGrid...", "Cancel", 0, 100)
    progress_dialog.setWindowTitle("Data Sync")
    progress_dialog.setWindowIcon(general.get_icon('logos/flow.png'))
    progress_dialog.setWindowModality(Qt.WindowModal)
    progress_dialog.setMinimumDuration(0)
    progress_dialog.show()
    
    # Create and start sync thread
    sync_thread = SyncDataThread()
    
    # Connect signals
    sync_thread.progress_changed.connect(progress_dialog.setValue)
    sync_thread.status_changed.connect(progress_dialog.setLabelText)
    
    def on_finished(success):
        progress_dialog.close()
        if success:
            print("Data sync completed successfully!")
        else:
            print("Data sync failed!")
    
    def on_canceled():
        if sync_thread.isRunning():
            sync_thread.terminate()
            sync_thread.wait()
    
    sync_thread.finished_signal.connect(on_finished)
    progress_dialog.canceled.connect(on_canceled)
    
    sync_thread.start()
    
    # Keep the dialog responsive
    while sync_thread.isRunning():
        QApplication.processEvents()
        if progress_dialog.wasCanceled():
            break
    
    return sync_thread.isFinished()


def get_all_tasks_of_shot(shot_name,project_name):
    """
    Fetches all tasks for a specific shot from ShotGrid.
    """
    if not shot_name:
        print("Shot Name is missing.")
        return []
    if not project_name:
        print("Project Name is missing.")
        return []

    # Try to get shot_id from shot_name
    shot = _get_sg().find_one("Shot", [["code", "is", shot_name], ["project.Project.name", "is", project_name]], ["id"])
    if shot:
        shot_id = shot["id"]
    else:
        print(f"Shot with name '{shot_name}' in project '{project_name}' not found.")
        return []

    print("Fetching tasks for shot:", shot_name)
    filters = [
        ["entity.Shot.code", "is", shot_name],
        ["project.Project.name", "is", project_name]
    ]
    fields = ["id", "project", "sg_sequence", "content", "sg_status_list", "start_date", "due_date"]
    tasks = _get_sg().find("Task", filters, fields)
    
    if not tasks:
        print(f"No tasks found for shot: {shot_name} in project: {project_name}")
        return []

    total = len(tasks)
    for idx, task in enumerate(tasks):
        print(f"Processing task {idx+1}/{total}...")
        timelog_filters = [
            ["entity", "is", {'type': 'Task', 'id': task['id']}]
        ]
        timelog_fields = ['duration']
        timelogs = _get_sg().find("TimeLog", timelog_filters, timelog_fields)
        total_duration = sum(tl.get('duration', 0) or 0 for tl in timelogs)
        task['time_logged'] = total_duration

    print("Tasks fetched successfully.")
    return tasks

