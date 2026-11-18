"""Package smoke test for the Headless Launcher split.

Run headless from the package root:
    set QT_QPA_PLATFORM=offscreen
    python -m test.test_imports

Verifies the full import graph resolves (including add_methods_to_class running
against RenderApp), that the ui router exposes its surface, that no GUI-process
module imports hou/pxr at code level, and that the splash lifecycle runs.
ASCII-only output.
"""

import os
import sys
import ast

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

# Ensure the package root (parent of this test package) is importable.
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)


def test_no_real_hou_pxr_imports():
    """hou/pxr must appear ONLY inside embedded hython string literals."""
    bad = []
    for base, _dirs, files in os.walk(os.path.join(_ROOT, "func")):
        for f in files:
            if not f.endswith(".py"):
                continue
            path = os.path.join(base, f)
            tree = ast.parse(open(path, encoding="utf-8").read())
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    names = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom):
                    names = [node.module or ""]
                else:
                    continue
                for n in names:
                    if (n or "").split(".")[0] in ("hou", "pxr"):
                        bad.append((path, node.lineno, n))
    assert not bad, f"real hou/pxr imports found: {bad}"
    print("[OK] no code-level hou/pxr imports in func/")


def test_full_import_graph():
    import func.bootstrap  # noqa: F401
    try:
        import res_rc  # noqa: F401
    except ImportError:
        print("[WARN] res_rc absent (dev mode)")
    import func.config  # noqa: F401
    import func.hython_scripts  # noqa: F401
    import func.local.workers  # noqa: F401
    import func.deadline.submitter  # noqa: F401
    import func.deadline.monitor  # noqa: F401
    import ui  # triggers the re-export router
    import func.app_core as core  # runs add_methods_to_class(RenderApp)
    assert hasattr(core, "RenderApp")
    assert callable(core.run)
    for nm in ("BrandedSplash", "RenderJobWindow", "DeadlineConfigDialog",
               "ModeSelectionDialog", "GlassyProgressBar", "DESIGN_TOKENS"):
        assert hasattr(ui, nm), nm
    print("[OK] full import graph + ui router resolved")


def test_3_0_kit():
    """The 3.0 paint kit imports, and its marks actually produce artwork.

    ADDED 2026-08-30. The five 3.0 modules had no smoke coverage at all, so a
    broken import or a missing asset in any of them would not have surfaced
    until the artist opened the app -- which is exactly the failure mode this
    whole test file exists to prevent.

    It asserts the MARKS COME BACK NON-NULL, not merely that the module
    imports: the Houdini badge and every icon are loaded from the Qt resource
    system, and a missing resource returns a null pixmap SILENTLY (both call
    sites treat it as "draw a fallback"). See [[qt-resource-vs-disk-in-frozen-exe]].
    """
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication(sys.argv)
    from ui.shared import controls3, icons3, paint3, theme3, widgets3

    tok = theme3.TOKENS
    for key in ("bg", "accent", "blue", "cyan", "text", "white", "mesh",
                "card", "line", "radius", "drop_alpha"):
        assert key in tok, "theme3.TOKENS lost %r" % key
    assert tok["text"] == "#FFFFFF", "type colour must stay PURE white"
    assert tok["white"] != tok["text"], (
        "`white` is the LIGHT colour glows blend toward and must stay warm; "
        "collapsing it onto `text` makes every glow go chalky")

    for name in icons3.NAMES:
        pm = icons3.icon(name, tok["accent"], 17, 1.7)
        assert pm is not None and not pm.isNull(), "icon %r is empty" % name
    badge = icons3.houdini(tok["accent"], 22)
    assert badge is not None and not badge.isNull(), \
        "the Houdini badge did not load - check res/app.qrc and res_rc.py"

    assert callable(paint3.bloom) and callable(paint3.mesh)
    assert callable(controls3.s5_split) and callable(controls3.drop_card)
    # the S5 width must grow with the label, or a hand-counted box crops it
    f = theme3.font(13)
    assert controls3.s5_width("Clear Queue", f, 40) < \
        controls3.s5_width("Start Analyzing", f, 40)

    b = widgets3.SplitButton("Start Analyzing", "play", 1.0,
                             widgets3.ACTION_H)
    assert b.width() > widgets3.ACTION_H, "SplitButton did not size to its label"
    b.deleteLater()
    print("[OK] 3.0 paint kit imports, %d icons + the badge render"
          % len(icons3.NAMES))


def test_splash_lifecycle():
    import func.bootstrap  # noqa: F401
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication(sys.argv)
    from ui.shared.splash import BrandedSplash
    s = BrandedSplash(_ROOT)
    s.fade_in()
    for stage in ("Loading Qt resources...", "Reading configuration...",
                  "Initializing render engine...", "Ready"):
        s.set_stage(stage)
        app.processEvents()
    s.finish_to(None)
    app.processEvents()
    print("[OK] splash lifecycle ran")


if __name__ == "__main__":
    test_no_real_hou_pxr_imports()
    test_full_import_graph()
    test_3_0_kit()
    test_splash_lifecycle()
    print("[OK] all smoke tests passed")
