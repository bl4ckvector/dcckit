"""test/test_farm_mode_switch.py

The title-bar FARM LEGACY/MANAGED switch, on the REAL RenderApp window
(offscreen). save_config is redirected to a temp file, so the per-user
config.json is never written.

    python -m test.test_farm_mode_switch

ASCII only.
"""
import json
import os
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import func.bootstrap  # noqa: E402,F401  (first, as app.py does)
from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

_app = QApplication.instance() or QApplication(sys.argv)

import func.app_core as app_core  # noqa: E402
from ui.shared.farm_switch import FarmModeSwitch  # noqa: E402


def _window(mode, tmp_config):
    app_core.CONFIG_FILE_PATH = tmp_config
    return app_core.RenderApp(render_mode=mode)


def test_switch_only_in_deadline_mode_and_loads_saved_state():
    tmp = tempfile.mkdtemp(prefix="farmswitch_")
    cfg = os.path.join(tmp, "config.json")
    saved = app_core.CONFIG_FILE_PATH
    try:
        local = _window("Local Render", cfg)
        assert getattr(local, "_farm_mode_switch", None) is None
        local.close()

        win = _window("Deadline Launch", cfg)
        sw = win._farm_mode_switch
        assert isinstance(sw, FarmModeSwitch)
        layout = win.title_bar.layout()
        assert layout.indexOf(sw) == layout.indexOf(win.title_bar._mode_tag) + 2
        win.config["deadline"] = {"farm_mode": "managed"}
        QApplication.processEvents()          # the deferred load runs
        assert sw.is_managed() is True
        win.close()
    finally:
        app_core.CONFIG_FILE_PATH = saved


def test_click_switches_and_saves_both_ways():
    tmp = tempfile.mkdtemp(prefix="farmswitch_")
    cfg = os.path.join(tmp, "config.json")
    saved = app_core.CONFIG_FILE_PATH
    try:
        win = _window("Deadline Launch", cfg)
        win.config["deadline"] = {"pools": ["lgt_houdini"]}   # no farm_mode = legacy
        QApplication.processEvents()
        sw = win._farm_mode_switch
        assert sw.is_managed() is False
        centre = QPoint(sw.width() // 2, sw.height() // 2)

        QTest.mouseClick(sw, Qt.LeftButton, pos=centre)
        assert sw.is_managed() is True
        on_disk = json.load(open(cfg, encoding="utf-8"))
        assert on_disk["deadline"]["farm_mode"] == "managed"
        assert on_disk["deadline"]["pools"] == ["lgt_houdini"], "other settings kept"

        QTest.mouseClick(sw, Qt.LeftButton, pos=centre)
        assert sw.is_managed() is False
        assert json.load(open(cfg, encoding="utf-8"))["deadline"]["farm_mode"] == "legacy"
        win.close()
    finally:
        app_core.CONFIG_FILE_PATH = saved


def test_switch_flips_back_if_saving_fails():
    def boom(_managed):
        raise OSError("disk full")
    sw = FarmModeSwitch(managed=False, on_change=boom)
    try:
        QTest.mouseClick(sw, Qt.LeftButton, pos=QPoint(5, 5))
    except OSError:
        pass
    assert sw.is_managed() is False, "must never show a mode that was not saved"


if __name__ == "__main__":
    for _name, _fn in sorted(globals().items()):
        if _name.startswith("test_") and callable(_fn):
            _fn()
            print("[OK] " + _name)
    print("[OK] farm mode switch tests passed")
