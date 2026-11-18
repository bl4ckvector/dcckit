"""test/test_farm_managed_mode.py

Unit tests for the managed-farm-mode switch (func/farm_managed/mode.py) and the
LimitGroups job_data transform (func/farm_managed/submitter.py). Pure Python:
no Qt, no Deadline, no farm.

    python -m test.test_farm_managed_mode

ASCII only.
"""
import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from func.farm_managed.mode import (  # noqa: E402  (after the sys.path insert, like the other tests)
    farm_mode, limit_groups, DEFAULT_LIMIT_GROUPS,
    FARM_MODE_LEGACY, FARM_MODE_MANAGED,
)
from func.farm_managed.submitter import with_limit_groups, ManagedDeadlineSubmitter  # noqa: E402


# ---- the switch fails closed to legacy -------------------------------------

def test_farm_mode_defaults_to_legacy():
    for cfg in (None, {}, [], "managed", {"farm_mode": None}, {"farm_mode": ""},
                {"farm_mode": "legacy"}, {"farm_mode": "manged"}, {"farm_mode": 1},
                {"farm_mode": ["managed"]}):
        assert farm_mode(cfg) == FARM_MODE_LEGACY, cfg


def test_farm_mode_managed_only_on_exact_word():
    for value in ("managed", "MANAGED", "  Managed  "):
        assert farm_mode({"farm_mode": value}) == FARM_MODE_MANAGED, value


# ---- limit names ------------------------------------------------------------

def test_limit_groups_defaults_and_overrides():
    assert limit_groups({}) == DEFAULT_LIMIT_GROUPS
    assert limit_groups(None) == DEFAULT_LIMIT_GROUPS
    got = limit_groups({"limit_groups": {"hython": " houdini_engine ", "karma": "", "rman": 5}})
    assert got["hython"] == "houdini_engine"
    assert got["karma"] == DEFAULT_LIMIT_GROUPS["karma"]   # empty ignored
    assert got["rman"] == DEFAULT_LIMIT_GROUPS["rman"]     # non-string ignored


def test_limit_groups_returns_a_new_dict():
    got = limit_groups({})
    got["hython"] = "changed"
    assert DEFAULT_LIMIT_GROUPS["hython"] == "houdini_hython"


# ---- with_limit_groups ------------------------------------------------------

def test_adds_limit_line_without_mutating_input():
    job = {"name": "SHOT__beauty", "extra_env": {"BATCHRENDER_DENOISE": "1"}}
    out = with_limit_groups(job, ["houdini_hython"])
    assert out["extra_job_info"] == ["LimitGroups=houdini_hython"]
    assert "extra_job_info" not in job
    assert out["extra_env"] == job["extra_env"]


def test_keeps_existing_extra_job_info_and_appends():
    job = {"extra_job_info": ["Whitelist=wkr01"]}
    out = with_limit_groups(job, ["a", "b"])
    assert out["extra_job_info"] == ["Whitelist=wkr01", "LimitGroups=a,b"]
    assert job["extra_job_info"] == ["Whitelist=wkr01"]


def test_respects_caller_limit_line_and_parent_and_empty():
    own = {"extra_job_info": ["LimitGroups=custom"]}
    assert with_limit_groups(own, ["houdini_hython"])["extra_job_info"] == ["LimitGroups=custom"]
    parent = {"is_parent": True}
    assert "extra_job_info" not in with_limit_groups(parent, ["houdini_hython"])
    assert "extra_job_info" not in with_limit_groups({}, [])


# ---- ManagedDeadlineSubmitter delegates -------------------------------------

class _FakeLegacy:
    def __init__(self):
        self.calls = []

    def submit_job(self, job_data, dependencies=None, parent_job_id=None, batch_name=None):
        self.calls.append((job_data, dependencies, parent_job_id, batch_name))
        return "JOB123"

    def get_job_status(self, job_id):
        return {"id": job_id, "status": "Queued"}

    def get_job_tasks(self, job_id):
        return ["t"]


def test_managed_submitter_delegates_with_limit():
    fake = _FakeLegacy()
    seen = {}

    def factory(dc, ac):
        seen["args"] = (dc, ac)
        return fake

    dcfg = {"farm_mode": "managed", "limit_groups": {"hython": "lim_x"}}
    sub = ManagedDeadlineSubmitter(dcfg, {"submit_mode": "direct"}, legacy_factory=factory)
    assert seen["args"] == (dcfg, {"submit_mode": "direct"})
    assert sub.submit_job({"name": "n"}, ["dep"], parent_job_id=None, batch_name="B") == "JOB123"
    job_data, deps, parent, batch = fake.calls[0]
    assert job_data["extra_job_info"] == ["LimitGroups=lim_x"]
    assert (deps, parent, batch) == (["dep"], None, "B")
    assert sub.get_job_status("J")["status"] == "Queued"
    assert sub.get_job_tasks("J") == ["t"]


if __name__ == "__main__":
    for _name, _fn in sorted(globals().items()):
        if _name.startswith("test_") and callable(_fn):
            _fn()
            print("[OK] " + _name)
    print("[OK] farm managed mode tests passed")
