"""test/test_passes_table_behaviour.py

Guards the Render Passes table's BEHAVIOUR across the 3.0 re-skin.

WHY THIS FILE EXISTS. `func/app_core.py` is not just the UI -- it is the live
render and Deadline submit path, and this project's own notes call re-skinning
its passes table "the highest risk in the project". A screenshot proves the
table LOOKS right. It cannot prove that ticking a pass still reaches the model
that submission reads, that folding a scene still hides its rows, or that the
filter still works. Those are the things that would cost an artist a farm
submission, and none of them are visible in a picture.

So this asserts the four contracts the re-skin had to preserve, by driving the
REAL `RenderApp` with the shape the analysis worker produces:

    1. the check state lives in the MODEL and `selected_passes` follows it
    2. folding a scene hides exactly its own pass rows, and unfolding restores
    3. the search filter still hides non-matching rows
    4. a checked pass in a COLLAPSED scene is still submitted -- submission
       reads checkState from the model, never from visibility

    set QT_QPA_PLATFORM=offscreen
    python -m test.test_passes_table_behaviour

ASCII-only output.
"""

import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

SCENES = (
    ("s010_0100_lighting_v012.hip", ("char_beauty", "char_utility",
                                     "env_beauty", "fx_smoke")),
    ("s010_0250_lighting_v004.hip", ("char_beauty", "env_beauty")),
)


def _analyzed():
    out = {}
    for hip, passes in SCENES:
        full = "Q:/METAL/shots/seq/shot/lighting/scene/" + hip
        out[full] = [{
            "path": "/stage/%s_%s" % (os.path.splitext(hip)[0], name),
            "source_file": full,
            "output": "Q:/METAL/renders/%s/%s.$F4.exr" % (name, name),
            "frame_range": {"start": 1001, "end": 1120, "step": 1,
                            "mode": "FFR"},
            "resolution": {"x": 2048, "y": 1080},
        } for name in passes]
    return out


def _pass_rows(table):
    """Model rows that carry a checkable pass (not a band, not a separator)."""
    out = []
    for r in range(table.rowCount()):
        it = table.item(r, 1)
        if it is not None and (it.flags() & Qt.ItemIsUserCheckable):
            out.append(r)
    return out


def _band_rows(table):
    return [r for r in range(table.rowCount())
            if table.item(r, 0) is not None
            and table.item(r, 0).data(Qt.UserRole + 2) == "GROUP_HEADER"]


