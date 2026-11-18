# LumaForge / LightForge Dynamic Engine Menu Registration
import nuke
import luma_forge

if nuke.GUI:
    nuke.menu("Nodes").addCommand("Image/LumaForge", "luma_forge.build_luma_forge()", icon="zb.png")
