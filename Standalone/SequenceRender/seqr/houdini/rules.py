"""rules.py — which branch of a ``zebu.SeqrShotSwitch`` a shot takes.

Katana's VariableSwitch, Solaris side. Input 0 is the default branch; input N
(N >= 1) has a pattern string. The first input whose pattern matches the
current shot wins, and no match falls through to input 0.

Patterns are shot names or ``fnmatch`` globs, separated by spaces or commas:
``"SPG_4541 SPG_48*"``. Matching is case-sensitive, because shot folder names
are case-sensitive on the share, so ``spg_4541`` matching ``SPG_4541`` would
hide a typo.
"""
from __future__ import annotations

import re
from fnmatch import fnmatchcase

_SPLIT = re.compile(r"[\s,]+")


def parse_patterns(text: str) -> list[str]:
    return [p for p in _SPLIT.split(text or "") if p]


def matches(shot: str, text: str) -> bool:
    return bool(shot) and any(fnmatchcase(shot, p) for p in parse_patterns(text))


def active_input(shot: str, rules: list[str]) -> int:
    """``rules[i]`` belongs to input ``i + 1``. Returns 0 when nothing matches."""
    for index, text in enumerate(rules, start=1):
        if matches(shot, text):
            return index
    return 0


def unmatched_shots(shots: list[str], rules: list[str]) -> list[str]:
    """Shots that fall through to the default branch."""
    return [s for s in shots if active_input(s, rules) == 0]


def overlapping(shots: list[str], rules: list[str]) -> dict[str, list[int]]:
    """Shots matched by more than one input. Only the first one is used, so this is usually a mistake."""
    hits = {}
    for shot in shots:
        inputs = [i for i, text in enumerate(rules, start=1) if matches(shot, text)]
        if len(inputs) > 1:
            hits[shot] = inputs
    return hits
