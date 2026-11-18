"""
base.py — Abstract base class and data structures for all AnimQC checks.

Every check subclasses BaseCheck and implements run(). If fixable=True, fix()
must also be implemented.

Two execution contexts:
  - Maya checks  (scene.py)  receive a RunContext with maya_available=True
  - USD checks   (cache/naming/animation) receive a RunContext with stage set
"""

from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional


class Severity(str, Enum):
    ERROR   = "error"    # Must fix before delivery
    WARNING = "warning"  # Should fix
    INFO    = "info"     # Advisory only


class Category(str, Enum):
    CACHE     = "Cache"
    NAMING    = "Naming"
    ANIMATION = "Animation"
    SCENE     = "Scene (Maya)"


# Component type token — AnimQC results are prim-path based (no component
# selection in Maya viewport for USD prims), so we use a single "prims" type.
COMP_PRIMS = "prims"


@dataclass
class RunContext:
    """
    Passed to every check's run() method.

    For USD checks (cache / naming / animation):
        stage       — opened pxr.Usd.Stage
        cache_path  — path to the .usd/.usdc file on disk
        shot_start  — expected first frame (int)
        shot_end    — expected last frame (int)

    For Maya scene checks:
        maya_available — True (checks can use maya.cmds freely)
        shot_start / shot_end still passed so scene checks can validate them
        against Maya's playback range.
    """
    stage:           Any     = None   # pxr.Usd.Stage or None
    cache_path:      str     = ""
    shot_start:      int     = 1001
    shot_end:        int     = 1100
    maya_available:  bool    = True


@dataclass
class CheckResult:
    """
    Unified result returned by every BaseCheck.run().

    items: list[str] of prim paths (or descriptive strings) that failed.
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
    Subclass this and set class attributes, then implement run().

    class MyCheck(BaseCheck):
        id          = "my_check"
        label       = "My Check"
        category    = Category.CACHE
        severity    = Severity.WARNING
        fixable     = False
        description = "Detects something bad."
        profiles    = ["shot", "cache"]

        def run(self, ctx: RunContext) -> CheckResult:
            ...
    """

    id:          str      = ""
    label:       str      = ""
    category:    Category = Category.CACHE
    severity:    Severity = Severity.WARNING
    fixable:     bool     = False
    description: str      = ""
    profiles:    list     = []

    # ------------------------------------------------------------------ #
    #  Override in subclass                                               #
    # ------------------------------------------------------------------ #

    def run(self, ctx: RunContext) -> CheckResult:
        """Run the check and return a CheckResult."""
        raise NotImplementedError(f"{self.__class__.__name__}.run() not implemented")

    def fix(self, result: CheckResult) -> int:
        """
        Auto-fix issues found in result.
        Returns the number of items fixed.
        """
        raise NotImplementedError(f"{self.__class__.__name__} is not fixable")

    # ------------------------------------------------------------------ #
    #  Helpers available to all checks                                    #
    # ------------------------------------------------------------------ #

    def _ok(self) -> CheckResult:
        return CheckResult(check_id=self.id, items=[])

    def _result(self, items: list) -> CheckResult:
        return CheckResult(check_id=self.id, items=items)

    def _err(self, msg: str) -> CheckResult:
        r = CheckResult(check_id=self.id, items=[])
        r.error_msg = msg
        return r
