"""stage_builder tests — the parts that decide whether an assembly gets built
twice.

stage_builder runs inside Maya, but every DCC import is lazy, so a stub
`maya.cmds` is enough to exercise the stage lookup and the work-layer reader.
The USD reading is real.

Regression these cover
----------------------
A work layer is file-backed and outlives the scene that wrote it. Reopening (or
starting a new scene in the same folder) leaves a populated .usda on disk with no
proxy shape in the Maya scene. The tool used to report an empty assembly there,
so the artist re-added props that were already placed and the stage composed both
sets — every prop twice, with a `1` suffix on the second copy.
"""

import sys
import types

import pytest

from assembly_pipeline.tools import stage_builder

WORK_LAYER = """#usda 1.0
(
    defaultPrim = "envColosseum"
)

def Xform "envColosseum"
{{
    def Scope "geo"
    {{
        def Xform "propChair" (
            instanceable = true
            prepend references = @{chair}@</propChair>
            variants = {{
                string modelVariant = "AvA"
            }}
        )
        {{
            double3 xformOp:translate = (1, 2, 3)
            uniform token[] xformOpOrder = ["xformOp:translate"]
        }}

        def Xform "propTable" (
            instanceable = true
            prepend references = @{table}@</propTable>
            variants = {{
                string modelVariant = "AvA"
            }}
        )
        {{
        }}
    }}
}}
"""


class FakeScene:
    """Just enough of maya.cmds for the stage lookup."""

    def __init__(self, scene_name):
        self.scene_name = str(scene_name)
        # full DAG path -> filePath attribute value
        self.proxy_shapes = {}

    # -- helpers ----------------------------------------------------------
    def add_proxy_shape(self, transform, file_path):
        dag = f"|{transform}|{transform}Shape"
        self.proxy_shapes[dag] = str(file_path)
        return dag

    def _transform_of(self, dag):
        return dag.strip("|").split("|")[0]

    # -- cmds surface -----------------------------------------------------
    def file(self, query=False, sceneName=False, **_):
        return self.scene_name

    def objExists(self, name):
        return any(
            self._transform_of(dag) == name or dag.split("|")[-1] == name
            for dag in self.proxy_shapes
        )

    def listRelatives(self, name, shapes=False, fullPath=False, **_):
        found = [
            dag for dag in self.proxy_shapes if self._transform_of(dag) == name
        ]
        return found or None

    def nodeType(self, node):
        return (
            stage_builder.PROXY_SHAPE_TYPE
            if node in self.proxy_shapes
            else "transform"
        )

    def ls(self, *args, **kwargs):
        if kwargs.get("type") == stage_builder.PROXY_SHAPE_TYPE:
            return list(self.proxy_shapes)
        return [args[0]] if args else []

    def getAttr(self, attribute):
        node, _, _ = attribute.rpartition(".")
        return self.proxy_shapes.get(node, "")


@pytest.fixture
def maya_scene(show, monkeypatch, tmp_path):
    """A saved Maya scene in the artist's work area, with no stage in it yet."""
    scene_dir = tmp_path / "work" / "scInprogress"
    scene_dir.mkdir(parents=True)
    scene = FakeScene(scene_dir / "envColosseum_env_v001.ma")

    module = types.ModuleType("maya.cmds")
    for name in (
        "file", "objExists", "listRelatives", "nodeType", "ls", "getAttr",
    ):
        setattr(module, name, getattr(scene, name))

    maya_module = types.ModuleType("maya")
    maya_module.cmds = module
    monkeypatch.setitem(sys.modules, "maya", maya_module)
    monkeypatch.setitem(sys.modules, "maya.cmds", module)

    scene.work_layer = scene_dir / "envColosseum_assembly.usda"
    return scene


def _write_work_layer(scene, show):
    scene.work_layer.write_text(
        WORK_LAYER.format(
            chair=str(show.masters["propChair"]).replace("\\", "/"),
            table=str(show.masters["propTable"]).replace("\\", "/"),
        ),
        encoding="utf-8",
    )
    return scene.work_layer


def test_pending_elements_are_reported_when_no_stage_is_live(maya_scene, show):
    """The empty-assembly lie that caused the double-add."""
    _write_work_layer(maya_scene, show)

    pending = stage_builder.pending_layer_elements("envColosseum")

    assert [element.prim_name for element in pending] == ["propChair", "propTable"]
    assert pending[0].model_variant == "AvA"
    assert pending[0].translate == (1.0, 2.0, 3.0)


