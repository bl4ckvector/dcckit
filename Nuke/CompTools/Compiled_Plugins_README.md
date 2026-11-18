# Compiled_Plugins — deployed separately (not in git)

The compiled Nuke plugins (DeepC, ETC, 3DE lens-distortion `.dll`s for NK16) are
**not** committed. Compiled binaries belong in the deploy payload, not git history;
they land back at `Nuke/CompTools/Compiled_Plugins/` on the workstation via the
DCCKIT deploy. The menu/gizmo source still loads without them — only the compiled
nodes are unavailable in a lean dev checkout.
