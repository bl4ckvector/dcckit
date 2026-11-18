"""
Character Scorpion Finalization Script

PUBLISH:
    from shows.A6 import charScorpion
    charScorpion.run()
"""

import maya.cmds as mc
from rigging_pipeline.utils.rig_utils.utils_rig import rigx_create_pivot_space


_LEG_PIVOT_DATA = [
    ("IKLegFront1_L",  "IKFKAlignedLegFront1_L",  "FrontLeg5_L"),
    ("IKLegMiddle1_L", "IKFKAlignedLegMiddle1_L", "MiddleLeg5_L"),
    ("IKLegBack1_L",   "IKFKAlignedLegBack1_L",   "BackLeg5_L"),
    ("IKLegFront1_R",  "IKFKAlignedLegFront1_R",  "FrontLeg5_R"),
    ("IKLegMiddle1_R", "IKFKAlignedLegMiddle1_R", "MiddleLeg5_R"),
    ("IKLegBack1_R",   "IKFKAlignedLegBack1_R",   "BackLeg5_R"),
    ("IKLegFront3_L",  "IKFKAlignedLegFront3_L",  "SmallfrontClw05_L"),
    ("IKLegFront4_L",  "IKFKAlignedLegFront4_L",  "SmallFrontLeg5_L"),
    ("IKLegMiddle2_L", "IKFKAlignedLegMiddle2_L", "SmallMiddleLeg5_L"),
    ("IKLegFront3_R",  "IKFKAlignedLegFront3_R",  "SmallfrontClw05_R"),
    ("IKLegFront4_R",  "IKFKAlignedLegFront4_R",  "SmallFrontLeg5_R"),
    ("IKLegMiddle2_R", "IKFKAlignedLegMiddle2_R", "SmallMiddleLeg5_R"),
    ("IKLegFront2_L",  "IKFKAlignedLegFront2_L",  "frontClw06_L"),
    ("IKLegFront2_R",  "IKFKAlignedLegFront2_R",  "frontClw06_R"),
    ("IKLegBack2_L",   "IKFKAlignedOffsetLegBack2_L", "SmallBackLeg5_L"),
    ("IKLegBack2_R",   "IKFKAlignedOffsetLegBack2_R", "SmallBackLeg5_R"),
]


class charScorpionFinalize:
    """Scorpion character finalization."""

    def __init__(self, character_name="Scorpion"):
        self.character_name = character_name

    def _setup_leg_pivot_spaces(self):
        """Create main/tip pivot space on all six IK leg controls."""
        for control, main_ctrl, tip_ctrl in _LEG_PIVOT_DATA:
            if mc.objExists(f"{control}_pivotSpace_pivot_ctrl"):
                continue
            rigx_create_pivot_space(
                control,
                "pivotSpace",
                ["main", "tip"],
                [main_ctrl, tip_ctrl],
            )

    def run(self):
        mc.undoInfo(openChunk=True, chunkName=f"{self.character_name} Finalization")
        try:
            self._setup_leg_pivot_spaces()
        except Exception as e:
            print(f"\n❌ {self.character_name} Finalization Failed: {e}")
            raise
        finally:
            mc.undoInfo(closeChunk=True)


def run():
    charScorpionFinalize("Scorpion").run()


if __name__ == "__main__":
    run()
