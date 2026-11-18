"""
rigx_liveAnnotator.py
--------------------------------------------------------------------
Live Attribute Annotator.

Creates an in-viewport, scalable text annotation that live-links to a
selected object's Channel Box attributes. The annotation is drawn by a
small custom API 2.0 locator plugin (scalableAnnotation) that is
generated and loaded on demand.

Entry point:
    show_live_annotator_tool()   -> builds/loads the plugin, opens the UI
"""

import os
from functools import partial

import maya.cmds as cmds


# ==========================================
# 1. THE CUSTOM PLUGIN
# ==========================================

PLUGIN_NAME = "scalableLiveAnnotation.py"

# The API 2.0 plugin code (draw-override locator that renders scalable text).
PLUGIN_CODE = """import maya.api.OpenMaya as om
import maya.api.OpenMayaUI as omui
import maya.api.OpenMayaRender as omr

def maya_useNewAPI(): pass

class DrawData(om.MUserData):
    def __init__(self):
        super(DrawData, self).__init__(False)
        self.text = ""
        self.textSize = 14
        # FIX: Reverted to MColor, which setColor() strictly requires
        self.color = om.MColor([1.0, 1.0, 0.0, 1.0])

class ScalableAnnoNode(omui.MPxLocatorNode):
    # Bumped ID to 0x0008777B so Maya ignores the broken cached version
    id = om.MTypeId(0x0008777B)
    drawDbClassification = "drawdb/geometry/scalableAnno"
    drawRegistrantId = "ScalableAnnoNodePlugin"

    aText = om.MObject()
    aTextSize = om.MObject()
    aColor = om.MObject()

    @classmethod
    def creator(cls):
        return ScalableAnnoNode()

    @classmethod
    def initialize(cls):
        fnTyped = om.MFnTypedAttribute()
        fnNum = om.MFnNumericAttribute()
        fnString = om.MFnStringData()

        cls.aText = fnTyped.create("text", "txt", om.MFnData.kString, fnString.create("Initializing..."))
        fnTyped.storable = True
        om.MPxNode.addAttribute(cls.aText)

        cls.aTextSize = fnNum.create("textSize", "tsz", om.MFnNumericData.kInt, 14)
        fnNum.keyable = True
        fnNum.setMin(5)
        fnNum.setMax(500)
        om.MPxNode.addAttribute(cls.aTextSize)

        cls.aColor = fnNum.createColor("color", "clr")
        fnNum.default = (1.0, 1.0, 0.0)
        fnNum.keyable = True
        om.MPxNode.addAttribute(cls.aColor)

class ScalableAnnoDrawOverride(omr.MPxDrawOverride):
    @classmethod
    def creator(cls, obj):
        return ScalableAnnoDrawOverride(obj)

    def __init__(self, obj):
        super(ScalableAnnoDrawOverride, self).__init__(obj, None, False)

    def supportedDrawAPIs(self):
        return omr.MRenderer.kAllDevices

    def isBounded(self, objPath, cameraPath):
        return False

    def boundingBox(self, objPath, cameraPath):
        return om.MBoundingBox(om.MPoint(-1,-1,-1), om.MPoint(1,1,1))

    def disableInternalBoundingBox(self, objPath):
        return True

    def prepareForDraw(self, objPath, cameraPath, frameContext, oldData):
        node = objPath.node()
        fnNode = om.MFnDependencyNode(node)

        data = DrawData()
        data.text = fnNode.findPlug("text", True).asString()
        data.textSize = fnNode.findPlug("textSize", True).asInt()

        colorPlug = fnNode.findPlug("color", True)

        # Pull values and format strictly into an MColor object
        r = colorPlug.child(0).asFloat()
        g = colorPlug.child(1).asFloat()
        b = colorPlug.child(2).asFloat()
        data.color = om.MColor([r, g, b, 1.0])

        return data

    def hasUIDrawables(self):
        return True

    def addUIDrawables(self, objPath, drawManager, frameContext, data):
        if not isinstance(data, DrawData):
            return
        drawManager.beginDrawable()
        drawManager.setColor(data.color) # Strictly requires om.MColor
        drawManager.setFontSize(data.textSize)
        drawManager.text(om.MPoint(0, 0, 0), data.text, omr.MUIDrawManager.kCenter)
        drawManager.endDrawable()

def initializePlugin(plugin):
    pluginFn = om.MFnPlugin(plugin, "Custom Scalable Anno", "1.2", "Any")
    try:
        pluginFn.registerNode("scalableAnnotation", ScalableAnnoNode.id, ScalableAnnoNode.creator, ScalableAnnoNode.initialize, om.MPxNode.kLocatorNode, ScalableAnnoNode.drawDbClassification)
    except Exception as e:
        import maya.OpenMaya as om1
        om1.MGlobal.displayError(f"Failed to register node: {e}")
    try:
        omr.MDrawRegistry.registerDrawOverrideCreator(ScalableAnnoNode.drawDbClassification, ScalableAnnoNode.drawRegistrantId, ScalableAnnoDrawOverride.creator)
    except Exception as e:
        pass

def uninitializePlugin(plugin):
    pluginFn = om.MFnPlugin(plugin)
    try:
        omr.MDrawRegistry.deregisterDrawOverrideCreator(ScalableAnnoNode.drawDbClassification, ScalableAnnoNode.drawRegistrantId)
    except: pass
    try:
        pluginFn.deregisterNode(ScalableAnnoNode.id)
    except: pass
"""


