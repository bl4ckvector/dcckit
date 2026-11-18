"""RigX Spline Tool - build a spline-on-surface rig from a joint chain.

Workflow: pass a joint chain, then Build All runs, in order:
    spline on surface -> primary controls -> IK spline -> skin surface -> connect.
"""

from __future__ import annotations

# Maya imports
try:
    import maya.cmds as cmds
    import maya.OpenMayaUI as omui
    from shiboken2 import wrapInstance
    MAYA_AVAILABLE = True
except ImportError:
    MAYA_AVAILABLE = False
    print("Warning: Maya modules not available. This tool must be run within Maya.")

# Qt imports
from PySide2 import QtWidgets, QtCore

# Pipeline imports (theme + banner keep the tool consistent with other modules)
from rigging_pipeline.io.rigx_theme import THEME_STYLESHEET
from rigging_pipeline.io.rigx_ui_banner import Banner


def maya_main_window():
    """Return Maya's main window as a QWidget for parenting."""
    if not MAYA_AVAILABLE:
        return None
    ptr = omui.MQtUtil.mainWindow()
    if ptr is None:
        return None
    return wrapInstance(int(ptr), QtWidgets.QWidget)


# =========================================================
# Spline On Surface - core logic
# =========================================================
def add_surface_attributes(shape):
    """Add GlobalScale / Stretch / DefaultLength attrs on the surface shape."""
    if not cmds.attributeQuery("GlobalScale", n=shape, exists=True):
        cmds.addAttr(shape, ln="GlobalScale", at="double", min=0, max=1, dv=1, k=True)

    # Stretch DEFAULT = 1
    if not cmds.attributeQuery("Stretch", n=shape, exists=True):
        cmds.addAttr(shape, ln="Stretch", at="long", min=0, max=1, dv=1, k=True)

    if not cmds.attributeQuery("DefaultLength", n=shape, exists=True):
        cmds.addAttr(shape, ln="DefaultLength", at="double", dv=0, k=True)


def build_surface_from_joints(joints, name, axis="Y", offset=1.0):
    """Build a lofted NURBS surface from a joint chain.

    Creates a curve through the joint positions, duplicates it +offset and
    -offset along the chosen axis, then lofts the two rails into a surface.

    Args:
        joints (list): joint names, ordered along the chain.
        name (str): prefix for the created nodes.
        axis (str): "X", "Y" or "Z" - direction the offset is applied along.
        offset (float): offset distance for each rail curve.

    Returns:
        str: the lofted surface transform.
    """
    if len(joints) < 2:
        cmds.warning("Need at least 2 joints to build a surface.")
        return None

    points = [cmds.xform(j, q=True, ws=True, t=True) for j in joints]
    # Create at the highest degree the point count allows, then rebuild to
    # degree 3 so every curve (base + both offset duplicates) is cubic.
    create_degree = min(3, len(points) - 1)
    base_crv = cmds.curve(d=create_degree, p=points, n=name + "_base_Crv")

    # Rebuild the base curve uniformly (degree 3) so the surface loops end up
    # evenly spaced along its length (instead of following joint spacing).
    cmds.rebuildCurve(
        base_crv, ch=False, rpo=True, rt=0, kr=0,
        d=3, s=max(1, len(points) - 1),
    )

    axis_index = {"X": 0, "Y": 1, "Z": 2}[axis.upper()]

    pos_vec = [0.0, 0.0, 0.0]
    pos_vec[axis_index] = offset
    neg_vec = [0.0, 0.0, 0.0]
    neg_vec[axis_index] = -offset

    crv_pos = cmds.duplicate(base_crv, n=name + "_pos_Crv")[0]
    cmds.move(pos_vec[0], pos_vec[1], pos_vec[2], crv_pos, r=True, ws=True)

    crv_neg = cmds.duplicate(base_crv, n=name + "_neg_Crv")[0]
    cmds.move(neg_vec[0], neg_vec[1], neg_vec[2], crv_neg, r=True, ws=True)

    cmds.delete(base_crv)

    surface = cmds.loft(
        crv_pos, crv_neg,
        ch=True, u=True, c=0, ar=1, d=3, ss=1, rn=0, po=0, rsn=True,
        n=name + "_loft_Surface"
    )[0]

    # Bake the loft so the rail curves are no longer needed.
    cmds.delete(surface, ch=True)

    # Rebuild the surface's U direction (along the chain) to degree 3 so it
    # stays smooth/cubic like the profile curves. spansU = joints - 1 keeps the
    # loop spacing tied to the chain; the extra CV columns (joints + 2 total)
    # are distributed across the joints at skin time.
    cmds.rebuildSurface(
        surface,
        ch=False, rpo=True, rt=0, kr=0,
        dir=0,                       # U only
        du=3,                        # cubic U -> smooth along the chain
        su=max(1, len(points) - 1),
    )

    cmds.delete(crv_pos, crv_neg)

    return surface


