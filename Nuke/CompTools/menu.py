
# CENTRAL menu.py 
# This file builds all the menus for all the users.


from zb_Internal_Tools import zshotContextUI
import os, sys, re, subprocess
import nuke, nukescripts




# -----------------------------------------------------------------------------
# HOTKEYS
# -----------------------------------------------------------------------------

if nuke.GUI:
    #Gui wrapped to speeed up headless mode

    menu_name = f"[ {os.environ.get('METAL_SHOW', 'Show')} : {os.environ.get('METAL_SEQ', 'Seq')} : {os.environ.get('METAL_SHOT', 'Shot')} : {os.environ.get('METAL_DEPT', 'Dept')} ]"
    m = nuke.menu("Nuke").addCommand(menu_name, "", "", index=0)
    m.setEnabled(False)

    
    #read from write by deepshikha
    nuke.menu("Nuke").addCommand("ZebuFX/Read from Write", "import zbLoadWrite; zbLoadWrite.load_write()", "ctrl+R")
    #old read from write
    #nuke.menu("Nuke").addCommand("ZebuFX/Read from Write", "import zb_read_from_write; zb_read_from_write.create_proper_read_from_write()", "Ctrl+R")

    #RV launcher
    nuke.menu("Nuke").addCommand('Viewer/Launch in RV', 'import rv_launcher; rv_launcher.open_in_rv()', "U")
    #ZB ShotGrid Panel
    nuke.menu("Nuke").addCommand("ZebuFX/ZB ShotGrid Panel", "import zbShotgridPanel; zbShotgridPanel.show_window()")

    # Define the list of merge operations you want quick access to
    merge_ops = ['minus', 'divide', 'exclusion', 'overlay', 'stencil', 'mask', 'matte', 'from', 'geometric', 'difference', 'disjoint-over']
    # Loop through and add them to the Merge menu
    m = nuke.menu('Nodes').findItem('Merge/Merges')
    if m:
        for op in merge_ops:
            label = op.capitalize()
            m.addCommand(label, "nuke.createNode('Merge2', 'operation %s')" % op, icon="Merge.png")

    #nuke.menu("Nodes").addCommand("Z Tools/Z Crop", "import Z_Crop ; Z_Crop.create_padded_crop", icon = "Q:/public/Nuke_Main/icons/Z Crop.png")



    nuke.menu("Nuke").addCommand("METAL/reSync Frame Range", "import zshotContextUI; zshotContextUI.sync_frame_range()", icon="Defocus.png")
    nuke.menu("Nuke").addCommand("METAL/Set Cut Range (Viewer)", "import zshotContextUI; zshotContextUI.set_cut_range()", icon="TimeClip.png")
    nuke.menu("Nuke").addCommand("METAL/Open  Folder", "import zshotContextUI; zshotContextUI.open_ShotRead_Folder()","E", icon="Constant.png")
    nuke.menu("Nuke").addCommand("METAL/Shot Info Panel", "import zbShotInfo; zbShotInfo.show_window()", icon="StickyNote.png")

    #dev mode visibility
    if os.environ.get("ENVIRONMENT") == "dev":
        devMode = nuke.menu("Nuke").addCommand("Dev", "",index=0)
        devMode.setEnabled(False)
else:
    nuke.tprint('skipped Training menu (no GUI)')



#Sync frame range directly from shot_meta.usda when a script is loaded or newly created
if nuke.GUI:
    try:
        import zshotContextUI
        zshotContextUI.update_favorite_dirs()
        nuke.addOnScriptLoad(zshotContextUI.sync_frame_range)
        nuke.addOnCreate(zshotContextUI.sync_frame_range, nodeClass='Root')
    except Exception as e:
        nuke.tprint(f"Pipeline Notice: Could not create Metal context menu from zshotContextUI - {e}")



