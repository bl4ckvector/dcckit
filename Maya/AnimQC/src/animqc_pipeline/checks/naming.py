"""
naming.py — USD prim path and asset naming convention checks.

Pipeline convention:  <type>_<name>_<variant>
  e.g.  chr_hero_default   prp_sword_worn   env_forest_day   veh_truck_clean

Checks here operate on the opened USD stage.
"""

from __future__ import annotations
import re

from .base import BaseCheck, CheckResult, Category, Severity, RunContext

_VALID_TYPES = ("chr", "prp", "env", "veh")
_NAMING_RE   = re.compile(r"^(chr|prp|env|veh)_[a-zA-Z0-9]+_[a-zA-Z0-9]+$")


class RootPrimPresent(BaseCheck):
    id          = "root_prim_present"
    label       = "Root Prim Present"
    category    = Category.NAMING
    severity    = Severity.ERROR
    fixable     = False
    description = (
        "The USD stage must have exactly one root prim. "
        "Missing or multiple roots indicate a malformed export."
    )
    profiles    = ["shot", "cache"]

    def run(self, ctx: RunContext) -> CheckResult:
        if ctx.stage is None:
            return self._err("No stage available.")
        try:
            roots = ctx.stage.GetPseudoRoot().GetChildren()
            if len(roots) == 1:
                return self._ok()
            if len(roots) == 0:
                return self._result(["Stage has no root prims."])
            return self._result(
                [f"Multiple root prims found: {[p.GetPath().pathString for p in roots]}"]
            )
        except Exception as e:
            return self._err(str(e))


class PrimNamingConvention(BaseCheck):
    id          = "prim_naming_convention"
    label       = "Prim Naming Convention"
    category    = Category.NAMING
    severity    = Severity.WARNING
    fixable     = False
    description = (
        "Root prim name must match the pipeline pattern: "
        "<type>_<name>_<variant>  (e.g. chr_hero_default, prp_sword_worn). "
        "Valid type prefixes: chr, prp, env, veh."
    )
    profiles    = ["shot", "cache"]

    def run(self, ctx: RunContext) -> CheckResult:
        if ctx.stage is None:
            return self._err("No stage available.")
        try:
            roots = ctx.stage.GetPseudoRoot().GetChildren()
            issues = []
            for prim in roots:
                name = prim.GetName()
                if not _NAMING_RE.match(name):
                    issues.append(
                        f"'{name}' does not match <type>_<name>_<variant> "
                        f"(valid types: {', '.join(_VALID_TYPES)})"
                    )
            return self._result(issues) if issues else self._ok()
        except Exception as e:
            return self._err(str(e))


class AssetInfoPresent(BaseCheck):
    id          = "asset_info_present"
    label       = "Asset Info Metadata"
    category    = Category.NAMING
    severity    = Severity.INFO
    fixable     = False
    description = (
        "Root prim should carry USD assetInfo metadata (identifier). "
        "This enables downstream asset tracking and USD resolver integration."
    )
    profiles    = ["shot", "cache"]

    def run(self, ctx: RunContext) -> CheckResult:
        if ctx.stage is None:
            return self._err("No stage available.")
        try:
            roots = ctx.stage.GetPseudoRoot().GetChildren()
            issues = []
            for prim in roots:
                info = prim.GetAssetInfo()
                if not info or not info.get("identifier"):
                    issues.append(
                        f"{prim.GetPath()}: missing assetInfo:identifier"
                    )
            return self._result(issues) if issues else self._ok()
        except Exception as e:
            return self._err(str(e))


class NoUnexpectedNamespaces(BaseCheck):
    id          = "no_unexpected_namespaces"
    label       = "No Namespace Colons in Prim Names"
    category    = Category.NAMING
    severity    = Severity.WARNING
    fixable     = False
    description = (
        "Prim names must not contain colons (:). Colons indicate leftover Maya "
        "namespaces that were not stripped during USD export."
    )
    profiles    = ["shot", "cache"]

    def run(self, ctx: RunContext) -> CheckResult:
        if ctx.stage is None:
            return self._err("No stage available.")
        try:
            issues = []
            for prim in ctx.stage.Traverse():
                if ":" in prim.GetName():
                    issues.append(prim.GetPath().pathString)
            return self._result(issues) if issues else self._ok()
        except Exception as e:
            return self._err(str(e))


ALL_CHECKS = [
    RootPrimPresent(),
    PrimNamingConvention(),
    AssetInfoPresent(),
    NoUnexpectedNamespaces(),
]
