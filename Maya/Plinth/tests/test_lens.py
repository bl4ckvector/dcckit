import math

import pytest

from daily_pipeline.core import lens


def test_plane_size_matches_the_camera_frustum_at_the_focus_distance():
    # 35mm full aperture (1.417 x 0.945 in) at 50mm, 200 units away
    width, height = lens.plane_size(200.0, 50.0, 1.417, 0.945)
    assert width == pytest.approx(200.0 * 1.417 * 25.4 / 50.0)
    assert height == pytest.approx(200.0 * 0.945 * 25.4 / 50.0)


def test_plane_size_rejects_a_zero_focal_length():
    with pytest.raises(ValueError):
        lens.plane_size(100.0, 0.0, 1.417, 0.945)


FULL_FRAME_MM = 36.0
HD = 16.0 / 9.0


def test_orbit_distance_is_the_tightest_fit_for_the_whole_turn():
    box = (-20, 0, -15, 20, 180, 15)
    d = lens.orbit_distance(box, 50.0, FULL_FRAME_MM, HD, elevation_deg=10.0, margin=1.0)
    assert lens.orbit_fits(box, d * 1.001, 50.0, FULL_FRAME_MM, HD, 10.0, 1.0)
    assert not lens.orbit_fits(box, d * 0.98, 50.0, FULL_FRAME_MM, HD, 10.0, 1.0)


def test_an_off_origin_asset_needs_more_distance_than_a_centred_one():
    centred = (-20, 0, -15, 20, 180, 15)
    shifted = (80, 0, -65, 120, 180, -35)
    near = lens.orbit_distance(centred, 50.0, FULL_FRAME_MM, HD, 10.0, 1.0)
    far = lens.orbit_distance(shifted, 50.0, FULL_FRAME_MM, HD, 10.0, 1.0)
    assert far > near
    assert lens.orbit_fits(shifted, far * 1.001, 50.0, FULL_FRAME_MM, HD, 10.0, 1.0)


def test_margin_pads_the_fit():
    box = (-20, 0, -15, 20, 180, 15)
    tight = lens.orbit_distance(box, 50.0, FULL_FRAME_MM, HD, 10.0, 1.0)
    padded = lens.orbit_distance(box, 50.0, FULL_FRAME_MM, HD, 10.0, 1.2)
    assert padded > tight
    # padded: everything sits inside the inner 1/1.2 of the frame
    assert lens.orbit_fits(box, padded * 1.001, 50.0, FULL_FRAME_MM, HD, 10.0, 1.2)


def test_a_longer_lens_backs_the_camera_off():
    box = (-20, 0, -15, 20, 180, 15)
    assert (lens.orbit_distance(box, 85.0, FULL_FRAME_MM, HD, 10.0, 1.1)
            > lens.orbit_distance(box, 35.0, FULL_FRAME_MM, HD, 10.0, 1.1))


def test_orbit_radius_of_a_centred_box_is_its_half_diagonal():
    assert lens.orbit_radius((-3, 0, -4, 3, 10, 4)) == pytest.approx(5.0)


def test_orbit_radius_of_an_off_origin_box_reaches_its_far_corner():
    # the turntable spins about the world Y axis, so the far corner sweeps the widest circle
    assert lens.orbit_radius((100, 0, -10, 120, 5, 10)) == pytest.approx(math.hypot(120, 10))


def test_orbit_position_puts_the_camera_above_and_behind_on_plus_z():
    y, z = lens.orbit_position(100.0, 30.0)
    assert y == pytest.approx(50.0)
    assert z == pytest.approx(100.0 * math.cos(math.radians(30.0)))


def test_focus_depth_is_measured_along_the_view_axis():
    # a target 10 off-axis still focuses at its depth, not its straight-line distance
    assert lens.focus_depth((0, 0, 0), (0, 0, -1), (10, 0, -50)) == pytest.approx(50.0)
    assert lens.focus_depth((0, 0, 0), (0, 0, -1), (0, 0, 5)) == pytest.approx(-5.0)


def test_bbox_center_spans_every_box():
    boxes = [(0, 0, 0, 1, 1, 1), (4, -2, 0, 6, 0, 2)]
    assert lens.bbox_center(boxes) == (3.0, -0.5, 1.0)
    assert lens.bbox_center([]) is None


def test_bbox_size():
    assert lens.bbox_size((0, -1, 2, 4, 3, 5)) == (4.0, 4.0, 3.0)


def test_camera_info_is_plain_ascii_for_the_burn_in():
    text = lens.camera_info("TT_cam", 50.0, 5.6, 123.456, "cm")
    assert text == "TT_cam | 50mm | f/5.6 | focus 123.5cm"
    text.encode("ascii")


def test_camera_info_for_keyed_focus_does_not_claim_one_distance():
    assert lens.camera_info("cam", 50.0, 4.0, None, "cm") == "cam | 50mm | f/4 | focus keyed"


def test_camera_info_trims_whole_number_focal_and_fstop():
    assert lens.camera_info("cam", 35.5, 8.0, 10.0, "m") == "cam | 35.5mm | f/8 | focus 10.0m"


# a creature standing off to the side and up from the origin, deeper than wide
CREATURE = (60, 20, -90, 260, 220, 110)


def test_front_aim_is_the_box_centre_seen_from_the_front():
    assert lens.front_aim(CREATURE) == (160.0, 120.0)


def test_front_fit_holds_the_box_for_the_whole_turn():
    aim = lens.front_aim(CREATURE)
    d = lens.front_distance(CREATURE, 50.0, FULL_FRAME_MM, HD, 0.0, 1.0)
    assert lens.frame_overflow(CREATURE, d * 1.001, aim, 50.0, FULL_FRAME_MM, HD, 0.0, 1.0) == []


def test_front_fit_pulls_back_only_as_far_as_the_turn_needs():
    aim = lens.front_aim(CREATURE)
    d = lens.front_distance(CREATURE, 50.0, FULL_FRAME_MM, HD, 0.0, 1.0)
    # any closer and some angle of the turn loses part of the box
    assert lens.frame_overflow(CREATURE, d * 0.98, aim, 50.0, FULL_FRAME_MM, HD, 0.0, 1.0)


def test_front_fit_is_further_back_than_a_front_only_shot_of_a_deep_creature():
    aim = lens.front_aim(CREATURE)
    front_only = lens.fit_distance(CREATURE, aim, 50.0, FULL_FRAME_MM, HD, 0.0, 1.0, [0.0])
    assert lens.front_distance(CREATURE, 50.0, FULL_FRAME_MM, HD, 0.0, 1.0) > front_only


def test_whole_turn_fit_never_overflows():
    d = lens.orbit_distance(CREATURE, 50.0, FULL_FRAME_MM, HD, 10.0, 1.0)
    aim = (0.0, (CREATURE[1] + CREATURE[4]) * 0.5)
    assert lens.frame_overflow(CREATURE, d * 1.001, aim, 50.0, FULL_FRAME_MM, HD, 10.0, 1.0) == []