def _bake_joint_orient(jnt, ref):
    """Match jnt's world orientation to ref, baked into jointOrient.

    Rotation only - the joint keeps its position. Rotate channels end at zero
    with the orientation living in jointOrient (clean joint orient).
    """
    cmds.setAttr(jnt + ".jointOrient", 0, 0, 0)
    cmds.setAttr(jnt + ".rotate", 0, 0, 0)
    cmds.matchTransform(jnt, ref, rotation=True)

    rot = cmds.getAttr(jnt + ".rotate")[0]
    cmds.setAttr(jnt + ".jointOrient", rot[0], rot[1], rot[2])
    cmds.setAttr(jnt + ".rotate", 0, 0, 0)


def create_spline_on_surface(name, num, surface=None, joints=None):
    """Build the spline-on-surface joint system on a NURBS surface.

    Args:
        name (str): prefix for all created nodes.
        num (int): number of joints to distribute along the surface (>= 2).
        surface (str): NURBS surface transform to build on. If None, the
            current selection is used.
        joints (list): the passed main joints. Accepted for API consistency
            with the rest of the build; the control/joint orientation is left
            to the motion path (no reorientation to the primary controls).
    """
    nm = name
    num = int(num)

    if num < 2:
        cmds.warning("Minimum 2 joints required")
        return

    if surface is None:
        sel = cmds.ls(sl=True, type="transform")
        if not sel:
            cmds.warning("Select a NURBS surface")
            return
        surface = sel[0]

    surface = cmds.rename(surface, nm + "_Surface")
    shape = cmds.listRelatives(surface, s=True, type="nurbsSurface")[0]

    add_surface_attributes(shape)

    # =====================================================
    # Duplicate curves
    # =====================================================
    t_crv = cmds.rename(
        cmds.duplicateCurve(surface + ".v[0.5]", ch=True)[0],
        nm + "_translate_Crv"
    )
    r_crv = cmds.rename(
        cmds.duplicateCurve(surface + ".v[0.4]", ch=True)[0],
        nm + "_rotate_Crv"
    )

    t_shape = cmds.listRelatives(t_crv, s=True)[0]
    r_shape = cmds.listRelatives(r_crv, s=True)[0]

    # =====================================================
    # Curve Info + Global Stretch Network
    # =====================================================
    curveInfo = cmds.createNode("curveInfo", n=nm + "_curveInfo")
    cmds.connectAttr(t_shape + ".worldSpace[0]", curveInfo + ".inputCurve", f=True)

    # Store default length ONCE
    if cmds.getAttr(shape + ".DefaultLength") == 0:
        cmds.setAttr(shape + ".DefaultLength", cmds.getAttr(curveInfo + ".arcLength"))

    md = cmds.createNode("multiplyDivide", n=nm + "_MD")
    cmds.setAttr(md + ".operation", 2)  # Divide

    cmds.connectAttr(curveInfo + ".arcLength", md + ".input1X", f=True)
    cmds.connectAttr(shape + ".GlobalScale", md + ".input2X", f=True)

    global_remap = cmds.createNode("remapValue", n=nm + "_Global_Remap")
    cmds.connectAttr(md + ".outputX", global_remap + ".inputMax", f=True)
    cmds.connectAttr(shape + ".DefaultLength", global_remap + ".inputValue", f=True)

    cmds.setAttr(global_remap + ".inputMin", 0)
    cmds.setAttr(global_remap + ".outputMin", 0)
    cmds.setAttr(global_remap + ".outputMax", 1)

    blend = cmds.createNode("blendTwoAttr", n=nm + "_Stretch_Blend")
    cmds.connectAttr(shape + ".Stretch", blend + ".attributesBlender", f=True)
    cmds.connectAttr(global_remap + ".outValue", blend + ".input[0]", f=True)
    cmds.setAttr(blend + ".input[1]", 1)

    rev = cmds.createNode("reverse", n=nm + "_Reverse")
    cmds.connectAttr(blend + ".output", rev + ".inputX", f=True)

    bc = cmds.createNode("blendColors", n=nm + "_BlendColors")
    cmds.connectAttr(rev + ".outputX", bc + ".color1R", f=True)
    cmds.connectAttr(blend + ".output", bc + ".color2G", f=True)
    cmds.connectAttr(shape + ".Stretch", bc + ".blender", f=True)

    cmds.setAttr(bc + ".color1G", 1)
    cmds.setAttr(bc + ".color2R", 0)
    cmds.setAttr(shape + ".DefaultLength", lock=True, keyable=False, channelBox=False)

    # =====================================================
    # Joint Distribution
    # =====================================================
    joints_grp = cmds.group(em=True, n=nm + "_Joints_Group")
    step = 1.0 / (num - 1)

    for i in range(num):

        idx = "{0:02d}".format(i + 1)
        u = step * i

        mp_t = cmds.createNode("motionPath", n="{0}_{1}_MP_translate".format(nm, idx))
        mp_r = cmds.createNode("motionPath", n="{0}_{1}_MP_rotate".format(nm, idx))
        pma = cmds.createNode("plusMinusAverage", n="{0}_{1}_PMA".format(nm, idx))

        cmds.setAttr(pma + ".operation", 2)

        cmds.connectAttr(t_shape + ".worldSpace[0]", mp_t + ".geometryPath", f=True)
        cmds.connectAttr(r_shape + ".worldSpace[0]", mp_r + ".geometryPath", f=True)

        cmds.setAttr(mp_t + ".fractionMode", 1)
        cmds.setAttr(mp_r + ".fractionMode", 1)

        cmds.setAttr(mp_t + ".follow", 1)
        cmds.setAttr(mp_r + ".follow", 0)
        cmds.setAttr(mp_r + ".frontAxis", 0)
        cmds.setAttr(mp_r + ".upAxis", 1)

        rv = cmds.createNode("remapValue", n="{0}_{1}_U_Remap".format(nm, idx))
        cmds.connectAttr(bc + ".outputR", rv + ".outputMin", f=True)
        cmds.connectAttr(bc + ".outputG", rv + ".outputMax", f=True)

        cmds.setAttr(rv + ".inputMin", 0)
        cmds.setAttr(rv + ".inputMax", 1)
        cmds.setAttr(rv + ".inputValue", u)

        cmds.connectAttr(rv + ".outValue", mp_t + ".uValue", f=True)
        cmds.connectAttr(rv + ".outValue", mp_r + ".uValue", f=True)

        cmds.connectAttr(mp_r + ".allCoordinates", pma + ".input3D[0]", f=True)
        cmds.connectAttr(mp_t + ".allCoordinates", pma + ".input3D[1]", f=True)
        cmds.connectAttr(pma + ".output3D", mp_t + ".worldUpVector", f=True)

        cmds.select(clear=True)
        jnt = cmds.joint(n="{0}_{1}_Jnt".format(nm, idx))

        # Control + offset group; joint parented under the control. The top
        # group stays surface-attached (motionPath drives it).
        ctrl = cmds.circle(n="{0}_{1}_Ctrl".format(nm, idx), nr=(1, 0, 0), ch=False)[0]
        cmds.parent(jnt, ctrl)
        ctrl_grp = cmds.group(ctrl, n="{0}_{1}_Ctrl_Grp".format(nm, idx))
        grp = cmds.group(ctrl_grp, n="{0}_{1}_Jnt_Group".format(nm, idx))

        cmds.connectAttr(mp_t + ".allCoordinates", grp + ".translate", f=True)
        cmds.connectAttr(mp_t + ".rotate", grp + ".rotate", f=True)

        cmds.connectAttr(shape + ".GlobalScale", grp + ".scaleX", f=True)
        cmds.connectAttr(shape + ".GlobalScale", grp + ".scaleY", f=True)
        cmds.connectAttr(shape + ".GlobalScale", grp + ".scaleZ", f=True)

        cmds.parent(grp, joints_grp)

        # The control and its joint keep the orientation the motion path gives
        # them - no reorientation to match the primary controls.

    # Curves + surface in one group, joints in another, both under a main group.
    surface_grp = cmds.group(surface, t_crv, r_crv, n=nm + "_Surface_Group")
    main_grp = cmds.group(surface_grp, joints_grp, n=nm + "_Main_Group")

    cmds.select(main_grp)
    print("Spline system created successfully (Stretch default = 1)")


