import sys
import zipfile
from pathlib import Path

_BIN = Path(__file__).resolve().parents[1] / "bin"
if str(_BIN) not in sys.path:
    sys.path.insert(0, str(_BIN))

import deploy  # noqa: E402


def _sample_tree(root: Path) -> None:
    (root / "Maya" / "common_utils").mkdir(parents=True)
    (root / "Maya" / "PipelineTools.py").write_text("x")
    (root / "Maya" / "common_utils" / "path_resolver.py").write_text("x")
    (root / "version_manifest.json").write_text("{}")
    # things that must NOT ship:
    (root / ".git").mkdir()
    (root / ".git" / "config").write_text("x")
    (root / "tests").mkdir()
    (root / "tests" / "test_x.py").write_text("x")
    (root / "Maya" / "__pycache__").mkdir()
    (root / "Maya" / "__pycache__" / "x.pyc").write_text("x")


def test_iter_files_excludes_vcs_tests_caches(tmp_path):
    _sample_tree(tmp_path)
    rels = {p.relative_to(tmp_path).as_posix() for p in deploy.iter_files(tmp_path)}
    assert "Maya/PipelineTools.py" in rels
    assert "version_manifest.json" in rels
    assert not any(r.startswith((".git", "tests")) for r in rels)
    assert not any(r.endswith(".pyc") for r in rels)


def test_deploy_copies_tree(tmp_path):
    src, target = tmp_path / "src", tmp_path / "out"
    _sample_tree(src)
    n = deploy.deploy(src, target)
    assert (target / "Maya" / "PipelineTools.py").is_file()
    assert not (target / ".git").exists()
    assert n == 3  # PipelineTools.py, path_resolver.py, version_manifest.json


def test_make_zip_packs_only_shippable(tmp_path):
    src, zip_path = tmp_path / "src", tmp_path / "dcckit.zip"
    _sample_tree(src)
    deploy.make_zip(src, zip_path)
    names = set(zipfile.ZipFile(zip_path).namelist())
    assert "Maya/PipelineTools.py" in names
    assert not any(n.startswith((".git", "tests")) for n in names)


def test_dry_run_delivers_nothing(tmp_path):
    src, target = tmp_path / "src", tmp_path / "out"
    _sample_tree(src)
    n = deploy.deploy(src, target, dry_run=True)
    assert n == 3 and not target.exists()  # counted, but nothing written
