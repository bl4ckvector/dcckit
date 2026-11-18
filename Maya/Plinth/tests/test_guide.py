from daily_pipeline.core import guide


def test_the_guide_ships_where_the_info_button_looks():
    path = guide.path()
    assert path.name == "index.html"
    assert path.parent.name == "docs"
    assert path.is_file(), f"Plinth's info button opens {path}, which is missing"


def test_the_guide_has_its_screenshots():
    images = guide.path().parent / "images"
    assert (images / "tab_rig.png").is_file()
