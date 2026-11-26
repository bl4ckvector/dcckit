"""The rig-vs-model check reads the published model's geometry names from both
the nested DepartmentMetadata["model"] block (METAL and TARS today) and the old
flat block (MAYA-452/453). Before this, a nested record gave [] and the check
compared nothing."""
import json

import pytest

from anim_pipeline.utils import animx_rig_model_validation as v

NAMES = ["body", "eyeL"]


@pytest.mark.parametrize("record, expected", [
    ({"DepartmentMetadata": {"model": {"geometryNames": NAMES}}}, NAMES),
    ({"DepartmentMetadata": {"geometryNames": NAMES}}, NAMES),
    ({"model": {"geometryNames": NAMES}}, NAMES),
    ({"DepartmentMetadata": {"rig": {"sets": ["a"]}}}, []),
    ({"DepartmentMetadata": "broken"}, []),
    ({}, []),
])
def test_geometry_names_from_either_shape(record, expected):
    assert v._get_geometry_names(record) == expected


def test_published_geometry_names_from_a_nested_tars_record(tmp_path, monkeypatch):
    version = tmp_path / "Production" / "Assets" / "charBoar" / "publish" / "model" / "AvA" / "v002"
    version.mkdir(parents=True)
    (version / "metadata.json").write_text(json.dumps(
        {"DepartmentMetadata": {"model": {"geometryNames": NAMES}}}))
    (version.parent / "v001").mkdir()
    monkeypatch.setenv("PRODUCTION_PATH", str(tmp_path / "Production"))
    assert v.get_published_geometry_names("charBoar") == NAMES
