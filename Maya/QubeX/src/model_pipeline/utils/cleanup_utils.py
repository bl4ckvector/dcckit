# cleanup_utils.py — re-exports from shared common_utils.cleanup_utils.
# Kept for backward compatibility; do not add logic here.
from common_utils.cleanup_utils import *  # noqa: F401, F403
from common_utils.cleanup_utils import (  # noqa: F401 (explicit for IDE support)
    delete_unknown_nodes,
    remove_empty_groups,
    cleanup_mesh_history,
    freeze_transforms,
    delete_default_cameras,
    delete_default_lights,
    remove_unused_uv_sets,
    delete_unused_materials,
    delete_unknown_plugins,
    delete_unused_nodes,
    cleanup_namespaces,
    delete_unused_curves,
    cleanup_reference_nodes,
    delete_unused_anim_layers,
    create_clean_mesh_duplicate,
    strip_extra_attributes_from_meshes,
    create_set_from_selection_and_groups,
)
