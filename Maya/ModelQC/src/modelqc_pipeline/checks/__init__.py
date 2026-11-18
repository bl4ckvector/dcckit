"""Auto-import all check modules so registry can collect them."""
from .base import BaseCheck, CheckResult, Category, Severity  # noqa: F401
from . import naming, topology, uvs, transforms, scene, pipeline  # noqa: F401
