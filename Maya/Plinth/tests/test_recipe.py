import pytest

from daily_pipeline.core import recipe

ALL = [recipe.WIREFRAME, recipe.WIRE_ON_SHADED, recipe.SHADED, recipe.TEXTURED, recipe.LIT]


def test_each_recipe_frame_is_shot_once_per_mode_in_order():
    shots = recipe.shot_list([1001, 1002], ALL, None, 1)
    assert shots == [(1001, m) for m in ALL] + [(1002, m) for m in ALL]


def test_frames_outside_the_recipe_keep_the_default_look():
    shots = recipe.shot_list([1001, 1002, 1003], [recipe.WIREFRAME, recipe.LIT], {1002}, 1)
    assert shots == [(1001, recipe.DEFAULT_MODE), (1002, recipe.WIREFRAME),
                     (1002, recipe.LIT), (1003, recipe.DEFAULT_MODE)]


def test_each_mode_can_hold_for_several_frames():
    shots = recipe.shot_list([1001], [recipe.WIREFRAME, recipe.SHADED], None, 3)
    assert shots == [(1001, recipe.WIREFRAME)] * 3 + [(1001, recipe.SHADED)] * 3


def test_a_recipe_needs_a_mode_and_a_positive_hold():
    with pytest.raises(ValueError):
        recipe.shot_list([1001], [], None, 1)
    with pytest.raises(ValueError):
        recipe.shot_list([1001], [recipe.SHADED], None, 0)


def test_a_recipe_frame_must_be_in_the_daily():
    with pytest.raises(ValueError, match="1500"):
        recipe.shot_list([1001, 1002], [recipe.SHADED], {1500}, 1)


def test_unknown_modes_are_refused():
    with pytest.raises(ValueError, match="sketchy"):
        recipe.shot_list([1001], ["sketchy"], None, 1)


def test_every_mode_has_a_label_and_viewport_settings():
    for mode in recipe.MODES:
        assert recipe.label(mode)
        settings = recipe.viewport_settings(mode)
        assert settings["displayAppearance"] in ("wireframe", "smoothShaded")


def test_the_default_mode_is_the_look_dailies_always_had():
    assert recipe.viewport_settings(recipe.DEFAULT_MODE) == {
        "displayAppearance": "smoothShaded", "wireframeOnShaded": False,
        "displayTextures": True, "displayLights": "default", "shadows": False}


def test_recipe_round_trips_through_its_saved_form():
    saved = recipe.Recipe(enabled=True, modes=(recipe.LIT, recipe.WIREFRAME), hold=2,
                          apply_to=recipe.APPLY_FRAMES, frames="1001, 1010")
    assert recipe.Recipe.from_json(saved.to_json()) == saved


def test_a_damaged_saved_recipe_falls_back_to_the_default():
    assert recipe.Recipe.from_json("not json") == recipe.Recipe()
    assert recipe.Recipe.from_json('{"modes": ["sketchy"], "hold": -4}') == recipe.Recipe()


def test_recipe_summary_for_the_slate():
    assert recipe.summary([recipe.WIREFRAME, recipe.LIT], 5) == "Recipe Wireframe > Lit on 5 frames"
    assert recipe.summary([recipe.SHADED], 1) == "Recipe Smooth Shaded on 1 frame"
