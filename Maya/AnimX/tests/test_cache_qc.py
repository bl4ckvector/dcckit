"""
Tests: animation Cache QC against the downstream CFX master.

The tool answers one question for an animator - "does my published cache reach
the downstream departments intact?" - so these tests cover:

  * master + contract + manifest resolution against the current path layout
  * the metalTransformsEmbedded / metalCameraEmbedded handshake flags that decide
    whether the transform JSON may be re-applied (double-transform guard)
  * the frame-range fallback, since no dept rebuild authors timeCodes on the
    dept master itself
  * every per-asset QC verdict: missing cache, stale master, blocking version
    pin, deactivated geo, overlay/geo version mismatch, frame coverage
  * the legacy per-prim transform re-apply, which targets the resetXformStack
    world-space anchor, and its translate precision / scale handling

No Maya required - the modules under test import maya.cmds only inside the
functions that stage into a scene.
"""

import json
from pathlib import Path

import pytest
from pxr import Gf, Usd, UsdGeom

from anim_pipeline.utils.animx_cache_qc import (
    QC_FAIL,
    QC_INFO,
    QC_PASS,
    QC_WARN,
    cache_frame_range,
    get_asset_transform_json,
    get_cfx_master_usd,
    latest_published_anim_version,
    load_cfx_contract,
    load_shot_pins,
    read_master_embed_flags,
    resolve_shot_frame_range,
    run_cache_qc,
    _version_from_path,
    _version_num,
)
from anim_pipeline.utils.animx_cache_stage import (
    apply_transform_caches_to_master_stage,
    load_transform_data_to_usd_prim,
    lock_stage_for_qc,
    unlock_stage_layers,
)
from conftest import (
    ASSET_NAME,
    FRAME_END,
    FRAME_START,
    SHOT_NAME,
    VARIANT,
    VARIANT_KEY,
)


# ─── Builders for the master/contract/manifest trio ──────────────────────────

def write_cfx_master(shot_dir, transforms_embedded=True, camera_embedded=True,
                     start=None, end=None):
    """Write publish/master/cfx/{shot}_cfx.usda the way _write_dept_usd does.

    Note the default: NO startTimeCode/endTimeCode, because no dept rebuild
    passes time_meta today. That is the case the frame-range fallback exists for.
    """
    cfx_dir = shot_dir / "publish" / "master" / "cfx"
    cfx_dir.mkdir(parents=True, exist_ok=True)
    out = cfx_dir / f"{SHOT_NAME}_cfx.usda"

    flags = []
    if transforms_embedded:
        flags.append("        bool metalTransformsEmbedded = 1")
    if camera_embedded:
        flags.append("        bool metalCameraEmbedded = 1")
    flag_block = ""
    if flags:
        flag_block = "    customLayerData = {\n" + "\n".join(flags) + "\n    }\n"

    timing = ""
    if start is not None and end is not None:
        timing = f"    startTimeCode = {start}\n    endTimeCode = {end}\n"

    out.write_text(
        "#usda 1.0\n(\n"
        '    defaultPrim = "Shot"\n'
        + flag_block
        + "    subLayers = [\n"
        '        @../stage/' + SHOT_NAME + '_stage_layout.usda@\n'
        "    ]\n"
        + timing
        + ")\n\n"
        'over "Shot"\n{\n}\n'
    )
    return out


def write_cfx_contract(shot_dir, geo=None, overlay=None, deactivated=("rig", "mtl"),
                       transform_source_mtime=None, embed_transforms=True):
    """Write the CFX contract the way _write_dept_contract does."""
    cfx_dir = shot_dir / "publish" / "master" / "cfx"
    cfx_dir.mkdir(parents=True, exist_ok=True)
    entry = {
        "scope": "Characters",
        "deactivated": list(deactivated),
        "geo": str(geo) if geo else None,
        "groom": None,
    }
    if overlay:
        entry["transform_overlay"] = str(overlay).replace("\\", "/")
    if transform_source_mtime is not None:
        entry["transform_source_mtime"] = transform_source_mtime

    contract = {
        "shot": SHOT_NAME,
        "dept": "cfx",
        "built_at": "2026-08-04T10:00:00",
        "built_by": "tester",
        "embed_transforms": embed_transforms,
        "embed_camera": True,
        "cameras": {},
        "assets": {VARIANT_KEY: entry},
    }
    path = cfx_dir / f"{SHOT_NAME}_cfx_contract.json"
    path.write_text(json.dumps(contract, indent=4))
    return path


def write_shot_manifest(shot_dir, animation=None, transform_cache=None):
    master = shot_dir / "publish" / "master"
    master.mkdir(parents=True, exist_ok=True)
    entry = {"asset": VARIANT_KEY.split("_rig")[0], "variant": "AvA"}
    if animation:
        entry["animation"] = str(animation)
    if transform_cache:
        entry["transform_cache"] = str(transform_cache)
    path = master / "shot_manifest.json"
    path.write_text(json.dumps({"data": {VARIANT_KEY: entry}, "shot_name": SHOT_NAME}, indent=4))
    return path


