"""Relocatable package mode (src/relocate.py)."""

from __future__ import annotations

import json
import os
import shutil
import stat
from pathlib import Path

import pytest
from pxr import Usd, UsdShade

from conftest import all_files, move_tree
from src import localize_textures, relocate

A_ROOT = "projects/P/Production/Assets/charA"
B_ROOT = "projects/P/Production/Assets/propB"


def _package(metal: dict, out: Path, **kw) -> dict:
    return relocate.package_assets(
        metal["projects"], "P", ["charA"], out, name="pkg", verbose=False, **kw
    )


# ── path helpers ──────────────────────────────────────────────────────────────

def test_package_rel_keeps_path_below_metal_root():
    assert relocate.package_rel("Q:/METAL/projects/A6/x.usda", "Q:/METAL") == "projects/A6/x.usda"
    assert relocate.package_rel(r"q:\metal\projects\A6\x.usda", r"Q:\METAL") == "projects/A6/x.usda"


def test_package_rel_puts_outside_files_under_external():
    assert relocate.package_rel("D:/lib/hdri/a.exr", "Q:/METAL") == "_external/D/lib/hdri/a.exr"
    assert relocate.package_rel("//server/share/a.exr", "Q:/METAL") == "_external/server/share/a.exr"


def test_relative_ref_is_always_anchored():
    assert relocate.relative_ref("a/b/tex.tex", "a/b/layer.usda") == "./tex.tex"
    assert relocate.relative_ref("x/tex.tex", "a/b/layer.usda") == "../../x/tex.tex"


# ── scope ─────────────────────────────────────────────────────────────────────

def test_scope_keeps_only_the_newest_version_and_skips_work(metal):
    rel = {p.relative_to(metal["a"]).as_posix() for p in relocate.scope_files(metal["a"])}
    assert "publish/model/AvA/v003/charA_model.usda" in rel
    assert "publish/model/AvA/v002/charA_model.usda" not in rel
    assert "model/release/AvA/v002/charA_model.ma" in rel
    assert "model/release/AvA/v001/charA_model.ma" not in rel
    assert "publish/master/charA_AvA_master.usda" in rel
    assert not any("maya/artist" in r or "mari_files" in r for r in rel)
    assert not any(".mayaSwatches" in r or r.endswith("Thumbs.db") for r in rel)


# ── planning ──────────────────────────────────────────────────────────────────

def test_plan_pulls_in_pinned_versions_other_assets_and_external_files(metal):
    plan = relocate.plan_package([metal["a"]], str(metal["root"]), log=lambda _m: None)
    deps = {f.rel for f in plan.files if f.reason == "dependency"}
    assert f"{A_ROOT}/publish/model/AvA/v002/charA_model.usda" in deps
    assert f"{A_ROOT}/publish/model/AvA/v001/charA_model.usda" not in {f.rel for f in plan.files}
    assert f"{B_ROOT}/publish/lookdev/AvA/v002/propB_lookdev.usda" in deps
    assert f"{B_ROOT}/publish/texture/AvA/v004/propB_ROUGH.tex" in deps
    assert any(r.startswith("_external/") and r.endswith("hdri/studio.exr") for r in deps)


def test_plan_reports_missing_and_unparseable_layers(metal):
    plan = relocate.plan_package([metal["a"]], str(metal["root"]), log=lambda _m: None)
    assert [Path(m.ref).name for m in plan.missing] == ["deleted.tex"]
    assert [Path(t).name for t in plan.text_layers] == ["charA_master.usda"]


# ── end to end ────────────────────────────────────────────────────────────────

