import sys
import traceback
from pathlib import Path

_LOG = Path.home() / "framerange_error.log"

try:
    from PySide6.QtWidgets import QApplication
    from framerange_manager.main import launch_plugin

    app = QApplication.instance() or QApplication(sys.argv)
    win = launch_plugin()
    sys.exit(app.exec())

except Exception:
    _LOG.write_text(traceback.format_exc(), encoding="utf-8")
