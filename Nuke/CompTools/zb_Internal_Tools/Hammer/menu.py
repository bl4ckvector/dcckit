import nuke

nuke.menu("Nodes").addCommand("Image/Hammer", "nuke.createNode('Hammer')", icon="zb.png")

nuke.menu("Nuke").addCommand("ZebuFX/Paund hammer", "import Hammer_Helper; [Hammer_Helper.fetch_and_update(n) for n in nuke.selectedNodes('Hammer')]", "shift+f")
