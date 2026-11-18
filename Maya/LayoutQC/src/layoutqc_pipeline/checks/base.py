"""
base.py — Abstract base class and data structures for all LayoutQC checks.

Every check subclasses BaseCheck and implements run(). If fixable=True, fix()
must also be implemented. Checks operate in a Maya scene context only (no USD).
"""

from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class Severity(str, Enum):
    ERROR   = "error"    # Must fix before delivery
    WARNING = "warning"  # Should fix
    INFO    = "info"     # Advisory only


class Category(str, Enum):
    CAMERA    = "Camera"
    NAMING    = "Naming"
    SCENE     = "Scene"
    HIERARCHY = "Hierarchy"
    ASSETS    = "Assets & References"


# Component type tokens
COMP_NODES = "nodes"   # list of node names


@dataclass
class RunContext:
    """
    Passed to every check's run() method.

    shot_start / shot_end are used by scene and camera checks to
    validate frame ranges against the shot's expected cut.
    """
    shot_start: int = 1001
    shot_end:   int = 1100


@dataclass
class CheckResult:
    """
    Unified result returned by every BaseCheck.run().

    items: list[str] of node names / descriptive strings that failed.
    """
    check_id:  str
    items:     list = field(default_factory=list)
    error_msg: str  = ""

    @property
    def issue_count(self) -> int:
        return len(self.items)

    @property
    def passed(self) -> bool:
        return self.issue_count == 0 and not self.error_msg


class BaseCheck:
    """
    Subclass this and implement run().

    class MyCheck(BaseCheck):
        id          = "my_check"
        label       = "My Check"
        category    = Category.CAMERA
        severity    = Severity.WARNING
        fixable     = False
        description = "Detects something bad."
        profiles    = ["shot", "delivery"]

        def run(self, ctx: RunContext) -> CheckResult:
            ...
    """

    id:          str      = ""
    label:       str      = ""
    category:    Category = Category.SCENE
    severity:    Severity = Severity.WARNING
    fixable:     bool     = False
    description: str      = ""
    profiles:    list     = []

    def run(self, ctx: RunContext) -> CheckResult:
        raise NotImplementedError(f"{self.__class__.__name__}.run() not implemented")

    def fix(self, result: CheckResult) -> int:
        raise NotImplementedError(f"{self.__class__.__name__} is not fixable")

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _ok(self) -> CheckResult:
        return CheckResult(check_id=self.id, items=[])

    def _result(self, items: list) -> CheckResult:
        return CheckResult(check_id=self.id, items=items)

    def _err(self, msg: str) -> CheckResult:
        r = CheckResult(check_id=self.id, items=[])
        r.error_msg = msg
        return r
