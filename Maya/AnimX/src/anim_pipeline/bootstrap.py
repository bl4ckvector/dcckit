"""
bootstrap.py

AnimX Package Bootstrap and Reload System
Handles loading and reloading of all animX packages and modules.
"""

import os
import sys
import importlib


def reload_all():
    """
    1) Purge all anim_pipeline modules from sys.modules.
    2) Re-import + reload core anim_pipeline.
    3) Reload UI modules so you see edits immediately.
    4) Reload any utility modules.
    """
    from common_utils.bootstrap_utils import reload_package, purge_modules
    from common_utils.notifications import show_notification

    # Display version information
    try:
        base_dir = os.path.dirname(__file__)
        animx_src = os.path.dirname(base_dir)
        if animx_src not in sys.path:
            sys.path.insert(0, animx_src)
        import importlib.util
        version_path = os.path.join(animx_src, "version.py")
        spec = importlib.util.spec_from_file_location("animx_version", version_path)
        version_module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(version_module)
        print(version_module.get_detailed_version())
        message = f"✅ {version_module.get_version_string()} - All Loaded Successfully!"
    except Exception:
        print("⚠️ Version information not available")
        message = "✅ AnimX: All Loaded Successfully!"

    has_errors = False

    show_notification(message, success=True, color=[0.59, 0.82, 1.0])

    # 1) Purge all existing anim_pipeline modules
    try:
        purge_modules("anim_pipeline")
    except Exception as e:
        print(f"❌ Error purging modules: {e}")
        has_errors = True

    # 2) Reload core pipeline
    try:
        import anim_pipeline
        reload_package(anim_pipeline)
        print("✅ Core pipeline loaded")
    except Exception as e:
        print(f"❌ Failed to reload core pipeline: {e}")
        has_errors = True

    # 3) Reload UI modules
    for module_name in [
        "anim_pipeline.tools.ui.animx_transfer_anim_to_rig_ui",
        "anim_pipeline.tools.ui.animx_transfer_attributes_ui",
        "anim_pipeline.tools.ui.animx_rig_model_validation_ui",
    ]:
        try:
            if module_name in sys.modules:
                importlib.reload(sys.modules[module_name])
                print(f"✅ Reloaded {module_name}")
        except Exception as e:
            print(f"⚠️ Failed to reload {module_name}: {e}")
            has_errors = True

    # 4) Reload utility modules
    for module_name in [
        "anim_pipeline.utils.animx_camera_utils",
        "anim_pipeline.utils.animx_cleanup_utils",
        "anim_pipeline.utils.animx_pipeline_utils",
        "anim_pipeline.utils.animx_manifest",
        # Cache QC: pure logic -> Maya staging -> UI. Reload in dependency order.
        "anim_pipeline.utils.animx_cache_qc",
        "anim_pipeline.utils.animx_cache_stage",
        "anim_pipeline.utils.animx_cache_gather",
        "anim_pipeline.utils.animx_preview",
        "anim_pipeline.utils.animx_rig_model_validation",
        "anim_pipeline.tools.animx_curve_handler",
        "anim_pipeline.tools.animx_stage_update",
        "anim_pipeline.tools.animx_studio_library",
        "anim_pipeline.tools.ui.animx_curve_hub",
    ]:
        try:
            if module_name in sys.modules:
                importlib.reload(sys.modules[module_name])
                print(f"✅ Reloaded {module_name}")
        except Exception as e:
            print(f"⚠️ Failed to reload {module_name}: {e}")

    if has_errors:
        show_notification("❌ AnimX: Failed to Load Scripts", success=False)
