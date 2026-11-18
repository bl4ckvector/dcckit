
# CENTRAL init.py 
# This file sets up all the shared plugin paths for all the users.

import nuke
import os
import sys

nuke.pluginAddPath("Q:/METAL/api")

nuke.pluginAddPath('./zb_Internal_Tools')
nuke.pluginAddPath('./zb_interanl_Gizmos')

nuke.pluginAddPath('./ThirdParty_Tools')
nuke.pluginAddPath('./ThirdParty_Gizmos')

nuke.pluginAddPath('./icons')

nuke.pluginAddPath('./Compiled_Plugins')

# Initialize Metal API context before setting up project-specific paths
try:
    nuke.tprint(f"METAL: Current Metal Context: {os.environ.get('METAL_SHOW', '')} / {os.environ.get('METAL_SEQ', '')} / {os.environ.get('METAL_SHOT', '')} / {os.environ.get('METAL_DEPT', '')}")
except Exception as e:
    nuke.tprint(f"METAL: Could not initialize Metal API context - {e}")

#Show based tools:
nuke.pluginAddPath(f"Q:/METAL/projects/{os.environ.get('METAL_SHOW')}/meta/nukeCompData/ShowTools")





# dev user tools
nuke.pluginAddPath('Q:/public/Shubh/TD_updates/Publishes')
nuke.pluginAddPath('Q:/public/PrasannaBhat/MetalNukeTools')