def test_package_works_after_moving_and_removing_the_source(metal, tmp_path):
    summary = _package(metal, tmp_path / "out")
    assert summary["problems"] == []

    moved = move_tree(tmp_path / "out" / "pkg", tmp_path / "other_server" / "Studio")
    shutil.rmtree(metal["root"])
    shutil.rmtree(metal["ext"].parents[1])

    stage = Usd.Stage.Open(str(moved / A_ROOT / "publish/master/charA_AvA_master.usda"))
    assert stage.GetPrimAtPath("/charA/body_v002"), "pinned model version did not compose"
    assert stage.GetPrimAtPath("/charA/mtl/col"), "lookdev sublayer did not compose"

    col_attr = stage.GetPrimAtPath("/charA/mtl/col").GetAttribute("inputs:filename")
    col = col_attr.Get()
    assert col.path.startswith("./textures/")
    # A <UDIM> pattern never gets a resolvedPath (absolute ones neither); Hydra
    # anchors it through UdimUtils against the layer that authored it.
    authored_in = col_attr.GetPropertyStack()[0].layer
    pattern = UsdShade.UdimUtils.ResolveUdimPath(col.path, authored_in)
    tiles = UsdShade.UdimUtils.ResolveUdimTilePaths(pattern, authored_in)
    assert Path(pattern).is_relative_to(moved)
    assert len(tiles) == 2

    rough = stage.GetPrimAtPath("/charA/mtl/rough").GetAttribute("inputs:filename").Get()
    assert Path(rough.resolvedPath).is_file()
    assert Path(rough.resolvedPath).is_relative_to(moved)


def test_no_absolute_path_is_left_in_any_layer(metal, tmp_path):
    _package(metal, tmp_path / "out")
    pkg = tmp_path / "out" / "pkg"
    for layer in pkg.rglob("*.usd*"):
        refs, _ = relocate.layer_refs(str(layer))
        assert not [r for r in refs if relocate._is_abs(r)], layer


@pytest.mark.parametrize("ref, expected", [
    ("Q:/METAL/projects/P/a/textures/c_<udim>.tex", "./textures/c_<UDIM>.tex"),
    ("textures/c_<udim>.tex", "textures/c_<UDIM>.tex"),
    ("./textures/c_<UDIM>.tex", "./textures/c_<UDIM>.tex"),
    ("../model/x.usda", "../model/x.usda"),
])
def test_relocate_ref_makes_udim_anchorable(ref, expected):
    assert relocate.relocate_ref(ref, "projects/P/a/l.usda", "Q:/METAL") == expected


def test_lowercase_udim_is_uppercased_in_every_layer(metal, tmp_path):
    _package(metal, tmp_path / "out")
    pkg = tmp_path / "out" / "pkg"
    publish = (pkg / A_ROOT / "publish/lookdev/AvA/v001/charA_lookdev.usda").read_text()
    release = (pkg / A_ROOT / "lookdev/release/AvA/v001/charA_lookdev.usda").read_text()
    assert "@./textures/charA_COL_<UDIM>.tex@" in publish
    assert "@textures/charA_COL_<UDIM>.tex@" in release
    assert "<udim>" not in publish + release


def _udim_refs(pkg: Path) -> dict[str, list[str]]:
    out = {}
    for layer in sorted(pkg.rglob("*.usd*")):
        refs, _ = relocate.layer_refs(str(layer))
        udims = [r for r in refs if "<udim>" in r.lower()]
        if udims:
            out[layer.relative_to(pkg).as_posix()] = udims
    return out


def test_package_ships_the_localizer(metal, tmp_path):
    _package(metal, tmp_path / "out")
    pkg = tmp_path / "out" / "pkg"
    assert (pkg / "localize_textures.py").read_text() == Path(localize_textures.__file__).read_text()
    assert "localize_textures.py" in (pkg / "localize_textures.bat").read_text()


def test_localize_makes_udim_paths_absolute_at_the_new_location(metal, tmp_path):
    _package(metal, tmp_path / "out")
    moved = move_tree(tmp_path / "out" / "pkg", tmp_path / "other_server" / "Studio")
    shutil.rmtree(metal["root"])

    assert localize_textures.localize(str(moved)) == 2
    refs = _udim_refs(moved)
    assert refs and all(relocate._is_abs(r) for rs in refs.values() for r in rs)
    assert all(Path(r).is_relative_to(moved) and "<UDIM>" in r for rs in refs.values() for r in rs)

    stage = Usd.Stage.Open(str(moved / A_ROOT / "publish/master/charA_AvA_master.usda"))
    rough = stage.GetPrimAtPath("/charA/mtl/rough").GetAttribute("inputs:filename").Get()
    assert not relocate._is_abs(rough.path), "non-UDIM paths stay relative"


def test_localize_relative_round_trips(metal, tmp_path):
    _package(metal, tmp_path / "out")
    pkg = tmp_path / "out" / "pkg"
    def targets(refs: dict[str, list[str]]) -> dict[str, list[str]]:
        # "textures/x" comes back as "./textures/x": same file, both anchor in Karma.
        return {k: [r.removeprefix("./") for r in v] for k, v in refs.items()}

    before = _udim_refs(pkg)
    localize_textures.localize(str(pkg))
    assert localize_textures.localize(str(pkg), relative=True) == 2
    assert targets(_udim_refs(pkg)) == targets(before)