def _ensure_plugin_loaded():
    """Generate the plugin file (if needed) and (re)load it in Maya."""
    plugin_dir = os.path.join(cmds.internalVar(userAppDir=True), "scripts")
    plugin_path = os.path.join(plugin_dir, PLUGIN_NAME)

    # Force unload any stale/broken version currently held in memory.
    if cmds.pluginInfo(PLUGIN_NAME, query=True, loaded=True):
        nodes = cmds.ls(type="scalableAnnotation")
        if nodes:
            cmds.delete(nodes)

        cmds.flushUndo()
        try:
            cmds.unloadPlugin(PLUGIN_NAME, force=True)
        except Exception as e:
            print(f"Warning: Could not unload old plugin: {e}")

    # Write the plugin file.
    if not os.path.exists(plugin_dir):
        os.makedirs(plugin_dir)

    with open(plugin_path, "w") as f:
        f.write(PLUGIN_CODE)

    if not cmds.pluginInfo(PLUGIN_NAME, query=True, loaded=True):
        cmds.loadPlugin(plugin_path)


# ==========================================
# 2. THE UI SYSTEM
# ==========================================

class LiveAttributeAnnotatorUI(object):
    def __init__(self):
        self.window_name = "LiveAttrAnnotatorUI"
        self.current_anno_transform = None
        self.build_ui()

    def build_ui(self):
        if cmds.window(self.window_name, exists=True):
            cmds.deleteUI(self.window_name)

        self.window = cmds.window(self.window_name, title="Custom Live Annotator", widthHeight=(320, 260))
        cmds.columnLayout(adjustableColumn=True, rowSpacing=10, columnAttach=('both', 15))

        cmds.separator(height=5, style='none')
        cmds.text(label="1. Select object  2. Highlight Channel Box attrs", align='center')
        cmds.separator(height=5, style='in')

        # Action Button
        cmds.button(label="Create Scalable Live Annotation", command=self.create_annotation, height=35, backgroundColor=(0.2, 0.6, 0.8))

        self.fontsize_slider = cmds.intSliderGrp(
            label="Font Size",
            field=True,
            minValue=8, maxValue=120, value=24, step=1,
            changeCommand=self.update_properties,
            dragCommand=self.update_properties
        )

        cmds.separator(height=5, style='none')

        # Color Presets
        cmds.text(label="Quick Colors:", align='left')
        cmds.rowColumnLayout(numberOfColumns=7, columnSpacing=[(i, 4) for i in range(1, 8)])
        cmds.button(label="", width=30, height=20, bgc=(1, 0, 0), command=lambda x: self.set_preset_color(1.0, 0.0, 0.0))
        cmds.button(label="", width=30, height=20, bgc=(0, 1, 0), command=lambda x: self.set_preset_color(0.0, 1.0, 0.0))
        cmds.button(label="", width=30, height=20, bgc=(0, 0, 1), command=lambda x: self.set_preset_color(0.0, 0.5, 1.0))
        cmds.button(label="", width=30, height=20, bgc=(1, 1, 0), command=lambda x: self.set_preset_color(1.0, 1.0, 0.0))
        cmds.button(label="", width=30, height=20, bgc=(0, 1, 1), command=lambda x: self.set_preset_color(0.0, 1.0, 1.0))
        cmds.button(label="", width=30, height=20, bgc=(1, 0, 1), command=lambda x: self.set_preset_color(1.0, 0.0, 1.0))
        cmds.button(label="", width=30, height=20, bgc=(1, 1, 1), command=lambda x: self.set_preset_color(1.0, 1.0, 1.0))
        cmds.setParent('..')

        # Custom Color Picker
        self.color_picker = cmds.colorSliderGrp(
            label="Custom Color",
            rgb=(1.0, 1.0, 0.0),
            changeCommand=self.update_properties,
            dragCommand=self.update_properties
        )

        cmds.showWindow(self.window)

    def set_preset_color(self, r, g, b):
        cmds.colorSliderGrp(self.color_picker, edit=True, rgb=(r, g, b))
        self.update_properties()

    def get_target_annotations(self):
        sel = cmds.ls(selection=True)
        valid_annos = []

        for obj in sel:
            shapes = cmds.listRelatives(obj, shapes=True, type='scalableAnnotation') or []
            if shapes or cmds.nodeType(obj) == 'scalableAnnotation':
                valid_annos.append(obj if not shapes else shapes[0])

        if valid_annos:
            return [cmds.listRelatives(s, parent=True)[0] for s in valid_annos]
        elif self.current_anno_transform and cmds.objExists(self.current_anno_transform):
            return [self.current_anno_transform]

        return []

    def update_properties(self, *args):
        targets = self.get_target_annotations()
        if not targets:
            return

        fontsize = cmds.intSliderGrp(self.fontsize_slider, q=True, value=True)
        color_val = cmds.colorSliderGrp(self.color_picker, q=True, rgbValue=True)

        for transform in targets:
            shapes = cmds.listRelatives(transform, shapes=True, type='scalableAnnotation')
            if shapes:
                shape = shapes[0]
                cmds.setAttr(f"{shape}.textSize", fontsize)
                cmds.setAttr(f"{shape}.color", color_val[0], color_val[1], color_val[2], type="double3")

    def update_anno_text(self, obj, attrs, anno_shape, *args):
        if not cmds.objExists(obj) or not cmds.objExists(anno_shape):
            return

        anno_text = f"{obj}\n" + "-" * 15 + "\n"
        for attr in attrs:
            try:
                val = cmds.getAttr(f"{obj}.{attr}")
                if isinstance(val, float):
                    anno_text += f"{attr} : {val:.3f}\n"
                else:
                    anno_text += f"{attr} : {val}\n"
            except Exception:
                pass

        cmds.setAttr(f"{anno_shape}.text", anno_text, type="string")

    def create_annotation(self, *args):
        sel = cmds.ls(selection=True)
        if not sel:
            cmds.warning("Please select an object.")
            return

        obj = sel[0]
        attrs = cmds.channelBox("mainChannelBox", q=True, selectedMainAttributes=True)

        if not attrs:
            cmds.warning("Please highlight at least one attribute in the Channel Box.")
            return

        # 1. Create our CUSTOM annotation node
        transform = cmds.createNode("transform", name=f"{obj}_LiveAnno")
        anno_shape = cmds.createNode("scalableAnnotation", parent=transform, name=f"{transform}Shape")
        self.current_anno_transform = transform

        # Offset it slightly above the object
        obj_pos = cmds.xform(obj, q=True, ws=True, t=True)
        cmds.xform(transform, ws=True, t=(obj_pos[0], obj_pos[1] + 2.0, obj_pos[2]))

        # 2. Build the live link using scriptJobs
        update_cb = partial(self.update_anno_text, obj, attrs, anno_shape)
        update_cb()

        for attr in attrs:
            cmds.scriptJob(attributeChange=[f"{obj}.{attr}", update_cb], killWithScene=True)

        # 3. Apply the UI's current font size and color
        self.update_properties()

        cmds.select(obj)
        print(f"Scalable Live Annotation created for {obj}.")


def show_live_annotator_tool():
    """Load the annotation plugin and open the Live Annotator UI."""
    _ensure_plugin_loaded()
    return LiveAttributeAnnotatorUI()


if __name__ == "__main__":
    show_live_annotator_tool()
