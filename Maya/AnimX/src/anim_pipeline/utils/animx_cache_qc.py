# animx_cache_qc.py
# ---------------------------------
# QC for animators: does a published animation cache reach the downstream
# departments intact? This module is the pure half - resolution, version
# comparison and the QC report. Maya-side staging lives in animx_cache_stage.py
# and the Qt window in animx_cache_gather.py.
#
# The CFX master (publish/master/cfx/{shot}_cfx.usda) is the first downstream
# consumer of animation geometry, so it is the only file the tool looks at.
#
# The report is built from files that already exist - the master's header, its
# CFX contract, shot_manifest.json and shot_pins.json - so it catches the
# failures a viewport cannot show: a dept rebuild that never ran, a version pin
# holding an old cache, a missing publish, an overlay baked from another version.
#
# Nothing here imports Qt or Maya, so the QC layer is testable outside a DCC
# (Maya/AnimX/tests/test_cache_qc.py).
#
# This is the single implementation of the tool: METAL's Cache Preview menu item
# delegates here instead of keeping its own copy.
# ---------------------------------

import json
import os
import re
from pathlib import Path


# ---------------------------------------------------------------------------
# QC vocabulary
# ---------------------------------------------------------------------------

QC_PASS = "PASS"
QC_INFO = "INFO"
QC_WARN = "WARN"
QC_FAIL = "FAIL"


# Scopes the CFX rebuild is expected to switch off (usdManager._CFX_DEACTIVATE:
# rig + mtl, with rig kept active in UsdSkel mode). Anything else being
# deactivated is a USD Super edit the animator should know about.
_EXPECTED_CFX_DEACTIVATED = {"rig", "mtl"}

_VERSION_RE = re.compile(r"^v(\d+)$")


# ---------------------------------------------------------------------------
# SHOT / PATH RESOLUTION
# ---------------------------------------------------------------------------

def get_shots_root():
    """Return Shots root path for the jobbed-in show (PRODUCTION_PATH/Shots)."""
    production = os.environ.get("PRODUCTION_PATH")
    if not production:
        return None
    shots_path = Path(production) / "Shots"
    return shots_path if shots_path.exists() else None


def list_sequences_and_shots():
    """
    List sequences (first level under Shots) and shots (second level) for the jobbed-in show.
    Returns: list of dicts [{"sequence": str, "shot": str, "path": Path}, ...]
    """
    root = get_shots_root()
    if not root:
        return []
    result = []
    for seq_dir in sorted(root.iterdir()):
        if not seq_dir.is_dir():
            continue
        seq_name = seq_dir.name
        for shot_dir in sorted(seq_dir.iterdir()):
            if not shot_dir.is_dir():
                continue
            result.append({
                "sequence": seq_name,
                "shot": shot_dir.name,
                "path": shot_dir,
            })
    return result


def get_current_job_shot():
    """Return (sequence, shot) for the jobbed-in shot, or (None, None).

    JOB_PATH is {shot_or_asset}/{department}, so JOB_PATH.parent is the shot root
    and its parent is the sequence folder. Asset jobs are rejected by checking
    that the grandparent is the Shots root.
    """
    job = os.environ.get("JOB_PATH")
    if not job:
        return (None, None)
    shot_dir = Path(job).parent
    seq_dir = shot_dir.parent
    if seq_dir.parent.name.lower() != "shots":
        return (None, None)
    return (seq_dir.name, shot_dir.name)


def get_cfx_master_usd(shot_path):
    """Return publish/master/cfx/{shot}_cfx.usda, or None if it has not been built.

    Written by usdManager.rebuild_cfx_shot_usd on every animation publish (it
    needs a published layout first, for the stage_layout it sublayers). The old
    combined publish/master/{shot}_master.usda has not been written since the
    manifest + contract refactor.
    """
    shot_path = Path(shot_path)
    master = shot_path / "publish" / "master" / "cfx" / f"{shot_path.name}_cfx.usda"
    return str(master) if master.is_file() else None


def get_cfx_contract_path(shot_path):
    """Return the CFX contract path (may not exist)."""
    shot_path = Path(shot_path)
    return shot_path / "publish" / "master" / "cfx" / f"{shot_path.name}_cfx_contract.json"


def _read_json(path):
    """Read a JSON file, returning {} on any failure."""
    try:
        with open(path) as fh:
            return json.load(fh)
    except (OSError, ValueError) as e:
        print(f"[CacheQC] Could not read {path}: {e}")
        return {}


def load_cfx_contract(shot_path):
    """Load publish/master/cfx/{shot}_cfx_contract.json, or {}.

    The contract records what the CFX master was actually built with - resolved
    geo per asset, deactivated scopes, transform overlays, build stamp.
    """
    path = get_cfx_contract_path(shot_path)
    return _read_json(path) if path.is_file() else {}


