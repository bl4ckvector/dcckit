"""
main.py — EnvX tool entry points.

One function per user-facing action, matching the LayX/AnimX convention so shelf
buttons and the METAL menu can call a stable name.
"""

from __future__ import annotations


def env_assembly_tool():
    """Open the EnvX env assembly builder."""
    from .ui.assembly_window import show_assembly_window

    return show_assembly_window()
