"""Nuke auto-runs this at startup (GUI and batch) for the ``{DCCKIT_ROOT}/Nuke``
NUKE_PATH entry. It dispatches: each DCCKIT Nuke tool subdir is added to the plugin
path so Nuke sources its own ``init.py``. Guarded so a bad tool can never abort
Nuke's startup. (The heavy lifting is in ``_dispatch`` so it stays testable.)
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
    sys.stderr.write("DCCKIT Nuke init.py dispatch failed: %s\n" % _exc)