def write_shot_pins(shot_dir, **sources):
    master = shot_dir / "publish" / "master"
    master.mkdir(parents=True, exist_ok=True)
    path = master / "shot_pins.json"
    path.write_text(json.dumps({"pins": {VARIANT_KEY: dict(sources)}}, indent=4))
    return path


def write_transforms_json(shot_dir, version="v003", frames=(FRAME_START, FRAME_END)):
    """Animation transform cache JSON as the anim release writes it."""
    out_dir = shot_dir / "publish" / "animation" / VARIANT_KEY / version
    out_dir.mkdir(parents=True, exist_ok=True)
    count = int(frames[1] - frames[0]) + 1
    path = out_dir / f"{VARIANT_KEY}_transforms.json"
    path.write_text(json.dumps({
        "start_frame": frames[0],
        "frame_rate": 24,
        "controls": {
            VARIANT_KEY: {
                "translate": {
                    "x": [float(i) for i in range(count)],
                    "y": [0.0] * count,
                    "z": [0.0] * count,
                }
            }
        },
    }))
    return path


def write_overlay(shot_dir, version="v003"):
    out_dir = shot_dir / "publish" / "master" / "xform" / VARIANT_KEY / version
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{VARIANT_KEY}_transform.usda"
    path.write_text(
        "#usda 1.0\n(\n"
        '    defaultPrim = "Shot"\n'
        f"    startTimeCode = {FRAME_START}\n"
        f"    endTimeCode = {FRAME_END}\n"
        ")\n\n"
        'over "Shot"\n{\n}\n'
    )
    return path


def anim_cache_path(shot_dir, version="v003"):
    return shot_dir / "publish" / "animation" / VARIANT_KEY / version / f"{VARIANT_KEY}_animation.usda"


def check(report, asset_index=0, name=None):
    """Return the named check dict from an asset row."""
    checks = report["assets"][asset_index]["checks"]
    for c in checks:
        if c["name"] == name:
            return c
    return None


@pytest.fixture()
def clean_shot(shot_dir):
    """A shot whose CFX master is fully up to date with the newest publish (v003)."""
    geo = anim_cache_path(shot_dir, "v003")
    tc = write_transforms_json(shot_dir, "v003")
    overlay = write_overlay(shot_dir, "v003")
    write_cfx_master(shot_dir)
    write_cfx_contract(shot_dir, geo=geo, overlay=overlay,
                       transform_source_mtime=tc.stat().st_mtime)
    write_shot_manifest(shot_dir, animation=geo, transform_cache=tc)
    return shot_dir


# ─── Path + version resolution ───────────────────────────────────────────────

class TestResolution:
    """The tool must look where the current pipeline actually writes."""

    def test_no_master_before_it_is_built(self, shot_dir):
        assert get_cfx_master_usd(shot_dir) is None

    def test_master_resolved_from_cfx_subfolder(self, shot_dir):
        expected = write_cfx_master(shot_dir)
        resolved = get_cfx_master_usd(shot_dir)
        assert resolved is not None
        assert str(expected) == str(resolved).replace("/", "\\") or \
               expected.as_posix() == resolved.replace("\\", "/")

    def test_legacy_combined_master_is_not_used(self, shot_dir):
        """publish/master/{shot}_master.usda has not been written since the
        manifest+contract refactor - finding it must not count as a CFX master."""
        legacy = shot_dir / "publish" / "master" / f"{SHOT_NAME}_master.usda"
        legacy.parent.mkdir(parents=True, exist_ok=True)
        legacy.write_text('#usda 1.0\n(\n    defaultPrim = "Shot"\n)\n')
        assert get_cfx_master_usd(shot_dir) is None

    def test_contract_and_pins_load(self, clean_shot):
        contract = load_cfx_contract(clean_shot)
        assert contract["dept"] == "cfx"
        assert VARIANT_KEY in contract["assets"]
        assert load_shot_pins(clean_shot) == {}
        write_shot_pins(clean_shot, animation="v001")
        assert load_shot_pins(clean_shot)[VARIANT_KEY]["animation"] == "v001"

    def test_latest_published_version(self, shot_dir):
        assert latest_published_anim_version(shot_dir, VARIANT_KEY) == "v003"
        assert latest_published_anim_version(shot_dir, "nope_rig") is None

    @pytest.mark.parametrize("path,expected", [
        ("Q:/x/publish/animation/charX_rig/v012/charX_animation.usda", "v012"),
        ("Q:\\x\\publish\\master\\xform\\charX_rig\\v007\\charX_transform.usda", "v007"),
        ("", None),
        (None, None),
    ])
    def test_version_from_path(self, path, expected):
        assert _version_from_path(path) == expected

    def test_version_num_orders_correctly(self):
        assert _version_num("v012") > _version_num("v009")
        assert _version_num("garbage") == -1

    def test_transform_json_comes_from_the_manifest(self, clean_shot):
        """The manifest records the exact path - no directory scanning, and keyed
        by variant key (charX_rig), not asset name."""
        resolved = get_asset_transform_json(clean_shot, VARIANT_KEY)
        assert resolved is not None
        assert resolved.endswith(f"{VARIANT_KEY}_transforms.json")
        assert get_asset_transform_json(clean_shot, "charOther_rig") is None