def test_unparseable_master_is_rewritten_as_text(metal, tmp_path):
    _package(metal, tmp_path / "out")
    text = (tmp_path / "out" / "pkg" / A_ROOT / "publish/master/charA_master.usda").read_text()
    assert "@../model/master/charA_AvA_model_master.usda@" in text
    assert str(metal["root"]).replace("\\", "/") not in text


def test_only_scope_and_dependencies_are_copied(metal, tmp_path):
    _package(metal, tmp_path / "out")
    files = all_files(tmp_path / "out" / "pkg")
    assert f"{A_ROOT}/model/release/AvA/v002/charA_model.ma" in files
    assert not any("/maya/" in f or "mari_files" in f or "/v001/charA_model.ma" in f for f in files)
    assert {"PACKAGE_README.txt", "package_manifest.json",
            "localize_textures.py", "localize_textures.bat"} <= files


def test_metadata_json_is_copied_untouched(metal, tmp_path):
    _package(metal, tmp_path / "out")
    src = metal["a"] / "publish/model/AvA/v003/metadata.json"
    dst = tmp_path / "out" / "pkg" / A_ROOT / "publish/model/AvA/v003/metadata.json"
    assert dst.read_text() == src.read_text()


def test_hardlinks_never_let_a_rewrite_reach_the_source(metal, tmp_path):
    layer = metal["a"] / "publish/lookdev/AvA/v001/charA_lookdev.usda"
    before = layer.read_text()
    _package(metal, tmp_path / "out", copy_mode="hardlink")
    assert layer.read_text() == before
    tex_src = metal["a"] / "publish/lookdev/AvA/v001/textures/charA_COL_1001.tex"
    tex_dst = tmp_path / "out" / "pkg" / A_ROOT / "publish/lookdev/AvA/v001/textures/charA_COL_1001.tex"
    assert tex_dst.stat().st_ino == tex_src.stat().st_ino, "data files should hardlink"


def test_a_second_run_in_the_same_process_still_rewrites(metal, tmp_path):
    _package(metal, tmp_path / "out")
    summary = _package(metal, tmp_path / "out")
    assert summary["paths_relocated"] > 0
    assert summary["problems"] == []


def test_manifest_records_sources_and_missing(metal, tmp_path):
    summary = _package(metal, tmp_path / "out")
    manifest = json.loads((tmp_path / "out" / "pkg" / "package_manifest.json").read_text())
    assert manifest["file_count"] == summary["file_count"] == len(manifest["files"])
    assert {f["reason"] for f in manifest["files"]} == {"latest", "dependency"}
    assert [Path(m["ref"]).name for m in manifest["missing_on_source"]] == ["deleted.tex"]


def test_dry_run_writes_nothing(metal, tmp_path):
    summary = _package(metal, tmp_path / "out", dry_run=True)
    assert summary["file_count"] > 0
    assert not (tmp_path / "out").exists()


def test_dry_run_lists_what_is_missing_or_unparseable_on_the_source(metal, tmp_path):
    lines: list[str] = []
    relocate.package_assets(metal["projects"], "P", ["charA"], tmp_path / "out",
                            name="pkg", dry_run=True, log=lines.append)
    missing = [line for line in lines if "MISSING on source" in line]
    assert len(missing) == 1
    assert "deleted.tex" in missing[0] and "charA_lookdev.usda" in missing[0]
    assert any("NOT VALID USD" in line and "charA_master.usda" in line for line in lines)


def test_refuses_output_inside_a_source_asset(metal):
    with pytest.raises(ValueError):
        _package(metal, metal["a"] / "publish")


def test_an_output_root_too_deep_for_windows_fails_before_copying(metal, tmp_path, monkeypatch):
    monkeypatch.setattr(relocate, "_long_paths_enabled", lambda: False)
    deep = tmp_path / ("d" * 200)
    with pytest.raises(ValueError, match="Windows limit"):
        _package(metal, deep)
    assert not deep.exists()


