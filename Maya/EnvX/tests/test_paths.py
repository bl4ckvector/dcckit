"""Tests for assembly_pipeline.core.paths."""

from pathlib import Path

from assembly_pipeline.core import paths


def test_master_usda_for(show):
    master = paths.master_usda_for(show.assets_path, "propChair")
    assert master == show.masters["propChair"]
    assert master.is_file()


def test_assembly_release_dir_layout(show):
    release_dir = paths.assembly_release_dir(show.assets_path, "envColosseum", "AvA")
    assert release_dir == show.assets_path / "envColosseum" / "env" / "release" / "AvA"


def test_assembly_file_names():
    assert paths.assembly_file_name("envColosseum") == "envColosseum_env.usda"
    assert paths.assembly_json_name("envColosseum") == "envColosseum_env.json"


def test_list_variants_empty_when_nothing_released(show):
    assert paths.list_variants(show.assets_path, "envColosseum") == []


def test_list_variants_excludes_master(show):
    root = paths.assembly_release_root(show.assets_path, "envColosseum")
    for name in ("AvA", "BvA", "master"):
        (root / name).mkdir(parents=True)
    assert paths.list_variants(show.assets_path, "envColosseum") == ["AvA", "BvA"]


def test_next_version_dir_starts_at_v001(tmp_path):
    version_dir = paths.next_version_dir(tmp_path / "AvA")
    assert version_dir.name == "v001"
    assert version_dir.is_dir()


def test_next_version_dir_increments(tmp_path):
    variant_dir = tmp_path / "AvA"
    for name in ("v001", "v002"):
        (variant_dir / name).mkdir(parents=True)
    assert paths.next_version_dir(variant_dir).name == "v003"


def test_next_version_dir_never_reuses_a_gap(tmp_path):
    """A deleted middle version must not be handed back — that would make a new
    release sort below already-published work."""
    variant_dir = tmp_path / "AvA"
    for name in ("v001", "v003"):
        (variant_dir / name).mkdir(parents=True)
    assert paths.next_version_dir(variant_dir).name == "v004"


def test_next_version_dir_ignores_non_version_folders(tmp_path):
    variant_dir = tmp_path / "AvA"
    (variant_dir / "v001").mkdir(parents=True)
    (variant_dir / "latest").mkdir()
    (variant_dir / "notes").mkdir()
    assert paths.next_version_dir(variant_dir).name == "v002"


def test_latest_version_dir_none_when_empty(tmp_path):
    assert paths.latest_version_dir(tmp_path / "missing") is None


def test_usd_relpath_matches_envx_depth(show):
    """From {asset}/env/release/{variant}/v001 up to Assets/ is five levels — the
    depth EnvX's released assemblies use."""
    version_dir = (
        show.assets_path / "envColosseum" / "env" / "release" / "AvA" / "v001"
    )
    rel = paths.usd_relpath(show.masters["propChair"], version_dir)
    assert rel == "../../../../../propChair/publish/master/propChair_master.usda"
    assert "\\" not in rel


def test_resolve_usd_relpath_round_trips(show):
    version_dir = (
        show.assets_path / "envColosseum" / "env" / "release" / "AvA" / "v001"
    )
    rel = paths.usd_relpath(show.masters["propChair"], version_dir)
    resolved = paths.resolve_usd_relpath(rel, version_dir)
    assert resolved == Path(str(show.masters["propChair"]))


# ---------------------------------------------------------------------------
# Mount-spelling mismatch (mapped drive vs UNC)
# ---------------------------------------------------------------------------

# Q: is a mapped drive to this share on the studio network. A path read back off
# a live Maya stage can arrive in either spelling.
_UNC_MASTER = r"\\zasbgrstr006\zfxstorage\METAL\projects\A-Lib\Production\Assets\propChair\publish\master\propChair_master.usda"
_DRIVE_ASSETS = r"Q:\METAL\projects\A-Lib\Production\Assets"


def test_rebase_onto_assets_converts_unc_to_mapped_drive():
    rebased = paths.rebase_onto_assets(_UNC_MASTER, _DRIVE_ASSETS)
    assert rebased == Path(
        r"Q:\METAL\projects\A-Lib\Production\Assets\propChair\publish\master\propChair_master.usda"
    )


def test_rebase_onto_assets_is_a_noop_when_already_rooted(show):
    master = show.masters["propChair"]
    assert paths.rebase_onto_assets(master, show.assets_path) == Path(str(master))


def test_rebase_onto_assets_without_assets_segment_returns_input():
    stray = r"D:\somewhere\else\propChair_master.usda"
    assert paths.rebase_onto_assets(stray, _DRIVE_ASSETS) == Path(stray)


def test_rebase_onto_assets_uses_the_rightmost_assets_segment():
    """A show root could itself contain a folder named Assets; the master's own
    Assets segment is the rightmost one."""
    nested = r"\\srv\share\Assets\projects\Show\Production\Assets\propChair\publish\master\propChair_master.usda"
    assert paths.rebase_onto_assets(nested, _DRIVE_ASSETS) == Path(
        r"Q:\METAL\projects\A-Lib\Production\Assets\propChair\publish\master\propChair_master.usda"
    )


def test_usd_relpath_raises_nothing_across_mounts():
    """The reported failure: os.path.relpath refuses across mounts. usd_relpath
    must degrade to an absolute reference rather than blocking a publish."""
    release_dir = r"Q:\METAL\projects\A-Lib\Production\Assets\envColosseum\env\release\AvA\v001"
    rel = paths.usd_relpath(_UNC_MASTER, release_dir)
    assert rel  # did not raise
    assert "\\" not in rel


def test_rebased_path_then_relpath_gives_the_envx_form():
    """Rebasing first restores the five-up relative reference EnvX writes."""
    release_dir = r"Q:\METAL\projects\A-Lib\Production\Assets\envColosseum\env\release\AvA\v001"
    rebased = paths.rebase_onto_assets(_UNC_MASTER, _DRIVE_ASSETS)
    assert paths.usd_relpath(rebased, release_dir) == (
        "../../../../../propChair/publish/master/propChair_master.usda"
    )


def test_resolve_usd_relpath_passes_absolute_through(show):
    absolute = str(show.masters["propTable"])
    assert paths.resolve_usd_relpath(absolute, show.assets_path) == Path(absolute)