# ─── Embed handshake flags ───────────────────────────────────────────────────

class TestEmbedFlags:
    """metalTransformsEmbedded is the double-transform guard - it decides whether
    the JSON may be re-applied on top of what the master already composes."""

    def test_flags_read_from_custom_layer_data(self, shot_dir):
        master = write_cfx_master(shot_dir, transforms_embedded=True, camera_embedded=True)
        flags = read_master_embed_flags(master)
        assert flags == {"transforms": True, "camera": True}

    def test_absent_flags_read_as_not_embedded(self, shot_dir):
        """Conservative direction: a master built before the embed landed still
        gets the legacy re-apply rather than silently losing its placement."""
        master = write_cfx_master(shot_dir, transforms_embedded=False, camera_embedded=False)
        assert read_master_embed_flags(master) == {"transforms": False, "camera": False}

    def test_camera_only_embed(self, shot_dir):
        master = write_cfx_master(shot_dir, transforms_embedded=False, camera_embedded=True)
        flags = read_master_embed_flags(master)
        assert flags["camera"] is True
        assert flags["transforms"] is False


# ─── Frame range ─────────────────────────────────────────────────────────────

class TestFrameRange:
    def test_falls_back_to_stage_layout_when_master_has_none(self, shot_dir):
        """No dept rebuild passes time_meta, so the master authors no timeCodes -
        without this fallback Maya lands on a 0-0 timeline."""
        master = write_cfx_master(shot_dir)
        assert resolve_shot_frame_range(shot_dir, master) == (FRAME_START, FRAME_END)

    def test_master_own_range_wins_when_authored(self, shot_dir):
        master = write_cfx_master(shot_dir, start=900, end=950)
        assert resolve_shot_frame_range(shot_dir, master) == (900, 950)

    def test_cache_range_follows_one_sublayer_hop(self, shot_dir, tmp_path):
        """Published animation USDs are thin wrappers - the range lives in the
        release file they sublayer."""
        release = tmp_path / "release.usda"
        release.write_text(
            "#usda 1.0\n(\n"
            f"    startTimeCode = {FRAME_START}\n    endTimeCode = {FRAME_END}\n)\n"
            'def Scope "Shot" {}\n'
        )
        wrapper = tmp_path / "wrapper.usda"
        wrapper.write_text(
            "#usda 1.0\n(\n"
            f'    subLayers = [\n        @{release.name}@\n    ]\n)\n'
        )
        assert cache_frame_range(wrapper) == (FRAME_START, FRAME_END)


# ─── QC verdicts ─────────────────────────────────────────────────────────────

