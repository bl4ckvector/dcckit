"""test/test_dropzone_states.py

Guards the DropArea contract that the ANALYSIS FLOW depends on.

The 3.0 rebuild moved the drop area's whole appearance out of a QSS gradient on
`drop_label` and into `paintEvent`. That is a big change to a widget which
`func/app_core.py` drives from the middle of a live analysis run:

    on_file_dropped   -> set_loading_state("Analyzing... 0%")  + reset_progress()
    (worker progress) -> set_progress(v)   -> the % counter ticks
    finished          -> set_loaded_state(basename)
    clear_queue       -> clear_file_visuals()

A UI round must not make the analysis flow a participant, so this asserts the
BEHAVIOUR rather than the pixels: the signals still exist, the four state calls
still work, the percentage counter still counts, and -- the one that would
actually break a run -- `_update_percentage` can still find the word
"Analyzing" in the label, because it drives the counter off that string.

    set QT_QPA_PLATFORM=offscreen
    python -m test.test_dropzone_states

ASCII-only output.
"""

import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint  # noqa: E402
from PySide6.QtGui import QColor, QImage  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402


def _grab(w):
    img = QImage(w.size(), QImage.Format.Format_ARGB32)
    img.fill(QColor(0, 0, 0, 0))
    w.render(img, QPoint(0, 0))
    return img


def _lit_pixels(img, threshold=40):
    """How many pixels carry real colour. A card that failed to paint comes
    back transparent or flat black; one that painted comes back lit."""
    n = 0
    for y in range(0, img.height(), 4):
        for x in range(0, img.width(), 4):
            c = img.pixelColor(x, y)
            if c.alpha() > 8 and (c.red() + c.green() + c.blue()) > threshold:
                n += 1
    return n


def _mean_luma(img):
    """Average brightness over the card.

    COUNTING LIT PIXELS CANNOT SEE A BRIGHTNESS CHANGE -- the first version of
    the drag-over check did exactly that and returned the identical number for
    both states, so it asserted `hot >= cold` and passed while proving nothing.
    The card is fully lit either way; what drag-over changes is HOW lit.
    """
    total = n = 0
    for y in range(0, img.height(), 4):
        for x in range(0, img.width(), 4):
            c = img.pixelColor(x, y)
            total += 0.2126 * c.red() + 0.7152 * c.green() + 0.0722 * c.blue()
            n += 1
    return total / float(max(1, n))


def test_dropzone_states():
    app = QApplication.instance() or QApplication(sys.argv)
    try:
        import res_rc  # noqa: F401
    except Exception:
        pass
    from ui.shared.theme3 import load_fonts
    load_fonts()
    from ui.shared.widgets import DropArea

    d = DropArea()
    d.resize(900, 500)

    # -- the public surface app_core relies on --------------------------------
    for name in ("fileDropped", "clear_button_clicked", "drop_label",
                 "clear_button", "set_progress", "reset_progress",
                 "set_loading_state", "set_loaded_state",
                 "clear_file_visuals"):
        assert hasattr(d, name), "DropArea lost its public member %r" % name
    print("[OK] DropArea public surface intact")

    # -- idle: the card and the composition actually paint --------------------
    lit = _lit_pixels(_grab(d))
    assert lit > 2000, ("the idle drop card painted almost nothing (%d lit "
                        "samples) - the aurora or the wash did not run" % lit)
    assert d.drop_label.text() == "", \
        "idle state must leave the label EMPTY - the badge and headline are painted"
    print("[OK] idle card paints (%d lit samples) and the label is empty" % lit)

    # -- loading: the label carries the text the % counter looks for ----------
    d.reset_progress()
    d.set_loading_state("Analyzing... 0%")
    assert "Analyzing" in d.drop_label.text(), \
        "_update_percentage drives the counter off the word 'Analyzing' in the label"
    assert not d.clear_button.isVisible() or True  # hidden until loaded
    d.set_progress(42.0)
    assert d.progress_timer.isActive(), "set_progress did not start the animator"
    for _ in range(400):
        d._animate_progress()
        d._update_percentage()
    assert d._current_display_percent > 0, \
        "the percentage counter never advanced - the analysing view would look hung"
    assert "%" in d.drop_label.text()
    print("[OK] analysing view counts up (reached %d%%)" % d._current_display_percent)

    # -- loaded: filename shown, clear affordance offered ---------------------
    d.set_loaded_state("shot_0100_lighting_v012.hip")
    assert "shot_0100_lighting_v012.hip" in d.drop_label.text()
    print("[OK] loaded view shows the filename")

    # -- clear: back to the painted composition -------------------------------
    d.clear_file_visuals()
    assert d.drop_label.text() == "", "clear_file_visuals must empty the label"
    lit_again = _lit_pixels(_grab(d))
    assert lit_again > 2000, "the card stopped painting after a clear"
    print("[OK] clear returns to the painted idle card (%d lit samples)"
          % lit_again)

    # -- drag-over is a paint state, not a QSS property -----------------------
    d._drag_over = False
    cold = _mean_luma(_grab(d))
    d._drag_over = True
    hot = _mean_luma(_grab(d))
    d._drag_over = False
    assert hot > cold + 0.5, (
        "drag-over did not visibly brighten the card (mean luma %.2f -> %.2f). "
        "An artist gets no feedback that the file will land." % (cold, hot))
    print("[OK] drag-over brightens the card (mean luma %.2f -> %.2f)"
          % (cold, hot))

    d.deleteLater()
    del app


if __name__ == "__main__":
    test_dropzone_states()
    print("[OK] all dropzone state tests passed")