def test_passes_table_behaviour():
    app = QApplication.instance() or QApplication(sys.argv)
    try:
        import res_rc  # noqa: F401
    except Exception:
        pass
    from ui.shared.theme3 import load_fonts
    load_fonts()

    from func.app_core import RenderApp
    win = RenderApp(render_mode="Deadline Launch")
    win.resize(1500, 900)
    win.analyzed_files = _analyzed()
    win._populate_deadline_table()
    t = win.passes_table

    bands = _band_rows(t)
    passes = _pass_rows(t)
    assert len(bands) == len(SCENES), \
        "expected one .hip band per scene, got %d for %d scenes" % (
            len(bands), len(SCENES))
    assert len(passes) == sum(len(p) for _, p in SCENES), \
        "expected %d pass rows, got %d" % (
            sum(len(p) for _, p in SCENES), len(passes))
    print("[OK] populated: %d bands, %d pass rows" % (len(bands), len(passes)))

    # -- 1. the model is the source of truth ---------------------------------
    #
    # THE TICK AND THE REFRESH ARE TWO STEPS, and the first version of this test
    # got that wrong. `update_visuals_and_state` is driven by the table's
    # `itemSelectionChanged` (app_core ~1465), so a real CLICK refreshes it
    # because clicking a checkbox also selects the row. Setting the check state
    # programmatically changes the model without touching the selection, so the
    # refresh never ran and the test accused the app of a bug it does not have.
    # Measured, not assumed: calling the refresh directly gave 6 entries, 1
    # checked, and the label "1 pass selected."
    first = passes[0]
    t.item(first, 1).setCheckState(Qt.Checked)
    win.update_visuals_and_state()
    app.processEvents()
    assert t.item(first, 1).checkState() == Qt.Checked
    assert sum(1 for v in win.selected_passes.values() if v) == 1, (
        "the ticked pass did not reach `selected_passes` -- the count under the "
        "table AND the min-1-pool submit guard both read that dict")
    assert win.pass_status_label.text().startswith("1 pass"), (
        "the selection count did not update: %r" % win.pass_status_label.text())
    print("[OK] a ticked pass reaches selected_passes and the count line")

    # -- 2. fold / unfold ------------------------------------------------------
    band = bands[0]
    kids = t.item(band, 0).data(Qt.UserRole + 3) or []
    assert kids, "the band lost its child-row list (UserRole+3)"
    assert not any(t.isRowHidden(r) for r in kids), "rows start expanded"
    win._on_passes_cell_clicked(band, 0)
    app.processEvents()
    assert all(t.isRowHidden(r) for r in kids), (
        "folding the scene did not hide its pass rows")
    # ... and nothing ELSE moved
    others = [r for r in passes if r not in kids]
    assert not any(t.isRowHidden(r) for r in others), (
        "folding one scene hid rows belonging to another")
    print("[OK] folding hides exactly that scene's %d rows" % len(kids))

    # -- 4. a checked pass in a COLLAPSED scene still counts -------------------
    # This is the one that would silently lose an artist's work: submission must
    # read the MODEL, never what happens to be visible.
    assert first in kids, "test assumption: the ticked pass is in the folded scene"
    assert t.item(first, 1).checkState() == Qt.Checked, (
        "folding a scene cleared its passes' check state")
    assert sum(win.selected_passes.values()) >= 1, (
        "folding a scene dropped its checked passes from selected_passes -- a "
        "submit would silently skip them")
    print("[OK] a checked pass survives its scene being folded")

    win._on_passes_cell_clicked(band, 0)
    app.processEvents()
    assert not any(t.isRowHidden(r) for r in kids), "unfolding did not restore"
    print("[OK] unfolding restores the rows")

    # -- 3. the search filter --------------------------------------------------
    win.filter_edit.setText("fx_smoke")
    app.processEvents()
    shown = [r for r in passes if not t.isRowHidden(r)]
    assert shown, "the filter hid every pass row"
    for r in shown:
        assert "fx_smoke" in t.item(r, 1).text(), (
            "the filter left a non-matching row visible: %r"
            % t.item(r, 1).text())
    win.filter_edit.setText("")
    app.processEvents()
    assert not any(t.isRowHidden(r) for r in passes), \
        "clearing the filter did not bring every row back"
    print("[OK] the search filter still hides non-matching rows")

    # -- the per-hip controls are still there ---------------------------------
    # Priority / Chunk are editable model items on the band; Pools is a widget.
    # Indices come from the app's own column constants so the 2026-09-03 Denoise
    # column (inserted before Frame Range) cannot silently desync this guard.
    from func.app_core import (DL_COL_PRIORITY, DL_COL_CHUNK, DL_COL_POOLS,
                               DL_COL_DENOISE, DL_COL_COUNT)
    b0 = bands[0]
    assert t.columnCount() == DL_COL_COUNT, \
        "Deadline table should have %d columns, got %d" % (DL_COL_COUNT, t.columnCount())
    assert t.item(b0, DL_COL_PRIORITY) is not None and t.item(b0, DL_COL_PRIORITY).data(Qt.UserRole) == "HIP_PRIORITY"
    assert t.item(b0, DL_COL_CHUNK) is not None and t.item(b0, DL_COL_CHUNK).data(Qt.UserRole) == "HIP_CHUNK"
    assert t.cellWidget(b0, DL_COL_POOLS) is not None, "the per-hip Pools control is gone"
    print("[OK] per-hip Priority / Chunk / Pools all still present")

    # -- and the fold arrow is a real mark, not a tofu box ---------------------
    from ui.shared import icons3
    from ui.shared import theme3
    for name in ("chev_down", "chev_right"):
        pm = icons3.icon(name, theme3.TOKENS["accent"], 18, 1.8)
        img = pm.toImage()
        ink = sum(1 for y in range(0, img.height())
                  for x in range(0, img.width())
                  if img.pixelColor(x, y).alpha() > 40)
        assert ink > 20, ("%s drew almost nothing (%d px) - the fold arrow "
                          "would be invisible" % (name, ink))
    print("[OK] both fold arrows draw real geometry")

    win.close()
    del app