class TestQCVerdicts:

    def test_no_master_is_a_fail_with_an_actionable_message(self, shot_dir):
        report = run_cache_qc(shot_dir)
        assert report["status"] == QC_FAIL
        assert report["assets"] == []
        assert any("publish/master/cfx" in e for e in report["errors"])

    def test_clean_shot_passes(self, clean_shot):
        report = run_cache_qc(clean_shot)
        assert report["status"] == QC_PASS, [c for a in report["assets"] for c in a["checks"]]
        assert report["built_by"] == "tester"
        assert report["frame_range"] == (FRAME_START, FRAME_END)
        assert check(report, name="Cache present")["status"] == QC_PASS
        assert check(report, name="Master up to date")["status"] == QC_PASS
        assert check(report, name="Transform cache")["status"] == QC_PASS

    def test_stale_master_fails(self, shot_dir):
        """The master composes v001 while v003 is published - the CFX rebuild
        never ran, so downstream is still on the old cache."""
        geo = anim_cache_path(shot_dir, "v001")
        write_cfx_master(shot_dir)
        write_cfx_contract(shot_dir, geo=geo)
        write_shot_manifest(shot_dir, animation=geo)

        report = run_cache_qc(shot_dir)
        stale = check(report, name="Master up to date")
        assert report["status"] == QC_FAIL
        assert stale["status"] == QC_FAIL
        assert "v001" in stale["detail"] and "v003" in stale["detail"]

    def test_blocking_version_pin_fails(self, clean_shot):
        """A pin on an older version keeps a fresh publish out of the master -
        invisible in any viewport, so the report is the only place it shows."""
        write_shot_pins(clean_shot, animation="v001")
        report = run_cache_qc(clean_shot)
        pin = check(report, name="Version pin")
        assert pin["status"] == QC_FAIL
        assert "shot_pins.json" in pin["detail"]

    def test_pin_on_latest_version_is_only_informational(self, clean_shot):
        write_shot_pins(clean_shot, animation="v003")
        report = run_cache_qc(clean_shot)
        assert check(report, name="Version pin")["status"] == QC_INFO
        assert report["status"] == QC_PASS

    def test_missing_cache_fails(self, shot_dir):
        """Asset placed in layout, nothing published - downstream gets a static rig."""
        write_cfx_master(shot_dir)
        write_cfx_contract(shot_dir, geo=None)
        write_shot_manifest(shot_dir)

        report = run_cache_qc(shot_dir)
        present = check(report, name="Cache present")
        assert present["status"] == QC_FAIL
        assert "static rig" in present["detail"]

    def test_contract_pointing_at_a_missing_file_fails(self, shot_dir):
        write_cfx_master(shot_dir)
        write_cfx_contract(shot_dir, geo=shot_dir / "publish" / "animation" / VARIANT_KEY / "v009" / "gone.usda")
        write_shot_manifest(shot_dir)
        assert check(run_cache_qc(shot_dir), name="Cache present")["status"] == QC_FAIL

    def test_deactivated_geo_fails(self, clean_shot):
        write_cfx_contract(
            clean_shot,
            geo=anim_cache_path(clean_shot, "v003"),
            overlay=write_overlay(clean_shot, "v003"),
            deactivated=("rig", "mtl", "geo"),
        )
        scopes = check(run_cache_qc(clean_shot), name="Scopes active")
        assert scopes["status"] == QC_FAIL
        assert "invisible downstream" in scopes["detail"]

    def test_expected_deactivated_scopes_pass(self, clean_shot):
        assert check(run_cache_qc(clean_shot), name="Scopes active")["status"] == QC_PASS

    def test_unexpected_deactivated_scope_warns(self, clean_shot):
        write_cfx_contract(
            clean_shot,
            geo=anim_cache_path(clean_shot, "v003"),
            overlay=write_overlay(clean_shot, "v003"),
            deactivated=("rig", "mtl", "groom"),
        )
        scopes = check(run_cache_qc(clean_shot), name="Scopes active")
        assert scopes["status"] == QC_WARN
        assert "groom" in scopes["detail"]

    def test_overlay_version_mismatch_fails(self, shot_dir):
        """Placement baked from a different publish than the geometry."""
        write_cfx_master(shot_dir)
        tc = write_transforms_json(shot_dir, "v003")
        write_cfx_contract(
            shot_dir,
            geo=anim_cache_path(shot_dir, "v003"),
            overlay=write_overlay(shot_dir, "v001"),
        )
        write_shot_manifest(shot_dir, animation=anim_cache_path(shot_dir, "v003"), transform_cache=tc)

        transform = check(run_cache_qc(shot_dir), name="Transform cache")
        assert transform["status"] == QC_FAIL
        assert "different publishes" in transform["detail"]

    def test_missing_overlay_fails_when_a_cache_was_published(self, shot_dir):
        write_cfx_master(shot_dir)
        tc = write_transforms_json(shot_dir, "v003")
        write_cfx_contract(shot_dir, geo=anim_cache_path(shot_dir, "v003"), overlay=None)
        write_shot_manifest(shot_dir, animation=anim_cache_path(shot_dir, "v003"), transform_cache=tc)

        transform = check(run_cache_qc(shot_dir), name="Transform cache")
        assert transform["status"] == QC_FAIL
        assert "origin" in transform["detail"]

    def test_transforms_json_edited_after_the_bake_fails(self, clean_shot):
        tc = write_transforms_json(clean_shot, "v003")
        write_cfx_contract(
            clean_shot,
            geo=anim_cache_path(clean_shot, "v003"),
            overlay=write_overlay(clean_shot, "v003"),
            transform_source_mtime=tc.stat().st_mtime - 600,
        )
        transform = check(run_cache_qc(clean_shot), name="Transform cache")
        assert transform["status"] == QC_FAIL
        assert "stale placement" in transform["detail"]

    def test_no_transform_cache_is_informational(self, shot_dir):
        """Assets not animated on their global control publish no transforms.json."""
        write_cfx_master(shot_dir)
        write_cfx_contract(shot_dir, geo=anim_cache_path(shot_dir, "v003"))
        write_shot_manifest(shot_dir, animation=anim_cache_path(shot_dir, "v003"))

        report = run_cache_qc(shot_dir)
        assert check(report, name="Transform cache")["status"] == QC_INFO
        assert report["status"] == QC_PASS

    def test_unembedded_master_warns_about_downstream(self, shot_dir):
        """Without the embed the preview can re-apply the JSON, but downstream
        needs the Solaris HDA to do the same - the animator should know."""
        write_cfx_master(shot_dir, transforms_embedded=False)
        tc = write_transforms_json(shot_dir, "v003")
        write_cfx_contract(shot_dir, geo=anim_cache_path(shot_dir, "v003"))
        write_shot_manifest(shot_dir, animation=anim_cache_path(shot_dir, "v003"), transform_cache=tc)

        transform = check(run_cache_qc(shot_dir), name="Transform cache")
        assert transform["status"] == QC_WARN
        assert "stage-master HDA" in transform["detail"]

    def test_short_cache_fails_frame_coverage(self, shot_dir):
        """A cache that stops before the shot does makes downstream hold frames."""
        short = shot_dir / "publish" / "animation" / VARIANT_KEY / "v003" / "short.usda"
        short.write_text(
            "#usda 1.0\n(\n"
            f"    startTimeCode = {FRAME_START}\n"
            f"    endTimeCode = {FRAME_END - 20}\n)\n"
            'def Scope "Shot" {}\n'
        )
        write_cfx_master(shot_dir)
        write_cfx_contract(shot_dir, geo=short)
        write_shot_manifest(shot_dir, animation=short)

        coverage = check(run_cache_qc(shot_dir), name="Frame coverage")
        assert coverage["status"] == QC_FAIL
        assert "hold frames" in coverage["detail"]

    def test_full_length_cache_passes_frame_coverage(self, shot_dir):
        full = shot_dir / "publish" / "animation" / VARIANT_KEY / "v003" / "full.usda"
        full.write_text(
            "#usda 1.0\n(\n"
            f"    startTimeCode = {FRAME_START}\n    endTimeCode = {FRAME_END}\n)\n"
            'def Scope "Shot" {}\n'
        )
        write_cfx_master(shot_dir)
        write_cfx_contract(shot_dir, geo=full)
        write_shot_manifest(shot_dir, animation=full)

        assert check(run_cache_qc(shot_dir), name="Frame coverage")["status"] == QC_PASS

    def test_falls_back_to_manifest_assets_without_a_contract(self, shot_dir):
        write_cfx_master(shot_dir)
        write_shot_manifest(shot_dir, animation=anim_cache_path(shot_dir, "v003"))
        report = run_cache_qc(shot_dir)
        assert [a["asset"] for a in report["assets"]] == [VARIANT_KEY]
        assert any("contract" in e for e in report["errors"])


