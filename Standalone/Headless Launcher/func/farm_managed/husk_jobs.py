"""Plan the Deadline jobs for one pass on the husk backend. Pure: no I/O.

One pass becomes up to three CommandLine jobs, submitted in this order:

  export   hython, 1 task: load the hip once, apply the driver overrides, write
           the USD + manifest.                     LimitGroups = houdini_hython
  render   bundled Python -> husk, the pass frames (Deadline tasks), reading
           that manifest.          LimitGroups = karma_husk or rman_husk
  denoise  hython, 1 task, only for RenderMan passes with denoise ON: run the
           ZRS denoise shell over the rendered frames. LimitGroups = houdini_hython

`depends_on` names the job(s) each one waits for; the submitter turns them into
JobDependencies once the earlier job ids exist.

Frame-string and job-info conventions follow the legacy submitter
(func/deadline/submitter.py submit_job), which is not edited.
"""

from func.farm_managed.renderer import FAMILY_RENDERMAN, LIMIT_KIND

_CMD_META = set(' \t<>&|^()')

# COPIED FROM submitter.py job_lines: same failure-detection overrides.
_FAILURE_LINES = [
    "OverrideJobFailureDetection=true",
    "FailureDetectionJobErrors=100000",
    "OverrideTaskFailureDetection=true",
    "FailureDetectionTaskErrors=100000",
    "SendJobErrorWarning=false",
    "IgnoreBadJobDetection=true",
]


def safe_quote(value):
    """COPY of submitter.py safe_quote: quote if empty, or if it contains a
    space or a cmd.exe metacharacter (an unquoted <F4> output is a redirect)."""
    text = str(value)
    if not text or any(ch in _CMD_META for ch in text):
        return '"%s"' % text.replace('"', '\\"')
    return text


def normalize_frames(frames, f_mode):
    """Legacy Frames= rule: FML lists pass through; a redundant 'x1' step is
    dropped; a real step ('1001-1100x2') is kept."""
    frames = str(frames or "1")
    if f_mode != "FML" and "x" in frames:
        base, _, step = frames.partition("x")
        if step.strip() in ("", "1"):
            return base
    return frames


def first_frame(job_data):
    frames = normalize_frames(job_data.get("frames"), job_data.get("f_mode", "FFR"))
    head = frames.replace(",", " ").replace("-", " ").split()
    try:
        return int(head[0])
    except (IndexError, ValueError):
        return int(job_data.get("f_start", 1))


def render_chunk(job_data, chunk_size):
    """FML/LOF are discrete frame lists: one frame per task. Ranges keep the
    requested chunk size; the task gets <STARTFRAME>/<ENDFRAME> plus the step."""
    if job_data.get("f_mode") in ("FML", "LOF"):
        return 1
    return max(1, int(chunk_size or 1))


def wants_denoise(job_data, renderer):
    env = job_data.get("extra_env") or {}
    return (renderer["family"] == FAMILY_RENDERMAN
            and str(env.get("BATCHRENDER_DENOISE", "0")) == "1")


def _common_lines(name, ctx):
    lines = ["Plugin=CommandLine", "Name=%s" % name, "UserName=%s" % ctx["username"],
             "ConcurrentTasks=1", "Priority=%d" % int(ctx["priority"])]
    lines += _FAILURE_LINES
    lines.append("Pool=%s" % ",".join(ctx["pools"]))
    if ctx.get("batch_name"):
        lines.append("BatchName=%s" % ctx["batch_name"])
    return lines


def _plugin_lines(args):
    return [
        r"Executable=C:\Windows\System32\cmd.exe",
        "Arguments=/c " + " ".join(args),
        r"StartupDirectory=C:\\",
        "Shell=True",
    ]


def _env_lines(job_data):
    env = job_data.get("extra_env") or {}
    return ["EnvironmentKeyValue%d=%s=%s" % (i, k, v) for i, (k, v) in enumerate(env.items())]


def plan_pass_jobs(job_data, renderer, limits, paths, ctx):
    """Return the ordered job specs for one pass.

    paths: wrapper_hython, wrapper_python, export_driver, denoise_driver,
           husk_task, spec, manifest  (all on shared storage)
    ctx:   username, priority, pools, batch_name, chunk_size
    """
    name = job_data.get("name", "Houdini Render Job")
    f_mode = job_data.get("f_mode", "FFR")
    frames = normalize_frames(job_data.get("frames"), f_mode)
    q = safe_quote
    jobs = []

    export_info = _common_lines(name + "__export", ctx) + [
        "Frames=%d" % first_frame(job_data), "ChunkSize=1",
        "LimitGroups=%s" % limits["hython"]] + _env_lines(job_data)
    jobs.append({"key": "export", "depends_on": [], "job_info": export_info,
                 "plugin_info": _plugin_lines([q(paths["wrapper_hython"]),
                                               q(paths["export_driver"]), q(paths["spec"])])})

    render_info = _common_lines(name, ctx) + [
        "Frames=%s" % frames, "ChunkSize=%d" % render_chunk(job_data, ctx.get("chunk_size")),
        "LimitGroups=%s" % limits[LIMIT_KIND[renderer["family"]]]] + _env_lines(job_data)
    output = job_data.get("output") or ""
    if output:
        out_dir, _, out_file = output.replace("/", "\\").rpartition("\\")
        render_info += ["OutputDirectory0=%s" % out_dir, "OutputFilename0=%s" % out_file]
    step = int(job_data.get("f_step", 1) or 1) if f_mode not in ("FML", "LOF") else 1
    jobs.append({"key": "render", "depends_on": ["export"], "job_info": render_info,
                 "plugin_info": _plugin_lines([
                     q(paths["wrapper_python"]), q(paths["husk_task"]),
                     "--manifest", q(paths["manifest"]),
                     "--start", "<STARTFRAME>", "--end", "<ENDFRAME>", "--step", str(step)])})

    if wants_denoise(job_data, renderer):
        denoise_info = _common_lines(name + "__denoise", ctx) + [
            "Frames=%d" % first_frame(job_data), "ChunkSize=1",
            "LimitGroups=%s" % limits["hython"]] + _env_lines(job_data)
        jobs.append({"key": "denoise", "depends_on": ["render"], "job_info": denoise_info,
                     "plugin_info": _plugin_lines([q(paths["wrapper_hython"]),
                                                   q(paths["denoise_driver"]), q(paths["spec"])])})
    return jobs


def pass_spec(job_data, renderer, manifest_path):
    """The JSON handed to the export and denoise drivers: everything the legacy
    driver receives as CLI args, plus the renderer and where to write the manifest."""
    keys = ("name", "hip_file", "rop_path", "output", "f_start", "f_end", "f_step",
            "res_x", "res_y", "motion_blur", "render_all_frames_single", "frames",
            "f_mode", "locked_username", "locked_version", "extra_env")
    spec = {k: job_data.get(k) for k in keys if k in job_data}
    spec.update({"version": 1, "renderer": dict(renderer), "manifest": manifest_path})
    return spec
