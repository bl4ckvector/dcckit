import nuke


if nuke.GUI:
    nuke.pluginAddPath('./AnimationMaker')
    nuke.pluginAddPath('./BatchGartner')
    nuke.pluginAddPath('./Juicer')
    nuke.pluginAddPath('./Kadatha')
    nuke.pluginAddPath('./sharedToolsets')
    nuke.pluginAddPath('./stamps')
    nuke.pluginAddPath('./fileseq')
else:
    nuke.tprint('No GUI available,skipped loading third party tools')