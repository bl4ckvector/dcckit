"""Shared utilities imported by every DCCKIT Maya tool (path resolution, the
manifest reader, and the department shelf policy). Kept DCC-light: ``maya`` is
imported lazily only where a shelf is actually touched, so these import cleanly
under CI with no Maya session."""