def test_pass_toggle_is_glass_and_seamless():
    """The pass control is the G4 glass toggle, and it stands on its own row.

    TWO THINGS THAT WOULD OTHERWISE FAIL SILENTLY.

    1. THE CONTROL IS ACTUALLY DRAWN, AND IT REFLECTS THE MODEL. The toggle is
       blitted by the delegate into a slot the STYLESHEET reserves. Lose either
       half -- the `QTableWidget::indicator` rule, or the delegate branch -- and
       the app still runs, still submits, and shows a blank gap or a stock
       checkbox where the control should be. So this renders the real table with
       one pass on and one off and asserts the two rows differ INSIDE the slot.

    2. THE CONTROL'S GROUND MATCHES THE ROW IT SITS ON. It carries an opaque
       backdrop of its own, because glass has to refract something. If that
       backdrop is built differently from the way the view paints the row, the
       toggle wears a faint rectangle -- and that is exactly what happened
       twice: once from computing the selection wash by hand, then again from
       letting the wash land on a transparent image so it composited twice over
       the real row. Both were invisible in a green test suite and obvious in a
       pixel scan, so this scans.
    """
    app = QApplication.instance() or QApplication(sys.argv)
    try:
        import res_rc  # noqa: F401
    except Exception:
        pass
    from ui.shared.theme3 import load_fonts
    load_fonts()

    from PySide6.QtGui import QImage
    from func.app_core import RenderApp
    from ui.shared.widgets import PASS_TOGGLE_SLOT_W

    win = RenderApp(render_mode="Deadline Launch")
    win.resize(1500, 900)
    win.analyzed_files = _analyzed()
    win._populate_deadline_table()
    t = win.passes_table
    rows = _pass_rows(t)
    assert len(rows) >= 2, "need two pass rows to compare on and off"

    t.item(rows[0], 1).setCheckState(Qt.Checked)
    t.item(rows[1], 1).setCheckState(Qt.Unchecked)
    t.selectRow(rows[0])
    win.update_visuals_and_state()
    t.viewport().show()
    app.processEvents()

    img = QImage(t.viewport().size(), QImage.Format.Format_ARGB32)
    img.fill(0)
    t.viewport().render(img)

    def _slot(row):
        r = t.visualItemRect(t.item(row, 1))
        x0 = r.left() + 2
        return (x0, min(int(x0 + PASS_TOGGLE_SLOT_W), img.width() - 1),
                r.center().y())

    ax0, ax1, ay = _slot(rows[0])
    bx0, bx1, by = _slot(rows[1])
    diff = sum(1 for i in range(ax1 - ax0)
               if img.pixel(ax0 + i, ay) != img.pixel(bx0 + i, by))
    assert diff > 6, (
        "the ON and OFF pass rows look the same across the toggle slot (%d "
        "differing pixels) -- the control is not being drawn, or is not "
        "reading CheckStateRole" % diff)
    print("[OK] the glass toggle draws, and ON differs from OFF (%d px)" % diff)

    # -- no seam: the row's colour must not STEP at the pixmap's edges ---------
    # Sampled ABOVE the pill, where only the backdrop is, and on the SELECTED
    # row, because the selection wash is what both earlier bugs got wrong.
    #
    # THIS USED TO ASSERT "exactly one colour", WHICH WAS RIGHT UNTIL IT WASN'T.
    # On the old flat panel the row really was one tone. Now `PassesTable`
    # paints the card's aurora, so the ground legitimately varies across the
    # row and a flatness test would fail on correct rendering -- the classic
    # measure that answers a DIFFERENT question from the one being asked.
    # What "seamless" actually means is: no DISCONTINUITY. A gradient steps by
    # 0-1 per pixel; the mismatched backdrop that prompted all this stepped by
    # ~19 at the pixmap's edge.
    r = t.visualItemRect(t.item(rows[0], 1))
    y = r.top() + 3
    x0 = r.left() + 12                       # inside the slab, past its rounding
    x1 = min(x0 + int(PASS_TOGGLE_SLOT_W) + 40, img.width() - 1)
    worst, worst_x = 0, None
    prev = None
    for x in range(x0, x1):
        px = img.pixel(x, y)
        cur = ((px >> 16) & 255, (px >> 8) & 255, px & 255)
        if prev is not None:
            step = max(abs(a - b) for a, b in zip(cur, prev))
            if step > worst:
                worst, worst_x = step, x
        prev = cur
    # THRESHOLD 2, AND IT WAS CALIBRATED AGAINST THE BROKEN STATE, not chosen.
    # Correct rendering steps by 1. Forcing the delegate back to the old
    # flat-card assumption steps by 4 here -- and by up to 8 across the table
    # at the shipped wash strength, 17 at full -- so 6 (the first guess) let
    # the bug straight through. The negative check that caught that is
    # `neg_seam.py`; run it after touching this.
    assert worst <= 2, (
        "the toggle's backdrop steps against its row: a jump of %d at x=%d "
        "(y=%d). A smooth ground moves 0-1 per pixel, so this is the control "
        "wearing its own rectangle." % (worst, worst_x, y))
    print("[OK] the toggle's ground joins its row with no step (worst %d)"
          % worst)

    win.close()
    del app


def test_no_pool_tag_tracks_the_launch_guard():
    """The NO POOL tag appears exactly when a submit would be refused.

    A warning that disagrees with the thing it warns about is worse than no
    warning, so the tag and `_submit_to_deadline`'s min-1 guard share ONE
    condition (`_hip_has_no_pool`). This proves the chain end to end: the
    condition flips with the state, the model carries it, and the band actually
    PAINTS it -- three separate places any of which could silently no-op.

    NOTE the first run of this looked like a bug and was not: with the shipped
    config a global pool is ticked, so no hip blocks and no tag should show.
    The state has to be MADE before the tag can be asserted.
    """
    app = QApplication.instance() or QApplication(sys.argv)
    try:
        import res_rc  # noqa: F401
    except Exception:
        pass
    from ui.shared.theme3 import load_fonts
    load_fonts()
    from PySide6.QtGui import QImage
    from func.app_core import RenderApp

    win = RenderApp(render_mode="Deadline Launch")
    win.resize(1500, 900)
    win.analyzed_files = _analyzed()
    win._populate_deadline_table()
    t = win.passes_table
    bands = _band_rows(t)
    assert len(bands) >= 2, "need two scenes to tell the two states apart"

    def _flag(row):
        return bool(t.item(row, 0).data(Qt.UserRole + 6))

    def _hip(row):
        return t.item(row, 0).data(Qt.UserRole + 1)

    # No pool anywhere -> every hip blocks, so every band warns.
    for cb in win.dl_pool_checkboxes.values():
        cb.setChecked(False)
    win._refresh_pool_warnings()
    assert all(_flag(b) for b in bands), \
        "no pool is selected anywhere, so every band should warn"
    assert all(win._hip_has_no_pool(_hip(b)) for b in bands)

    # Give ONE hip its own pool -> only that one goes quiet.
    win.hip_settings.setdefault(_hip(bands[1]), {})['pools'] = ['fx_pool']
    win._refresh_pool_warnings()
    assert _flag(bands[0]) and not _flag(bands[1]), \
        "a per-hip pool must clear that hip's warning and no other"

    # A GLOBAL pool covers whatever has no per-hip choice.
    for cb in win.dl_pool_checkboxes.values():
        cb.setChecked(True)
        break
    win._refresh_pool_warnings()
    assert not any(_flag(b) for b in bands), \
        "a globally checked pool covers every hip, so nothing should warn"
    print("[OK] the NO POOL flag tracks per-hip AND global pool state")

    # And it is actually PAINTED, not merely stamped on the model.
    for cb in win.dl_pool_checkboxes.values():
        cb.setChecked(False)
    win.hip_settings.clear()
    win._refresh_pool_warnings()
    t.viewport().show()
    app.processEvents()
    img = QImage(t.viewport().size(), QImage.Format.Format_ARGB32)
    img.fill(0)
    t.viewport().render(img)
    r = t.visualItemRect(t.item(bands[0], 0))
    red = 0
    for y in range(r.top() + 2, r.bottom() - 2):
        for x in range(r.left(), min(r.right(), img.width() - 1)):
            px = img.pixel(x, y)
            cr, cg, cb_ = (px >> 16) & 255, (px >> 8) & 255, px & 255
            if cr > 90 and cr - cg > 40 and cr - cb_ > 40:
                red += 1
    assert red > 60, (
        "the band carries the NO POOL flag but almost no red was painted "
        "(%d px) - the tag is not being drawn" % red)
    print("[OK] the NO POOL tag is actually painted on the band (%d px)" % red)

    win.close()
    del app


