


nuke.pluginAddPath('./Author')
nuke.pluginAddPath('./Utils')
nuke.pluginAddPath('./zbPublisher')
nuke.pluginAddPath('./Hammer')

if nuke.GUI:
    nuke.pluginAddPath('./AOV_Alloy')
    nuke.pluginAddPath('./LumaForge')
    nuke.pluginAddPath('./zbSaveAsOpen')
    nuke.pluginAddPath('./trainingGames')
    nuke.pluginAddPath('./retimeMatcher')


else:
    nuke.tprint('No GUI available,skipped loading internal tools')