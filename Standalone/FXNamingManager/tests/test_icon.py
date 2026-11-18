"""Icon tests — generator output and the Qt wiring.

The icon is generated, not hand-drawn, so these assert the properties that make
it usable rather than how it looks: every declared size is really embedded (not
downscaled from one bitmap), and Qt resolves it.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

TOOL_ROOT = Path(__file__).resolve().parent.parent
ICON_DIR = TOOL_ROOT / "config" / "icons"
ICO = ICON_DIR / "fx_naming.ico"
PNG = ICON_DIR / "fx_naming.png"
MAKER = ICON_DIR / "make_icon.py"


class TestShippedFiles:
    def test_generator_is_committed(self):
        assert MAKER.is_file()

    def test_icon_files_are_committed(self):
        # A missing icon degrades gracefully at runtime, but it should not be
        # missing from the repo — the .bat launchers and the built exe use it.
        assert ICO.is_file(), f"{ICO} missing - run: python config/icons/make_icon.py"
        assert PNG.is_file(), f"{PNG} missing - run: python config/icons/make_icon.py"


class TestGenerator:
    def test_regenerates_deterministically(self, tmp_path):
        """Re-running must not produce a different file, or every build would
        show the icon as modified in git."""
        pytest.importorskip("PIL")
        before = ICO.read_bytes(), PNG.read_bytes()
        result = subprocess.run(
            [sys.executable, str(MAKER)],
            cwd=str(TOOL_ROOT), capture_output=True, text=True,
        )
        assert result.returncode == 0, result.stderr
        assert (ICO.read_bytes(), PNG.read_bytes()) == before

    def test_embeds_every_declared_size(self):
        pytest.importorskip("PIL")
        from PIL import Image

        sys.path.insert(0, str(ICON_DIR))
        try:
            import make_icon
        finally:
            sys.path.pop(0)
        with Image.open(ICO) as img:
            embedded = {tuple(s) for s in img.info.get("sizes", [])}
        assert embedded == {(s, s) for s in make_icon.SIZES}

    def test_each_size_is_drawn_not_downscaled(self):
        """The 16px frame is drawn at 16px with reduced detail, so it must differ
        from a naive downscale of the 256px frame."""
        pytest.importorskip("PIL")
        from PIL import Image

        sys.path.insert(0, str(ICON_DIR))
        try:
            import make_icon
        finally:
            sys.path.pop(0)
        drawn = make_icon._draw_icon(16)
        downscaled = make_icon._draw_icon(256).resize((16, 16), Image.LANCZOS)
        assert drawn.tobytes() != downscaled.tobytes()

    def test_small_sizes_drop_the_inscription(self):
        sys.path.insert(0, str(ICON_DIR))
        try:
            import make_icon
        finally:
            sys.path.pop(0)
        assert make_icon._detail_for(16) == "plain"
        assert make_icon._detail_for(24) == "plain"
        assert make_icon._detail_for(32) == "full"
        assert make_icon._detail_for(256) == "full"

    def test_accent_matches_the_stylesheet(self):
        """The tag colour and the UI accent must not drift apart."""
        sys.path.insert(0, str(ICON_DIR))
        try:
            import make_icon
        finally:
            sys.path.pop(0)
        qss = (TOOL_ROOT / "fx_naming" / "ui" / "style.qss").read_text(encoding="utf-8")
        r, g, b, _ = make_icon.ACCENT
        assert f"#{r:02x}{g:02x}{b:02x}" in qss.lower()

    def test_every_frame_has_transparent_corners(self):
        """The tile is rounded, so the corner pixel must be transparent -
        otherwise the icon shows as a hard square on any background."""
        sys.path.insert(0, str(ICON_DIR))
        try:
            import make_icon
        finally:
            sys.path.pop(0)
        for size in make_icon.SIZES:
            assert make_icon._draw_icon(size).getpixel((0, 0))[3] == 0, size


class TestQtWiring:
    def test_app_icon_resolves_every_size(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        pytest.importorskip("PySide6")
        from PySide6.QtWidgets import QApplication

        sys.path.insert(0, str(ICON_DIR))
        try:
            import make_icon
        finally:
            sys.path.pop(0)

        QApplication.instance() or QApplication([])
        from fx_naming.ui import app_icon

        icon = app_icon()
        assert not icon.isNull()
        available = {(s.width(), s.height()) for s in icon.availableSizes()}
        assert available == {(s, s) for s in make_icon.SIZES}

    def test_app_icon_is_null_when_the_files_are_missing(self, monkeypatch, tmp_path):
        """A missing icon must never stop the tool from opening."""
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        pytest.importorskip("PySide6")
        from PySide6.QtWidgets import QApplication

        QApplication.instance() or QApplication([])
        from fx_naming.ui import main_window

        monkeypatch.setattr(main_window, "_ICON_DIR", tmp_path / "nope")
        assert main_window.app_icon().isNull()

    def test_window_sets_its_own_icon(self, tmp_path, monkeypatch):
        """An embedded launch never runs app.py's setWindowIcon."""
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        pytest.importorskip("PySide6")
        from PySide6.QtWidgets import QApplication, QMessageBox

        for var in ("FX_NAMING_DB", "FX_NAMING_DEFAULTS_DB", "FX_NAMING_LEGACY_JSON"):
            monkeypatch.delenv(var, raising=False)
        monkeypatch.setenv("FX_NAMING_ROOT", str(tmp_path))
        monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.No)

        QApplication.instance() or QApplication([])
        from fx_naming.ui import FXNamingManager

        win = FXNamingManager()
        try:
            assert not win.windowIcon().isNull()
        finally:
            win.close()