def load_shot_manifest(shot_path):
    """Load publish/master/shot_manifest.json, or {} (legacy shot_data.json fallback)."""
    master_dir = Path(shot_path) / "publish" / "master"
    for name in ("shot_manifest.json", "shot_data.json"):
        candidate = master_dir / name
        if candidate.is_file():
            return _read_json(candidate)
    return {}


def load_shot_pins(shot_path):
    """Load per-asset version pins from publish/master/shot_pins.json.

    Returns { variant_key: { source: version } }. Pins are applied as a read-time
    overlay on every dept rebuild, so an older pin silently keeps a fresh publish
    out of the master - which is exactly what this tool needs to report.
    """
    pins_path = Path(shot_path) / "publish" / "master" / "shot_pins.json"
    if not pins_path.is_file():
        return {}
    return (_read_json(pins_path).get("pins") or {})


def read_master_embed_flags(master_usd):
    """Read the dept master's embed handshake flags from its customLayerData.

    usdManager._write_dept_usd stamps metalTransformsEmbedded when it sublayers
    the baked transform overlays and metalCameraEmbedded when it sublayers the
    published animation camera. An absent flag is read as NOT embedded - the
    conservative direction, so the legacy JSON re-apply still runs on masters
    built before the embed landed.
    """
    from pxr import Sdf  # type: ignore

    flags = {"transforms": False, "camera": False}
    layer = Sdf.Layer.FindOrOpen(str(master_usd).replace("\\", "/"))
    if not layer:
        return flags
    data = layer.customLayerData or {}
    flags["transforms"] = bool(data.get("metalTransformsEmbedded", False))
    flags["camera"] = bool(data.get("metalCameraEmbedded", False))
    return flags


# ---------------------------------------------------------------------------
# VERSION + FRAME RANGE HELPERS
# ---------------------------------------------------------------------------

def _version_num(version):
    """'v012' -> 12. Unparseable -> -1 so it always sorts below a real version."""
    match = _VERSION_RE.match(str(version or ""))
    return int(match.group(1)) if match else -1


def _version_from_path(path):
    """Last v### folder in a path.

    .../publish/animation/charX_rig/v012/charX_animation.usda -> 'v012'
    """
    if not path:
        return None
    versions = [p for p in str(path).replace("\\", "/").split("/") if _VERSION_RE.match(p)]
    return versions[-1] if versions else None


def latest_published_anim_version(shot_path, variant_key):
    """Newest v### folder under publish/animation/{variant_key}, or None."""
    anim_dir = Path(shot_path) / "publish" / "animation" / variant_key
    if not anim_dir.is_dir():
        return None
    versions = [d.name for d in anim_dir.iterdir() if d.is_dir() and _VERSION_RE.match(d.name)]
    return max(versions, key=_version_num) if versions else None


def _open_layer(path):
    from pxr import Sdf  # type: ignore
    try:
        return Sdf.Layer.FindOrOpen(str(path).replace("\\", "/"))
    except Exception as e:
        print(f"[CacheQC] Could not open layer {path}: {e}")
        return None


def _authored_range(layer):
    """(start, end) if a layer authors a non-degenerate frame range, else None."""
    if not layer:
        return None
    if not (layer.HasStartTimeCode() and layer.HasEndTimeCode()):
        return None
    start, end = layer.startTimeCode, layer.endTimeCode
    return (start, end) if end > start else None


def resolve_shot_frame_range(shot_path, master_usd=None):
    """Resolve the shot frame range for the preview.

    No dept rebuild passes time_meta to _write_dept_usd today, so the CFX master
    carries no startTimeCode/endTimeCode of its own and Maya would otherwise land
    on a 0-0 timeline. Fall back to the stage_layout it sublayers (which
    build_stage_layout_from_rigs does author), then to the widest range across
    the master's remaining sublayers.
    """
    shot_path = Path(shot_path)

    if master_usd:
        rng = _authored_range(_open_layer(master_usd))
        if rng:
            return rng

    stage_layout = shot_path / "publish" / "master" / "stage" / f"{shot_path.name}_stage_layout.usda"
    if stage_layout.is_file():
        rng = _authored_range(_open_layer(stage_layout))
        if rng:
            return rng

    if not master_usd:
        return None
    layer = _open_layer(master_usd)
    if not layer:
        return None
    ranges = []
    for sub in layer.subLayerPaths:
        rng = _authored_range(_open_layer(layer.ComputeAbsolutePath(sub)))
        if rng:
            ranges.append(rng)
    if not ranges:
        return None
    return (min(r[0] for r in ranges), max(r[1] for r in ranges))


