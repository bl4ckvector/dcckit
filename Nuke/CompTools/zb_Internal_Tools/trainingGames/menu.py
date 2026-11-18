if nuke.GUI:
    # Helper function to add commands safely
    def add_game_command(menu, name, command, shortcut=""):
        try:
            menu.addCommand(name, command, shortcut)
        except Exception as e:
            nuke.tprint(f"Error adding {name}: {e}")

    # Get or Create Menu
    menubar = nuke.menu("Nuke")
    m = menubar.addMenu("ZebuFX/Training Games") if not menubar.findItem("ZebuFX/Training Games") else menubar.findItem("ZebuFX/Training Games")

    try:
        #import color_matcher
        add_game_command(m, "Color Matcher", "import color_matcher ; color_matcher.start_color_matcher()")
    except ImportError:
        nuke.tprint("Training Menu: Could not find color_matcher.py")

    # -----------------------------------------------------------------------------
    # 6. HOTKEY HERO
    # -----------------------------------------------------------------------------
    try:
        #import hotkey_hero
        add_game_command(m, "Hotkey Hero", "import hotkey_hero ; hotkey_hero.start_hotkey_hero()")
    except ImportError:
        nuke.tprint("Training Menu: Could not find hotkey_hero.py")

    # -----------------------------------------------------------------------------
    # 7. BLEND MODE BLITZ
    # -----------------------------------------------------------------------------
    try:
        #import blend_mode_blitz
        add_game_command(m, "Blend Mode Blitz", "import blend_mode_blitz ; blend_mode_blitz.start_blend_blitz()")
    except ImportError:
        nuke.tprint("Game Menu: Could not find blend_mode_blitz.py")

    # -----------------------------------------------------------------------------
    # 8. GRAIN TRAINER
    # -----------------------------------------------------------------------------
    try:
        #import grain_trainer
        add_game_command(m, "Grain Trainer", "import grain_trainer ; grain_trainer.start_grain_trainer()")
    except ImportError:
        nuke.tprint("Game Menu: Could not find grain_trainer.py")

    try:
        #import pixel_hunter
        add_game_command(m, "Pixel Hunter (QC)", "import pixel_hunter ; pixel_hunter.start_pixel_hunter()")
    except ImportError:
        nuke.tprint("Game Menu: Could not find pixel_hunter.py")

else:
    nuke.tprint('skipped Training menu (no GUI)')