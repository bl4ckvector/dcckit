import pytest

from daily_pipeline.core import frames


def test_single_frames_and_ranges_are_merged_sorted_and_unique():
    assert frames.parse_frame_spec("1010, 1001-1003 1002") == [1001, 1002, 1003, 1010]


def test_a_stepped_range_keeps_its_last_frame():
    assert frames.parse_frame_spec("1001-1010x4") == [1001, 1005, 1009, 1010]


def test_negative_frames_parse():
    assert frames.parse_frame_spec("-2--1, 0") == [-2, -1, 0]


@pytest.mark.parametrize("spec", ["", "   ", "abc", "10-5", "1-10x0", "1-10x-2", "1,,x"])
def test_bad_specs_raise_with_the_offending_token(spec):
    with pytest.raises(ValueError):
        frames.parse_frame_spec(spec)


def test_interval_frames_always_include_the_end():
    assert frames.interval_frames(1, 33, 16) == [1, 17, 33]
    assert frames.interval_frames(1, 40, 16) == [1, 17, 33, 40]


def test_interval_frames_reject_a_bad_step_or_range():
    with pytest.raises(ValueError):
        frames.interval_frames(1, 10, 0)
    with pytest.raises(ValueError):
        frames.interval_frames(10, 1, 2)


def test_turntable_frames_are_the_frames_per_turn_from_the_start():
    # what the artist typed is what the timeline and the daily show
    assert frames.turntable_frames(1001, 10) == list(range(1001, 1011))


def test_turntable_keys_span_the_whole_turn_inclusive():
    # 0 degrees on the first frame, 360 on the last: 10 frames -> 1001 and 1010
    assert frames.turntable_keys(1001, 10) == (1001, 1010)


@pytest.mark.parametrize("count", [0, 1])
def test_a_turn_needs_two_frames(count):
    with pytest.raises(ValueError):
        frames.turntable_frames(1, count)
    with pytest.raises(ValueError):
        frames.turntable_keys(1, count)


def test_range_label_is_first_to_last():
    assert frames.range_label([1005, 1001, 1010]) == "1001-1010"
    assert frames.range_label([7]) == "7-7"


def test_compact_label_collapses_runs():
    assert frames.compact_label([1, 2, 3, 5, 7, 8]) == "1-3, 5, 7-8"
    assert frames.compact_label([]) == ""


def test_fps_from_maya_time_unit():
    assert frames.fps_from_time_unit("film") == 24.0
    assert frames.fps_from_time_unit("pal") == 25.0
    assert frames.fps_from_time_unit("23.976fps") == pytest.approx(23.976)
    assert frames.fps_from_time_unit("unknownUnit") == 24.0


# ---- poses: camera angles keyed on the Plinth rig, each held for a while ----

def test_a_pose_rig_spans_every_pose_and_the_last_hold():
    assert frames.rig_span(None, [1001, 1025, 1049], 24) == (1001, 1072)


def test_a_turntable_alone_spans_its_turn():
    # the camera's rest key sits on the first turn frame
    assert frames.rig_span((1001, 1120), [1001], 24) == (1001, 1120)


def test_poses_after_a_turntable_extend_it():
    assert frames.rig_span((1001, 1120), [1001, 1121, 1145], 24) == (1001, 1168)


def test_a_rig_with_nothing_keyed_has_no_span():
    assert frames.rig_span(None, [], 24) is None


def test_fractional_keys_round_out_to_whole_frames():
    assert frames.rig_span(None, [1000.5, 1010.2], 10) == (1000, 1020)


def test_the_next_pose_follows_the_turntable():
    assert frames.next_pose_frame((1001, 1120), [1001], 24) == 1121


def test_the_next_pose_follows_the_last_hold():
    assert frames.next_pose_frame((1001, 1120), [1001, 1121], 24) == 1145
    assert frames.next_pose_frame(None, [1001, 1025], 24) == 1049


def test_the_next_pose_needs_something_to_follow():
    with pytest.raises(ValueError):
        frames.next_pose_frame(None, [], 24)


def test_a_pose_hold_is_at_least_one_frame():
    with pytest.raises(ValueError):
        frames.rig_span(None, [1001], 0)


def test_a_short_turn_is_not_stretched_by_the_rest_pose():
    # the rest key is part of the turn, not a pose: it gets no hold
    assert frames.rig_span((1001, 1012), [1001], 24) == (1001, 1012)
    assert frames.next_pose_frame((1001, 1012), [1001], 24) == 1013
    assert frames.rig_span((1001, 1012), [1001, 1013], 24) == (1001, 1036)
