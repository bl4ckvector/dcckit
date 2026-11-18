"""Client-side remote submitter -- the SAFE half that DOES ship to artists.

This module contains NO submission logic. It only forwards the artist's job spec
to the server (`server/submit_server.py`, which never ships) and returns whatever
the server sends back. So even fully decompiled, this reveals the request shape
and the server URL/token -- never the wrapper/OCIO/husk algorithm.

`RemoteDeadlineSubmitter` mirrors the interface of
`func.deadline.submitter.DeadlineSubmitter` exactly -- `submit_job`,
`get_job_status`, `get_job_tasks` -- so the one call site in
`app_core._submit_to_deadline` swaps classes with a factory and nothing else
changes. `make_submitter()` is that factory; `remote_fetch_pool_names()` mirrors
the module-level pool fetch.

Stdlib only (urllib) so the client gains no new dependency.
"""

import json
import urllib.request
import urllib.error

from func.config import logger


class RemoteSubmitError(RuntimeError):
    """A submit that reached the server but the server refused or failed.

    Kept distinct from a transport error so the UI can tell 'the farm rejected
    this job' from 'the server is unreachable'.
    """


def _server_bits(app_config):
    """(url, token) from the app config, url trimmed of a trailing slash."""
    ac = app_config or {}
    url = str(ac.get("server_url", "")).strip().rstrip("/")
    token = str(ac.get("server_token", "")).strip()
    return url, token


def _request(app_config, method, path, query=None, body=None, timeout=120):
    url, token = _server_bits(app_config)
    if not url:
        raise RemoteSubmitError(
            "submit_mode is 'server' but no 'server_url' is set in config.json")
    full = url + path
    if query:
        from urllib.parse import urlencode
        full = full + "?" + urlencode(query)
    data = None
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(full, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        # The server answered, but with an error status -> read its JSON body so
        # the real reason (e.g. a Deadline rejection) reaches the artist.
        try:
            payload = json.loads(e.read().decode("utf-8"))
            msg = payload.get("error", "HTTP %s" % e.code)
        except Exception:
            msg = "HTTP %s" % e.code
        raise RemoteSubmitError(msg)
    except urllib.error.URLError as e:
        raise RemoteSubmitError(
            "cannot reach the submit server at %s (%s)" % (url, e.reason))


class RemoteDeadlineSubmitter:
    """Same interface as DeadlineSubmitter, but every call is a request to the
    server. Constructed exactly like the real one so the call site is identical.
    """

    def __init__(self, deadline_config, app_config=None):
        self.deadline_config = deadline_config or {}
        self.app_config = app_config or {}
        url, _ = _server_bits(self.app_config)
        if logger:
            logger.info("[REMOTE] submit_mode=server -> %s", url or "(no url)")

    def submit_job(self, job_data, dependencies=None, parent_job_id=None,
                   batch_name=None):
        payload = {
            "deadline_config": self.deadline_config,
            "app_config": self.app_config,
            "job_data": job_data,
            "dependencies": dependencies,
            "parent_job_id": parent_job_id,
            "batch_name": batch_name,
        }
        out = _request(self.app_config, "POST", "/submit_one", body=payload)
        job_id = out.get("job_id")
        if not job_id:
            raise RemoteSubmitError(out.get("error", "server returned no job_id"))
        return job_id

    def get_job_status(self, job_id):
        out = _request(self.app_config, "GET", "/job_status", query={
            "job_id": job_id,
            "deadline_config": json.dumps(self.deadline_config),
            "app_config": json.dumps(self.app_config),
        })
        return out.get("status")

    def get_job_tasks(self, job_id):
        out = _request(self.app_config, "GET", "/job_tasks", query={
            "job_id": job_id,
            "deadline_config": json.dumps(self.deadline_config),
            "app_config": json.dumps(self.app_config),
        })
        return out.get("tasks")


def remote_fetch_pool_names(app_config):
    """Pool list from the server -- mirrors `submitter.fetch_deadline_pool_names`."""
    out = _request(app_config, "GET", "/pools", timeout=30)
    return list(out.get("pools", []))


def server_health(app_config, timeout=6):
    """(reachable: bool, info: dict). Cheap check for a 'test connection' button."""
    try:
        out = _request(app_config, "GET", "/health", timeout=timeout)
        return True, out
    except Exception as e:
        return False, {"error": str(e)}


def is_server_mode(app_config):
    return str((app_config or {}).get("submit_mode", "direct")).strip().lower() == "server"


def make_submitter(deadline_config, app_config):
    """THE FACTORY. Server mode -> the remote (safe) submitter; otherwise the
    real one, imported LAZILY so a protected client build can exclude
    `func/deadline/submitter.py` entirely (Nuitka --nofollow-import-to).
    """
    if is_server_mode(app_config):
        return RemoteDeadlineSubmitter(deadline_config, app_config)
    from func.deadline.submitter import DeadlineSubmitter
    return DeadlineSubmitter(deadline_config, app_config)


def deadline_available(app_config):
    """Whether the tool can submit -- WITHOUT forcing local Deadline in server
    mode.

    In SERVER mode the artist's own machine has no Deadline (that is the whole
    point), so a local `DEADLINE_AVAILABLE` check would wrongly disable the tool.
    Return True and let the server report a real problem via a clear error. In
    DIRECT mode, defer to the real submitter's `DEADLINE_AVAILABLE`, imported
    lazily so a protected client build need not carry the submitter at all.
    """
    if is_server_mode(app_config):
        return True
    try:
        from func.deadline.submitter import DEADLINE_AVAILABLE
        return bool(DEADLINE_AVAILABLE)
    except Exception:
        return False


def fetch_pool_names(app_config):
    """Pool names, from the server in server mode, else the local submitter.

    Mirrors the old bare `fetch_deadline_pool_names()` call site, but routed so
    an artist with no local Deadline still gets the farm's pools from the server.
    """
    if is_server_mode(app_config):
        try:
            return remote_fetch_pool_names(app_config)
        except Exception as e:
            if logger:
                logger.warning("[REMOTE] pool fetch failed: %s", e)
            return []
    from func.deadline.submitter import fetch_deadline_pool_names
    return list(fetch_deadline_pool_names() or [])
