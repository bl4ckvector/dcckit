"""Auto-import all check modules so the registry can collect them."""
from .base import BaseCheck, CheckResult, Category, Severity  # noqa: F401
from . import cache, naming, animation, scene                  # noqa: F401
