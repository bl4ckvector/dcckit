"""Submit one pass on the husk backend: export -> render -> (denoise).

Writes its scripts next to the hip on shared storage under `managed_*` names
(never the legacy driver_latest.py / wrapper_latest.bat), then submits the
jobs planned by husk_jobs with deadlinecommand.

The export job is submitted SUSPENDED and resumed only after every later job
is queued. If a later submit fails, nothing has run: the export stays
suspended, its id is in the error, and no job is deleted.
"""

import json
import os
import re
import subprocess
import tempfile
import threading
import uuid

from func.farm_managed import drivers, wrapper
from func.farm_managed.husk_jobs import pass_spec, plan_pass_jobs

_WORKER_TASK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "worker", "husk_task.py")
_write_lock = threading.Lock()


def swap_drive(path_str):
    """COPY of submitter.py swap_drive: artist Z: is Q: on the workers."""
    if path_str and len(path_str) > 1 and path_str[0].lower() == "z" and path_str[1] == ":":
        return "Q:" + path_str[2:]
    return path_str or ""


def worker_paths(job_data):
    """Return a copy of job_data with hip/output mapped to worker drives."""
    jd = dict(job_data)
    jd["hip_file"] = os.path.normpath(swap_drive(jd.get("hip_file", "")))
    if jd.get("output"):
        jd["output"] = os.path.normpath(swap_drive(jd["output"]))
    return jd


def _write(path, text):
    with _write_lock:
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)


def write_scripts(jd, renderer):
    """Write wrappers, worker task, drivers and the pass spec. Returns paths."""
    scripts = os.path.join(os.path.dirname(jd["hip_file"]), "_deadline_scripts")
    os.makedirs(scripts, exist_ok=True)
    uniq = "%s_%s" % (os.path.basename(jd.get("rop_path", "pass")), uuid.uuid4().hex[:8])
    paths = {
        "wrapper_hython": os.path.join(scripts, "managed_wrapper_hython.bat"),
        "wrapper_python": os.path.join(scripts, "managed_wrapper_python.bat"),
        "husk_task": os.path.join(scripts, "managed_husk_task.py"),
        "export_driver": os.path.join(scripts, "managed_export_driver.py"),
        "denoise_driver": os.path.join(scripts, "managed_denoise_driver.py"),
        "spec": os.path.join(scripts, "managed_spec_%s.json" % uniq),
        "manifest": os.path.join(scripts, "managed_manifest_%s.json" % uniq),
    }
    hou_ver, hou_full = wrapper.scene_versions(jd["hip_file"])
    ocio = wrapper.resolve_ocio_config()
    _write(paths["wrapper_hython"], wrapper.build_wrapper(
        "hython", wrapper.EXE_HYTHON, hou_ver, hou_full, ocio))
    _write(paths["wrapper_python"], wrapper.build_wrapper(
        "husk-task", wrapper.EXE_BUNDLED_PYTHON, hou_ver, hou_full, ocio))
    with open(_WORKER_TASK, "r", encoding="utf-8") as f:
        _write(paths["husk_task"], f.read())
    _write(paths["export_driver"], drivers.EXPORT_DRIVER_SCRIPT or "")
    _write(paths["denoise_driver"], drivers.DENOISE_DRIVER_SCRIPT or "")
    _write(paths["spec"], json.dumps(pass_spec(jd, renderer, paths["manifest"]), indent=2))
    return paths


def run_deadline(deadlinecommand, args):
    proc = subprocess.run([deadlinecommand] + list(args), capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError("deadlinecommand %s failed: %s"
                           % (args[0], (proc.stderr or proc.stdout or "").strip()[:500]))
    return proc.stdout or ""


def submit_one(deadlinecommand, job_info, plugin_info):
    """Write the two info files, submit, return the JobID."""
    tmp = tempfile.gettempdir()
    uniq = uuid.uuid4().hex[:12]
    job_path = os.path.join(tmp, "managed_job_%s.job" % uniq)
    plugin_path = os.path.join(tmp, "managed_plugin_%s.job" % uniq)
    with open(job_path, "w", encoding="utf-8") as f:
        f.write("\n".join(job_info))
    with open(plugin_path, "w", encoding="utf-8") as f:
        f.write("\n".join(plugin_info))
    out = run_deadline(deadlinecommand, [job_path, plugin_path])
    match = re.search(r"JobID=([0-9a-fA-F]+)", out)
    if not match:
        raise RuntimeError("No JobID returned from Deadline: %s" % out[:500])
    return match.group(1)


def submit_husk_pass(deadlinecommand, job_data, renderer, limits, ctx):
    """Submit export/render/(denoise) for one pass. Returns the RENDER job id."""
    jd = worker_paths(job_data)
    paths = write_scripts(jd, renderer)
    ids = {}
    for job in plan_pass_jobs(jd, renderer, limits, paths, ctx):
        info = list(job["job_info"])
        deps = [ids[k] for k in job["depends_on"]]
        if deps:
            info.append("JobDependencies=%s" % ",".join(deps))
        if job["key"] == "export":
            info.append("InitialStatus=Suspended")
        try:
            ids[job["key"]] = submit_one(deadlinecommand, info, job["plugin_info"])
        except RuntimeError as exc:
            held = (" Export job %s is left SUSPENDED (nothing ran)." % ids["export"]
                    if "export" in ids else "")
            raise RuntimeError("husk %s job failed to submit: %s.%s" % (job["key"], exc, held))
    run_deadline(deadlinecommand, ["-ResumeJob", ids["export"]])
    print("[DEADLINE][MANAGED] husk pass %s: export=%s render=%s denoise=%s"
          % (jd.get("name"), ids.get("export"), ids.get("render"), ids.get("denoise", "-")))
    return ids["render"]
