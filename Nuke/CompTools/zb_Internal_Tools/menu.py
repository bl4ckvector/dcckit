import os
import nuke
if nuke.GUI:
    import zbAutoSave
    import DIMatte
    import zshotContextUI
    import zbPathValidation
    import zbOnScriptLoadChecks
    import zbKnobDefaults


if nuke.GUI:

    # ZB copy and paste
    nuke.menu("Nuke").addCommand('Edit/zb Copy', 'import zbCopyPaste ; zbCopyPaste.z_copy()', '+c', icon = 'zb.png', index = 8)
    nuke.menu("Nuke").addCommand('Edit/zb Paste', 'import zbCopyPaste ; zbCopyPaste.z_paste()', '+v', icon = 'zb.png', index = 9)

    # makeDaily | METAL
    nuke.menu("Nuke").addCommand('Render/Make Daily', 'import zmakeDailyUI ; zmakeDailyUI.show_window()', 'f6', icon='zb.png')

    #Deadline submission minimal
    nuke.menu("Nuke").addCommand('Render/Deadline(Minimal)', 'import SubmitNukeToDeadlineMinimal ; SubmitNukeToDeadlineMinimal.SubmitToDeadlineMinimal()', 'f8', icon='zb.png')
    #Deadline submission full
    nuke.menu("Nuke").addCommand("Render/Deadline(Full)", "import DeadlineNukeClient ; DeadlineNukeClient.main()", "Alt+F8")

    #Clean channels from script root
    nuke.menu("Nuke").addCommand('ZebuFX/Clean Channels', 'import cleanChannels ; cleanChannels.show_clean_channels()', icon='zb.png')

    #Reorder inputs
    nuke.menu("Nuke").addCommand("ZebuFX/Reorder Inputs","import inputReorder ; inputReorder.open_input_reorder()")

    nuke.menu("Nuke").addCommand("ZebuFX/read node scanner","import ListReadPaths ; ListReadPaths.scan_read_nodes_gui()")
    nuke.menu("Nuke").addCommand("ZebuFX/Build LumaForge", "import luma_forge ; luma_forge.build_luma_forge()", icon='zb.png')


