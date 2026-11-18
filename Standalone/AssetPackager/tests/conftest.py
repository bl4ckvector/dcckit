"""Shared fixtures: a miniature METAL root shaped like a real A6 asset."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def _write(path: Path, text: str = "x") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _usda(body: str, header: str = "") -> str:
    return f"#usda 1.0\n(\n{header}\n)\n\n{body}\n"


@pytest.fixture
def metal(tmp_path: Path) -> dict:
    """A METAL root with charA (the asset to package) and propB (a dependency).

    charA's layers mix relative paths with absolute ones into its own folder,
    into propB, and into a folder outside METAL — the same mix as charScorpion.
    """
    root = tmp_path / "METAL"
    assets = root / "projects" / "P" / "Production" / "Assets"
    a = assets / "charA"
    b = assets / "propB"
    ext = tmp_path / "elsewhere" / "hdri" / "studio.exr"
    _write(ext)
    A = str(a).replace("\\", "/")
    B = str(b).replace("\\", "/")
    E = str(ext).replace("\\", "/")

    # Master: relative into dept masters, like METAL writes them.
    _write(a / "publish" / "master" / "charA_AvA_master.usda", _usda(
        'def Xform "charA" (\n'
        '    prepend references = @../model/master/charA_AvA_model_master.usda@</charA>\n'
        ')\n{\n'
        '    over "mtl" (\n'
        '        prepend references = @../lookdev/master/charA_AvA_lookdev_master.usda@</mtl>\n'
        '    )\n    {\n    }\n}',
        'defaultPrim = "charA"'))
    # A master USD cannot parse: a variant name with a space.
    _write(a / "publish" / "master" / "charA_master.usda", _usda(
        'def Xform "charA" (\n'
        '    variants = { string modelVariant = "AvA" }\n'
        '    prepend variantSets = "modelVariant"\n'
        ')\n{\n'
        '    variantSet "modelVariant" = {\n'
        '        "AvA" (\n'
        f'            prepend references = @{A}/publish/model/master/charA_AvA_model_master.usda@</charA>\n'
        '        ) {\n        }\n'
        '        "Build Rig" {\n        }\n'
        '    }\n}'))
    # Dept master pins model v002 (absolute) although v003 exists.
    _write(a / "publish" / "model" / "master" / "charA_AvA_model_master.usda", _usda(
        'def Xform "charA" (\n'
        f'    prepend references = @{A}/publish/model/AvA/v002/charA_model.usda@</charA>\n'
        ')\n{\n}'))
    for v in ("v001", "v002", "v003"):
        _write(a / "publish" / "model" / "AvA" / v / "charA_model.usda", _usda(
            f'def Xform "charA"\n{{\n    def Mesh "body_{v}"\n    {{\n    }}\n}}'))
        _write(a / "publish" / "model" / "AvA" / v / "metadata.json", f'{{"Path": "{A}"}}')
    _write(a / "publish" / "model" / "AvA" / "v003" / ".mayaSwatches" / "x.swatches")

    # Lookdev: absolute UDIM texture, a texture in propB, an external HDRI,
    # a sublayer from propB, and a path that is missing on the source.
    tex = a / "publish" / "lookdev" / "AvA" / "v001" / "textures"
    for tile in ("1001", "1002"):
        _write(tex / f"charA_COL_{tile}.tex")
    _write(b / "publish" / "texture" / "AvA" / "v004" / "propB_ROUGH.tex")
    _write(b / "publish" / "lookdev" / "AvA" / "v002" / "propB_lookdev.usda", _usda(
        'def "propB"\n{\n}'))
    _write(a / "publish" / "lookdev" / "master" / "charA_AvA_lookdev_master.usda", _usda(
        'def Scope "mtl"\n{\n}',
        f'subLayers = [@{A}/publish/lookdev/AvA/v001/charA_lookdev.usda@]'))
    _write(a / "publish" / "lookdev" / "AvA" / "v001" / "charA_lookdev.usda", _usda(
        'def Scope "mtl" (\n'
        f'    prepend references = @{B}/publish/lookdev/AvA/v002/propB_lookdev.usda@</propB>\n'
        ')\n{\n'
        '    def Shader "col"\n    {\n'
        f'        asset inputs:filename = @{A}/publish/lookdev/AvA/v001/textures/charA_COL_<udim>.tex@\n'
        '    }\n'
        '    def Shader "rough"\n    {\n'
        f'        asset inputs:filename = @{B}/publish/texture/AvA/v004/propB_ROUGH.tex@\n'
        '    }\n'
        '    def Shader "env"\n    {\n'
        f'        asset inputs:filename = @{E}@\n'
        '    }\n'
        '    def Shader "gone"\n    {\n'
        f'        asset inputs:filename = @{A}/publish/lookdev/AvA/v001/textures/deleted.tex@\n'
        '    }\n'
        '}'))

    # Release: two versions, only the newest belongs in the package.
    for v in ("v001", "v002"):
        _write(a / "model" / "release" / "AvA" / v / "charA_model.ma", f"// {v} Q:/METAL/softwares/OCIO/config.ocio")
    # Lookdev release keeps bare relative textures/ paths, as METAL writes them.
    rel_tex = a / "lookdev" / "release" / "AvA" / "v001"
    _write(rel_tex / "textures" / "charA_COL_1001.tex")
    _write(rel_tex / "charA_lookdev.usda", _usda(
        'def Shader "col"\n{\n'
        '    asset inputs:filename = @textures/charA_COL_<udim>.tex@\n'
        '}'))
    # Artist work — never packaged.
    _write(a / "model" / "maya" / "artist" / "scene" / "wip.ma")
    _write(a / "texture" / "mari_files" / "artist" / "v009" / "paint.exr")
    _write(a / "publish" / "master" / "Thumbs.db")

    return {"root": root, "projects": root / "projects", "a": a, "b": b, "ext": ext}


def all_files(root: Path) -> set[str]:
    return {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}


def move_tree(src: Path, dst: Path) -> Path:
    """Move a package somewhere else, like copying it to another server."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    os.replace(src, dst)
    return dst
