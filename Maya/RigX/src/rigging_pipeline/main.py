
from importlib import reload
import kntr.kntr_tigerFinalize
import kntr.kntr_slenderLorisFinalize
import utils
import tools


def reload_kntr():
    reload(kntr)
    print("✅ Reloaded kntr.kntr_tigerFinalize")

# UTILS

def dev_reload_all():
    import importlib
    import kntr, utils, tools
    from bootstrap import reload_package
    reload_package(utils)
    reload_package(tools)
    reload_package(kntr)
    importlib.reload(main)
    print("🔁 All tools reloaded.")



# CORE

def rigx_tagManager():
    ui.rigx_tagTeam_UI.show_tag_manager()




def displayMode():
    utils.rigx_displayMode.ModelVisibilityTool()


def dynMatrixParent():
    utils.rigx_dynamicMatrixParent.MatrixDynParent()


def rigxRename():
    utils.rigx_renameTool.launch_renameTool()


def rigxValidator():
    tools.rigx_riggingValidator.launch_riggingValidator()


def mirrorVolumeJoint():
    utils.rigx_mirrorVolumeJoint.show_mirror_ui()

def coreFinalize(asset_name):
    utils.rigx_publishFinalize.rigx_publish(asset_name)
    # Use the shared implementation from CharacterSet
    from rigging_pipeline.tools.ui_backend.rigx_validator.CharacterSet import create_anim_set_from_controls
    create_anim_set_from_controls()


# FOR KNTR
# def kntr_tigerFinalize():
#     kntr.kntr_tigerFinalize.kntr_tigerFinalize()

# def kntr_slenderLorisFinalize():
#     kntr.kntr_slenderLorisFinalize.kntr_slenderLorisFinalize()

# def kntr_bisonFinalize():
#     kntr.kntr_bisonFinalize.kntr_bisonFinalize()