def test_all_none_buttons():
    """All / None tick the passes the FILTER is showing, through the model.

    Three things worth guarding, because each would look fine on screen and be
    wrong where it counts:
      * the count line and `selected_passes` must follow (a programmatic
        setCheckState does not fire itemSelectionChanged, so the refresh has to
        be explicit -- exactly the trap the first draft of this suite hit);
      * with a filter typed, All must not silently tick the rows it is hiding;
      * a pass inside a COLLAPSED scene must still be included, because a
        collapsed-but-checked pass DOES submit.
    """
    app = QApplication.instance() or QApplication(sys.argv)
    try:
        import res_rc  # noqa: F401
    except Exception:
        pass
    from ui.shared.theme3 import load_fonts
    load_fonts()
    from func.app_core import RenderApp

    win = RenderApp(render_mode="Deadline Launch")
    win.resize(1500, 900)
    win.analyzed_files = _analyzed()
    win._populate_deadline_table()
    t = win.passes_table
    rows = _pass_rows(t)
    total = sum(len(p) for _h, p in SCENES)
    assert len(rows) == total

    def _checked():
        return [r for r in rows if t.item(r, 1).checkState() == Qt.Checked]

    win.select_all_btn.click()
    assert len(_checked()) == total, \
        "All ticked %d of %d passes" % (len(_checked()), total)
    assert sum(win.selected_passes.values()) == total, \
        "All did not reach selected_passes - the submit path reads that"
    assert "%d passes" % total in win.pass_status_label.text(), \
        "the count line did not follow All: %r" % win.pass_status_label.text()

    win.select_none_btn.click()
    assert not _checked(), "None left %d passes ticked" % len(_checked())
    assert sum(win.selected_passes.values()) == 0

    # -- with a filter typed, All must touch ONLY what is shown ---------------
    win.filter_edit.setText("char_beauty")
    app.processEvents()
    win.select_all_btn.click()
    got = {t.item(r, 1).text() for r in _checked()}
    assert got and all("char_beauty" in n for n in got), \
        "All ticked rows the filter was hiding: %s" % sorted(got)
    shown = len([r for r in rows if not t.isRowHidden(r)])
    assert len(_checked()) == shown, \
        "All ticked %d but the filter shows %d" % (len(_checked()), shown)
    win.filter_edit.setText("")
    app.processEvents()
    win.select_none_btn.click()

    # -- a COLLAPSED scene's passes are still included ------------------------
    bands = _band_rows(t)
    win._on_passes_cell_clicked(bands[0], 0)          # fold the first scene
    app.processEvents()
    assert t.isRowHidden(rows[0]), "the scene did not fold"
    win.select_all_btn.click()
    assert len(_checked()) == total, (
        "All skipped the folded scene's passes (%d of %d) - a folded pass "
        "still submits, so it must still be selectable"
        % (len(_checked()), total))
    print("[OK] All / None follow the filter, the model and the count line")
    print("[OK] All still includes a collapsed scene's passes")

    win.close()
    del app



def _ink(img, rect):
    """The most saturated pixel in `rect`, as (r, g, b).

    The capsule's FILL is the state colour at alpha 40 over a dark card, and its
    text and dot are the colour at full strength -- so the most saturated pixel
    in the cell is the state's ink. Sampling that, rather than a mean, is what
    makes this robust to the capsule moving or resizing.
    """
    best, spread = (0, 0, 0), -1
    for y in range(rect.top(), rect.bottom() + 1):
        if y < 0 or y >= img.height():
            continue
        for x in range(rect.left(), rect.right() + 1):
            if x < 0 or x >= img.width():
                continue
            c = img.pixelColor(x, y)
            r, g, b = c.red(), c.green(), c.blue()
            s = max(r, g, b) - min(r, g, b)
            if s > spread:
                best, spread = (r, g, b), s
    return best


