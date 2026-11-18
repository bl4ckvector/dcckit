"""
Character Monster Finalization Script
"""

import maya.cmds as mc
from rigging_pipeline.utils.parent_space_utils import ParentSpaceSetup


class charMonsterFinalize:
    """Monster character finalization."""

    def __init__(self, character_name="Monster"):
        self.character_name = character_name

    def _connect_scale_attributes(self):
        """Connect scale attributes from MainExtra2 to surface shapes."""
        main_extra = 'MainExtra2'
        for surface in ['Tail_SurfaceShape', 'Tongue_SurfaceShape']:
            if mc.objExists(surface) and mc.objExists(f"{main_extra}.scaleX"):
                mc.connectAttr(f"{main_extra}.scaleX", f"{surface}.GlobalScale", f=True)
                print(f"✅ Connected {main_extra}.scaleX -> {surface}.GlobalScale")

    def run(self):
        """Execute finalization with undo support."""
        mc.undoInfo(openChunk=True, chunkName=f"{self.character_name} Finalization")
        try:
            ParentSpaceSetup.headSpace_finalize("RootX_M")
            self._connect_scale_attributes()
            mc.undoInfo(closeChunk=True)
        except Exception as e:
            mc.undoInfo(closeChunk=True)
            print(f"\n❌ {self.character_name} Finalization Failed: {e}")
            raise

def run():
    """Entry point for explicit execution from shelf/button."""
    charMonsterFinalize("Monster").run()


if __name__ == "__main__":
    run()
