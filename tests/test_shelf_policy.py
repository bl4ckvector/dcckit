import json

from common_utils import shelf_policy as sp


def test_department_to_shelf_mapping(monkeypatch):
    monkeypatch.delenv("DCCKIT_SHELF_POLICY", raising=False)
    assert sp.shelf_tools_for("rig") == ("RigX",)
    assert sp.shelf_tools_for("model") == ("QubeX",)
    assert sp.shelf_tools_for("matchMove") == ("LayX", "AnimX")  # case-insensitive
    assert sp.shelf_tools_for("comp") == ()  # a department with no pipeline shelf


def test_no_department_shows_every_shelf(monkeypatch):
    monkeypatch.delenv("DCCKIT_SHELF_POLICY", raising=False)
    assert set(sp.shelf_tools_for(None)) == {"RigX", "QubeX", "LayX", "AnimX"}
    assert set(sp.shelf_tools_for("")) == {"RigX", "QubeX", "LayX", "AnimX"}


def test_shelves_to_remove_is_the_complement(monkeypatch):
    monkeypatch.delenv("DCCKIT_SHELF_POLICY", raising=False)
    # a rig session should not carry the modelling/layout/anim shelves
    assert set(sp.shelves_to_remove("rig")) == {"qubeX", "layX", "animX"}


def test_config_file_overrides_defaults(monkeypatch, tmp_path):
    cfg = tmp_path / "policy.json"
    cfg.write_text(json.dumps({
        "shelves": {"FxX": "fxX"},
        "departments": {"fx": ["FxX"]},
    }))
    monkeypatch.setenv("DCCKIT_SHELF_POLICY", str(cfg))
    assert sp.shelf_tools_for("fx") == ("FxX",)
    assert sp.pipeline_shelves() == {"FxX": "fxX"}


def test_bad_config_falls_back_to_defaults(monkeypatch, tmp_path):
    cfg = tmp_path / "broken.json"
    cfg.write_text("{not json")
    monkeypatch.setenv("DCCKIT_SHELF_POLICY", str(cfg))
    assert sp.shelf_tools_for("rig") == ("RigX",)


def test_remove_disallowed_is_a_noop_in_batch(fake_maya):
    # fake cmds.about(batch=True) -> remove_shelf returns early, nothing removed.
    assert sp.remove_disallowed_shelves("rig", cmds=fake_maya.cmds, mel=fake_maya.mel) == []
