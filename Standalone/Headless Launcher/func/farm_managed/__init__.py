"""Managed farm mode -- an OPT-IN alternate Deadline submit path.

Switched on per machine by `config.json` -> `deadline.farm_mode = "managed"`.
Anything else (missing key, "legacy", a typo) keeps the legacy path, which this
package never edits, patches or imports eagerly. See
docs/plans/feat-farm-license-husk.html.
"""
