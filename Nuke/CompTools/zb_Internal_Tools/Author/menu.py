import os
import sys

import nuke

nodemenu = nuke.menu("Nodes")
authorMenu = nodemenu.menu("Image")
authorMenu.addCommand("Author", "nuke.createNode('Author')", "w", icon="zb.png")
authorMenu.addCommand("geo_Author", "nuke.createNode('geo_Author')", icon="zb.png")
authorMenu.addCommand("deep_Author", "nuke.createNode('deep_Author')", icon="zb.png")

# compansate default write to alt+w
authorMenu.addCommand("Write", "nuke.createNode('Write')", "alt+w", icon="Write.png")