def test_local_status_shows_render_state():
    """The Local STATUS column reports the live render, not just the checkbox.

    STATUS is a LOCAL-MODE column (Deadline's table has no such column -- its
    column 4 is Resolution). It used to say only Enabled / Disabled, so during a
    render it told the artist nothing while a separate window carried all the
    progress. This asserts the four things that could each break silently:

        1. the queue stamps every pass Waiting, and the running one Rendering
        2. the states are PAINTED as capsules in the right colours -- a missed
           delegate change would render them as plain grey text, which no
           import test and no behaviour assert would ever notice
        3. ticking a pass mid-render does NOT wipe the live state off the row
        4. Deadline mode is untouched -- its column 4 is Resolution, and a
           stray write there would corrupt an artist's settings
    """
    from PySide6.QtGui import QImage
    app = QApplication.instance() or QApplication(sys.argv)
    try:
        import res_rc  # noqa: F401
    except Exception:
        pass
    from ui.shared.theme3 import load_fonts
    load_fonts()
    from ui.shared.widgets import DropArea, PassStatusDelegate
    DropArea.ANIMATE_ENTRANCE = False

    from func.app_core import RenderApp, LOCAL_STATUS_COL, LO_COL_COUNT
    win = RenderApp(render_mode="Local Render")
    win.resize(1500, 900)
    win.show()
    app.processEvents()

    rops = _analyzed()[list(_analyzed().keys())[0]]
    win.rop_info = {p["path"]: p for p in rops}
    win._populate_table(rops)
    app.processEvents()
    t = win.passes_table
    assert t.columnCount() == LO_COL_COUNT, \
        "Local mode should be a %d-column table (Denoise + STATUS)" % LO_COL_COUNT
    assert t.horizontalHeaderItem(LOCAL_STATUS_COL).text() == "STATUS", \
        "column %d is not STATUS" % LOCAL_STATUS_COL
    assert t.rowCount() == len(rops), \
        "expected %d local pass rows, got %d" % (len(rops), t.rowCount())

    names = [os.path.basename(p["path"]) for p in rops]
    jobs = [{"rop_path": p["path"]} for p in rops]

    def status_of(name):
        for r in range(t.rowCount()):
            it = t.item(r, 0)
            if it is not None and os.path.basename(it.data(Qt.UserRole)) == name:
                return t.item(r, LOCAL_STATUS_COL).text()
        raise AssertionError("no row for %s" % name)

    def row_of(name):
        for r in range(t.rowCount()):
            it = t.item(r, 0)
            if it is not None and os.path.basename(it.data(Qt.UserRole)) == name:
                return r
        raise AssertionError("no row for %s" % name)

    # -- at rest the column still mirrors the checkbox ------------------------
    assert status_of(names[0]) == "Disabled", \
        "a fresh unticked pass should read Disabled, got %r" % status_of(names[0])

    # -- 1. the queue stamps Waiting, then Rendering -------------------------
    win._mark_local_passes_queued(jobs)
    for n in names:
        assert status_of(n) == "Waiting", \
            "queued pass %s reads %r, expected Waiting" % (n, status_of(n))
    win._set_local_pass_status(names[1], "Rendering")
    assert status_of(names[1]) == "Rendering"
    assert status_of(names[0]) == "Waiting", \
        "Rendering leaked onto another row - the row match is wrong"
    print("[OK] the queue stamps Waiting, and only the live pass says Rendering")

    # -- 2. the states are PAINTED, in the right colours ----------------------
    win._set_local_pass_status(names[2], "Done")
    win._set_local_pass_status(names[3], "Failed")
    # THE PASSES TABLE LIVES ON TAB 1. Without this the viewport renders as pure
    # black, and pure black is ALSO low-saturation -- so the "Waiting is grey"
    # assert below passed against a blank image. Every colour check here is
    # therefore preceded by a visible-ink floor, so a blank render fails loudly
    # instead of quietly agreeing with the one state that expects no colour.
    win.main_tabs.setCurrentIndex(1)
    app.processEvents()
    img = QImage(t.viewport().size(), QImage.Format.Format_ARGB32)
    img.fill(0)
    t.viewport().render(img)

    def cell_ink(name):
        rect = t.visualRect(t.model().index(row_of(name), LOCAL_STATUS_COL))
        r, g, b = _ink(img, rect)
        assert max(r, g, b) > 40, (
            "the STATUS cell for %s rendered with no visible ink -- rgb(%d,%d,%d)"
            " in a %dx%d rect. A blank render must not be read as a colour."
            % (name, r, g, b, rect.width(), rect.height()))
        return r, g, b

    r, g, b = cell_ink(names[0])                     # Waiting -> near-grey
    assert max(r, g, b) - min(r, g, b) < 30, \
        "Waiting should be a quiet grey, got rgb(%d,%d,%d)" % (r, g, b)
    r, g, b = cell_ink(names[1])                     # Rendering -> warm orange
    assert r > g and b < g, \
        "Rendering should be the warm accent, got rgb(%d,%d,%d)" % (r, g, b)
    r, g, b = cell_ink(names[2])                     # Done -> green
    assert g > r, "Done should be green, got rgb(%d,%d,%d)" % (r, g, b)
    r, g, b = cell_ink(names[3])                     # Failed -> pink-red
    assert r > g and b > g, \
        "Failed should be the one red, got rgb(%d,%d,%d)" % (r, g, b)
    print("[OK] Waiting / Rendering / Done / Failed are painted as capsules, "
          "each in its own ink")

    # The delegate must classify every state it is handed. A state the app can
    # write but the delegate does not know falls through to PLAIN TEXT -- the
    # exact silent failure this whole check exists for.
    for state in ("Enabled", "Disabled", "Waiting", "Rendering", "Done",
                  "Failed", "Cancelled"):
        assert PassStatusDelegate._status_key(state) is not None, \
            "the delegate does not know the state %r" % state
    assert PassStatusDelegate._status_key("Rendering 42%") == "rendering", \
        "a percent suffix must keep its capsule (matched on the first word)"
    assert PassStatusDelegate._status_key("Q:/renders/x.exr") is None, \
        "an output path must NOT be mistaken for a status"

    # -- 3. ticking a pass mid-render must not wipe the live state ------------
    live_row = row_of(names[1])
    other_row = row_of(names[0])
    t.item(other_row, 0).setCheckState(Qt.Checked)
    app.processEvents()
    assert status_of(names[1]) == "Rendering", \
        "ticking another pass wiped the live state off the rendering row"
    t.item(live_row, 0).setCheckState(Qt.Checked)
    app.processEvents()
    assert status_of(names[1]) == "Rendering", \
        "ticking the RENDERING pass itself wiped its own live state"

    # CALIBRATION -- prove the assertion above is actually sensitive. With the
    # lock released, the very same click MUST clobber the row. A guard that has
    # never been seen to fail has never been tested, and this file has already
    # shipped one tolerance that passed against a deliberately broken build.
    win._local_render_state = {}
    t.item(live_row, 0).setCheckState(Qt.Unchecked)
    app.processEvents()
    assert status_of(names[1]) == "Disabled", \
        ("with the lock released the click should have clobbered the row - it "
         "did not, so this test would pass even with the guard removed")
    print("[OK] a mid-render tick cannot wipe the live state "
          "(and the check is calibrated: removing the lock breaks it)")

    # -- 4. Deadline mode is untouched ---------------------------------------
    win.close()
    dl = RenderApp(render_mode="Deadline Launch")
    dl.resize(1500, 900)
    dl.analyzed_files = _analyzed()
    dl._populate_deadline_table()
    dt = dl.passes_table

    # SNAPSHOT THE WHOLE TABLE, not one cell. An earlier version read
    # `dt.item(prow, 4).text()` on the belief that Deadline column 4 was the
    # frame range; it is RESOLUTION, and resolution is a cell WIDGET, so item()
    # returned None and the check died instead of checking. Comparing every
    # item text is both correct and independent of what the columns happen to
    # be -- which matters, because the point is that NOTHING is written here.
    def snapshot():
        return {(r, c): (dt.item(r, c).text() if dt.item(r, c) else None)
                for r in range(dt.rowCount())
                for c in range(dt.columnCount())}

    before = snapshot()
    for n in names:
        dl._set_local_pass_status(n, "Rendering")
    dl._mark_local_passes_queued([{"rop_path": p["path"]} for p in rops])
    after = snapshot()
    changed = {k: (before[k], after[k]) for k in before if before[k] != after[k]}
    assert not changed, (
        "the STATUS writer changed %d cell(s) in Deadline mode: %r -- its "
        "column 4 is the artist's Resolution, and nothing here is a status"
        % (len(changed), dict(list(changed.items())[:4])))
    assert not dl._local_render_state, \
        "Deadline mode should not accumulate local render states"
    print("[OK] Deadline mode is never written to (all %d cells unchanged)"
          % len(before))

    dl.close()
    del app