def test_no_pending_elements_without_a_work_layer(maya_scene, show):
    assert stage_builder.pending_layer_elements("envColosseum") == []


def test_no_pending_elements_once_a_stage_is_live(maya_scene, show):
    """With a stage in the scene the stage is the truth, not the file."""
    _write_work_layer(maya_scene, show)
    maya_scene.add_proxy_shape("envColosseum_assembly_stage", maya_scene.work_layer)

    assert stage_builder.pending_layer_elements("envColosseum") == []


def test_find_stage_shape_matches_a_renamed_transform_by_its_layer(maya_scene, show):
    """A stage whose transform was renamed is still that asset's stage.

    Missing it would create a second proxy shape over the same work layer, and
    every prim in the assembly would render twice.
    """
    _write_work_layer(maya_scene, show)
    dag = maya_scene.add_proxy_shape("someone_renamed_this", maya_scene.work_layer)

    assert stage_builder.find_stage_shape("envColosseum") == dag


def test_find_stage_shape_ignores_another_assets_stage(maya_scene, show):
    _write_work_layer(maya_scene, show)
    maya_scene.add_proxy_shape(
        "envOther_assembly_stage", maya_scene.work_layer.parent / "envOther_assembly.usda"
    )

    assert stage_builder.find_stage_shape("envColosseum") is None


class FreshlyCreatedShape:
    """maya.cmds as it behaves right after createNode made a proxy shape.

    createNode names a shape's auto-created parent by stripping a trailing
    "Shape", so the transform is already called `<asset>_assembly_stage`.
    Re-parenting the shape under that same transform is what Maya refuses.
    """

    def __init__(self, transform="envColosseum_assembly_stage"):
        self.transform = f"|{transform}"
        self.shape = f"{self.transform}|{transform}Shape"
        self.parent_calls = []
        self.deleted = []

    def listRelatives(self, name, parent=False, shapes=False, fullPath=False, **_):
        if parent:
            return [self.transform] if name.endswith("Shape") else None
        if shapes:
            return [self.shape] if name in (self.transform, self.transform.strip("|")) else None
        return None

    def nodeType(self, node):
        return stage_builder.PROXY_SHAPE_TYPE if node == self.shape else "transform"

    def objExists(self, name):
        return name in (self.transform, self.transform.strip("|"), self.shape)

    def ls(self, *args, **kwargs):
        if not args:
            return []
        if kwargs.get("type") == "transform":
            return [self.transform] if self.objExists(args[0]) else []
        return [self.shape if args[0].endswith("Shape") else args[0]]

    def parent(self, *args, **kwargs):
        self.parent_calls.append((args, kwargs))
        raise RuntimeError("Maya command error")

    def delete(self, node):
        self.deleted.append(node)


@pytest.fixture
def fresh_shape(monkeypatch):
    scene = FreshlyCreatedShape()

    module = types.ModuleType("maya.cmds")
    for name in ("listRelatives", "nodeType", "objExists", "ls", "parent", "delete"):
        setattr(module, name, getattr(scene, name))

    maya_module = types.ModuleType("maya")
    maya_module.cmds = module
    monkeypatch.setitem(sys.modules, "maya", maya_module)
    monkeypatch.setitem(sys.modules, "maya.cmds", module)
    return scene


def test_shape_whose_parent_is_already_named_correctly_is_left_alone(fresh_shape):
    """The blank-scene failure: 'Could not create the USD stage: Maya command error'.

    Maya's auto-named transform already carries the wanted name, so objExists()
    reported it as taken and the shape was re-parented under its own parent.
    Maya warns and then errors, so no stage was ever created and nothing could
    be added to the assembly.
    """
    homed = stage_builder._home_shape_under(
        "envColosseum_assembly_stageShape", "envColosseum_assembly_stage"
    )

    assert homed == fresh_shape.shape
    assert fresh_shape.parent_calls == []
    assert fresh_shape.deleted == []


# ---------------------------------------------------------------------------
# Where the work layer goes
# ---------------------------------------------------------------------------
#
# The work layer is EnvX's scratch: it is rewritten on every edit. Landing it in
# a release folder put a second .usda beside the released `{asset}_env.usda`,
# METAL's publish picked the alphabetically-first of the two, and `_assembly`
# beats `_env`. Three envColosseum publishes wrapped the work layer -- absolute
# UNC references instead of the release's relative ones -- and because
# `env_variant_publishes` looks for `{asset}_env.usda` BY NAME, the env asset
# master was never built. Nothing failed at publish time; the env simply could
# not be gathered into a shot.


