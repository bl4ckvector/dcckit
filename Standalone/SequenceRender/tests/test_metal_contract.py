"""SEQR mirrors three path helpers from METAL's usdManager. Fail if they drift.

Skips when there is no METAL checkout (or usdManager cannot import, e.g. no
usd-core), the same guard METAL uses for its SDK contract tests.
"""
import os
import sys
from pathlib import Path

import pytest

from seqr.core import paths

METAL_ROOT = Path(os.environ.get("METAL_CHECKOUT", r"D:\ZBU_DEV\METAL"))


@pytest.fixture(scope="module")
def usd_manager():
    if not (METAL_ROOT / "metal" / "utils" / "usdManager.py").exists():
        pytest.skip(f"no METAL checkout at {METAL_ROOT}")
    sys.path.insert(0, str(METAL_ROOT))
    try:
        from metal.utils import usdManager  # noqa: PLC0415
    except Exception as exc:  # noqa: BLE001 — any import failure means "cannot check here"
        pytest.skip(f"usdManager not importable: {exc}")
    finally:
        sys.path.remove(str(METAL_ROOT))
    return usdManager


def test_lighting_master_path_matches(usd_manager, tmp_path):
    shot = tmp_path / "EP001_0010"
    assert paths.lighting_master_path(shot) == usd_manager.dept_master_path(str(shot), "lighting")
    assert paths.lighting_contract_path(shot) == usd_manager.dept_contract_path(str(shot), "lighting")
    assert paths.stage_layout_path(shot) == usd_manager.stage_layout_path(str(shot))


@pytest.mark.parametrize("dept", ["lighting", "cfx", "fx", "crowd"])
def test_every_dept_master_path_matches(usd_manager, tmp_path, dept):
    shot = tmp_path / "bpa_1500"
    assert paths.dept_master_path(shot, dept) == usd_manager.dept_master_path(str(shot), dept)


def test_qc_masters_are_real_dept_masters(usd_manager):
    from seqr.qc.rules import QC_RULES  # noqa: PLC0415
    assert {rule.master for rule in QC_RULES.values()} <= set(usd_manager.SHOT_DEPT_MASTERS)
