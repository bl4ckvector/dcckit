"""Recipes: show a daily frame in several viewport modes, one after another.

A recipe is an ordered list of viewport modes (wireframe, wireframe on shaded,
smooth shaded, textured, lit) and the daily frames it applies to. Each of those
frames becomes one shot per mode, ``hold`` movie frames each, in the recipe's
order; every other frame is shot once in the default look. Qt-free and
Maya-free: the playblast applies ``viewport_settings()`` to its private panel.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Collection, Dict, List, Optional, Sequence, Tuple

WIREFRAME = "wireframe"
WIRE_ON_SHADED = "wireOnShaded"
SHADED = "shaded"
TEXTURED = "textured"
LIT = "lit"

# catalogue order: what the Recipe tab lists first
MODES = (WIREFRAME, WIRE_ON_SHADED, SHADED, TEXTURED, LIT)
# a frame outside the recipe -- the look dailies always had
DEFAULT_MODE = TEXTURED

_LABELS = {
    WIREFRAME: "Wireframe",
    WIRE_ON_SHADED: "Wireframe on Shaded",
    SHADED: "Smooth Shaded",
    TEXTURED: "Textured",
    LIT: "Lit",
}


def _settings(appearance: str, wire: bool, textures: bool, lights: str, shadows: bool) -> dict:
    return {"displayAppearance": appearance, "wireframeOnShaded": wire,
            "displayTextures": textures, "displayLights": lights, "shadows": shadows}


# cmds.modelEditor flags for each mode
_VIEWPORT = {
    WIREFRAME: _settings("wireframe", False, False, "default", False),
    WIRE_ON_SHADED: _settings("smoothShaded", True, False, "default", False),
    SHADED: _settings("smoothShaded", False, False, "default", False),
    TEXTURED: _settings("smoothShaded", False, True, "default", False),
    LIT: _settings("smoothShaded", False, True, "all", True),
}

# which daily frames a recipe applies to
APPLY_ALL = "all"
APPLY_POSES = "poses"
APPLY_FRAMES = "frames"
_APPLY = (APPLY_ALL, APPLY_POSES, APPLY_FRAMES)


def label(mode: str) -> str:
    return _LABELS[mode]


def viewport_settings(mode: str) -> Dict[str, object]:
    return dict(_VIEWPORT[mode])


def _check(modes: Sequence[str], hold: int) -> None:
    if not modes:
        raise ValueError("Tick at least one viewport mode in the recipe.")
    unknown = [m for m in modes if m not in _VIEWPORT]
    if unknown:
        raise ValueError(f"Unknown viewport mode '{unknown[0]}'.")
    if hold < 1:
        raise ValueError(f"Each mode must hold for at least one frame, got {hold}.")


def shot_list(daily_frames: Sequence[int], modes: Sequence[str],
              recipe_frames: Optional[Collection[int]], hold: int) -> List[Tuple[int, str]]:
    """(scene frame, viewport mode) for every movie frame, in order.

    ``recipe_frames`` None applies the recipe to every daily frame. A recipe
    frame missing from the daily raises, naming it -- it would silently do nothing.
    """
    _check(modes, hold)
    if recipe_frames is not None:
        missing = sorted(set(recipe_frames) - set(daily_frames))
        if missing:
            raise ValueError(f"Recipe frame {missing[0]} is not in the daily's frames.")
    shots = []
    for frame in daily_frames:
        if recipe_frames is None or frame in recipe_frames:
            for mode in modes:
                shots += [(frame, mode)] * hold
        else:
            shots.append((frame, DEFAULT_MODE))
    return shots


def summary(modes: Sequence[str], frame_count: int) -> str:
    """'Recipe Wireframe > Lit on 5 frames' for the slate description."""
    plural = "" if frame_count == 1 else "s"
    return f"Recipe {' > '.join(label(m) for m in modes)} on {frame_count} frame{plural}"


@dataclass(frozen=True)
class Recipe:
    """What the Recipe tab holds, saved between sessions."""
    enabled: bool = False
    modes: Tuple[str, ...] = MODES
    hold: int = 1
    apply_to: str = APPLY_ALL
    frames: str = ""
    # modes the artist unticked, kept in their place in the order
    off: Tuple[str, ...] = field(default=())

    @property
    def ticked(self) -> Tuple[str, ...]:
        """The modes to shoot, in order."""
        return tuple(m for m in self.modes if m not in self.off)

    def to_json(self) -> str:
        return json.dumps({"enabled": self.enabled, "modes": list(self.modes), "hold": self.hold,
                           "apply_to": self.apply_to, "frames": self.frames,
                           "off": list(self.off)})

    @classmethod
    def from_json(cls, text: str) -> "Recipe":
        """The saved recipe, or the default when it is missing or damaged."""
        try:
            data = json.loads(text)
            made = cls(enabled=bool(data.get("enabled", False)),
                       modes=tuple(data.get("modes") or MODES), hold=int(data.get("hold", 1)),
                       apply_to=str(data.get("apply_to", APPLY_ALL)),
                       frames=str(data.get("frames", "")), off=tuple(data.get("off") or ()))
            _check(made.modes, made.hold)
            if made.apply_to not in _APPLY or set(made.off) - set(made.modes):
                raise ValueError(made.apply_to)
        except (ValueError, TypeError, AttributeError):
            return cls()
        return made
