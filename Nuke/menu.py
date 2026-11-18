"""Nuke auto-runs this at GUI startup for the ``{DCCKIT_ROOT}/Nuke`` NUKE_PATH entry.
It re-asserts the dispatch (idempotent) so every DCCKIT Nuke tool subdir is on the
plugin path for the menu phase -- Nuke then sources each tool's own ``menu.py``.
Guarded so a bad tool can never abort Nuke's startup.
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

try:
    import nuke  # type: ignore

    import _dispatch

    _dispatch.register(nuke, _HERE)
except Exception as _exc:  # noqa: BLE001 -- startup must survive any failure
    sys.stderr.write("DCCKIT Nuke menu.py dispatch failed: %s\n" % _exc)