def _scene_at(monkeypatch, scene_path):
    """Point a stub maya.cmds at a saved scene and nothing else."""
    module = types.ModuleType("maya.cmds")
    module.file = lambda query=False, sceneName=False, **_: str(scene_path)

    maya_module = types.ModuleType("maya")
    maya_module.cmds = module
    monkeypatch.setitem(sys.modules, "maya", maya_module)
    monkeypatch.setitem(sys.modules, "maya.cmds", module)


def test_work_layer_sits_beside_a_scene_in_the_work_area(monkeypatch, tmp_path):
    """The normal case, unchanged."""
    scene_dir = tmp_path / "env" / "maya" / "srikanth_p"
    _scene_at(monkeypatch, scene_dir / "envColosseum_env_v003.ma")

    assert stage_builder.assembly_layer_path("envColosseum") == (
        scene_dir / "envColosseum_assembly.usda"
    )


def test_work_layer_never_lands_in_a_release_folder(monkeypatch, tmp_path):
    """The regression: the released scene is opened straight out of release/."""
    job = tmp_path / "Assets" / "envColosseum" / "env"
    release = job / "release" / "AvA" / "v001"
    _scene_at(monkeypatch, release / "envColosseum_env.ma")
    monkeypatch.setenv("JOB_PATH", str(job))
    monkeypatch.setenv("USERNAME", "srikanth_p")

    layer = stage_builder.assembly_layer_path("envColosseum")

    assert not stage_builder._is_protected(layer.parent), (
        f"work layer would be written into a release folder: {layer}"
    )
    assert layer == job / "maya" / "srikanth_p" / "envColosseum_assembly.usda"


def test_work_layer_never_lands_in_a_publish_folder(monkeypatch, tmp_path):
    """publish/ is as immutable as release/ -- same rule, same reason."""
    job = tmp_path / "Assets" / "envColosseum" / "env"
    _scene_at(
        monkeypatch,
        job.parent / "publish" / "env" / "AvA" / "v005" / "envColosseum_env.ma",
    )
    monkeypatch.setenv("JOB_PATH", str(job))
    monkeypatch.setenv("USERNAME", "srikanth_p")

    layer = stage_builder.assembly_layer_path("envColosseum")

    assert not stage_builder._is_protected(layer.parent)


def test_a_released_scene_with_no_job_path_says_why(monkeypatch, tmp_path):
    """Refusing is right; refusing with the unsaved-scene message is not."""
    release = tmp_path / "env" / "release" / "AvA" / "v001"
    _scene_at(monkeypatch, release / "envColosseum_env.ma")
    monkeypatch.delenv("JOB_PATH", raising=False)

    with pytest.raises(stage_builder.StageError) as excinfo:
        stage_builder.assembly_layer_path("envColosseum")

    assert "released folder" in str(excinfo.value)


def test_an_unsaved_scene_still_falls_back_to_the_work_area(monkeypatch, tmp_path):
    """Pre-existing behaviour, kept."""
    job = tmp_path / "Assets" / "envColosseum" / "env"
    _scene_at(monkeypatch, "")
    monkeypatch.setenv("JOB_PATH", str(job))
    monkeypatch.setenv("USERNAME", "srikanth_p")

    assert stage_builder.assembly_layer_path("envColosseum") == (
        job / "maya" / "srikanth_p" / "envColosseum_assembly.usda"
    )


def test_an_unsaved_scene_with_no_job_path_still_says_unsaved(monkeypatch):
    _scene_at(monkeypatch, "")
    monkeypatch.delenv("JOB_PATH", raising=False)

    with pytest.raises(stage_builder.StageError) as excinfo:
        stage_builder.assembly_layer_path("envColosseum")

    assert "unsaved" in str(excinfo.value)


def test_a_folder_merely_named_like_a_release_is_not_protected(tmp_path):
    """`release` must match a path COMPONENT, not a substring of one."""
    assert not stage_builder._is_protected(tmp_path / "prerelease_tests" / "maya")
    assert stage_builder._is_protected(tmp_path / "env" / "release" / "AvA")
