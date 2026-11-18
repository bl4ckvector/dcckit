import hou
import re
import os


def version_up(element_name=None):
    # Validate environment variables
    env_keys = ["DEPARTMENT", "SHOT", "SEQUENCE", "SHOW", "PATH", "USER"]
    env_values = {key: hou.getenv(key) for key in env_keys}
    missing = [key for key, val in env_values.items() if not val]

    if missing:
        hou.ui.displayMessage(
            f"METAL ERROR\n"
            f"Missing or empty environment variables:\n{', '.join(missing)}\n\n"
            f"Please open Houdini through Metal to ensure proper environment setup.",
            buttons=("OK",),
            default_choice=0,
            close_choice=0,
            severity=hou.severityType.Error
        )
        return

    # Sanitize element_name: lowercase, spaces/special chars → underscores
    if element_name:
        element_name = re.sub(r"\W", "_", element_name.strip().lower())
        element_name = re.sub(r"_+", "_", element_name).strip("_")
        if not element_name:
            element_name = None

    hipfile = hou.hipFile.path()
    pattern = r"^(?P<shot>[A-Z0-9]+_\d+)_(?P<department>[a-z]+)_(?P<descriptor>.+_)?(?P<version>v\d+)$"

    if not hipfile or hou.hipFile.isNewFile():
        # New/untitled file — derive names from environment variables
        shot = env_values["SHOT"]
        dept = env_values["DEPARTMENT"].lower()
        descriptor = None
        version_str = None
        pad = 3
        base_path = env_values["PATH"].replace("\\", "/").rstrip("/")
        if not base_path.endswith("houdini"):
            base_path += "/houdini"
    else:
        # Existing file — parse and validate filename
        basename = os.path.splitext(os.path.basename(hipfile))[0]
        match = re.match(pattern, basename)

        if not match:
            hou.ui.displayMessage(
                f"METAL ERROR\n"
                f"Filename '{basename}' does not match the expected pattern:\n"
                f"SHOT_department_v###.hip  or  SHOT_department_descriptor_v###.hip\n\n"
                f"Please open Houdini through Metal and ensure proper naming convention.",
                buttons=("OK",),
                default_choice=0,
                close_choice=0,
                severity=hou.severityType.Error
            )
            return

        shot = match.group("shot")
        dept = match.group("department")
        descriptor = match.group("descriptor")  # e.g. "fire_" or None
        version_str = match.group("version")
        pad = max(len(version_str) - 1, 3)

        parts = hipfile.replace("\\", "/").split("/")
        try:
            base_path = "/".join(parts[: parts.index("houdini") + 1])
        except ValueError:
            hou.ui.displayMessage(
                "METAL ERROR\n"
                f"Could not find 'houdini' directory in path:\n{hipfile}",
                buttons=("OK",),
                default_choice=0,
                close_choice=0,
                severity=hou.severityType.Error
            )
            return

    # Resolve license-appropriate extension
    lic_dict = {
        "Commercial": "hip",
        "Indie": "hiplc",
        "Apprentice": "hipnc",
        "ApprenticeHD": "hipnc",
        "Education": "hipnc",
    }
    ext = lic_dict.get(hou.licenseCategory().name(), "hip")

    user = env_values["USER"].replace(".", "_")
    save_dir = f"{base_path}/{user}/hip"
    os.makedirs(save_dir, exist_ok=True)

    # Determine the effective descriptor for the new file
    new_descriptor = f"{element_name}_" if element_name else (descriptor or "")
    stem = f"{shot}_{dept}_{new_descriptor}"

    # Scan save_dir for existing versions of this stem to avoid overwriting
    existing_versions = []
    ver_scan = re.compile(rf"^{re.escape(stem)}(v\d+)$")
    if os.path.isdir(save_dir):
        for fname in os.listdir(save_dir):
            name_only = os.path.splitext(fname)[0]
            m = ver_scan.match(name_only)
            if m:
                existing_versions.append(int(m.group(1)[1:]))

    if existing_versions:
        next_ver = max(existing_versions) + 1
    elif element_name or not version_str:
        next_ver = 1  # new descriptor or new file — start fresh
    else:
        next_ver = int(version_str[1:]) + 1  # same descriptor, no files yet

    new_version = f"v{next_ver:0{pad}d}"
    new_basename = f"{stem}{new_version}"
    save_path = f"{save_dir}/{new_basename}.{ext}"

    hou.hipFile.save(file_name=save_path, save_to_recent_files=True)

    msg = f"Version Up: {new_basename}.{ext}"
    hou.ui.setStatusMessage(msg, severity=hou.severityType.ImportantMessage)