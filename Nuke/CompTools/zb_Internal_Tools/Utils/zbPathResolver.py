import os
import re

import nuke

# --- Token Configuration ---
# Define static fallback tokens here
DEFAULT_TOKENS = {
    "{QBase}": "Q:/METAL/projects",
    "{prod}": "Production/Shots",
    "{4pad}": "####",
    "{vender}": "ZBU",
}

# Define mapping for environment variables to tokens.
# Format: "{token}": ("ENV_VAR_NAME", is_required_boolean)
# If is_required is True and the variable is missing, a warning will be appended to the info UI.
ENV_TOKENS = {
    "{user}": ("USERNAME", False),
    "{show}": ("METAL_SHOW", True),
    "{seq}": ("METAL_SEQ", True),
    "{shot}": ("METAL_SHOT", True),
    "{dept}": ("METAL_DEPT", True),
    "{shotPath}": ("METAL_SHOTPATH", True),
    "{jobPath}": ("JOB_PATH", True),
    "{prodPath}": ("PRODUCTION_PATH", True),
}
# ---------------------------


def get_script_info():
    """Parses the current script name and returns its parts as a dictionary."""
    try:
        script_path = nuke.root().name()
    except ValueError:
        return None
    
    if script_path == "Root":
        return None
    try:
        # Strip extension (e.g., .nk)
        base_filename = os.path.basename(script_path).replace(".nk", "")
        # Split by underscore, filtering out empty strings
        parts = [p for p in base_filename.split("_") if p]

        if len(parts) < 6:  # Require at least enough parts for the new structure
            return None

        # Parse version part from the last element, which might contain a dot (e.g., v003.002)
        v_parts = parts[-1].split(".")
        vmajor = v_parts[0] if len(v_parts) > 0 else parts[-1]
        vminor = v_parts[1] if len(v_parts) > 1 else ""

        info = {
            "fseq_fshot": f"{parts[0]}_{parts[1]}_{parts[2]}_{parts[3]}",
            "fseq": f"{parts[0]}_{parts[1]}",
            "fshot": f"{parts[2]}_{parts[3]}",
            "task": parts[4],
            "subName": parts[-2],
            "vmajor": vmajor,
            "vminor": vminor,
        }
        return info
    except Exception:
        print(f"[pathResolver] Error parsing script name {script_path}")
        return None


def resolve_path(template, version=None, subcategory="", is_info=False, missing_out=None):
    """Resolves a file path template by replacing tokens with actual values."""
    if not template:
        return ""

    # Load default tokens
    tokens = DEFAULT_TOKENS.copy()

    missing_contexts = []
    for token, (env_key, is_required) in ENV_TOKENS.items():
        val = os.environ.get(env_key)
        if val:
            tokens[token] = val
        elif is_required:
            missing_contexts.append(env_key)

    # Extract info from current script
    script_info = get_script_info()
    if script_info:
        for k, v in script_info.items():
            tokens[f"{{{k}}}"] = str(v)

    # Handle version token (expects integer or formatted string)
    if version is not None:
        tokens["{version}"] = format_version_string(version)
    else:
        tokens["{version}"] = ""

    # Handle subcategory token
    tokens["{subcategory}"] = str(subcategory) if subcategory else ""

    # print(
    #     f"[pathResolver] Tokens -> Version: {tokens.get('{version}')}, Subcategory: '{tokens.get('{subcategory}')}'"
    # )

    resolved = template
    for token, value in tokens.items():
        if value:  # Only replace if value is not empty
            resolved = resolved.replace(token, str(value))

    #print(f"[pathResolver] Initial resolution: {resolved}")

    # Check if unresolved tokens match any knob on the current node
    unresolved_tokens = re.findall(r'\{([^}]+)\}', resolved)
    if unresolved_tokens:
        try:
            node = nuke.thisNode()
        except Exception:
            node = None
            
        for t in unresolved_tokens:
            token_str = f"{{{t}}}"
            if node and t in node.knobs():
                val = str(node[t].value())
                resolved = resolved.replace(token_str, val)
            else:
                if token_str not in missing_contexts:
                    missing_contexts.append(token_str)

    final_path = resolved
    
    # Export the missing contexts to the caller if a list was provided
    if missing_out is not None:
        for m in missing_contexts:
            if m not in missing_out:
                missing_out.append(m)
        
    #print(f"[pathResolver] Final path: {final_path}")
    return final_path


def format_version_string(num):
    """Converts integer to 'v001' format."""
    if num is None:
        return "v001"
    try:
        return f"v{int(num):03d}"
    except ValueError:
        return str(num)
