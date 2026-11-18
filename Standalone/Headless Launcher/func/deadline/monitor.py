"""DeadlineMonitor - polls Deadline jobs and emits status updates.

Extracted verbatim from batchRender_v22.0_Beta_Testing.py (lines 9846-9882).
Faithful re-packaging move only; logic unchanged.
"""

from PySide6.QtCore import QObject, Signal, QTimer

from func.config import logger
# CONFIDENTIAL SPLIT (2026-09-02): route through the factory, not a direct import
# of the crown-jewel submitter, so (a) polling works in server mode via the
# server's /job_status, and (b) a protected client build can exclude
# func/deadline/submitter.py. In direct mode this is the real submitter, lazily
# loaded -- byte-for-byte the old behaviour.
from func.deadline.remote import make_submitter


class DeadlineMonitor(QObject):
    """Monitors Deadline jobs and emits status updates."""
    status_update = Signal(dict)  # Emits job status dict

    def __init__(self, deadline_config, job_ids, app_config=None):
        super().__init__()
        self.config = deadline_config
        self.job_ids = job_ids
        # Server mode -> polls via the server; direct mode -> the real submitter.
        self.submitter = make_submitter(deadline_config, app_config or {})
        self.is_monitoring = False
        self.monitor_timer = QTimer()
        self.monitor_timer.timeout.connect(self._poll_jobs)

    def start_monitoring(self, interval_ms=2000):
        """Start polling job status."""
        self.is_monitoring = True
        self.monitor_timer.start(interval_ms)
        self._poll_jobs()  # Immediate first poll

    def stop_monitoring(self):
        """Stop polling job status."""
        self.is_monitoring = False
        self.monitor_timer.stop()

    def _poll_jobs(self):
        """Poll all jobs for status updates."""
        if not self.is_monitoring:
            return

        for job_id in self.job_ids:
            try:
                status = self.submitter.get_job_status(job_id)
                self.status_update.emit(status)
            except Exception as e:
                self.status_update.emit({'id': job_id, 'status': 'Error', 'error': str(e)})
