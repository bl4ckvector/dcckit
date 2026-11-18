"""A minimal stand-in for ``hou``: only what seqr.houdini touches.

It is not a Houdini simulator. Each fake method records or returns exactly what
the code under test needs, so a test that passes here proves the orchestration
(order, arguments, error paths), and ``tests/hython_itest.py`` proves Houdini
agrees.
"""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace


class FakeRel:
    def __init__(self, targets):
        self.targets = targets

    def GetTargets(self):  # noqa: N802
        return list(self.targets)


class FakePrim:
    def __init__(self, path: str, type_name: str, camera: str | None = None) -> None:
        self.path, self.type_name, self.camera = path, type_name, camera

    def GetRelationship(self, name):  # noqa: N802
        return FakeRel([self.camera] if (name == "camera" and self.camera) else [])

    def IsValid(self):  # noqa: N802
        return True

    def GetTypeName(self):  # noqa: N802
        return self.type_name

    def GetPath(self):  # noqa: N802
        return self.path

    def __bool__(self):
        return True


class FakeStage:
    def __init__(self, prims: dict, camera: str | None = "/Shot/Cameras/cam") -> None:
        """prims: path -> type. RenderSettings prims point at ``camera``."""
        self.prims = {p: FakePrim(p, t, camera if t == "RenderSettings" else None) for p, t in prims.items()}

    def GetPrimAtPath(self, path):  # noqa: N802
        return self.prims.get(path)

    def Traverse(self):  # noqa: N802
        return list(self.prims.values())


class FakeParm:
    def __init__(self, node, name):
        self.node, self.name = node, name

    def set(self, value):
        self.node.values[self.name] = value

    def eval(self):
        return self.node.values.get(self.name)

    def evalAsString(self):  # noqa: N802
        return str(self.node.values.get(self.name, ""))


class FakeNode:
    def __init__(self, name, path, category="lop", type_name="null", stage=None,
                 parms=None, inputs=None, hou=None):
        self._name, self._path, self.category = name, path, category
        self.type_name, self._stage, self.hou = type_name, stage, hou
        self.values = dict(parms or {})
        self._inputs = inputs or []
        self.destroyed = False
        self.cooked = 0

    def name(self):
        return self._name

    def path(self):
        return self._path

    def type(self):
        return SimpleNamespace(category=lambda: self.category, name=lambda: self.type_name)

    def parm(self, name):
        return FakeParm(self, name) if name in self.values or self.type_name == "usd" else None

    def parmTuple(self, name):  # noqa: N802
        return self.parm(name)

    def evalParm(self, name):  # noqa: N802
        return self.values[name]

    def stage(self):
        return self._stage

    def errors(self):
        return []

    def inputs(self):
        return self._inputs

    def cook(self, force=False):
        self.cooked += 1

    def destroy(self):
        self.destroyed = True

    # USD ROP behaviour
    def render(self, frame_range=None, verbose=False):
        self.hou.rendered.append((self.values.get("loppath"), frame_range))
        out = Path(self.values["lopoutput"])
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text("#usda 1.0\n")


class FakeHou:
    def __init__(self, nodes=None, ui=False):
        self.context = {}
        self.installed, self.loaded, self.rendered, self.frames = [], [], [], []
        self.nodes = nodes or []
        self.ui = ui
        self.playbar_range = None
        self.hip_path = "untitled.hip"
        self.rops = []
        hou = self
        self.hda = SimpleNamespace(installFile=lambda p, **kw: hou.installed.append(p))
        self.hipFile = SimpleNamespace(load=self._load, path=lambda: hou.hip_path)
        self.playbar = SimpleNamespace(
            setFrameRange=lambda a, b: setattr(hou, "playbar_range", (a, b)),
            setPlaybackRange=lambda a, b: None)

    def _load(self, path, suppress_save_prompt=False, ignore_load_warnings=False):
        self.loaded.append(path)
        self.hip_path = path

    def contextOption(self, name):  # noqa: N802
        return self.context.get(name)

    def setContextOption(self, name, value):  # noqa: N802
        self.context[name] = value

    def lopNodeTypeCategory(self):  # noqa: N802
        return "lop"

    def isUIAvailable(self):  # noqa: N802
        return self.ui

    def setFrame(self, frame):  # noqa: N802
        self.frames.append(frame)

    def applicationVersionString(self):  # noqa: N802
        return "20.5.522"

    def node(self, path):
        if path == "/":
            return SimpleNamespace(allSubChildren=lambda: list(self.nodes))
        if path == "/out":
            def create(type_name, name):
                rop = FakeNode(name, f"/out/{name}", "rop", type_name, hou=self)
                self.rops.append(rop)
                return rop
            return SimpleNamespace(createNode=create)
        if path == "/stage":
            display = next((n for n in self.nodes if n.values.get("_display")), None)
            return SimpleNamespace(displayNode=lambda: display)
        return None
