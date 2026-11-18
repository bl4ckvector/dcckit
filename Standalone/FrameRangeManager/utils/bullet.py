import json
from pathlib import Path
from datetime import datetime

# Path to the local JSON file
LOCAL_DATA_FILE = Path("Q:/METAL/data/local_data.json")

def load_local_data():
    """
    Loads data from the local JSON file.
    """
    if not LOCAL_DATA_FILE.exists():
        print(f"Error: Local data file '{LOCAL_DATA_FILE}' not found.")
        return None

    try:
        with open(LOCAL_DATA_FILE, "r") as file:
            return json.load(file)
    except Exception as e:
        print(f"Error loading local data: {e}")
        return None

def get_projects_from_shotgrid():
    """
    Fetches the list of projects from the local JSON file.
    """
    data = load_local_data()
    if not data or "projects" not in data:
        print("No projects found in local data.")
        return None

    projects_list = []
    for project in data["projects"]:
        projects_list.append({
            'name': project.get('name', 'Unnamed Project'),
            'id': project.get('id', 'Undefined'),
            'thumbnail': project.get('thumbnail', None)
        })

    return projects_list

def get_assets_from_shotgrid(project_id):
    """
    Fetches the list of assets for a specific project from the local JSON file.
    """
    data = load_local_data()
    if not data or "assets" not in data:
        print("No assets found in local data.")
        return None

    assets_list = []
    for asset in data["assets"]:
        if asset.get("project_id") == project_id:
            assets_list.append({
                'name': asset.get('name', 'Unnamed Asset'),
                'id': asset.get('id', 'Undefined'),
                'status': asset.get('status', 'Undefined'),
                'description': asset.get('description', 'No description'),
                'created_at': asset.get('created_at', 'Undefined'),
                'updated_at': asset.get('updated_at', 'Undefined'),
                'asset_type': asset.get('asset_type', 'Undefined')
            })

    return assets_list

def get_asset_departments_from_shotgrid(project_id):
    """
    Fetches the list of departments for assets from the local JSON file.
    """
    data = load_local_data()
    if not data or "asset_departments" not in data:
        print("No asset departments found in local data.")
        return None

    return data["asset_departments"]

def get_shot_departments_from_shotgrid(project_id):
    """
    Fetches the list of departments for shots from the local JSON file.
    """
    data = load_local_data()
    if not data or "shot_departments" not in data:
        print("No shot departments found in local data.")
        return None

    return data["shot_departments"]

def get_sequences_from_shotgrid(project_id):
    """
    Fetches the list of sequences for a specific project from the local JSON file.
    """
    data = load_local_data()
    if not data or "sequences" not in data:
        print("No sequences found in local data.")
        return None

    sequences_list = []
    for sequence in data["sequences"]:
        if sequence.get("project_id") == project_id:
            sequences_list.append({
                'name': sequence.get('name', 'Unnamed Sequence'),
                'id': sequence.get('id', 'Undefined'),
                'status': sequence.get('status', 'Undefined'),
                'description': sequence.get('description', 'No description'),
                'created_at': sequence.get('created_at', 'Undefined'),
                'updated_at': sequence.get('updated_at', 'Undefined')
            })

    return sequences_list

def get_shots_from_shotgrid(project_id, sequence_id):
    """
    Fetches the list of shots for a specific sequence from the local JSON file.
    """
    data = load_local_data()
    if not data or "shots" not in data:
        print("No shots found in local data.")
        return None

    shots_list = []
    for shot in data["shots"]:
        if shot.get("project_id") == project_id and shot.get("sequence_id") == sequence_id:
            updated_at = shot.get('updated_at', 'Undefined')
            if updated_at and isinstance(updated_at, str):
                try:
                    updated_at = datetime.fromisoformat(updated_at).strftime("%H:%M %d/%m/%Y")
                except ValueError:
                    pass

            shots_list.append({
                'name': shot.get('name', 'Unnamed Shot'),
                'id': shot.get('id', 'Undefined'),
                'status': shot.get('status', 'Undefined'),
                'description': shot.get('description', 'No description'),
                'created_at': shot.get('created_at', 'Undefined'),
                'updated_at': updated_at,
                'fps': shot.get('fps', 'Undefined'),
                'type': shot.get('type', 'Undefined'),
                'cut_in': shot.get('cut_in', 'Undefined'),
                'cut_out': shot.get('cut_out', 'Undefined')
            })

    return shots_list

def sync_to_local_data():
    # Display a message indicating that the sync function if offline
    print("Syncing to local data is not available in offline mode.")
    # show a qmessage box with the message
    from PySide6.QtWidgets import QMessageBox
    QMessageBox.information(None, "Sync Offline", "Syncing to local data is not available in offline mode.")
    return None