def test_denoise_column_and_highlight():
    """The Denoise column (Task 1) and the enabled-row highlight (Task 2).

    Guards, both modes:
      1. the Denoise column exists at the right index with a T4 toggle per pass,
         default ON, and toggling it writes denoise_overrides + _denoise_on();
      2. ticking a pass makes its NAME bold + a brighter blue (the highlight),
         and un-ticking clears it. The passes delegate honours FontRole +
         ForegroundRole, so this is asserted on the model item, not by pixels.
    """
    app = QApplication.instance() or QApplication(sys.argv)
    try:
        import res_rc  # noqa: F401
    except Exception:
        pass
    from ui.shared.theme3 import load_fonts
    load_fonts()
    from ui.shared.widgets import DropArea, DenoiseToggle
    DropArea.ANIMATE_ENTRANCE = False
    from func.app_core import (RenderApp, PASS_HIGHLIGHT_BLUE,
                               DL_COL_DENOISE, DL_COL_PASS, DL_COL_OUTPUT,
                               DL_COL_FRAME, DL_COL_RES, DL_COL_PRIORITY,
                               LO_COL_DENOISE, LO_COL_PASS, LO_COL_OUTPUT,
                               LO_COL_FRAME, LO_COL_RES, LO_COL_COUNT)
    from PySide6.QtWidgets import QLineEdit
    from PySide6.QtGui import QColor, QFont

    _BLUE = QColor(PASS_HIGHLIGHT_BLUE)

    def _res_field_is_blue(table, row, res_col):
        """The Resolution cell is now a single editable 'W x H' ITEM (the two-box
        widget was removed 2026-09-10); the highlight recolours its foreground.
        Blue = the item's foreground is the highlight hex."""
        it = table.item(row, res_col)
        return it is not None and it.foreground().color().name().lower() == PASS_HIGHLIGHT_BLUE.lower()

    # NOTE: Qt's font.bold() is weight() > Medium, so DemiBold(600) reports True.
    # The highlight is Bold(700); the quiet base is DemiBold. So assert on the
    # WEIGHT, not bold(): an enabled name is exactly Bold, a disabled one is not.
    def _is_highlight_weight(it):
        return it.font().weight() == QFont.Weight.Bold

    # -- Deadline ------------------------------------------------------------
    win = RenderApp(render_mode="Deadline Launch")
    win.resize(1500, 900)
    win.analyzed_files = _analyzed()
    win._populate_deadline_table()
    t = win.passes_table
    assert t.horizontalHeaderItem(DL_COL_DENOISE).text().lower() == "renderman denoise", \
        "column %d is not the RenderMan Denoise header" % DL_COL_DENOISE
    prows = _pass_rows(t)
    assert prows, "no pass rows"
    for r in prows:
        w = t.cellWidget(r, DL_COL_DENOISE)
        tog = w.findChild(DenoiseToggle) if w else None
        assert tog is not None, "pass row %d has no Denoise toggle" % r
        assert tog.isOn(), "Denoise should default ON"
    # toggling OFF the first pass writes the override + flips _denoise_on
    r0 = prows[0]
    key0 = win._normalize_pass_key(t.item(r0, DL_COL_PASS).data(Qt.UserRole))
    assert win._denoise_on(key0) is True
    t.cellWidget(r0, DL_COL_DENOISE).findChild(DenoiseToggle).mousePressEvent(
        _left_click())
    app.processEvents()
    assert win.denoise_overrides.get(key0) is False, \
        "toggling Denoise OFF did not reach denoise_overrides"
    assert win._denoise_on(key0) is False
    print("[OK] Deadline: Denoise column, default ON, toggle reaches the model")

    # renderer-aware DEFAULT (2026-09-04): denoise is RenderMan-only, so a Karma pass
    # defaults OFF and a RenderMan pass ON when the user has NOT toggled it explicitly.
    if len(prows) > 1:
        r1 = prows[1]
        key1 = win._normalize_pass_key(t.item(r1, DL_COL_PASS).data(Qt.UserRole))
        win.denoise_overrides.pop(key1, None)               # no explicit toggle
        win.rop_info.setdefault(key1, {})["renderer"] = {"settings_family": "karma"}
        assert win._denoise_on(key1) is False, "Karma pass should default denoise OFF"
        win.rop_info[key1]["renderer"] = {"settings_family": "renderman"}
        assert win._denoise_on(key1) is True, "RenderMan pass should default denoise ON"
        win.denoise_overrides[key1] = False                 # explicit user OFF wins over ON default
        assert win._denoise_on(key1) is False, "user toggle must win over renderer default"
        print("[OK] Deadline: renderer-aware denoise default (Karma OFF, RenderMan ON, user wins)")

    # highlight: tick the second pass. The name goes bold + blue AND the WHOLE
    # ROW (Output path, Frame Range, Resolution, Priority) goes blue too
    # (Harshal, 2026-09-03). Overridden values would stay orange, but this row
    # is all defaults, so every cell is the highlight blue.
    r1 = prows[1]
    name = t.item(r1, DL_COL_PASS)
    t.item(r1, DL_COL_PASS).setCheckState(Qt.Checked)
    win.update_visuals_and_state()
    app.processEvents()
    assert _is_highlight_weight(name), "an enabled pass name should be Bold"
    fg = name.foreground().color()
    assert fg == _BLUE, \
        "enabled pass name is not the highlight blue (got %s)" % fg.name()
    for _col, _lbl in ((DL_COL_OUTPUT, "output path"),
                       (DL_COL_FRAME, "frame range"),
                       (DL_COL_PRIORITY, "priority")):
        assert t.item(r1, _col).foreground().color() == _BLUE, \
            "enabled row %s should be blue, is %s" % (
                _lbl, t.item(r1, _col).foreground().color().name())
    assert _res_field_is_blue(t, r1, DL_COL_RES), \
        "enabled row Resolution fields should be blue"
    # A pass priority edit must NOT have been written by the cosmetic recolour.
    _key1 = win._normalize_pass_key(name.data(Qt.UserRole))
    assert _key1 not in win.pass_priority_overrides, \
        "recolouring the Priority cell wrote a spurious priority override"
    # un-tick -> nothing on the row stays blue
    name.setCheckState(Qt.Unchecked)
    win.update_visuals_and_state()
    app.processEvents()
    assert not _is_highlight_weight(name), "a disabled pass name should not stay Bold"
    assert name.foreground().color() != _BLUE, "a disabled pass name should not stay blue"
    for _col in (DL_COL_OUTPUT, DL_COL_FRAME, DL_COL_PRIORITY):
        assert t.item(r1, _col).foreground().color() != _BLUE, \
            "a disabled row cell should not stay blue (col %d)" % _col
    assert not _res_field_is_blue(t, r1, DL_COL_RES), \
        "a disabled row Resolution should not stay blue"
    print("[OK] Deadline: enabled WHOLE ROW is blue (name/output/frame/res/priority), cleared when disabled")
    win.close()

    # -- Local ---------------------------------------------------------------
    win = RenderApp(render_mode="Local Render")
    win.resize(1500, 900)
    win.show()
    app.processEvents()
    rops = _analyzed()[list(_analyzed().keys())[0]]
    win.rop_info = {p["path"]: p for p in rops}
    win._populate_table(rops)
    app.processEvents()
    t = win.passes_table
    assert t.columnCount() == LO_COL_COUNT
    assert t.horizontalHeaderItem(LO_COL_DENOISE).text().lower() == "renderman denoise"
    tog = t.cellWidget(0, LO_COL_DENOISE).findChild(DenoiseToggle)
    assert tog is not None and tog.isOn(), "Local Denoise toggle missing or not ON"
    name = t.item(0, LO_COL_PASS)
    name.setCheckState(Qt.Checked)
    win.update_visuals_and_state()
    app.processEvents()
    assert _is_highlight_weight(name) and name.foreground().color() == _BLUE, \
        "Local: enabled pass name is not Bold + highlight blue"
    for _col, _lbl in ((LO_COL_OUTPUT, "output path"), (LO_COL_FRAME, "frame range")):
        assert t.item(0, _col).foreground().color() == _BLUE, \
            "Local: enabled row %s should be blue" % _lbl
    assert _res_field_is_blue(t, 0, LO_COL_RES), \
        "Local: enabled row Resolution fields should be blue"
    print("[OK] Local: Denoise column + WHOLE-ROW blue highlight both present")
    win.close()
    del app


