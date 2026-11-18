"""Where the Plinth user guide lives: Plinth/docs/index.html.

Found from this file, so it resolves in a repo checkout and in the Q: deploy
alike -- the deploy copies the whole Plinth folder, docs included.
"""

from __future__ import annotations

from pathlib import Path

# core -> daily_pipeline -> src -> Plinth
_PLINTH = Path(__file__).resolve().parents[3]


def path() -> Path:
    """The user guide's index.html (it may be missing from a partial copy)."""
    return _PLINTH / "docs" / "index.html"
