from daily_pipeline.core import naming


def test_playblast_path_sits_in_the_daily_folder():
    path = naming.playblast_path("C:/job/maya/scene/arjun/modelDailies/assetDaily",
                                 "charHero_model_v003", "assetDaily", "turntable")
    assert path == ("C:/job/maya/scene/arjun/modelDailies/assetDaily/"
                    "charHero_model_v003_assetDaily_turntable_playblast.mp4")


def test_playblast_path_for_an_unsaved_scene():
    path = naming.playblast_path("C:/tmp/", "", "assetDaily", "frames")
    assert path == "C:/tmp/untitled_assetDaily_frames_playblast.mp4"


def test_description_carries_mode_frames_and_lens():
    text = naming.daily_description("Teeth pass", "turntable", [1001, 1002, 1003],
                                    "cam | 50mm | f/8 | focus 120.0cm")
    assert text == ("Teeth pass | Turntable 1001-1003 (3f) | "
                    "cam | 50mm | f/8 | focus 120.0cm")


def test_description_for_custom_frames_lists_them():
    text = naming.daily_description("", "frames", [1001, 1010, 1011], "")
    assert text == "Frames 1001, 1010-1011 (3f)"


def test_rig_mode_names_what_the_rig_shoots():
    assert naming.rig_mode(has_turn=True, poses=0) == naming.MODE_TURNTABLE
    assert naming.rig_mode(has_turn=True, poses=3) == naming.MODE_TURNTABLE_POSES
    assert naming.rig_mode(has_turn=False, poses=3) == naming.MODE_POSES


def test_a_pose_daily_describes_its_range_and_pose_count():
    text = naming.daily_description("", naming.MODE_POSES, list(range(1001, 1073)), "", poses=3)
    assert text == "Poses 1001-1072 (72f, 3 poses)"
    text = naming.daily_description("", naming.MODE_TURNTABLE_POSES, list(range(1001, 1145)), "",
                                    poses=1)
    assert text == "Turntable + Poses 1001-1144 (144f, 1 pose)"
