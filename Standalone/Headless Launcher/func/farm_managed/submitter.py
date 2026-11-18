"""ManagedDeadlineSubmitter -- Phase 1 of managed farm mode.

Wraps the legacy submitter (whatever `func.deadline.remote.make_submitter`
returns, so direct and server submit modes both work) and adds a Deadline
`LimitGroups=` line to every RENDER job, so Deadline queues tasks instead of
launching more hython processes than there are licenses for.

It adds that line through `job_data["extra_job_info"]`, the pass-through the
legacy `DeadlineSubmitter.submit_job` already provides for exactly this
("add job-info lines ... WITHOUT a second submission path", submitter.py). So
the legacy code is not copied, edited or patched, and the submitted job differs
from a legacy job by that one line only (test/test_farm_managed_identical.py).

Parent (grouping) jobs run a 2-second cmd.exe no-op and use no license, so they
are passed through unchanged.
"""

from func.farm_managed import drivers
from func.farm_managed.mode import BACKEND_HUSK, limit_groups, managed_backend
from func.farm_managed.renderer import pass_renderer

LIMIT_GROUPS_KEY = "LimitGroups="


def with_limit_groups(job_data, names):
    """Return a NEW job_data dict whose `extra_job_info` ends with a
    `LimitGroups=` line for `names`. The input dict is never modified.

    Unchanged (returned as a shallow copy) when: it is a parent job, `names` is
    empty, or the caller already supplied its own LimitGroups line.
    """
    result = dict(job_data)
    if result.get("is_parent") or not names:
        return result
    existing = [str(line) for line in (result.get("extra_job_info") or [])]
    if any(line.strip().startswith(LIMIT_GROUPS_KEY) for line in existing):
        return result
    result["extra_job_info"] = existing + [LIMIT_GROUPS_KEY + ",".join(names)]
    return result


def _legacy_factory(deadline_config, app_config):
    # Imported lazily so this module stays importable without the confidential
    # submitter (protected builds route it through func.deadline.remote).
    from func.deadline.remote import make_submitter
    return make_submitter(deadline_config, app_config)


def husk_context(job_data, deadline_config, batch_name):
    """Job-info values for the husk jobs, resolved like the legacy submitter:
    per-hip values from job_data first, then the global Deadline config."""
    from func.config import _deadline_os_login_name, DEFAULT_DEADLINE_PRIORITY
    cfg = deadline_config or {}
    pools = job_data.get("pools")
    if not pools or not isinstance(pools, list):
        pools = cfg.get("pools")
    if not pools or not isinstance(pools, list):
        pools = [p.strip() for p in str(cfg.get("pool") or "lgt_houdini").split(",") if p.strip()]
    return {
        "username": _deadline_os_login_name(),
        "priority": int(job_data.get("priority", cfg.get("priority", DEFAULT_DEADLINE_PRIORITY))),
        "chunk_size": max(1, int(job_data.get("chunk_size", cfg.get("chunk_size", 1)))),
        "pools": pools or ["lgt_houdini"],
        "batch_name": batch_name or job_data.get("batch_name"),
    }


class ManagedDeadlineSubmitter:
    """Same interface as DeadlineSubmitter: submit_job / get_job_status /
    get_job_tasks. Status and task calls are passed straight to the legacy
    submitter.

    `pass_info` is the GUI's rop_info (read only). The husk backend needs it to
    know each pass's renderer at submit time.
    """

    def __init__(self, deadline_config, app_config=None, legacy_factory=None, pass_info=None):
        factory = legacy_factory or _legacy_factory
        self._legacy = factory(deadline_config, app_config or {})
        self._deadline_config = deadline_config or {}
        self._limits = limit_groups(deadline_config)
        self._render_limits = [self._limits["hython"]]
        self._backend = managed_backend(deadline_config)
        self._pass_info = pass_info or {}

    def _husk_renderer(self, job_data):
        """The pass renderer if THIS job can go the husk way, else None (with
        the reason printed)."""
        if self._backend != BACKEND_HUSK or job_data.get("is_parent"):
            return None
        reason = None
        renderer = pass_renderer(self._pass_info, job_data)
        if not drivers.ready():
            reason = "export/denoise drivers not built yet (spike S4/S5)"
        elif not getattr(self._legacy, "deadlinecommand", None):
            reason = "husk backend needs direct submit mode (deadlinecommand)"
        elif renderer is None:
            reason = "renderer unknown for this pass"
        if reason:
            print("[DEADLINE][MANAGED] %s: using hython backend - %s"
                  % (job_data.get("name"), reason))
            return None
        return renderer

    def submit_job(self, job_data, dependencies=None, parent_job_id=None, batch_name=None):
        renderer = self._husk_renderer(job_data)
        if renderer is not None:
            from func.farm_managed.husk_submit import submit_husk_pass
            return submit_husk_pass(
                self._legacy.deadlinecommand, job_data, renderer, self._limits,
                husk_context(job_data, self._deadline_config, batch_name))
        return self._legacy.submit_job(
            with_limit_groups(job_data, self._render_limits),
            dependencies,
            parent_job_id=parent_job_id,
            batch_name=batch_name,
        )

    def get_job_status(self, job_id):
        return self._legacy.get_job_status(job_id)

    def get_job_tasks(self, job_id):
        return self._legacy.get_job_tasks(job_id)