def test_long_paths_enabled_skips_the_length_check(metal, tmp_path, monkeypatch):
    monkeypatch.setattr(relocate, "_long_paths_enabled", lambda: True)
    plan = relocate.plan_package([metal["a"]], str(metal["root"]), log=lambda _m: None)
    relocate.check_path_lengths(plan, tmp_path / ("d" * 300))


# ── review fixes ──────────────────────────────────────────────────────────────

def test_read_only_source_layers_still_package(metal, tmp_path):
    layer = metal["a"] / "publish/lookdev/AvA/v001/charA_lookdev.usda"
    os.chmod(layer, stat.S_IREAD)
    try:
        summary = _package(metal, tmp_path / "out")
        summary = _package(metal, tmp_path / "out")  # a re-run replaces read-only copies too
    finally:
        os.chmod(layer, stat.S_IREAD | stat.S_IWRITE)
    assert summary["problems"] == []
    assert summary["paths_relocated"] > 0


def test_tiles_must_match_the_token_as_digits(tmp_path):
    for n in ("c_1001.tex", "c_1002.tex", "c_bak.tex"):
        (tmp_path / n).write_text("x")
    (tmp_path / "c_1003.tex").mkdir()  # a folder is never a tile
    hits = relocate.expand(f"{tmp_path.as_posix()}/c_<UDIM>.tex")
    assert sorted(Path(h).name for h in hits) == ["c_1001.tex", "c_1002.tex"]


def test_inside_does_not_match_a_sibling_with_the_same_prefix():
    assert relocate._inside("D:/pk/a/x.usd", "D:/pk/a")
    assert not relocate._inside("D:/pk/ab/x.usd", "D:/pk/a")


def test_rewrite_uses_the_case_the_file_was_copied_under():
    plan = relocate.Plan(
        (relocate.PackageFile("Q:/METAL/projects/P/a/Tex/c_1001.tex", "projects/P/a/Tex/c_1001.tex", "dependency"),),
        (), ())
    where = relocate.package_locations(plan)
    new = relocate.relocate_ref("Q:/METAL/projects/P/a/tex/c_<udim>.tex", "projects/P/a/l.usda", "Q:/METAL", where)
    assert new == "./Tex/c_<UDIM>.tex"


def test_an_ascii_usd_that_will_not_parse_is_handled_as_text(tmp_path):
    bad = tmp_path / "bad.usd"
    bad.write_text('#usda 1.0\ndef "x" {\n  variantSet "v" = { "Build Rig" { } }\n'
                   '  asset a = @Q:/METAL/projects/P/t.tex@\n}\n', encoding="utf-8")
    refs, parsed = relocate.layer_refs(str(bad))
    assert not parsed and refs == ["Q:/METAL/projects/P/t.tex"]


def test_text_rewrite_keeps_bytes_line_endings_and_doc_at_signs(tmp_path):
    bad = tmp_path / "bad.usda"
    raw = (b'#usda 1.0\r\n(\r\n  doc = "ask me@studio or a@b"\r\n)\r\n'
           b'def "x" { variantSet "v" = { "Build Rig" { } }\r\n'
           b'  asset a = @Q:/METAL/p/t.tex@  # caf\xe9 \r\n}\r\n')
    bad.write_bytes(raw)
    n = relocate.rewrite_layer(str(bad), lambda r: "./t.tex" if r.startswith("Q:") else r)
    assert n == 1
    assert bad.read_bytes() == raw.replace(b"@Q:/METAL/p/t.tex@", b"@./t.tex@")


def test_zip_keeps_a_dotted_package_name():
    assert relocate.zip_path_for(Path("D:/out/pkg_v1.2")) == Path("D:/out/pkg_v1.2.zip")


def test_progress_goes_to_the_log_callback_not_stdout(metal, tmp_path, capsys):
    lines: list[str] = []
    relocate.package_assets(metal["projects"], "P", ["charA"], tmp_path, name="pkg",
                            dry_run=True, log=lines.append)
    assert any(line.startswith("[plan]") for line in lines)
    assert "[plan]" not in capsys.readouterr().out


# ── progress ──────────────────────────────────────────────────────────────────

