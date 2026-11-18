"""Lens and framing math, shared by the turntable builder, focus keys and the burn-in.

Maya stores film aperture in inches and focal length in millimetres; everything
else is in scene units. The ratios below are unitless, so results come back in
whatever unit the distance went in.
"""

from __future__ import annotations

import math
from typing import Iterable, List, Optional, Sequence, Tuple

MM_PER_INCH = 25.4

Vec3 = Tuple[float, float, float]


def plane_size(distance: float, focal_mm: float,
               h_aperture_in: float, v_aperture_in: float) -> Tuple[float, float]:
    """Width and height of the camera's view at ``distance`` -- the focus plane's size."""
    if focal_mm <= 0:
        raise ValueError(f"Focal length must be positive, got {focal_mm}.")
    scale = distance * MM_PER_INCH / focal_mm
    return h_aperture_in * scale, v_aperture_in * scale


def orbit_radius(box: Sequence[float]) -> float:
    """How far ``box`` reaches from the world Y axis -- the circle it sweeps on a
    turntable pivoting at the grid origin. An asset off the origin sweeps wider."""
    xs, zs = (box[0], box[3]), (box[2], box[5])
    return max(math.hypot(x, z) for x in xs for z in zs)


# angles sampled around the turn when testing a fit (every 2 degrees)
_ORBIT_SAMPLES = 180
TURN_DEGREES = [360.0 * step / _ORBIT_SAMPLES for step in range(_ORBIT_SAMPLES)]


def front_aim(box: Sequence[float]) -> Tuple[float, float]:
    """(x, y) the front camera looks at: the box centre as seen from the front."""
    return (box[0] + box[3]) * 0.5, (box[1] + box[4]) * 0.5


def frame_fits(box: Sequence[float], distance: float, aim: Tuple[float, float],
               focal_mm: float, h_aperture_mm: float, aspect: float,
               elevation_deg: float, margin: float, degrees: Sequence[float]) -> bool:
    """True when every corner of ``box`` is inside the frame at each turn angle.

    Matches what tools.turntable builds: the camera sits in the spinning group
    at (aim x, aim y + d sin e, d cos e), pitched down by ``elevation_deg``,
    looking at (aim x, aim y) on the z = 0 plane; the group turns about the
    world Y axis. Turning the camera round the asset is the same as turning the
    asset under a still camera, which is what is computed here. Horizontal film
    fit; ``margin`` shrinks the usable frame (1.0 = edge to edge).
    """
    return not _overflow(box, distance, aim, focal_mm, h_aperture_mm, aspect,
                         elevation_deg, margin, degrees, stop_at_first=True)


def frame_overflow(box: Sequence[float], distance: float, aim: Tuple[float, float],
                   focal_mm: float, h_aperture_mm: float, aspect: float,
                   elevation_deg: float, margin: float = 1.0) -> List[int]:
    """Whole degrees of the turn at which part of ``box`` leaves the frame."""
    return _overflow(box, distance, aim, focal_mm, h_aperture_mm, aspect,
                     elevation_deg, margin, TURN_DEGREES, stop_at_first=False)


def _overflow(box, distance, aim, focal_mm, h_aperture_mm, aspect, elevation_deg,
              margin, degrees, stop_at_first) -> List[int]:
    tan_w = h_aperture_mm / (2.0 * focal_mm) / margin
    tan_h = tan_w / aspect
    e = math.radians(elevation_deg)
    aim_x, aim_y = aim
    cam_y, cam_z = aim_y + distance * math.sin(e), distance * math.cos(e)
    up = (math.cos(e), -math.sin(e))         # (y, z); camera right is world X
    forward = (-math.sin(e), -math.cos(e))   # (y, z)
    corners = [(x, y, z) for x in (box[0], box[3]) for y in (box[1], box[4])
               for z in (box[2], box[5])]
    failed = []
    for degree in degrees:
        a = math.radians(degree)
        ca, sa = math.cos(a), math.sin(a)
        for x, y, z in corners:
            dx = x * ca + z * sa - aim_x
            dy, dz = y - cam_y, -x * sa + z * ca - cam_z
            depth = dy * forward[0] + dz * forward[1]
            if (depth <= 0 or abs(dx) / depth > tan_w
                    or abs(dy * up[0] + dz * up[1]) / depth > tan_h):
                failed.append(int(round(degree)))
                if stop_at_first:
                    return failed
                break
    return failed


