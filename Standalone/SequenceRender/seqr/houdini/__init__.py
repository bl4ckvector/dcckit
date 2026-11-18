"""Code that runs inside Houdini 20.5 (GUI or hython).

Rules:
* Imports nothing from ``seqr.core`` and never ``metal_api``: the only input from
  the pipeline is ``seqr_manifest.json``.
* ``hou`` is imported lazily, inside the functions that need it, so the pure
  parts (manifest reading, shot rules, HDA discovery) are testable with pytest.
* The ZHDA assets (``zebu.SeqrShotInput``, ``zebu.SeqrShotSwitch``) hold only a
  thin PythonModule that imports ``seqr.houdini.bridge``. Fixes ship with a
  PIPELINETOOLS update, not a ZHDA re-deploy, the same split as zebuFxRelease
  and fx_naming.
"""