# ─── Legacy per-prim re-apply ────────────────────────────────────────────────

class TestLegacyTransformReapply:
    """Only reached on masters with no metalTransformsEmbedded flag."""

    def test_lands_on_the_reset_xform_stack_anchor(self, shot_dir):
        """The JSON holds world-space values, so they must land on the prim that
        anchors world space - resetXformStack discards ancestor transforms, so
        writing on the variant prim instead would have no effect."""
        tc = write_transforms_json(shot_dir, "v003")
        write_shot_manifest(shot_dir, transform_cache=tc)

        stage = Usd.Stage.CreateInMemory()
        UsdGeom.Scope.Define(stage, "/Shot")
        UsdGeom.Scope.Define(stage, "/Shot/Characters")
        variant = UsdGeom.Xform.Define(stage, f"/Shot/Characters/{VARIANT_KEY}")
        variant.AddTranslateOp().Set(Gf.Vec3d(500, 0, 0))          # layout placement
        geo = UsdGeom.Xform.Define(stage, f"/Shot/Characters/{VARIANT_KEY}/asset/geo")
        geo.SetResetXformStack(True)

        assert apply_transform_caches_to_master_stage(stage, shot_dir) == 1

        geo_ops = [
            op for op in geo.GetOrderedXformOps()
            if op.GetOpType() == UsdGeom.XformOp.TypeTranslate
        ]
        assert geo_ops, "the world-space anchor got no translate op"
        assert geo_ops[0].Get(Usd.TimeCode(FRAME_START + 10)) == Gf.Vec3d(10, 0, 0)
        # The layout placement on the variant prim must be left alone.
        assert variant.GetOrderedXformOps()[0].Get() == Gf.Vec3d(500, 0, 0)

    def test_reset_xform_stack_token_survives_the_new_op(self, shot_dir):
        """xformOpOrder is a value attr - the session layer wins outright, so the
        !resetXformStack! token has to be re-authored or the anchor is lost."""
        tc = write_transforms_json(shot_dir, "v003")
        write_shot_manifest(shot_dir, transform_cache=tc)

        stage = Usd.Stage.CreateInMemory()
        UsdGeom.Scope.Define(stage, "/Shot")
        UsdGeom.Scope.Define(stage, "/Shot/Characters")
        geo = UsdGeom.Xform.Define(stage, f"/Shot/Characters/{VARIANT_KEY}/geo")
        geo.SetResetXformStack(True)

        apply_transform_caches_to_master_stage(stage, shot_dir)

        order = list(geo.GetPrim().GetAttribute("xformOpOrder").Get() or [])
        assert order[0] == "!resetXformStack!", order
        assert "xformOp:translate" in order
        assert UsdGeom.Xformable(geo).GetResetXformStack() is True

    def test_falls_back_to_the_variant_prim_without_an_anchor(self, shot_dir):
        """Nothing in the subtree carries resetXformStack - the variant prim is
        the only xformable, so it takes the transform."""
        tc = write_transforms_json(shot_dir, "v003")
        write_shot_manifest(shot_dir, transform_cache=tc)

        stage = Usd.Stage.CreateInMemory()
        UsdGeom.Scope.Define(stage, "/Shot")
        UsdGeom.Scope.Define(stage, "/Shot/Characters")
        prim = UsdGeom.Xform.Define(stage, f"/Shot/Characters/{VARIANT_KEY}").GetPrim()

        applied = apply_transform_caches_to_master_stage(stage, shot_dir)
        assert applied == 1

        xformable = UsdGeom.Xformable(prim)
        translate_ops = [
            op for op in xformable.GetOrderedXformOps()
            if op.GetOpType() == UsdGeom.XformOp.TypeTranslate
        ]
        assert translate_ops, "no translate op was authored on the variant prim"
        assert translate_ops[0].Get(Usd.TimeCode(FRAME_START)) == Gf.Vec3d(0, 0, 0)
        assert translate_ops[0].Get(Usd.TimeCode(FRAME_START + 10)) == Gf.Vec3d(10, 0, 0)

    def test_assets_without_a_cache_are_skipped_quietly(self, shot_dir):
        write_shot_manifest(shot_dir)
        stage = Usd.Stage.CreateInMemory()
        UsdGeom.Scope.Define(stage, "/Shot")
        UsdGeom.Scope.Define(stage, "/Shot/Characters")
        UsdGeom.Xform.Define(stage, "/Shot/Characters/charNoCache_rig")
        assert apply_transform_caches_to_master_stage(stage, shot_dir) == 0


