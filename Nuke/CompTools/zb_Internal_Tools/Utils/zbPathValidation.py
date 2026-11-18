# pathcheck.py
#
# Nuke path validator
#
# Validates configured node paths against approved regex patterns and
# appends a warning to the node label when necessary.
#
# Validation order:
#
#   Allowed   -> No warning
#   Moderate  -> Moderate warning
#   Else       -> Critical warning
#
# Supported sources:
#   - Read.file
#   - Group.aov-path (if the knob exists)
#
# Usage:
#
#     import pathcheck
#     nuke.addOnScriptLoad(pathcheck.validate_paths)
#
# Optional menu item:
#
#     nuke.menu("Nuke").addCommand(
#         "Utilities/Recheck Path Validation",
#         pathcheck.validate_paths
#     )
#

import os
import re

import nuke


# =============================================================================
# CONFIGURATION
# =============================================================================

# Node classes and knobs to validate.
PATH_SOURCES = [
    ("Read", "file"),
    ("Group", "base_path"),
]

root_Paths = [
    r"Q:/METAL/",
    r"|Z:/METAL/",
    r"|//zasbgrstr005/tcstorage1/METAL/",
]

ROOT_PREFIX = f"(?:{''.join(root_Paths)})"

# Paths matching these patterns are considered valid.
ALLOWED_PATTERNS = [
    rf"^{ROOT_PREFIX}projects/{{show}}/Production/Shots/{{seq}}/{{shot}}/comp.*$",
    rf"^{ROOT_PREFIX}projects/{{show}}/Production/Shots/{{seq}}/{{shot}}/Plates.*$",
    rf"^{ROOT_PREFIX}projects/{{show}}/Production/Shots/{{seq}}/{{shot}}/dmp.*$",
    rf"^{ROOT_PREFIX}projects/{{show}}/Production/Shots/{{seq}}/{{shot}}/Publish.*$",
    rf"^{ROOT_PREFIX}projects/{{show}}/Production/Shots/{{seq}}/{{shot}}/lighting/unreal.*$",
    rf"^{ROOT_PREFIX}projects/{{show}}/Production/Shots/{{seq}}/{{shot}}/efx/release/FX Renders/.*$",
    rf"^{ROOT_PREFIX}projects/{{show}}/Production/Shots/{{seq}}/[^/]+/output/.*$",
    rf"^Q:/library_Elements/.*$",


    # Examples:
    # rf"^{ROOT_PREFIX}projects/{{show}}/Production/Shots/{{seq}}/{{shot}}/[^/]+/final/.*$",
]


# Paths matching these patterns receive a moderate warning.
MODERATE_PATTERNS = [
    rf"^{ROOT_PREFIX}projects/{{show}}/Production/Shots/{{seq}}/{{shot}}/.*$",
]


MARKERS = {
    "critical": "❴PC:C❵",
    "moderate": "❴PC:M❵",
}


MESSAGES = {
    "critical": "<font color=red>Path is outside approved show structure.</font>",
    "moderate": "<font color=orange>Path is outside preferred location.</font>",
}


# =============================================================================
# CONTEXT
# =============================================================================

_SCRIPT_CONTEXT_RE = re.compile(
    r"projects/(?P<show>[^/]+)/Production/Shots/"
    r"(?P<seq>[^/]+)/(?P<shot>[^/]+)/",
    re.IGNORECASE,
)


def get_script_context():
    script_path = nuke.root().name().replace("\\", "/")

    match = _SCRIPT_CONTEXT_RE.search(script_path)

    if not match:
        return None, None, None

    return (
        match.group("show"),
        match.group("seq"),
        match.group("shot"),
    )


def expand_pattern(pattern, context):
    """
    Replace placeholders in regex patterns.
    """

    if not context:
        # Fallback to general patterns if no context is found (e.g. script not saved)
        context = {
            "show": "[^/]+",
            "seq": "[^/]+",
            "shot": "[^/]+",
        }

    escaped_context = {k: re.escape(v) for k, v in context.items()}
    return pattern.format(**escaped_context)


# =============================================================================
# LABEL HELPERS
# =============================================================================

def remove_pathcheck_lines(label):
    """
    Remove existing PATHCHECK warnings while preserving user labels.
    """

    if not label:
        return ""

    cleaned = []

    for line in label.splitlines():
        if "❴PC:" not in line:
            cleaned.append(line)

    return "\n".join(cleaned)


def set_warning_label(node, severity):
    """
    Apply warning label while preserving user labels.
    """

    label_knob = node["label"]

    label = remove_pathcheck_lines(label_knob.value())

    if severity is None:
        label_knob.setValue(label)
        return

    warning = "{} {}".format(
        MARKERS[severity],
        MESSAGES[severity],
    )

    if label.strip():
        label = "{}\n\n{}".format(label.rstrip(), warning)
    else:
        label = warning

    label_knob.setValue(label)

# =============================================================================
# Clear warnings
# =============================================================================

def clear_pathcheck_warnings():
    """
    Remove all PATHCHECK warnings from all node labels.

    Returns:
        int: Number of modified nodes.
    """

    count = 0

    for node in nuke.allNodes(recurseGroups=True):

        if "label" not in node.knobs():
            continue

        label_knob = node["label"]

        original = label_knob.value()
        cleaned = remove_pathcheck_lines(original)

        if cleaned != original:
            label_knob.setValue(cleaned)
            count += 1

    return count


# =============================================================================
# VALIDATION
# =============================================================================

def matches_any(path, patterns, context):
    """
    Check whether path matches any regex pattern.
    """

    for pattern in patterns:
        pattern = expand_pattern(pattern, context)

        if re.match(pattern, path, re.IGNORECASE):
            return True

    return False


def get_path_severity(path, context):
    """
    Determine validation result.

    Returns:
        None
        "moderate"
        "critical"
    """

    path = path.replace("\\", "/")

    if matches_any(path, ALLOWED_PATTERNS, context):
        return None

    if matches_any(path, MODERATE_PATTERNS, context):
        return "moderate"

    return "critical"


# =============================================================================
# MAIN
# =============================================================================

def validate_paths():
    """
    Validate all configured node paths.

    Returns:
        dict containing counts.
    """

    show, seq, shot = get_script_context()
    if show and seq and shot:
        context = {"show": show, "seq": seq, "shot": shot}
    else:
        context = None

    results = {
        "allowed": 0,
        "moderate": 0,
        "critical": 0,
    }

    for node in nuke.allNodes(recurseGroups=True):

        for node_class, knob_name in PATH_SOURCES:

            if node.Class() != node_class:
                continue

            if knob_name not in node.knobs():
                continue

            try:
                path = node[knob_name].evaluate()
            except Exception:
                continue

            if not path:
                continue

            severity = get_path_severity(path, context)

            set_warning_label(node, severity)
            print ("added warnings to node labels")

            if severity is None:
                results["allowed"] += 1
            else:
                results[severity] += 1

            break

    return results


# =============================================================================
# OPTIONAL MENU REGISTRATION
# =============================================================================

# Uncomment if desired:
#
nuke.addOnScriptLoad(validate_paths)
nuke.menu("Nuke").addCommand("ZebuFX/Path Validation/Recheck",validate_paths)
nuke.menu("Nuke").addCommand("ZebuFX/Path Validation/Clear Warnings",clear_pathcheck_warnings)