def cache_frame_range(usd_path):
    """(start, end) for a published cache, following one sublayer hop.

    Published animation USDs are thin wrappers whose only content is a subLayers
    entry pointing at the release file, so the wrapper itself usually authors no
    timeCodes.
    """
    layer = _open_layer(usd_path)
    if not layer:
        return None
    rng = _authored_range(layer)
    if rng:
        return rng
    for sub in layer.subLayerPaths:
        rng = _authored_range(_open_layer(layer.ComputeAbsolutePath(sub)))
        if rng:
            return rng
    return None


# ---------------------------------------------------------------------------
# QC REPORT
# ---------------------------------------------------------------------------

def _worst(statuses):
    """Roll up check statuses: any FAIL -> FAIL, any WARN -> WARN, else PASS.

    INFO never escalates - it carries context (no transform cache published, no
    frame range authored), not a problem.
    """
    statuses = set(statuses)
    if QC_FAIL in statuses:
        return QC_FAIL
    if QC_WARN in statuses:
        return QC_WARN
    return QC_PASS


def _qc_asset(shot_path, variant_key, entry, manifest_entry, pins, shot_range, flags):
    """Run every per-asset check for one variant key. Returns a report row."""
    checks = []

    def add(name, status, detail):
        checks.append({"name": name, "status": status, "detail": detail})

    geo = entry.get("geo")
    geo_version = _version_from_path(geo)
    latest = latest_published_anim_version(shot_path, variant_key)

    # 1 - Is there a cache in the master at all?
    if not geo:
        add("Cache present", QC_FAIL,
            "No animation cache in the CFX master. The asset is placed in layout "
            "but nothing is published, so downstream gets a static rig.")
    elif not os.path.isfile(geo):
        add("Cache present", QC_FAIL,
            f"The contract points at a file that is missing on disk: {geo}")
    else:
        add("Cache present", QC_PASS,
            f"{geo_version or '?'} - {os.path.basename(geo)}")

    # 2 - Was the master built from the newest publish?
    if latest and geo_version:
        if _version_num(latest) > _version_num(geo_version):
            add("Master up to date", QC_FAIL,
                f"Master composes {geo_version} but {latest} is published. The CFX "
                "rebuild has not run since that publish, so downstream is still on "
                f"{geo_version}.")
        else:
            add("Master up to date", QC_PASS, f"{geo_version} is the newest publish")
    elif latest and not geo_version:
        add("Master up to date", QC_FAIL,
            f"{latest} is published but the master composes no cache for this asset.")

    # 3 - Is a version pin overriding the animator?
    pinned = pins.get("animation")
    if pinned:
        if latest and _version_num(pinned) < _version_num(latest):
            add("Version pin", QC_FAIL,
                f"Pinned to {pinned} in shot_pins.json - {latest} will NOT reach "
                "downstream until the pin is cleared in USD Super.")
        else:
            add("Version pin", QC_INFO, f"Pinned to {pinned} (currently the newest publish)")

    # 4 - Scopes switched off for this dept.
    deactivated = set(entry.get("deactivated") or [])
    if "geo" in deactivated:
        add("Scopes active", QC_FAIL,
            "geo is deactivated for CFX - the cache is composed but invisible downstream.")
    else:
        unexpected = deactivated - _EXPECTED_CFX_DEACTIVATED
        if unexpected:
            add("Scopes active", QC_WARN,
                "Unexpected deactivated scope(s): " + ", ".join(sorted(unexpected)))
        else:
            add("Scopes active", QC_PASS,
                "deactivated: " + (", ".join(sorted(deactivated)) or "none"))

    # 5 - Transform cache: baked overlay must exist and match the geo version.
    source_json = manifest_entry.get("transform_cache") or ""
    overlay = entry.get("transform_overlay")
    if flags.get("transforms"):
        if source_json and os.path.isfile(source_json):
            overlay_version = _version_from_path(overlay)
            if not overlay:
                add("Transform cache", QC_FAIL,
                    "transforms.json is published but no overlay is baked into the "
                    "master - the asset will sit at origin downstream.")
            elif not os.path.isfile(overlay):
                add("Transform cache", QC_FAIL,
                    f"The overlay recorded in the contract is missing on disk: {overlay}")
            elif geo_version and overlay_version and overlay_version != geo_version:
                add("Transform cache", QC_FAIL,
                    f"Overlay was baked from {overlay_version} but the geo cache is "
                    f"{geo_version} - placement and geometry come from different publishes.")
            else:
                baked_mtime = entry.get("transform_source_mtime")
                if baked_mtime and os.path.getmtime(source_json) > float(baked_mtime) + 1.0:
                    add("Transform cache", QC_FAIL,
                        "transforms.json changed after the overlay was baked - the "
                        "master carries stale placement.")
                else:
                    add("Transform cache", QC_PASS,
                        f"Baked overlay {overlay_version or ''} embedded in the master".strip())
        else:
            add("Transform cache", QC_INFO,
                "No transform cache published (asset is not animated on its global control).")
    elif source_json:
        add("Transform cache", QC_WARN,
            "The master does not embed transforms (metalTransformsEmbedded is not "
            "set). This preview re-applies the JSON per prim, but downstream needs "
            "the Solaris stage-master HDA to do the same.")

    # 6 - Does the cache cover the shot?
    if geo and os.path.isfile(geo) and shot_range:
        cached = cache_frame_range(geo)
        if not cached:
            add("Frame coverage", QC_INFO,
                "The cache authors no frame range - coverage could not be verified.")
        elif cached[0] > shot_range[0] + 0.001 or cached[1] < shot_range[1] - 0.001:
            add("Frame coverage", QC_FAIL,
                f"Cache covers {cached[0]:.0f}-{cached[1]:.0f} but the shot is "
                f"{shot_range[0]:.0f}-{shot_range[1]:.0f} - downstream will hold frames.")
        else:
            add("Frame coverage", QC_PASS, f"{cached[0]:.0f}-{cached[1]:.0f}")

    return {
        "asset": variant_key,
        "status": _worst(c["status"] for c in checks),
        "checks": checks,
        "geo": geo,
        "geo_version": geo_version,
        "latest_version": latest,
    }


