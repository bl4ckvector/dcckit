"""hython driver scripts for the husk backend's export and denoise jobs.

NOT WRITTEN YET (2026-10-07). They need a Houdini license to build and verify,
and depend on spike S4 (hython vs husk pixel parity) and S5 (export time/disk
and the exact usd_rop settings). Until both are set, `ready()` is False and the
managed submitter falls back to the Phase 1 hython backend, so selecting
`managed_backend = "husk"` can never send a job that cannot run.

Contract they must meet (see husk_jobs.pass_spec and worker/husk_task.py):
  export:  argv[1] = spec JSON. Load spec["hip_file"] once, apply the same
           overrides as HYTHON_RENDER_DRIVER_SCRIPT (resolution on ALL products,
           output paths, locked user/version, motion blur), lock the version
           folder ONCE, write the USD for the pass frames, and write
           spec["manifest"]: {usd, settings, delegate, aov_dirs, verbose}.
  denoise: argv[1] = spec JSON. Run the ZRS denoise shell over the rendered
           frames with ignore_inputs=True (as the legacy driver does), never
           re-rendering.
"""

EXPORT_DRIVER_SCRIPT = None
DENOISE_DRIVER_SCRIPT = None


def ready():
    return EXPORT_DRIVER_SCRIPT is not None and DENOISE_DRIVER_SCRIPT is not None