# ─── Translate precision + scale (moved from METAL test_transforms.py Phase 4) ──────────────────

class TestTransformCachePrecision:
    """
    Bug A: load_transform_data_to_usd_prim uses PrecisionFloat for translate.
           Float (~7 sig digits) loses sub-mm accuracy at coords > 1000 units.
    Bug B: scale data is silently dropped — no scale op is written.
    Fix: use PrecisionDouble for translate; add scale op handling.
    """

    def _prim(self, stage, path="/root"):
        return UsdGeom.Xform.Define(stage, path).GetPrim()

    def test_translate_op_uses_precision_double(self):
        """Translate op must be authored with PrecisionDouble.

        Float32 rounding is visible at VFX scene coordinates.
        """
        stage = Usd.Stage.CreateInMemory()
        prim = self._prim(stage)
        load_transform_data_to_usd_prim(
            prim, {"translate": {"x": [1000.001], "y": [0.0], "z": [0.0]}}, start_frame=1001.0
        )
        xformable = UsdGeom.Xformable(prim)
        translate_op = next(
            (o for o in xformable.GetOrderedXformOps()
             if o.GetOpType() == UsdGeom.XformOp.TypeTranslate),
            None,
        )
        assert translate_op is not None
        assert translate_op.GetPrecision() == UsdGeom.XformOp.PrecisionDouble, (
            "Translate op must use PrecisionDouble. "
            "Float32 rounds 1234.5678 to ~1234.568, losing sub-mm accuracy in VFX scenes."
        )

    def test_float32_precision_loss_is_demonstrable(self):
        """Baseline: show that float32 loses accuracy at large coords (motivates the fix).

        This test documents WHY PrecisionDouble is needed — it is not an xfail.
        A float32 op at x=1234567.89 rounds to the nearest float32, which differs
        from the original value by more than 0.1 units.
        """
        import struct
        original = 1234567.89
        float32_roundtrip = struct.unpack("f", struct.pack("f", original))[0]
        error = abs(float32_roundtrip - original)
        assert error > 0.01, (
            f"Expected float32 to lose >0.01 units at x={original}, "
            f"but error={error:.4f}. "
            "This confirms why PrecisionDouble is required for VFX scene coordinates."
        )

    def test_scale_op_written_when_scale_data_present(self):
        """Scale animation must not be silently dropped.

        Squash/stretch animation must survive the re-apply.
        """
        stage = Usd.Stage.CreateInMemory()
        prim = self._prim(stage)
        load_transform_data_to_usd_prim(
            prim,
            {
                "translate": {"x": [0.0], "y": [0.0], "z": [0.0]},
                "scale":     {"x": [2.0], "y": [0.5], "z": [1.0]},
            },
            start_frame=1001.0,
        )
        xformable = UsdGeom.Xformable(prim)
        scale_op = next(
            (o for o in xformable.GetOrderedXformOps()
             if o.GetOpType() == UsdGeom.XformOp.TypeScale),
            None,
        )
        assert scale_op is not None, (
            "Scale op must be created when scale data is present in control_data. "
            "Characters with squash/stretch lose scale animation silently today."
        )
        val = scale_op.Get(Usd.TimeCode(1001.0))
        assert abs(val[0] - 2.0) < 0.001, f"Scale X must be 2.0, got {val[0]}"
        assert abs(val[1] - 0.5) < 0.001, f"Scale Y must be 0.5, got {val[1]}"

    def test_translate_op_created(self):
        """Regression guard: translate op must always be created (current behaviour)."""
        stage = Usd.Stage.CreateInMemory()
        prim = self._prim(stage)
        load_transform_data_to_usd_prim(
            prim, {"translate": {"x": [1.0, 2.0], "y": [0.0, 0.0], "z": [0.0, 0.0]}},
            start_frame=1001.0,
        )
        xformable = UsdGeom.Xformable(prim)
        assert any(
            o.GetOpType() == UsdGeom.XformOp.TypeTranslate
            for o in xformable.GetOrderedXformOps()
        ), "Translate op must be created"

    def test_rotate_op_created_when_rotate_data_present(self):
        """Regression guard: rotate op must be created (current behaviour)."""
        stage = Usd.Stage.CreateInMemory()
        prim = self._prim(stage)
        load_transform_data_to_usd_prim(
            prim,
            {
                "translate": {"x": [0.0], "y": [0.0], "z": [0.0]},
                "rotate":    {"x": [0.0], "y": [45.0], "z": [0.0]},
            },
            start_frame=1001.0,
        )
        xformable = UsdGeom.Xformable(prim)
        rotate_op = next(
            (o for o in xformable.GetOrderedXformOps()
             if o.GetOpType() == UsdGeom.XformOp.TypeRotateXYZ),
            None,
        )
        assert rotate_op is not None
        val = rotate_op.Get(Usd.TimeCode(1001.0))
        assert abs(val[1] - 45.0) < 0.001, f"Rotate Y must be 45.0, got {val[1]}"

    def test_time_samples_start_at_given_start_frame(self):
        """Time samples must begin at start_frame, not at frame 0."""
        stage = Usd.Stage.CreateInMemory()
        prim = self._prim(stage)
        load_transform_data_to_usd_prim(
            prim,
            {"translate": {"x": [10.0, 20.0, 30.0], "y": [0, 0, 0], "z": [0, 0, 0]}},
            start_frame=1001.0,
        )
        xformable = UsdGeom.Xformable(prim)
        translate_op = next(
            o for o in xformable.GetOrderedXformOps()
            if o.GetOpType() == UsdGeom.XformOp.TypeTranslate
        )
        samples = translate_op.GetTimeSamples()
        assert 1001.0 in samples, f"Samples must include 1001.0, got {sorted(samples)}"
        assert 0.0 not in samples, "Samples must NOT start at frame 0"

    def test_third_frame_value_correct(self):
        """Frame 1003 must be the third value (index 2) in the translate list."""
        stage = Usd.Stage.CreateInMemory()
        prim = self._prim(stage)
        load_transform_data_to_usd_prim(
            prim,
            {"translate": {"x": [10.0, 20.0, 30.0], "y": [0, 0, 0], "z": [0, 0, 0]}},
            start_frame=1001.0,
        )
        xformable = UsdGeom.Xformable(prim)
        translate_op = next(
            o for o in xformable.GetOrderedXformOps()
            if o.GetOpType() == UsdGeom.XformOp.TypeTranslate
        )
        val = translate_op.Get(Usd.TimeCode(1003.0))
        assert abs(val[0] - 30.0) < 0.001, f"Frame 1003 translate X must be 30.0, got {val[0]}"

    def test_empty_translate_data_returns_false(self):
        """No op created when translate lists are empty."""
        stage = Usd.Stage.CreateInMemory()
        prim = self._prim(stage)
        result = load_transform_data_to_usd_prim(prim, {"translate": {}}, start_frame=1001.0)
        assert result is False, "Must return False when no translate data provided"

    def test_pads_short_axis_list_to_match_longest(self):
        """Shorter axis lists must be padded with the last value to match the longest."""
        stage = Usd.Stage.CreateInMemory()
        prim = self._prim(stage)
        load_transform_data_to_usd_prim(
            prim,
            {"translate": {"x": [1.0, 2.0, 3.0], "y": [5.0], "z": [0.0]}},
            start_frame=1001.0,
        )
        xformable = UsdGeom.Xformable(prim)
        translate_op = next(
            o for o in xformable.GetOrderedXformOps()
            if o.GetOpType() == UsdGeom.XformOp.TypeTranslate
        )
        # Y at frame 1003 should be padded to 5.0 (last value)
        val = translate_op.Get(Usd.TimeCode(1003.0))
        assert abs(val[1] - 5.0) < 0.001, f"Padded Y at frame 1003 must be 5.0, got {val[1]}"


