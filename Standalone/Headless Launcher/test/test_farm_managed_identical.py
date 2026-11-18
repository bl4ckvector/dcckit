"""test/test_farm_managed_identical.py

PROOF that managed farm mode leaves the legacy submit untouched.

Drives the REAL legacy DeadlineSubmitter.submit_job with a MOCK deadlinecommand
that copies the job-info and plugin-info files it is handed into a capture
folder. The same job is submitted twice -- once through the legacy submitter,
once through ManagedDeadlineSubmitter wrapping it -- and every file is compared:

  * plugin info, wrapper_latest.bat, driver_latest.py: byte-identical
  * job info: identical except ONE extra line, LimitGroups=houdini_hython
  * a parent (grouping) job: byte-identical in every file

    python -m test.test_farm_managed_identical

No farm, no Deadline repository. ASCII only.
"""
import os
import sys
import shutil
import tempfile

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)


def _make_capture_mock(dirpath, capture_dir):
    """A deadlinecommand stand-in: copy argv[1]/argv[2] into capture_dir as
    job.txt / plugin.txt, then print a JobID like the real one."""
    py = os.path.join(dirpath, "mock_dc_capture.py")
    with open(py, "w", encoding="utf-8") as f:
        f.write(
            "import sys, shutil, os\n"
            "cap = %r\n"
            "os.makedirs(cap, exist_ok=True)\n"
            "shutil.copyfile(sys.argv[1], os.path.join(cap, 'job.txt'))\n"
            "shutil.copyfile(sys.argv[2], os.path.join(cap, 'plugin.txt'))\n"
            "print('JobID=0123456789abcdef')\n" % capture_dir
        )
    bat = os.path.join(dirpath, "mock_dc_capture.bat")
    with open(bat, "w", encoding="utf-8") as f:
        f.write('@echo off\r\n"%s" "%s" %%*\r\n' % (sys.executable, py))
    return bat


def _job(hip_dir, is_parent=False):
    hip = os.path.join(hip_dir, "SHOT_0010_lighting_v001.hip")
    if not os.path.isfile(hip):
        with open(hip, "w", encoding="utf-8") as f:
            f.write("INDX houdini version 20.5.445\n" + "x" * 2048)
    job = {
        'name': "SHOT_0010__beauty_pass",
        'hip_file': hip,
        'rop_path': "/stage/mod/beauty_pass_render",
        'output': "Q:/renders/preview/beauty/v001/primary/beauty_primary.$F4.exr",
        'f_start': 1001, 'f_end': 1010, 'f_step': 1,
        'res_x': 0, 'res_y': 0, 'motion_blur': 'Default',
        'render_all_frames_single': 0,
        'frames': "1001-1010x1", 'f_mode': "FFR",
        'locked_username': "artist_a", 'locked_version': "v001",
        'batch_name': "LGT__FFR__SHOT_0010__t",
        'priority': 50, 'chunk_size': 1, 'pools': ["lgt_houdini"],
        'extra_env': {"BATCHRENDER_DENOISE": "1"},
    }
    if is_parent:
        job['is_parent'] = True
    return job


def _read(path):
    with open(path, "rb") as f:
        return f.read()


def _submit_and_capture(submitter, job, work, tag):
    """Submit, then return {name: bytes} for the four files that define a job."""
    cap = os.path.join(work, "cap_" + tag)
    submitter._capture_target(cap)
    submitter.submit_job(job, None, batch_name=job['batch_name'])
    scripts = os.path.join(os.path.dirname(job['hip_file']), "_deadline_scripts")
    files = {
        "job": _read(os.path.join(cap, "job.txt")),
        "plugin": _read(os.path.join(cap, "plugin.txt")),
    }
    if not job.get('is_parent'):
        files["wrapper"] = _read(os.path.join(scripts, "wrapper_latest.bat"))
        files["driver"] = _read(os.path.join(scripts, "driver_latest.py"))
    return files


def _legacy(work):
    """The real legacy submitter, pointed at a capture mock we can re-aim."""
    from func.deadline.submitter import DeadlineSubmitter
    sub = DeadlineSubmitter({'pools': ['lgt_houdini']}, {})

    def _capture_target(cap):
        sub.deadlinecommand = _make_capture_mock(work, cap)

    sub._capture_target = _capture_target
    return sub


def _managed(legacy):
    from func.farm_managed.submitter import ManagedDeadlineSubmitter
    managed = ManagedDeadlineSubmitter({'farm_mode': 'managed'}, {},
                                       legacy_factory=lambda dc, ac: legacy)
    managed._capture_target = legacy._capture_target
    return managed


def test_render_job_differs_only_by_limit_line():
    work = tempfile.mkdtemp(prefix="farmmanaged_")
    try:
        legacy = _legacy(work)
        a = _submit_and_capture(legacy, _job(work), work, "legacy")
        b = _submit_and_capture(_managed(legacy), _job(work), work, "managed")

        for key in ("plugin", "wrapper", "driver"):
            assert a[key] == b[key], "%s differs between legacy and managed" % key

        legacy_lines = a["job"].decode("utf-8").splitlines()
        managed_lines = b["job"].decode("utf-8").splitlines()
        limit_lines = [line for line in managed_lines if line.startswith("LimitGroups=")]
        assert limit_lines == ["LimitGroups=houdini_hython"], limit_lines
        assert not any(line.startswith("LimitGroups=") for line in legacy_lines), \
            "legacy job unexpectedly carries LimitGroups"
        # Removing that ONE line must give back the legacy job info exactly, in order.
        # (submit_job writes extra_job_info before the extra_env lines, so it is not last.)
        assert [line for line in managed_lines if line not in limit_lines] == legacy_lines, \
            "job info differs beyond the single LimitGroups line"
        print("[OK] render job: plugin/wrapper/driver identical, job info +1 line (%s)"
              % limit_lines[0])
    finally:
        shutil.rmtree(work, ignore_errors=True)


def test_parent_job_is_byte_identical():
    work = tempfile.mkdtemp(prefix="farmmanaged_parent_")
    try:
        legacy = _legacy(work)
        a = _submit_and_capture(legacy, _job(work, is_parent=True), work, "legacy")
        b = _submit_and_capture(_managed(legacy), _job(work, is_parent=True), work, "managed")
        assert a == b, "parent job differs between legacy and managed"
        print("[OK] parent job: byte-identical")
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    test_render_job_differs_only_by_limit_line()
    test_parent_job_is_byte_identical()
    print("[OK] farm managed identical tests passed")
