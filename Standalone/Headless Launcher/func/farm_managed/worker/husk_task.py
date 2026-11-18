"""Managed husk render task -- runs ON THE WORKER under Houdini's bundled Python.

License-free on purpose: this script is started by the managed wrapper with the
build's `python311\\python.exe` (not hython), so it holds no Houdini license.
It launches `husk`, which takes only a Karma Renderer license (Karma) or the
Pixar license (RenderMan) -- measured 2026-10-07, plan spike S1/S2.

Stdlib only (it runs outside the launcher's environment). ASCII-only output.

Inputs:
  --manifest PATH   JSON written by the managed EXPORT job:
                      usd        USD path; may contain $F / $F2..$F9 for per-frame files
                      settings   render settings prim path (husk --settings)
                      delegate   Hydra delegate (husk --renderer)
                      aov_dirs   output folders to create before rendering
                      verbose    husk verbosity (optional, default 2)
  --start N --end N [--step N]   Deadline <STARTFRAME>/<ENDFRAME> for this task

husk aborts with exit 150 (and a C++ stack, not an error) when an AOV output
folder is missing, and --make-output-path does not create it -- so every folder
in aov_dirs is created first.
"""

import argparse
import json
import os
import re
import subprocess
import sys

_FRAME_TOKEN = re.compile(r"\$F(\d?)")


def expand_frame(path, frame):
    """Replace $F / $F4-style tokens with the (zero-padded) frame number."""
    def _sub(match):
        pad = int(match.group(1) or 0)
        return str(frame).zfill(pad) if pad else str(frame)
    return _FRAME_TOKEN.sub(_sub, path)


def is_per_frame(usd_path):
    return bool(_FRAME_TOKEN.search(usd_path))


def task_frames(start, end, step):
    step = max(1, int(step))
    return list(range(int(start), int(end) + 1, step))


def husk_argv(husk_exe, manifest, usd_path, first, count, step):
    argv = [husk_exe,
            "--renderer", manifest["delegate"],
            "--settings", manifest["settings"],
            "--frame", str(first),
            "--frame-count", str(count),
            "--frame-inc", str(step),
            "--verbose", str(manifest.get("verbose", 2))]
    argv.extend(manifest.get("extra_args") or [])
    argv.append(usd_path)
    return argv


def plan_calls(husk_exe, manifest, start, end, step):
    """One husk call per frame for per-frame USD files; one call for the whole
    task when a single USD holds every frame."""
    frames = task_frames(start, end, step)
    usd = manifest["usd"]
    if not frames:
        return []
    if is_per_frame(usd):
        return [husk_argv(husk_exe, manifest, expand_frame(usd, f), f, 1, 1) for f in frames]
    return [husk_argv(husk_exe, manifest, usd, frames[0], len(frames), max(1, int(step)))]


def ensure_dirs(paths):
    for path in paths or []:
        if path and not os.path.isdir(path):
            os.makedirs(path, exist_ok=True)
            print("[HUSK] created output folder: %s" % path)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Managed husk render task")
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--start", required=True, type=int)
    parser.add_argument("--end", required=True, type=int)
    parser.add_argument("--step", default=1, type=int)
    args = parser.parse_args(argv)

    hfs = os.environ.get("HFS", "")
    husk_exe = os.path.join(hfs, "bin", "husk.exe")
    if not os.path.isfile(husk_exe):
        print("[HUSK][ERROR] husk not found: %s" % husk_exe)
        return 2
    try:
        with open(args.manifest, "r", encoding="utf-8") as f:
            manifest = json.load(f)
    except (OSError, ValueError) as exc:
        print("[HUSK][ERROR] cannot read manifest %s: %s" % (args.manifest, exc))
        return 2
    for key in ("usd", "settings", "delegate"):
        if not manifest.get(key):
            print("[HUSK][ERROR] manifest is missing '%s'" % key)
            return 2

    ensure_dirs(manifest.get("aov_dirs"))
    for call in plan_calls(husk_exe, manifest, args.start, args.end, args.step):
        print("[HUSK] " + " ".join('"%s"' % a if " " in a else a for a in call))
        sys.stdout.flush()
        code = subprocess.call(call)
        if code != 0:
            print("[HUSK][ERROR] husk exited with code %d" % code)
            return code
    print("[HUSK] task done: frames %d-%d" % (args.start, args.end))
    return 0


if __name__ == "__main__":
    sys.exit(main())
