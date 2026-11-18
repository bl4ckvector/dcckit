"""
base.py — Abstract base class and data structures for all ModelQC checks.

Every check subclasses BaseCheck and implements run(). If fixable=True, fix() must
also be implemented. The result format is intentionally compatible with the existing
modelChecker_runner.parse_errors() so the UI can select components in the viewport.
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
    NAMING    = "Naming"
    TOPOLOGY  = "Topology"
    UVS       = "UVs"
    TRANSFORMS = "Transforms"
    SCENE     = "Scene"
    PIPELINE  = "Pipeline"


# Component type tokens — same vocabulary as modelChecker_runner
COMP_NODES   = "nodes"
COMP_POLYGON = "polygon"
COMP_EDGE    = "edge"
COMP_VERTEX  = "vertex"
COMP_UV      = "uv"


@dataclass
class CheckResult:
    """
    Unified result returned by every BaseCheck.run().

    items:
      - For COMP_NODES   -> list[str]  of node UUIDs
      - For component types -> dict[uuid, list[int]]  of component indices
    """
    check_id:   str
    comp_type:  str                          # one of COMP_* constants
    items:      list | dict = field(default_factory=list)
    error_msg:  str = ""                     # set on unexpected exception

    @property
    def issue_count(self) -> int:
        if isinstance(self.items, dict):
            return sum(len(v) for v in self.items.values())
        return len(self.items)

    @property
    def passed(self) -> bool:
        return self.issue_count == 0


class BaseCheck:
    """
    Subclass this and set the class attributes, then implement run().

    class MyCheck(BaseCheck):
        id          = "my_check"
        label       = "My Check"
        category    = Category.TOPOLOGY
        severity    = Severity.WARNING
        fixable     = False
        description = "Detects something bad."

        def run(self, nodes: list, sl_mesh) -> CheckResult:
            ...
    """

    id:          str      = ""
    label:       str      = ""
    category:    Category = Category.SCENE
    severity:    Severity = Severity.WARNING
    fixable:     bool     = False
    description: str      = ""
    # Which profiles include this check: list of profile ids or ["all"]
    profiles:    list[str] = []

    # ------------------------------------------------------------------ #
    #  Override in subclass                                               #
    # ------------------------------------------------------------------ #

    def run(self, nodes: list, sl_mesh: Any) -> CheckResult:
        """Run the check and return a CheckResult."""
        raise NotImplementedError(f"{self.__class__.__name__}.run() not implemented")

    def fix(self, result: CheckResult) -> int:
        """
        Auto-fix issues found in result.
        Returns the number of items fixed.
        Raise NotImplementedError if fixable=False.
        """
        raise NotImplementedError(f"{self.__class__.__name__} is not fixable")

    # ------------------------------------------------------------------ #
    #  Helpers available to all checks                                    #
    # ------------------------------------------------------------------ #

    def _ok(self) -> CheckResult:
        return CheckResult(check_id=self.id, comp_type=COMP_NODES, items=[])

    def _result(self, comp_type: str, items) -> CheckResult:
        return CheckResult(check_id=self.id, comp_type=comp_type, items=items)

    def _err(self, msg: str) -> CheckResult:
        r = CheckResult(check_id=self.id, comp_type=COMP_NODES, items=[])
        r.error_msg = msg
        return r