def test_progress_reports_phases_and_ends_with_every_byte(metal, tmp_path):
    events: list[tuple[str, object]] = []
    summary = relocate.package_assets(metal["projects"], "P", ["charA"], tmp_path, name="pkg",
                                      verbose=False, progress=lambda p, s: events.append((p, s)))
    phases = [p for p, s in events if s is None]
    assert phases == ["plan", "transfer", "relocate", "verify", "done"]
    snaps = [s for p, s in events if s is not None]
    assert snaps[0].done == 0 and snaps[-1].done == snaps[-1].total == summary["total_bytes"]
    assert [s.done for s in snaps] == sorted(s.done for s in snaps)


def test_without_a_progress_callback_the_transfer_logs_its_eta(metal, tmp_path):
    lines: list[str] = []
    relocate.package_assets(metal["projects"], "P", ["charA"], tmp_path, name="pkg", log=lines.append)
    transfer = [line for line in lines if line.startswith("[transfer]") and "ETA" in line]
    assert transfer[0].startswith("[transfer]   0%") and "100%" in transfer[-1]
    assert len(transfer) <= 21  # one line per 5% at most


def test_unknown_asset_is_an_error(metal, tmp_path):
    with pytest.raises(FileNotFoundError):
        relocate.package_assets(metal["projects"], "P", ["nope"], tmp_path, verbose=False)


# ── a mapped drive spelt as its UNC share ─────────────────────────────────────
# Q: is \zasbgrstr006\zfxstorage; some layers author the UNC spelling.

def _fake_share(monkeypatch, tmp_path: Path) -> tuple[str, str]:
    """Pretend tmp_path's drive is mapped from //fakesrv/share."""
    drive = str(tmp_path)[:2].upper()  # "C:"
    monkeypatch.setattr(relocate, "_mapped_shares", lambda: (("//fakesrv/share/", f"{drive}/"),))
    return "//fakesrv/share", drive


def test_canonical_spells_a_mapped_share_with_its_drive(monkeypatch, tmp_path):
    unc, drive = _fake_share(monkeypatch, tmp_path)
    assert relocate.canonical(f"{unc}/METAL/x.usda") == f"{drive}/METAL/x.usda"
    assert relocate.canonical(r"\\FAKESRV\Share\METAL\x.usda") == f"{drive}/METAL/x.usda"
    assert relocate.canonical(unc) == f"{drive}/"
    assert relocate.canonical("//other/share/x.usda") == "//other/share/x.usda"
    assert relocate.canonical("//fakesrv/shared/x.usda") == "//fakesrv/shared/x.usda"
    assert relocate.canonical("D:/lib/a.exr") == "D:/lib/a.exr"


def test_a_unc_spelt_reference_is_packaged_as_the_metal_file_it_is(metal, tmp_path, monkeypatch):
    unc, _ = _fake_share(monkeypatch, tmp_path)
    b_unc = unc + str(metal["b"]).replace("\\", "/")[2:]
    layer = metal["a"] / "publish" / "master" / "charA_env.usda"
    layer.write_text(
        '#usda 1.0\n\ndef "env" (\n'
        f'    prepend references = @{b_unc}/publish/lookdev/AvA/v002/propB_lookdev.usda@</propB>\n'
        ')\n{\n}\n', encoding="utf-8")

    summary = _package(metal, tmp_path / "out")
    assert summary["problems"] == []
    files = json.loads((tmp_path / "out" / "pkg" / "package_manifest.json").read_text())["files"]
    rels = [f["rel"] for f in files]
    assert not [r for r in rels if "fakesrv" in r]
    assert rels.count(f"{B_ROOT}/publish/lookdev/AvA/v002/propB_lookdev.usda") == 1

    packaged = tmp_path / "out" / "pkg" / A_ROOT / "publish/master/charA_env.usda"
    refs, _ = relocate.layer_refs(str(packaged))
    assert refs == ["../../../propB/publish/lookdev/AvA/v002/propB_lookdev.usda"]
    stage = Usd.Stage.Open(str(packaged))
    used = {Path(lyr.identifier).name for lyr in stage.GetUsedLayers()}
    assert "propB_lookdev.usda" in used


def test_a_unc_projects_root_is_the_same_metal_root(metal, tmp_path, monkeypatch):
    unc, _ = _fake_share(monkeypatch, tmp_path)
    projects_unc = unc + str(metal["projects"]).replace("\\", "/")[2:]
    summary = relocate.package_assets(projects_unc, "P", ["charA"], tmp_path / "out",
                                      name="pkg", verbose=False)
    assert summary["problems"] == []
    assert summary["external_files"] == 1  # only the HDRI, really outside METAL
