"""rules.py — which QC a shot-level publish gets, and which master it renders.

Decided 2026-10-01 (docs/PLAN.md section 8). Each department's QC renders the
DOWNSTREAM master, the file the next department opens:

    animation -> animQC   on the cfx master       (the only master that always shows
                                                    new anim; the others prefer cfx geo)
    layout    -> layoutQC on the lighting master   (layout publish builds every master)
    cfx       -> cfxQC    on the lighting master   (cfx geo + groom always win there)
    efx / fx  -> fxQC     on the lighting master   (only lighting composes FX packages)
    crowd     -> crowdQC  on the lighting master

Keys are the department names METAL's publish_item routes on (item_type),
lower-cased. Anything else gets no QC.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class QCRule:
    name: str      # animQC: the daily's task name and the output folder suffix
    master: str    # usdManager dept master that is rendered


QC_RULES: dict[str, QCRule] = {
    "animation": QCRule("animQC", "cfx"),
    "layout": QCRule("layoutQC", "lighting"),
    "cfx": QCRule("cfxQC", "lighting"),
    "efx": QCRule("fxQC", "lighting"),
    "fx": QCRule("fxQC", "lighting"),
    "crowd": QCRule("crowdQC", "lighting"),
}


def rule_for(department: str) -> QCRule | None:
    """The QC for a publishing department, or None when it gets none."""
    return QC_RULES.get(str(department or "").strip().lower())
