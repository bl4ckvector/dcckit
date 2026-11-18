"""test/test_parallel_deadline_submit.py

Guards the PARALLEL Deadline submit (Harshal 2026-09-10: the launch was slow
because each pass spawned deadlinecommand.exe serially -- ~0.5s each -- on the UI
thread). _submit_to_deadline now prepares jobs serially then submits them in a
thread pool, so submit_job MUST be thread-safe.

This drives the REAL DeadlineSubmitter.submit_job with a MOCK deadlinecommand (a
tiny .bat -> python that sleeps and prints a unique JobID, and FAILS if either
info file it was handed is missing/empty -- which is exactly what a clobber
would do). It asserts N concurrent submits collide on no files, all return
unique ids, and are clearly faster than serial.

    python -m test.test_parallel_deadline_submit

No farm, no Deadline repository. ASCII only.
"""
import os
import sys
import time
import tempfile
import shutil
from concurrent.futures import ThreadPoolExecutor

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)


def _make_mock(dirpath):
    py = os.path.join(dirpath, "mock_dc.py")
    with open(py, "w", encoding="utf-8") as f:
        f.write(
            "import sys, time, uuid, os\n"
            "time.sleep(0.3)\n"
            "for a in sys.argv[1:3]:\n"
            "    if not (os.path.isfile(a) and os.path.getsize(a) > 0):\n"
            "        sys.stderr.write('MOCK_DC bad info file %r\\n' % a); sys.exit(2)\n"
            "print('JobID=' + uuid.uuid4().hex)\n"
        )
    bat = os.path.join(dirpath, "mock_dc.bat")
    with open(bat, "w", encoding="utf-8") as f:
        f.write('@echo off\r\n"%s" "%s" %%*\r\n' % (sys.executable, py))
    return bat


def _job(i, hip_dir):
    hip = os.path.join(hip_dir, "SHOT_%02d_lighting_v001.hip" % i)
    if not os.path.isfile(hip):
        with open(hip, "w", encoding="utf-8") as f:
            f.write("INDX houdini version 20.5.445\n" + "x" * 2048)
    return {
        'name': "SHOT_%02d__beauty_pass" % i,
        'hip_file': hip,
        'rop_path': "/stage/mod/beauty_pass_%02d_render" % i,
        'output': "Q:/renders/preview/beauty_%02d/v001/primary/beauty_%02d_primary.$F4.exr" % (i, i),
        'f_start': 1001, 'f_end': 1010, 'f_step': 1,
        'res_x': 0, 'res_y': 0, 'motion_blur': 'Default',
        'render_all_frames_single': 0,
        'frames': "1001-1010x1", 'f_mode': "FFR",
        'locked_username': "harshal_r", 'locked_version': "v001",
        'batch_name': "LGT__FFR__SHOT_%02d__t" % i,
        'priority': 50, 'chunk_size': 1, 'pools': ["lgt_houdini"],
        'extra_env': {"BATCHRENDER_DENOISE": "1"},
    }


def test_parallel_deadline_submit_is_threadsafe_and_faster():
    from func.deadline.submitter import DeadlineSubmitter

    work = tempfile.mkdtemp(prefix="paralleldl_")
    try:
        bat = _make_mock(work)
        sub = DeadlineSubmitter({'pools': ['lgt_houdini']}, {})
        sub.deadlinecommand = bat  # swap in the mock

        N = 6
        jobs = [_job(i, work) for i in range(N)]

        # serial baseline
        t0 = time.perf_counter()
        for j in jobs:
            sub.submit_job(j, None, batch_name=j['batch_name'])
        serial_dt = time.perf_counter() - t0

        # parallel (what _submit_to_deadline does)
        results = [None] * N

        def _one(idx):
            try:
                return (idx, sub.submit_job(jobs[idx], None,
                                            batch_name=jobs[idx]['batch_name']), None)
            except Exception:
                import traceback
                return (idx, None, traceback.format_exc())

        t0 = time.perf_counter()
        with ThreadPoolExecutor(max_workers=min(8, N)) as ex:
            for idx, jid, err in ex.map(_one, range(N)):
                results[idx] = (jid, err)
        par_dt = time.perf_counter() - t0

        ids = [r[0] for r in results if r[1] is None]
        errs = [r[1] for r in results if r[1] is not None]
        assert not errs, "parallel submit raised (file clobber?):\n%s" % "\n---\n".join(errs)
        assert len(ids) == N, "expected %d job ids, got %d" % (N, len(ids))
        assert len(set(ids)) == N, "job ids collided -- an info file was clobbered: %s" % ids
        assert par_dt < serial_dt * 0.65, \
            "parallel (%.2fs) is not clearly faster than serial (%.2fs)" % (par_dt, serial_dt)
        print("[OK] %d concurrent submits: unique ids, no file collision, %.1fx faster "
              "(serial %.2fs -> parallel %.2fs)" % (N, serial_dt / par_dt, serial_dt, par_dt))
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    test_parallel_deadline_submit_is_threadsafe_and_faster()
    print("[OK] parallel deadline submit tests passed")
