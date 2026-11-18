import nuke
nuke.menu("Nodes").addCommand("Time/Retime_publish", "nuke.createNode('Retime_publish')", icon="zb.png")
nuke.menu("Nodes").addCommand("Time/Retime_Loader", "nuke.createNode('Retime_Loader')", icon="zb.png")


nuke.menu("Nodes").addCommand("Draw/Ingester", "nuke.createNode('Ingester')", icon="zb.png")