def run_cache_qc(shot_path):
    """QC the published animation caches as the downstream CFX master composes them.

    Reads only files that already exist - the CFX master header, its contract,
    shot_manifest.json and shot_pins.json. No Maya, no staging, safe to call on
    any shot.

    Returns:
        dict with keys: shot, shot_path, master, flags, built_at, built_by,
        frame_range, assets (list of per-asset rows), errors, status.
    """
    shot_path = Path(shot_path)
    report = {
        "shot": shot_path.name,
        "shot_path": str(shot_path),
        "master": None,
        "flags": {"transforms": False, "camera": False},
        "built_at": None,
        "built_by": None,
        "frame_range": None,
        "assets": [],
        "errors": [],
        "status": QC_PASS,
    }

    master = get_cfx_master_usd(shot_path)
    if not master:
        report["errors"].append(
            f"No CFX master at publish/master/cfx/{shot_path.name}_cfx.usda. It is "
            "built on the first animation publish, and needs a published layout first."
        )
        report["status"] = QC_FAIL
        return report

    report["master"] = master
    report["flags"] = read_master_embed_flags(master)
    report["frame_range"] = resolve_shot_frame_range(shot_path, master)

    contract = load_cfx_contract(shot_path)
    if contract:
        report["built_at"] = contract.get("built_at")
        report["built_by"] = contract.get("built_by")
    else:
        report["errors"].append(
            "No CFX contract JSON next to the master - it predates the contract "
            "system, so per-asset QC falls back to the shot manifest."
        )

    manifest_data = (load_shot_manifest(shot_path) or {}).get("data", {}) or {}
    pins = load_shot_pins(shot_path)

    assets = contract.get("assets") or {key: {} for key in manifest_data}
    for variant_key in sorted(assets):
        report["assets"].append(_qc_asset(
            shot_path,
            variant_key,
            assets.get(variant_key) or {},
            manifest_data.get(variant_key) or {},
            pins.get(variant_key) or {},
            report["frame_range"],
            report["flags"],
        ))

    if report["assets"]:
        report["status"] = _worst(a["status"] for a in report["assets"])
    else:
        report["errors"].append("The master records no assets - nothing to QC.")
        report["status"] = QC_WARN

    return report


def get_asset_transform_json(shot_path, variant_key):
    """Transform cache JSON for a variant key, straight off the shot manifest.

    build_shot_master_x records the exact path under data[{vk}]["transform_cache"],
    so there is nothing to search for. Keyed by variant key (charX_rig), which is
    also the prim name under /Shot/{scope}.
    """
    data = (load_shot_manifest(shot_path) or {}).get("data", {}) or {}
    path = (data.get(variant_key) or {}).get("transform_cache") or ""
    return path if path and os.path.isfile(path) else None


def get_asset_latest_transform_json(anim_publish_path, asset_name):
    """Return path to latest *_transforms.json for an asset under shot publish/animation.

    Directory-scanning fallback for shots with no manifest at all. On any current
    shot get_asset_transform_json answers from the manifest and this is never
    reached.
    """
    anim_publish_path = Path(anim_publish_path)
    asset_dir = anim_publish_path / asset_name
    if not asset_dir.is_dir():
        return None
    version_dirs = [d for d in asset_dir.iterdir() if d.is_dir() and re.match(r"v\d+", d.name)]
    if not version_dirs:
        return None
    latest = max(version_dirs, key=lambda d: _version_num(d.name))
    for f in latest.iterdir():
        if f.is_file() and f.suffix.lower() == ".json" and "_transforms" in f.name.lower():
            return str(f)
    return None