def skin_surface_to_joints(name, joints):
    """Skin the built surface to the passed joints.

    Args:
        name (str): user-given prefix (the surface is "{name}_Surface").
        joints (list): the passed main joints to bind as influences.

    Returns:
        str: the skinCluster node.
    """
    surface = name + "_Surface"
    if not cmds.objExists(surface):
        cmds.warning(
            "Surface '{0}' not found. Build the spline on surface first.".format(surface))
        return None

    shape = cmds.listRelatives(
        surface, shapes=True, noIntermediate=True, type="nurbsSurface")[0]

    skin = cmds.skinCluster(
        joints, surface, toSelectedBones=True,
        n="{0}_Surface_SkinCluster".format(name))[0]

    # U is cubic now, so there are more CV columns (joints + 2) than joints.
    # Map each column proportionally along U to the nearest joint and bind it
    # fully, so every joint drives its share of loops.
    cv_u = cmds.getAttr(shape + ".spansU") + cmds.getAttr(shape + ".degreeU")
    cv_v = cmds.getAttr(shape + ".spansV") + cmds.getAttr(shape + ".degreeV")

    last = len(joints) - 1
    denom = cv_u - 1 if cv_u > 1 else 1
    for u in range(cv_u):
        jnt = joints[min(int(round(float(u) / denom * last)), last)]
        for v in range(cv_v):
            cmds.skinPercent(
                skin, "{0}.cv[{1}][{2}]".format(surface, u, v),
                transformValue=[(jnt, 1.0)])

    print("Surface skinned: CV columns distributed across joints.")
    return skin