def fit_distance(box: Sequence[float], aim: Tuple[float, float], focal_mm: float,
                 h_aperture_mm: float, aspect: float, elevation_deg: float,
                 margin: float, degrees: Sequence[float]) -> float:
    """The closest camera distance at which ``box`` fits the frame at every one of ``degrees``."""
    def fits(d):
        return frame_fits(box, d, aim, focal_mm, h_aperture_mm, aspect,
                          elevation_deg, margin, degrees)

    reach = max(orbit_radius(box), box[4] - box[1], 1e-3)
    lo, hi = 0.0, reach
    for _ in range(60):
        if fits(hi):
            break
        lo, hi = hi, hi * 2.0
    else:
        raise ValueError("Cannot frame this asset for a turntable; check its bounding box.")
    for _ in range(40):
        mid = (lo + hi) * 0.5
        lo, hi = (lo, mid) if fits(mid) else (mid, hi)
    return hi


def front_distance(box: Sequence[float], focal_mm: float, h_aperture_mm: float,
                   aspect: float, elevation_deg: float, margin: float = 1.1) -> float:
    """Front fit: frame one looks from the front at the box centre, pulled back
    just far enough that the box stays in frame for the whole turn."""
    return fit_distance(box, front_aim(box), focal_mm, h_aperture_mm, aspect,
                        elevation_deg, margin, TURN_DEGREES)


def orbit_distance(box: Sequence[float], focal_mm: float, h_aperture_mm: float,
                   aspect: float, elevation_deg: float, margin: float = 1.1) -> float:
    """Whole-turn fit: the box stays in frame at every angle, aimed at the axis at
    its mid height. An asset off the origin sweeps a wider circle, so it gets a
    wider shot."""
    return fit_distance(box, (0.0, (box[1] + box[4]) * 0.5), focal_mm, h_aperture_mm,
                        aspect, elevation_deg, margin, TURN_DEGREES)


def orbit_fits(box: Sequence[float], distance: float, focal_mm: float,
               h_aperture_mm: float, aspect: float, elevation_deg: float,
               margin: float = 1.0) -> bool:
    """True when the whole-turn camera at ``distance`` keeps ``box`` in frame all the way round."""
    return frame_fits(box, distance, (0.0, (box[1] + box[4]) * 0.5), focal_mm,
                      h_aperture_mm, aspect, elevation_deg, margin, TURN_DEGREES)


def orbit_position(distance: float, elevation_deg: float) -> Tuple[float, float]:
    """(y, z) of a camera ``distance`` from the pivot, raised by ``elevation_deg``, on +Z."""
    radians = math.radians(elevation_deg)
    return distance * math.sin(radians), distance * math.cos(radians)


def focus_depth(camera_pos: Sequence[float], forward: Sequence[float],
                target: Sequence[float]) -> float:
    """Depth of ``target`` along the view axis -- what focusDistance measures.

    Negative when the target is behind the camera.
    """
    return sum((t - c) * f for t, c, f in zip(target, camera_pos, forward))


def bbox_center(boxes: Iterable[Sequence[float]]) -> Optional[Vec3]:
    """Centre of the box spanning every (xmin, ymin, zmin, xmax, ymax, zmax), or None."""
    boxes = list(boxes)
    if not boxes:
        return None
    lo = [min(b[i] for b in boxes) for i in range(3)]
    hi = [max(b[i + 3] for b in boxes) for i in range(3)]
    return tuple((a + b) * 0.5 for a, b in zip(lo, hi))


def bbox_size(box: Sequence[float]) -> Vec3:
    return tuple(float(box[i + 3] - box[i]) for i in range(3))


def _trim(value: float, places: int) -> str:
    text = f"{value:.{places}f}".rstrip("0").rstrip(".")
    return text or "0"


def camera_info(camera: str, focal_mm: float, fstop: float,
                focus_distance: Optional[float], unit: str) -> str:
    """One-line lens summary for the burn-in. Plain ASCII: it reaches cp1252 consoles.

    ``focus_distance`` None means focus is keyed and changes over the daily.
    """
    focus = "focus keyed" if focus_distance is None else f"focus {focus_distance:.1f}{unit}"
    return f"{camera} | {_trim(focal_mm, 1)}mm | f/{_trim(fstop, 1)} | {focus}"