# ─── Read-only guard: the QC stage must not be able to modify the publish ────

class TestReadOnlyGuard:
    """The proxy shape opens the CFX master as the stage ROOT layer, so the default
    edit target is the published file itself. lock_stage_for_qc has to neutralise
    that before anything - artist or tool - authors an opinion."""

    def _open(self, shot_dir):
        from pxr import Usd
        master = write_cfx_master(shot_dir)
        write_cfx_contract(shot_dir, geo=anim_cache_path(shot_dir, "v003"))
        # Usd.Stage.Open(file) reproduces what mayaUsdProxyShape.filePath does:
        # the published master becomes the root layer.
        return master, Usd.Stage.Open(str(master))

    def test_edit_target_is_the_published_master_before_locking(self, shot_dir):
        """Documents the risk this guard exists for."""
        master, stage = self._open(shot_dir)
        assert stage.GetEditTarget().GetLayer() == stage.GetRootLayer()
        assert stage.GetRootLayer().realPath.replace("/", "\\").lower() == str(master).lower()

    def test_lock_redirects_edits_to_the_session_layer(self, shot_dir):
        master, stage = self._open(shot_dir)
        lock_stage_for_qc(stage, shot_dir)
        assert stage.GetEditTarget().GetLayer() == stage.GetSessionLayer()

    def test_published_layers_refuse_edits(self, shot_dir):
        master, stage = self._open(shot_dir)
        locked = lock_stage_for_qc(stage, shot_dir)
        assert locked, "expected the master (and stage_layout) to be locked"
        for layer in stage.GetUsedLayers():
            if layer == stage.GetSessionLayer() or layer.anonymous:
                continue
            assert layer.permissionToEdit is False, layer.identifier
            assert layer.permissionToSave is False, layer.identifier

    def test_hiding_a_prim_does_not_dirty_the_master(self, shot_dir):
        """The failure mode reported from production: an accidental Outliner hide
        being authored into the CFX master."""
        from pxr import UsdGeom
        master, stage = self._open(shot_dir)
        before = Path(master).read_bytes()
        lock_stage_for_qc(stage, shot_dir)

        prim = stage.GetPrimAtPath(f"/Shot/Characters/{VARIANT_KEY}")
        assert prim and prim.IsValid()
        UsdGeom.Imageable(prim).CreateVisibilityAttr(UsdGeom.Tokens.invisible)

        assert stage.GetRootLayer().dirty is False, "the published master was modified"
        assert stage.GetSessionLayer().GetPrimAtPath(
            f"/Shot/Characters/{VARIANT_KEY}"
        ) is not None, "the edit did not land in the session layer"
        # The opinion still composes, so the artist sees the hide take effect.
        assert UsdGeom.Imageable(prim).GetVisibilityAttr().Get() == UsdGeom.Tokens.invisible
        assert Path(master).read_bytes() == before

    def test_moving_a_prim_does_not_dirty_the_master(self, shot_dir):
        from pxr import Gf, UsdGeom
        master, stage = self._open(shot_dir)
        lock_stage_for_qc(stage, shot_dir)

        prim = stage.GetPrimAtPath(f"/Shot/Characters/{VARIANT_KEY}")
        # The layout already authors a translate op; dragging the manipulator
        # sets that existing op rather than adding a new one.
        translate_op = UsdGeom.Xformable(prim).GetOrderedXformOps()[0]
        translate_op.Set(Gf.Vec3d(999, 0, 0))

        assert stage.GetRootLayer().dirty is False
        assert stage.GetSessionLayer().dirty is True

    def test_asset_side_layers_stay_writable(self, shot_dir, tmp_path):
        """Asset publishes arrive by reference and other Maya tools edit them in the
        same session, so the lock is scoped to the shot's publish/ tree."""
        asset_master = (tmp_path / "Assets" / ASSET_NAME / "publish" / "master"
                        / f"{ASSET_NAME}_{VARIANT}_master.usda")
        asset_master.parent.mkdir(parents=True, exist_ok=True)
        asset_master.write_text(
            "#usda 1.0\n(\n"
            f'    defaultPrim = "{ASSET_NAME}"\n)\n'
            f'def Xform "{ASSET_NAME}"\n{{\n    def Scope "geo" {{}}\n}}\n'
        )
        master, stage = self._open(shot_dir)
        assert any(
            not layer.anonymous and "Assets" in (layer.realPath or "")
            for layer in stage.GetUsedLayers()
        ), "the asset master reference did not resolve - assertion would be vacuous"
        lock_stage_for_qc(stage, shot_dir)

        shot_publish = str(shot_dir / "publish")
        for layer in stage.GetUsedLayers():
            if layer.anonymous or layer == stage.GetSessionLayer():
                continue
            if not layer.realPath.replace("/", "\\").lower().startswith(shot_publish.lower()):
                assert layer.permissionToEdit is True, \
                    f"asset-side layer should stay writable: {layer.identifier}"

    def test_unlock_is_available_as_an_escape_hatch(self, shot_dir):
        master, stage = self._open(shot_dir)
        lock_stage_for_qc(stage, shot_dir)
        unlocked = unlock_stage_layers(stage, shot_dir)
        assert unlocked
        assert stage.GetRootLayer().permissionToEdit is True
