if nuke.GUI:
    nuke.menu("Nuke").addCommand('File/Open Comp...', 'import zbOpenAs ; zbOpenAs.show_open_dialog()', '^o', icon = 'zb.png')
    nuke.menu("Nuke").addCommand('File/Save Comp As...', 'import zbSaveAs ; zbSaveAs.show_save_dialog()', '^+s', icon = 'zb.png')
    nuke.menu("Nuke").addCommand('File/Save Comp', 'import zbSaveAs ; zbSaveAs.nuke_save_or_saveas()', '^s', icon = 'zb.png')
    nuke.menu("Nuke").addCommand('File/Major Version Up', 'import zbSaveAs ; zbSaveAs.major_v_up()', 'F2', icon = 'zb.png')
    nuke.menu("Nuke").addCommand('File/Minor Version Up', 'import zbSaveAs ; zbSaveAs.minor_v_up()', 'F1', icon = 'zb.png')

else:
    pass