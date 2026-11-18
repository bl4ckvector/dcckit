"""Shared fixtures — build a miniature show on disk so the core can be tested
without Maya, without a Q: mount, and without the real production layout.
"""

import sys
from pathlib import Path

import pytest

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))


MASTER_TEMPLATE = """#usda 1.0
(
    metersPerUnit = 0.01
    upAxis = "Y"
    defaultPrim = "{asset}"
)

def Xform "{asset}" (
    variants = {{
        string modelVariant = "{first_variant}"
        string lookdevVariant = "{first_variant}"
    }}
    prepend variantSets = ["modelVariant", "lookdevVariant"]
)
{{
    variantSet "modelVariant" = {{
{model_variants}
    }}
    variantSet "lookdevVariant" = {{
{lookdev_variants}
    }}
}}
"""


def _variant_blocks(variants) -> str:
    return "\n".join(
        f'        "{variant}" {{\n            def Scope "geo"\n            {{\n            }}\n        }}'
        for variant in variants
    )


def _write_master(assets_path: Path, asset: str, variants, lookdev_variants=None) -> Path:
    """Write a master declaring both variant sets.

    `lookdev_variants` defaults to just the first model variant, which is the
    common single-look asset. Pass an explicit tuple to model an asset whose
    looks are authored against several model variants (XvY = model X, look Y).
    """
    lookdev_variants = lookdev_variants or (variants[0],)
    master = assets_path / asset / "publish" / "master" / f"{asset}_master.usda"
    master.parent.mkdir(parents=True, exist_ok=True)
    master.write_text(
        MASTER_TEMPLATE.format(
            asset=asset,
            first_variant=variants[0],
            model_variants=_variant_blocks(variants),
            lookdev_variants=_variant_blocks(lookdev_variants),
        ),
        encoding="utf-8",
    )
    return master


ENV_MASTER_TEMPLATE = """#usda 1.0
(
    defaultPrim = "{asset}"
)

def Xform "{asset}" (
    kind = "assembly"
    variants = {{
        string modelVariant = "{first_variant}"
    }}
    prepend variantSets = ["modelVariant"]
)
{{
    variantSet "modelVariant" = {{
{model_variants}
    }}
}}
"""


def _write_env_master(assets_path: Path, asset: str, variants=("AvA",)) -> Path:
    """An env asset's master, as METAL's build_env_asset_master writes it.

    The `kind = "assembly"` on the root is what marks this an assembly rather
    than a component, and is the only thing distinguishing a nested env from a
    prop at placement time.
    """
    master = assets_path / asset / "publish" / "master" / f"{asset}_master.usda"
    master.parent.mkdir(parents=True, exist_ok=True)
    master.write_text(
        ENV_MASTER_TEMPLATE.format(
            asset=asset,
            first_variant=variants[0],
            model_variants=_variant_blocks(variants),
        ),
        encoding="utf-8",
    )
    return master


@pytest.fixture
def env_master(show):
    """A published nested env (envWing) available for placement inside another env."""
    return _write_env_master(show.assets_path, "envWing")


@pytest.fixture
def show(tmp_path):
    """A minimal show: Assets/ with three published props and one env asset.

    Returns an object exposing .assets_path plus helpers.
    """
    assets_path = tmp_path / "Production" / "Assets"
    assets_path.mkdir(parents=True)

    # (model variants, lookdev variants). propJug carries looks authored against
    # two different model variants so the XvY pairing rule has something real to
    # resolve; propChair has three models but only an A look, which is the case
    # where pairing must decline rather than guess.
    published = {
        "propChair": (("AvA", "BvA", "CvA"), None),
        "propTable": (("AvA",), None),
        "propJug": (("AvA", "BvA"), ("AvA", "AvB", "BvA")),
        "charHero": (("AvA",), None),
    }
    masters = {
        asset: _write_master(assets_path, asset, variants, lookdevs)
        for asset, (variants, lookdevs) in published.items()
    }

    # A prop that exists as a folder but was never published — must not be listed.
    (assets_path / "propUnpublished" / "model" / "work").mkdir(parents=True)

    # The env asset being assembled. No master; it is the assembly target.
    (assets_path / "envColosseum" / "env").mkdir(parents=True)

    # A released model thumbnail for propChair so thumbnail lookup has something.
    thumb_dir = assets_path / "propChair" / "model" / "release" / "AvA" / "v002"
    thumb_dir.mkdir(parents=True)
    (thumb_dir / "thumbnail.jpg").write_bytes(b"\xff\xd8\xff\xd9")

    class Show:
        pass

    show_obj = Show()
    show_obj.root = tmp_path
    show_obj.assets_path = assets_path
    show_obj.masters = masters
    show_obj.env_asset = "envColosseum"
    return show_obj
