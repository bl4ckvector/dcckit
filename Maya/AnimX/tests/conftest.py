"""
Pytest fixtures for the AnimX tool suite.

Run from Maya/AnimX:
    pytest tests/

The modules under test (animx_cache_qc, animx_cache_stage) import neither Qt nor
maya.cmds at module level, so they run in a plain Python environment with usd-core
installed. Anything that does need Maya is imported inside the function that uses
it and is therefore not exercised here.
"""

import json
import sys
from pathlib import Path

import pytest

# anim_pipeline lives under src/; common_utils sits next to the tool folders.
_ANIMX_ROOT = Path(__file__).resolve().parent.parent
for _path in (_ANIMX_ROOT / "src", _ANIMX_ROOT.parent):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))


# ─── Pipeline constants (mirror METAL's metal/tests/conftest.py) ──────────────

ASSET_NAME  = "charTestHuman"
VARIANT     = "AvA"
VARIANT_KEY = "charTestHuman_rig"   # as it appears in shot/animation/cfx folders
SHOT_NAME   = "TEST_0010"
FRAME_START = 1001
FRAME_END   = 1080
FPS         = 24


# ─── Minimal USD content builders ────────────────────────────────────────────

def make_stage_layout_usda(variant_key, asset, asset_master_path):
    """Stage layout USD - authors the shot frame range the dept masters lack."""
    fwd = str(asset_master_path).replace("\\", "/")
    return f"""\
#usda 1.0
(
    defaultPrim = "Shot"
    startTimeCode = {FRAME_START}
    endTimeCode = {FRAME_END}
    framesPerSecond = {FPS}
    timeCodesPerSecond = {FPS}
)
def Scope "Shot"
{{
    def Scope "Characters"
    {{
        def Xform "{variant_key}" (
            prepend references = @{fwd}@</{asset}>
        )
        {{
            double3 xformOp:translate = (100, 0, 0)
            uniform token[] xformOpOrder = ["xformOp:translate"]
        }}
    }}
}}
"""


def make_anim_usda(variant_key, asset):
    """Animation cache after fixAnimRelease - world-space xforms on geo."""
    return f"""\
#usda 1.0
(
    defaultPrim = "Shot"
)
def Scope "Shot"
{{
    def Scope "Characters"
    {{
        def Xform "{variant_key}"
        {{
            def Xform "{asset}"
            {{
                def Scope "geo"
                {{
                    bool resetXformStack = true
                    double3 xformOp:translate.timeSamples = {{
                        {FRAME_START}: (100, 0, 0),
                        {FRAME_END}: (200, 0, 0)
                    }}
                    uniform token[] xformOpOrder = ["xformOp:translate"]
                }}
            }}
        }}
    }}
}}
"""


# ─── Fixtures ────────────────────────────────────────────────────────────────

@pytest.fixture()
def shot_dir(tmp_path):
    """Shot publish structure: layout stage + animation v001-v003, no CFX master yet.

    Tests add the CFX master / contract / manifest themselves so each can describe
    a different downstream state.
    """
    shot_path = tmp_path / "Shots" / "TEST" / SHOT_NAME
    pub = shot_path / "publish"

    for ver in ("v001", "v002", "v003"):
        anim_ver = pub / "animation" / VARIANT_KEY / ver
        anim_ver.mkdir(parents=True)
        (anim_ver / f"{VARIANT_KEY}_animation.usda").write_text(
            make_anim_usda(VARIANT_KEY, ASSET_NAME)
        )
        (anim_ver / "metadata.json").write_text(json.dumps({
            "Asset": VARIANT_KEY, "Variant": VARIANT, "version": ver,
            "startFrame": FRAME_START, "endFrame": FRAME_END, "fps": FPS,
        }))

    for sub in ("stage", "cfx", "anim"):
        (pub / "master" / sub).mkdir(parents=True, exist_ok=True)

    asset_master = tmp_path / "Assets" / ASSET_NAME / "publish" / "master" / \
        f"{ASSET_NAME}_{VARIANT}_master.usda"
    (pub / "master" / "stage" / f"{SHOT_NAME}_stage_layout.usda").write_text(
        make_stage_layout_usda(VARIANT_KEY, ASSET_NAME, asset_master)
    )

    return shot_path
