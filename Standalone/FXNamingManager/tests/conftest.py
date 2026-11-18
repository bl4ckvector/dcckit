"""pytest configuration — put the tool root on sys.path so ``fx_naming``
imports without an install step (matches how the app itself launches)."""
from __future__ import annotations

import sys
from pathlib import Path

_TOOL_ROOT = Path(__file__).resolve().parent.parent
if str(_TOOL_ROOT) not in sys.path:
    sys.path.insert(0, str(_TOOL_ROOT))
