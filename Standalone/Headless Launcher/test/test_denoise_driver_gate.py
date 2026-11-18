"""test/test_denoise_driver_gate.py

Guards the per-pass Denoise toggle's BACKEND decision (2026-09-03).

The Denoise column writes BATCHRENDER_DENOISE per pass; the render driver reads
it to pick /out (denoise chain, ON) vs /stage (direct, OFF). This is
render-critical and, like everything in HYTHON_RENDER_DRIVER_SCRIPT, its syntax
and logic are invisible to every normal check -- the string only runs under
hython on a worker. So this:

  1. compiles the whole driver string (a bad indent there only surfaces
     mid-render otherwise);
  2. slices the ACTUAL gate block out of the driver and runs it with stubs,
     proving BATCHRENDER_DENOISE flips whether the ZRS /out shell is picked up.
     It runs the SHIPPED text, not a re-implementation.

    python -m test.test_denoise_driver_gate

ASCII-only output.
"""
import os
import sys
import textwrap

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import func.hython_scripts as hs  # noqa: E402

_START = "    render_node = rop\n"
_END = "\n    print(f\"[DRV] Rendering frames"


class _Type:
    def __init__(self, n):
        self._n = n

    def name(self):
        return self._n


class _Shell:
    def __init__(self, rop_name):
        self._r = rop_name

    def userData(self, k):
        return self._r if k == "zrs_farm_rop" else None

    def type(self):
        return _Type("shell")

    def path(self):
        return "/out/DENOISE_%s1" % self._r


class _Out:
    def __init__(self, rop_name):
        self._kids = [_Shell(rop_name)]

    def children(self):
        return self._kids


class _Rop:
    def name(self):
        return "beauty_env_all"

    def path(self):
        return "/stage/x/beauty_env_all"


class _Hou:
    def __init__(self, rop_name):
        self._out = _Out(rop_name)

    def node(self, p):
        return self._out if p == "/out" else None


def _gate_block():
    src = hs.HYTHON_RENDER_DRIVER_SCRIPT
    # THE WHOLE DRIVER MUST COMPILE. A stray indent in this raw string is a
    # mid-render crash, nothing sooner.
    compile(src, "driver_latest.py", "exec")
    i = src.index(_START)
    j = src.index(_END, i)
    block = textwrap.dedent(src[i:j])
    compile(block, "gate_block", "exec")
    return block


def _run_gate(block, denoise_env):
    environ = {} if denoise_env is None else {"BATCHRENDER_DENOISE": denoise_env}
    fake_os = type("O", (), {"environ": environ})()
    ns = {"rop": _Rop(), "os": fake_os, "hou": _Hou("beauty_env_all"),
          "print": lambda *a, **k: None, "Exception": Exception}
    exec(block, ns)
    return ns.get("_zrs_denoise_shell")


def test_denoise_driver_gate():
    block = _gate_block()
    print("[OK] driver script compiles and the gate block was located")

    cases = [(None, True, "absent -> ON (default)"),
             ("1", True, '"1" -> ON'),
             ("0", False, '"0" -> OFF')]
    for env, expect_found, label in cases:
        shell = _run_gate(block, env)
        found = shell is not None
        assert found == expect_found, (
            "BATCHRENDER_DENOISE %s: shell_found=%s, expected %s -- the driver "
            "would %s denoise when it should not"
            % (label, found, expect_found,
               "skip" if expect_found else "run"))
        print("[OK] BATCHRENDER_DENOISE %-22s shell_found=%s" % (label, found))

    # And the exec step downstream is guarded on exactly this variable, so OFF
    # cannot fire the chain: the shell it would run is None.
    assert _run_gate(block, "0") is None
    print("[OK] OFF leaves no denoise shell for the exec step to run")


if __name__ == "__main__":
    test_denoise_driver_gate()
    print("[OK] denoise driver gate test passed")