# =========================================================
# Primary Controls
# =========================================================
def _align_to_joint(node, jnt, ref):
    """Match a control node to a reference joint, then bake a clean joint orient.

    The node (control or its offset group) is aligned in world space to the
    reference joint. The joint under the control is zeroed and re-aligned so its
    orientation lives in jointOrient with clean rotate channels.
    """
    cmds.matchTransform(node, ref, position=True, rotation=True)
    _bake_joint_orient(jnt, ref)


def create_primary_controls(name, joints):
    """Create 3 primary controls (Start / Mid / End) from the passed joints.

    Each control has a joint parented under it and sits under its own offset
    group. The three offset groups are kept separate (no control hierarchy)
    under a single primary control group. Controls, offset groups and joints
    inherit the orientation of their reference main joint.

    Args:
        name (str): user-given prefix (e.g. "Tail" -> "TailMainStart_Ctrl").
        joints (list): the passed main joints, ordered along the chain.

    Returns:
        str: the primary control group.
    """
    if len(joints) < 2:
        cmds.warning("Need at least 2 joints for primary controls.")
        return None

    refs = {
        "Start": joints[0],
        "Mid": joints[len(joints) // 2],
        "End": joints[-1],
    }

    def make_unit(pos):
        ctrl = cmds.circle(
            n="{0}Main{1}_Ctrl".format(name, pos), nr=(1, 0, 0), ch=False)[0]
        cmds.select(clear=True)
        jnt = cmds.joint(n="{0}Main{1}".format(name, pos))
        cmds.parent(jnt, ctrl)
        return ctrl, jnt

    start_ctrl, start_jnt = make_unit("Start")
    mid_ctrl, mid_jnt = make_unit("Mid")
    end_ctrl, end_jnt = make_unit("End")

    # Offset group above every control.
    start_grp = cmds.group(start_ctrl, n="{0}MainStart_Ctrl_Grp".format(name))
    mid_grp = cmds.group(mid_ctrl, n="{0}MainMid_Ctrl_Grp".format(name))
    end_grp = cmds.group(end_ctrl, n="{0}MainEnd_Ctrl_Grp".format(name))

    # Align each control to its reference joint (each is independent).
    _align_to_joint(start_grp, start_jnt, refs["Start"])
    _align_to_joint(mid_grp, mid_jnt, refs["Mid"])
    _align_to_joint(end_grp, end_jnt, refs["End"])

    # Keep the 3 controls separate under a single primary control group.
    primary_grp = cmds.group(
        start_grp, mid_grp, end_grp, n="{0}PrimaryControl_Grp".format(name))

    cmds.select(primary_grp)
    print("Primary controls created successfully.")
    return primary_grp


# =========================================================
# IK Spline
# =========================================================
def create_ik_spline(name, joints):
    """Duplicate the passed joints and build a spline IK driven by a 3-CV curve.

    The curve is skinned to the 3 primary joints (Start / Mid / End) so each CV
    is driven 1:1 by one primary joint.

    Args:
        name (str): user-given prefix.
        joints (list): the passed main joints, ordered along the chain.

    Returns:
        str: the spline IK handle.
    """
    if len(joints) < 2:
        cmds.warning("Need at least 2 joints for the IK spline.")
        return None

    main_joints = [name + "MainStart", name + "MainMid", name + "MainEnd"]
    missing = [j for j in main_joints if not cmds.objExists(j)]
    if missing:
        cmds.warning(
            "Primary joints missing: {0}. Create primary controls first.".format(missing))
        return None

    # -----------------------------------------------------
    # Duplicate the passed joints into a fresh chain.
    # -----------------------------------------------------
    ik_joints = []
    for i, src in enumerate(joints):
        dup = cmds.duplicate(
            src, parentOnly=True,
            n="{0}IKSpline{1:02d}_JNT".format(name, i + 1))[0]
        if ik_joints:
            cmds.parent(dup, ik_joints[-1])
        elif cmds.listRelatives(dup, parent=True):
            cmds.parent(dup, world=True)
        ik_joints.append(dup)

    # -----------------------------------------------------
    # 3-CV curve through start / mid / end of the chain.
    # -----------------------------------------------------
    start_pos = cmds.xform(ik_joints[0], q=True, ws=True, t=True)
    mid_pos = cmds.xform(ik_joints[len(ik_joints) // 2], q=True, ws=True, t=True)
    end_pos = cmds.xform(ik_joints[-1], q=True, ws=True, t=True)

    crv = cmds.curve(
        d=2, p=[start_pos, mid_pos, end_pos], n="{0}IKSpline_Crv".format(name))

    # -----------------------------------------------------
    # Spline IK handle on the duplicated chain.
    # -----------------------------------------------------
    handle = cmds.ikHandle(
        sj=ik_joints[0],
        ee=ik_joints[-1],
        sol="ikSplineSolver",
        curve=crv,
        createCurve=False,
        parentCurve=False,
        n="{0}IKSpline_Handle".format(name),
    )[0]

    # -----------------------------------------------------
    # Skin the curve to the primary joints, one CV per joint.
    # -----------------------------------------------------
    skin = cmds.skinCluster(
        main_joints, crv, toSelectedBones=True, maximumInfluences=1,
        n="{0}IKSpline_SkinCluster".format(name))[0]

    cmds.skinPercent(skin, crv + ".cv[0]", transformValue=[(main_joints[0], 1.0)])
    cmds.skinPercent(skin, crv + ".cv[1]", transformValue=[(main_joints[1], 1.0)])
    cmds.skinPercent(skin, crv + ".cv[2]", transformValue=[(main_joints[2], 1.0)])

    # -----------------------------------------------------
    # Stretch network: arcLength / restLength -> joint scaleX.
    # -----------------------------------------------------
    crv_shape = cmds.listRelatives(crv, shapes=True, noIntermediate=True)[0]

    curve_info = cmds.createNode(
        "curveInfo", n="{0}IKSpline_curveInfo".format(name))
    cmds.connectAttr(crv_shape + ".worldSpace[0]", curve_info + ".inputCurve", f=True)

    rest_length = cmds.getAttr(curve_info + ".arcLength")

    md = cmds.createNode(
        "multiplyDivide", n="{0}IKSpline_Stretch_MD".format(name))
    cmds.setAttr(md + ".operation", 2)  # Divide
    cmds.connectAttr(curve_info + ".arcLength", md + ".input1X", f=True)
    cmds.setAttr(md + ".input2X", rest_length)

    for jnt in ik_joints:
        cmds.connectAttr(md + ".outputX", jnt + ".scaleX", f=True)

    cmds.select(handle)
    print("IK spline created successfully.")
    return handle


# =========================================================
# Attribute hook-up
# =========================================================
def connect_rig_attributes(name):
    """Add stretch / roll / twist attrs on the End control and wire them up.

    stretch -> surface Stretch, roll -> IK handle roll, twist -> IK handle twist.

    Args:
        name (str): user-given prefix.

    Returns:
        str: the End control the attributes were added to.
    """
    surface = name + "_Surface"
    handle = name + "IKSpline_Handle"
    end_ctrl = name + "MainEnd_Ctrl"

    missing = [n for n in (surface, handle, end_ctrl) if not cmds.objExists(n)]
    if missing:
        cmds.warning(
            "Missing nodes: {0}. Build the full rig first.".format(missing))
        return None

    shape = cmds.listRelatives(
        surface, shapes=True, noIntermediate=True, type="nurbsSurface")[0]

    # Attributes on the End control.
    if not cmds.attributeQuery("stretch", node=end_ctrl, exists=True):
        cmds.addAttr(end_ctrl, ln="stretch", at="double", min=0, max=1, dv=1, k=True)
    if not cmds.attributeQuery("roll", node=end_ctrl, exists=True):
        cmds.addAttr(end_ctrl, ln="roll", at="double", dv=0, k=True)
    if not cmds.attributeQuery("twist", node=end_ctrl, exists=True):
        cmds.addAttr(end_ctrl, ln="twist", at="double", dv=0, k=True)

    # Connections.
    cmds.connectAttr(end_ctrl + ".stretch", shape + ".Stretch", f=True)
    cmds.connectAttr(end_ctrl + ".roll", handle + ".roll", f=True)
    cmds.connectAttr(end_ctrl + ".twist", handle + ".twist", f=True)

    print("Rig attributes connected on {0}.".format(end_ctrl))
    return end_ctrl


class RigXSplineToolUI(QtWidgets.QDialog):
    """RigX Spline Tool - spline-on-surface rig builder."""

    WINDOW_TITLE = "RigX Spline Tool"

    def __init__(self, parent=None):
        super(RigXSplineToolUI, self).__init__(parent or maya_main_window())

        self.setObjectName("RigXSplineToolUI")
        self.setWindowTitle(self.WINDOW_TITLE)
        self.setMinimumWidth(320)
        self.setWindowFlags(self.windowFlags() | QtCore.Qt.Tool)
        self.setStyleSheet(f"""
            QDialog {{
                background-color: #2a2a2a;
            }}
            {THEME_STYLESHEET}
        """)

        self.joints = []

        self._build_ui()
        self._connect_signals()

    def _build_ui(self):
        layout = QtWidgets.QVBoxLayout(self)
        layout.setSpacing(10)
        layout.setContentsMargins(10, 10, 10, 10)

        banner = Banner("RigX Spline Tool", "rigX_icon_modules.png")
        layout.addWidget(banner)

        self.info_label = QtWidgets.QLabel(
            "Pass Joints to execute standard chain or the Spline Offset")

        self.joint_field = QtWidgets.QLineEdit()
        self.joint_field.setReadOnly(True)

        self.add_btn = QtWidgets.QPushButton("Pass Selected")

        row = QtWidgets.QHBoxLayout()
        row.addWidget(QtWidgets.QLabel("Joints:"))
        row.addWidget(self.joint_field)
        row.addWidget(self.add_btn)

        # -------------------------------------------------
        # Spline On Surface section
        # -------------------------------------------------
        self.spline_group = QtWidgets.QGroupBox("Spline On Surface")

        self.name_field = QtWidgets.QLineEdit()
        self.num_field = QtWidgets.QSpinBox()
        self.num_field.setMinimum(2)
        self.num_field.setMaximum(999)
        self.num_field.setValue(5)

        self.axis_combo = QtWidgets.QComboBox()
        self.axis_combo.addItems(["X", "Y", "Z"])
        self.axis_combo.setCurrentText("X")
        self.axis_combo.setMinimumHeight(24)
        self.axis_combo.setSizePolicy(
            QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)

        spline_form = QtWidgets.QFormLayout()
        spline_form.setFieldGrowthPolicy(QtWidgets.QFormLayout.AllNonFixedFieldsGrow)
        spline_form.setLabelAlignment(QtCore.Qt.AlignLeft)
        spline_form.addRow("Name", self.name_field)
        spline_form.addRow("No of Joints", self.num_field)
        spline_form.addRow("Offset Axis", self.axis_combo)

        self.build_all_btn = QtWidgets.QPushButton("Build All")
        self.build_all_btn.setMinimumHeight(40)
        self.build_all_btn.setStyleSheet("background-color: rgb(70, 120, 180);")

        spline_layout = QtWidgets.QVBoxLayout(self.spline_group)
        spline_layout.addLayout(spline_form)
        spline_layout.addWidget(self.build_all_btn)

        layout.addWidget(self.info_label)
        layout.addLayout(row)
        layout.addWidget(self.spline_group)

    def _connect_signals(self):
        self.add_btn.clicked.connect(self.add_selected_joints)
        self.build_all_btn.clicked.connect(self.build_all)

    def add_selected_joints(self):
        """Add currently selected joints in the scene to the list."""
        selected = cmds.ls(selection=True, type="joint", long=True) or []
        if not selected:
            cmds.warning("No joints selected.")
            return

        for jnt in selected:
            if jnt not in self.joints:
                self.joints.append(jnt)

        # Display the short names; store the long names for uniqueness.
        self.joint_field.setText(", ".join(j.split("|")[-1] for j in self.joints))

    def get_joints(self):
        """Return the collected list of joint names."""
        return list(self.joints)

    def build_primary_controls(self):
        """Read the Name field and build the 3 primary controls from the joints."""
        name = self.name_field.text().strip()
        if not name:
            cmds.warning("Enter a name.")
            return
        if not self.joints:
            cmds.warning("Pass joints first.")
            return

        create_primary_controls(name, self.joints)

    def build_ik_spline(self):
        """Read the Name field and build the IK spline from the passed joints."""
        name = self.name_field.text().strip()
        if not name:
            cmds.warning("Enter a name.")
            return
        if not self.joints:
            cmds.warning("Pass joints first.")
            return

        create_ik_spline(name, self.joints)

    def skin_surface(self):
        """Read the Name field and skin the built surface to the passed joints."""
        name = self.name_field.text().strip()
        if not name:
            cmds.warning("Enter a name.")
            return
        if not self.joints:
            cmds.warning("Pass joints first.")
            return

        skin_surface_to_joints(name, self.joints)

    def connect_attributes(self):
        """Read the Name field and wire up the End control stretch/roll/twist attrs."""
        name = self.name_field.text().strip()
        if not name:
            cmds.warning("Enter a name.")
            return

        connect_rig_attributes(name)

    def build_all(self):
        """Full build: spline, primary controls, IK spline, skin surface, connect."""
        name = self.name_field.text().strip()
        if not name:
            cmds.warning("Enter a name.")
            return
        if not self.joints:
            cmds.warning("Pass joints first.")
            return

        self.build_spline_on_surface()
        self.build_primary_controls()
        self.build_ik_spline()
        self.skin_surface()
        self.connect_attributes()

    def build_spline_on_surface(self):
        """Build a surface from the passed joints, then build the spline system.

        Falls back to the current NURBS-surface selection when no joints have
        been passed.
        """
        name = self.name_field.text().strip()
        if not name:
            cmds.warning("Enter a name.")
            return

        surface = None
        if self.joints:
            surface = build_surface_from_joints(
                self.joints,
                name,
                axis=self.axis_combo.currentText(),
            )
            if surface is None:
                return

        create_spline_on_surface(
            name, self.num_field.value(), surface=surface, joints=self.joints)


_spline_tool_window = None


def launch_splineTool():
    """Launch the RigX Spline Tool (single instance)."""
    global _spline_tool_window
    try:
        _spline_tool_window.close()
        _spline_tool_window.deleteLater()
    except (RuntimeError, AttributeError):
        pass

    _spline_tool_window = RigXSplineToolUI()
    _spline_tool_window.show()
    _spline_tool_window.raise_()
    _spline_tool_window.activateWindow()
    print("RigX Spline Tool launched successfully!")
    return _spline_tool_window
