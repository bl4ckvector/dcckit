"""Encoding guard — runtime messages must survive a cp1252 console.

Houdini/Maya publish checks print ``Issue.message`` and exception text straight
to a Windows console, where an em-dash or ellipsis raises UnicodeEncodeError.
Qt label text is exempt (Qt is Unicode-clean), so only the Qt-free layer and
the CLI are checked here.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from fx_naming.core.database import NamingDBSchemaError, NamingDatabase
from fx_naming.core.schema import NamingConvention, TokenEntry, parse_name
from fx_naming.core.validator import (
    validate_convention,
    validate_name,
    validate_token_value,
)

_TOOL_ROOT = Path(__file__).resolve().parent.parent


def assert_cp1252_safe(text: str) -> None:
    try:
        text.encode("cp1252")
    except UnicodeEncodeError as exc:
        pytest.fail(f"not cp1252-safe: {text!r} ({exc})")


def make(**overrides) -> NamingConvention:
    base = dict(asset_type="chr", element="smoke", lod="hi", variation="A", cache_type="vdb")
    base.update(overrides)
    return NamingConvention(**base)


VOCAB = [
    TokenEntry(field="asset_type", value="chr"),
    TokenEntry(field="element", value="smoke"),
    TokenEntry(field="element", value="retiredone", active=False),
    TokenEntry(field="lod", value="hi"),
    TokenEntry(field="variation", value="A"),
    TokenEntry(field="cache_type", value="vdb"),
]


class TestIssueMessages:
    @pytest.mark.parametrize("value", ["", "hero_smoke", "hero smoke", "s" * 30, "smoke"])
    def test_token_value_issues(self, value):
        for issue in validate_token_value("element", value, VOCAB):
            assert_cp1252_safe(issue.message)
            assert_cp1252_safe(str(issue))

    @pytest.mark.parametrize(
        "conv",
        [
            make(element=""),
            make(element="hero_smoke"),
            make(element="unicorn"),
            make(element="retiredone"),
        ],
    )
    def test_convention_issues(self, conv):
        for issue in validate_convention(conv, VOCAB, [make(id=1)]):
            assert_cp1252_safe(issue.message)
            assert_cp1252_safe(str(issue))

    def test_duplicate_issue(self):
        for issue in validate_convention(make(), VOCAB, [make(id=1)]):
            assert_cp1252_safe(str(issue))

    @pytest.mark.parametrize(
        "name", ["chr_smoke", "chrUnicornHiVdb_A", "chrSmokeLoVdb_A", ""]
    )
    def test_name_check_issues(self, name):
        for issue in validate_name(name, VOCAB, [make()]):
            assert_cp1252_safe(str(issue))


class TestExceptionMessages:
    def test_parse_error(self):
        with pytest.raises(ValueError) as exc:
            parse_name("chr_smoke")
        assert_cp1252_safe(str(exc.value))

    def test_schema_marker_error(self, tmp_path):
        import sqlite3

        path = tmp_path / "fx_naming.db"
        with sqlite3.connect(str(path)) as conn:
            conn.execute("CREATE TABLE x (y INTEGER)")
        with pytest.raises(NamingDBSchemaError) as exc:
            NamingDatabase(path).meta()
        assert_cp1252_safe(str(exc.value))

    def test_schema_version_error(self, tmp_path):
        db = NamingDatabase(tmp_path / "fx_naming.db", show="A-Lib")
        db.initialize()
        db.set_meta("schema_version", "99")
        with pytest.raises(NamingDBSchemaError) as exc:
            db.meta()
        assert_cp1252_safe(str(exc.value))

    def test_missing_show_error(self):
        from fx_naming.core.paths import show_data_dir

        with pytest.raises(ValueError) as exc:
            show_data_dir("")
        assert_cp1252_safe(str(exc.value))


class TestTokenDisplay:
    def test_display_string_is_safe(self):
        assert_cp1252_safe(TokenEntry(field="element", value="smoke", label="Smoke").display)


class TestCliOutput:
    def test_list_mode_prints_on_a_cp1252_console(self, tmp_path):
        """Runs --list in a subprocess with stdout forced to cp1252, which is
        what a plain Windows console gives us."""
        db = NamingDatabase(
            tmp_path / "projects" / "A-Lib" / "Data" / "fx_naming.db", show="A-Lib"
        )
        db.initialize()
        db.save_sheet([make(notes="hero element")], user="supe")

        env = {
            **__import__("os").environ,
            "FX_NAMING_ROOT": str(tmp_path),
            "PYTHONIOENCODING": "cp1252",
        }
        env.pop("FX_NAMING_DB", None)
        result = subprocess.run(
            [sys.executable, "app.py", "--list", "A-Lib"],
            cwd=str(_TOOL_ROOT),
            capture_output=True,
            text=True,
            env=env,
        )
        assert result.returncode == 0, result.stderr
        assert "chrSmokeHiVdb_A" in result.stdout
        assert "UnicodeEncodeError" not in result.stderr

    def test_missing_show_message_prints_on_a_cp1252_console(self, tmp_path):
        env = {
            **__import__("os").environ,
            "FX_NAMING_ROOT": str(tmp_path),
            "PYTHONIOENCODING": "cp1252",
        }
        env.pop("FX_NAMING_DB", None)
        result = subprocess.run(
            [sys.executable, "app.py", "--list", "NoSuchShow"],
            cwd=str(_TOOL_ROOT),
            capture_output=True,
            text=True,
            env=env,
        )
        assert result.returncode == 1
        assert "No FX naming database" in result.stderr
        assert "UnicodeEncodeError" not in result.stderr