def _left_click():
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtCore import QPointF, QEvent
    return QMouseEvent(QEvent.MouseButtonPress, QPointF(5, 5), QPointF(5, 5),
                       Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)


def test_toggle_updates_overview_live():
    """Toggling a checkbox on an ALREADY-SELECTED set must update the Submission
    Overview panel immediately -- WITHOUT a selection change (Harshal 2026-09-10:
    the panel "was not updating in realtime").

    THE BUG THIS GUARDS. The panel reads `selected_passes`, which used to be
    rebuilt only by `update_visuals_and_state` -- and that fires on
    `itemSelectionChanged`. Toggling a checkbox on rows that are already selected
    changes the check state but NOT the selection, so the refresh never ran and
    the panel stayed frozen until the next click. Proven with the real widget:
    the model showed 5 enabled while the panel still said 0.

    This drives the SAME path the app hits -- `on_item_changed` via a real
    setCheckState -- and asserts the panel is in step, with NO explicit
    `update_visuals_and_state`.
    """
    from PySide6.QtCore import QItemSelection, QItemSelectionModel
    app = QApplication.instance() or QApplication(sys.argv)
    try:
        import res_rc  # noqa: F401
    except Exception:
        pass
    from ui.shared.theme3 import load_fonts
    load_fonts()
    from func.app_core import RenderApp

    win = RenderApp(render_mode="Deadline Launch")
    win.resize(1500, 900)
    win.analyzed_files = _analyzed()
    win._populate_deadline_table()
    win.main_tabs.setCurrentIndex(1)
    t = win.passes_table
    app.processEvents()

    rows = _pass_rows(t)
    target = rows[:5]
    assert len(target) == 5

    # Multi-select the 5 rows (like a ctrl/shift select) -- no checkbox toggled
    # yet, so the panel shows 0 enabled.
    sm = t.selectionModel()
    sm.clearSelection()
    for r in target:
        sm.select(QItemSelection(t.model().index(r, 0),
                                 t.model().index(r, t.columnCount() - 1)),
                  QItemSelectionModel.Select)
    app.processEvents()
    ov0 = win._compute_submission_overview()
    assert ov0["stats"][0][1] == "0", \
        "expected 0 enabled before toggling, got %r" % ov0["stats"][0][1]

    # Toggle the checkbox on ONE of the selected rows. The selection does NOT
    # change, so ONLY on_item_changed runs -- update_visuals_and_state is never
    # called here.
    t.item(target[0], 1).setCheckState(Qt.Checked)
    app.processEvents()

    checked = sum(1 for r in target if t.item(r, 1).checkState() == Qt.Checked)
    assert checked == 5, "the toggle should tick all 5 selected rows, got %d" % checked
    on_now = sum(1 for v in win.selected_passes.values() if v)
    assert on_now == 5, (
        "selected_passes went stale: model has 5 enabled, panel reads %d -- the "
        "not-realtime bug is back" % on_now)
    ov1 = win._compute_submission_overview()
    assert ov1["stats"][0][1] == "5", \
        "panel ENABLED PASSES did not follow the toggle: %r" % ov1["stats"][0][1]
    assert ov1["count"].startswith("5 pass"), \
        "panel count line did not follow the toggle: %r" % ov1["count"]
    print("[OK] toggling a selected set updates the overview panel LIVE (no selection change)")

    win.close()
    del app


if __name__ == "__main__":
    test_passes_table_behaviour()
    test_pass_toggle_is_glass_and_seamless()
    test_no_pool_tag_tracks_the_launch_guard()
    test_all_none_buttons()
    test_local_status_shows_render_state()
    test_denoise_column_and_highlight()
    test_toggle_updates_overview_live()
    print("[OK] all passes table behaviour tests passed")
