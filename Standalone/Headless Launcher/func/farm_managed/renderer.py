"""Which renderer a submitted pass uses -- read from the analysis, never guessed.

The analyzer stores, per pass, `rop_info[(file_key, rop_path)]["renderer"]`
(func/hython_scripts.py `_rop_renderer_report`): the ROP's `current` token, the
`settings_family` of its render-settings LOP, and `effective`, the exact
delegate the render driver will use. The husk backend needs that at SUBMIT
time, to pick the render job's delegate and its Deadline limit.

`job_data` (built by the legacy submit loop, which is not edited) does not
carry the renderer, so the job is matched back to its rop_info entry the same
way the submit loop builds it: `rop_path` is the key's rop path, and `name` is
`<source hip stem>__<rop name>`.

Pure Python, no Qt, no hou.
"""

import os

FAMILY_KARMA = "karma"
FAMILY_RENDERMAN = "renderman"

# Same defaults as the driver/analyzer `_rop_renderer_report`.
DEFAULT_DELEGATE = {
    FAMILY_KARMA: "BRAY_HdKarma",
    FAMILY_RENDERMAN: "HdPrmanLoaderRendererPlugin",
}

# Which managed limit kind (mode.limit_groups key) each family renders under.
LIMIT_KIND = {FAMILY_KARMA: "karma", FAMILY_RENDERMAN: "rman"}


def family_from_token(token):
    """COPY of `_renderer_family_from_token` in func/hython_scripts.py
    (HYTHON_INSPECT_SCRIPT). Edit both together."""
    tl = (token or "").lower()
    if tl.startswith("bray_hdkarma") or "karma" in tl:
        return FAMILY_KARMA
    if "hdprman" in tl or "prman" in tl or "renderman" in tl:
        return FAMILY_RENDERMAN
    return None


def _source_stem(file_key, info):
    src = info.get("source_file") or file_key or ""
    return os.path.splitext(os.path.basename(str(src)))[0]


def find_pass_info(rop_info, job_data):
    """Return the rop_info entry for this job, or None if it cannot be matched
    unambiguously."""
    rop_path = job_data.get("rop_path") or ""
    name = job_data.get("name") or ""
    suffix = "__" + os.path.basename(rop_path)
    if not rop_path or not name.endswith(suffix):
        return None
    stem = name[: -len(suffix)]
    matches = [
        info for key, info in (rop_info or {}).items()
        if isinstance(key, tuple) and len(key) == 2 and key[1] == rop_path
        and isinstance(info, dict) and _source_stem(key[0], info) == stem
    ]
    return matches[0] if len(matches) == 1 else None


def pass_renderer(rop_info, job_data):
    """{"family": ..., "delegate": ...} for a job, or None when unknown.

    `delegate` is the analyzer's `effective` token when its family agrees, else
    the family default -- the same rule the render driver applies.
    """
    info = find_pass_info(rop_info, job_data)
    if info is None:
        return None
    report = info.get("renderer") or {}
    family = report.get("settings_family") or report.get("current_family")
    if family == "zebu":
        family = FAMILY_RENDERMAN
    if family not in DEFAULT_DELEGATE:
        return None
    delegate = report.get("effective") or ""
    if family_from_token(delegate) != family:
        delegate = DEFAULT_DELEGATE[family]
    return {"family": family, "delegate": delegate}
