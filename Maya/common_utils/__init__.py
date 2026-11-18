"""Shared utilities imported by every DCCKIT Maya tool (path resolution, the
manifest reader, the department shelf policy, and the ported METAL helpers:
themes, notifications, ui_banner, jobs/usd/cleanup/install utils).

The backbone modules (``path_resolver``, ``shelf_policy``, ``manifest``) are
DCC-light -- ``maya`` is imported lazily only where a shelf is touched -- so they
import under CI with no Maya. The re-exports below preserve the original package's
``from common_utils import jobs_utils, usd_utils`` surface, but are guarded: the
maya-coupled ones (usd_utils) are simply absent outside Maya rather than an import
error for the whole package."""

try:  # pure-python -- always available
    from . import jobs_utils  # noqa: F401
except Exception:  # pragma: no cover
    pass
try:  # maya-coupled -- present inside Maya, absent (harmlessly) under CI
    from . import usd_utils  # noqa: F401
except Exception:  # pragma: no cover
    pass
