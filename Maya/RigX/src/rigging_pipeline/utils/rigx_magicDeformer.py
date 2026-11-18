import maya.cmds as cmds
import time
import math
import sys


# =========================================New_Jnt_And_Rename
def NewJnt(positonN):
    objList = cmds.ls("NewVish_*_Jnt")
    alln = []
    for n in objList:
        objNewNum = int(n.split('_')[1])
        alln.append(objNewNum)
    alln.sort()
    alln2 = []
    for p in range(1, alln[0]):
        alln2.append(p)
    for d in range(len(alln) - 1):
        for n in range(alln[d] + 1, alln[d + 1]):
            alln2.append(n)
    cmds.select(d=True)
    if alln2 != []:
        if alln2[0] < 10:
            zro = "0"
            cmds.joint(n="NewVish_" + zro[0] + str(alln2[0]) + "_Jnt", p=positonN)
        else:
            cmds.joint(n="NewVish_" + str(alln2[0]) + "_Jnt", p=positonN)
    if alln2 == []:
        if alln[-1] + 1 < 10:
            zro = "0"
            cmds.joint(n="NewVish_" + zro[0] + str(alln[-1] + 1) + "_Jnt", p=positonN)
        else:
            cmds.joint(n="NewVish_" + str(alln[-1] + 1) + "_Jnt", p=positonN)


# =========================================Checking if default strings already Exists -- Function
def findString():
    mysStrings = ['CoolForge', 'Get_Test_Mesh']
    for gbgbg in mysStrings:
        if cmds.objExists(gbgbg):
            cmds.error("<<<<<(Please Rename " + gbgbg + " or delete it )>>>>>")


def SimpleCurveConvert():
    start_time = time.time()
    findString()
    selection0 = cmds.ls(sl=True)
    selecti_00 = selection0[0]
    selecti_01 = selection0[1]
    cmds.select(d=True)

    def SkinClustor(NamSkinClust):
        nodes = []
        node = cmds.listHistory(NamSkinClust)
        for damn in node:
            if cmds.nodeType(damn) == 'skinCluster':
                nodes.append(damn)
        return nodes

    cluster_00 = SkinClustor(selecti_00)
    cluster_01no = SkinClustor(selecti_01)
    Aljnts = cmds.skinCluster(selecti_00, inf=True, q=True)
    if cluster_01no == []:
        if cmds.objExists("New_Nagpal_Jnt") is False:
            cmds.joint(n="New_Nagpal_Jnt")
        cmds.skinCluster('New_Nagpal_Jnt', selecti_01)
    cmds.select(d=True)
    cluster_01 = SkinClustor(selecti_01)
    Meeshjnts = cmds.skinCluster(selecti_01, inf=True, q=True)
    unlockJnt = []
    for n in Meeshjnts:
        findlock = cmds.getAttr(n + '.liw')
        if findlock is False:
            unlockJnt.append(n)
    if unlockJnt == []:
        cmds.error("Please unlock one joint")
    if len(unlockJnt) > 1:
        cmds.error("Please only one joint should be unlocked")
    cmds.setAttr(unlockJnt[0] + '.liw', 1)
    cmds.select(selecti_01)
    polyCount2 = cmds.polyEvaluate(v=True)
    cmds.select(d=True)
    Value = []
    for fdf in range(polyCount2):
        JntVal = cmds.skinPercent(SkinClustor(selecti_01)[0], selecti_01 + '.vtx[' + str(fdf) + ']', transform=unlockJnt[0], query=True)
        Value.append(JntVal)
    for gfs in Aljnts:
        cmds.select(selecti_01)
        cmds.skinCluster(edit=True, ai=gfs, lw=1)
    cmds.wire(selecti_01, w=selecti_00, n='CoolForge', gw=False, en=1.000000, ce=0.000000, li=0.000000, dds=[(0, 1000)])
    cmds.setAttr("CoolForge.rotation", 0)
    for xx in Aljnts:
        whichVer = []
        verName = cmds.select(xx, r=True)
        cmds.move(1, xx + '.rotatePivot', y=True, r=True)
        whichVer.append(xx)
        cmds.select(selecti_01)
        cmds.duplicate(n='Get_Test_Mesh')
        cmds.move(-1, xx + '.rotatePivot', y=True, r=True)
        cmds.select(selecti_01)
        polyCount = cmds.polyEvaluate(v=True)
        set_01ZMain = []
        set_02ZMain = []
        finlDist = []
        for x in range(3):
            set_01Z = []
            set_02Z = []
            for d in range(polyCount):
                Attr = cmds.xform(selecti_01 + '.vtx[' + str(d) + ']', q=True, ws=True, t=True)[x]
                set_01Z.append((Attr))
            for b in range(polyCount):
                Attrs = cmds.xform('Get_Test_Mesh' + '.vtx[' + str(b) + ']', q=True, ws=True, t=True)[x]
                set_02Z.append((Attrs))
            cmds.select(d=True)
            set_01ZMain.append(set_01Z)
            set_02ZMain.append(set_02Z)
        for o in range(polyCount):
            x1 = float(set_01ZMain[0][o])
            y1 = float(set_01ZMain[1][o])
            z1 = float(set_01ZMain[2][o])
            x2 = float(set_02ZMain[0][o])
            y2 = float(set_02ZMain[1][o])
            z2 = float(set_02ZMain[2][o])
            findis = math.sqrt(((x1 - x2) * (x1 - x2)) + ((y1 - y2) * (y1 - y2)) + ((z1 - z2) * (z1 - z2)))
            finlDist.append(findis)
        FinelWeight = []
        for nnn in range(len(Value)):
            FinelW = (Value[nnn] / 1.0) * finlDist[nnn]
            FinelWeight.append(FinelW)
        cmds.setAttr(unlockJnt[0] + '.liw', 0)
        for R in range(int(polyCount)):
            if FinelWeight[R] != 0.0:
                cmds.skinPercent(SkinClustor(selecti_01)[0], selecti_01 + '.vtx[' + str(R) + ']', tv=(whichVer[0], FinelWeight[R]))
        cmds.delete('Get_Test_Mesh')
    for fv in Aljnts:
        cmds.setAttr(fv + '.liw', 0)
    cmds.skinCluster(SkinClustor(selecti_01)[0], e=True, ri=unlockJnt[0])
    if cluster_01no == []:
        cmds.delete(unlockJnt[0])
    cmds.delete('CoolForge')
    cmds.delete(selecti_00 + 'BaseWire')
    sys.stdout.write('You have done a great job. ' " %s seconds " % (time.time() - start_time))


def ClusterConvert():
    start_time = time.time()
    findString()
    selection0 = cmds.ls(sl=True)
    positon = cmds.getAttr(selection0[0] + '.origin')[0]
    cmds.select(d=True)

    def SkinClustor(NamSkinClust):
        nodes = []
        node = cmds.listHistory(NamSkinClust)
        for damn in node:
            if cmds.nodeType(damn) == 'skinCluster':
                nodes.append(damn)
        return nodes

    if len(SkinClustor(selection0[-1])) == 0:
        if cmds.objExists("New_Vishu_Jnt") is False:
            cmds.joint(n="New_Vishu_Jnt")
        cmds.skinCluster('New_Vishu_Jnt', selection0[-1])
    Meeshjnts = cmds.skinCluster(selection0[-1], inf=True, q=True)
    cmds.setAttr(Meeshjnts[0] + '.liw', 1)
    cmds.select(selection0[0], r=True)
    for nnn in range(len(selection0) - 1):
        cmds.select(selection0[nnn], add=True)
    cmds.move(1, y=True, r=True)
    cmds.duplicate(selection0[-1], n='Get_Test_Mesh')
    cmds.move(-1, y=True, r=True)
    cmds.select(selection0[-1])
    polyCount = cmds.polyEvaluate(v=True)
    set_01ZMain = []
    set_02ZMain = []
    finlDist = []
    for x in range(3):
        set_01Z = []
        set_02Z = []
        for d in range(polyCount):
            Attr = '%.3f' % cmds.xform(selection0[-1] + '.vtx[' + str(d) + ']', q=True, ws=True, t=True)[x]
            set_01Z.append((Attr))
        for b in range(polyCount):
            Attrs = '%.3f' % cmds.xform('Get_Test_Mesh' + '.vtx[' + str(b) + ']', q=True, ws=True, t=True)[x]
            set_02Z.append((Attrs))
        cmds.select(d=True)
        set_01ZMain.append(set_01Z)
        set_02ZMain.append(set_02Z)
    for o in range(polyCount):
        x1 = float(set_01ZMain[0][o])
        y1 = float(set_01ZMain[1][o])
        z1 = float(set_01ZMain[2][o])
        x2 = float(set_02ZMain[0][o])
        y2 = float(set_02ZMain[1][o])
        z2 = float(set_02ZMain[2][o])
        findis = math.sqrt(((x1 - x2) * (x1 - x2)) + ((y1 - y2) * (y1 - y2)) + ((z1 - z2) * (z1 - z2)))
        finlDist.append(findis)
    if cmds.objExists("NewVish_01_Jnt") is False:
        cmds.joint(n="NewVish_01_Jnt", p=positon)
    else:
        NewJnt(positon)
    NwJnt = cmds.ls(sl=True)
    cmds.select(selection0[-1])
    cmds.skinCluster(edit=True, ai=NwJnt[0], lw=1)
    for R in range(polyCount):
        cmds.setAttr(Meeshjnts[0] + '.liw', 0)
        if finlDist[R] != 0.0:
            cmds.skinPercent(SkinClustor(selection0[-1])[0], selection0[-1] + '.vtx[' + str(R) + ']', tv=(NwJnt[0], finlDist[R]))
    cmds.delete('Get_Test_Mesh')
    sys.stdout.write('You have done a great job. ' " %s seconds " % (time.time() - start_time))


def SoftConvert():
    start_time = time.time()
    findString()
    selection0 = cmds.ls(sl=True)
    selecti_00 = selection0[0]
    cmds.cluster(n='VishClust')
    shapename = cmds.listHistory(selecti_00)[0]
    positon = cmds.getAttr("VishClustHandleShape.origin")[0]
    cmds.delete('VishClust')
    cmds.select(shapename)
    cmds.pickWalk(d='up')
    transName = cmds.ls(sl=True)
    cmds.select(d=True)

    def SkinClustor(NamSkinClust):
        nodes = []
        node = cmds.listHistory(NamSkinClust)
        for damn in node:
            if cmds.nodeType(damn) == 'skinCluster':
                nodes.append(damn)
        return nodes

    cluster_01no = SkinClustor(transName)
    if cluster_01no == []:
        if cmds.objExists("New_VishHold_Jnt") is False:
            cmds.joint(n="New_VishHold_Jnt")
        cmds.skinCluster('New_VishHold_Jnt', transName)
    cmds.select(d=True)
    cluster_01 = SkinClustor(transName)
    newJnt01 = []
    if cmds.objExists("NewVish_01_Jnt") is True:
        cmds.select(d=True)
        NewJnt(positon)
        NwJnt = cmds.ls(sl=True)
        newJnt01.append(NwJnt[0])
        cmds.select(transName)
        cmds.skinCluster(edit=True, ai=NwJnt[0], lw=1, wt=0)
        cmds.select(d=True)
    if cmds.objExists("NewVish_01_Jnt") is False:
        cmds.select(d=True)
        cmds.joint(n="NewVish_01_Jnt", p=positon)
        NwJnt = cmds.ls(sl=True)
        newJnt01.append(NwJnt[0])
        cmds.select(transName)
        cmds.skinCluster(edit=True, ai="NewVish_01_Jnt", lw=1, wt=0)
    Meeshjnts = cmds.skinCluster(transName, inf=True, q=True)
    cmds.setAttr(Meeshjnts[0] + '.liw', 1)
    cmds.select(selecti_00, r=True)
    for nnn in range(len(selection0)):
        cmds.select(selection0[nnn], add=True)
    cmds.move(1, y=True, r=True)
    cmds.duplicate(transName[0], n='Get_Test_Mesh')
    cmds.move(-1, y=True, r=True)
    cmds.select(transName[0])
    polyCount = cmds.polyEvaluate(v=True)
    set_01ZMain = []
    set_02ZMain = []
    finlDist = []
    for x in range(3):
        set_01Z = []
        set_02Z = []
        for d in range(polyCount):
            Attr = '%.3f' % cmds.xform(transName[0] + '.vtx[' + str(d) + ']', q=True, ws=True, t=True)[x]
            set_01Z.append((Attr))
        for b in range(polyCount):
            Attrs = '%.3f' % cmds.xform('Get_Test_Mesh' + '.vtx[' + str(b) + ']', q=True, ws=True, t=True)[x]
            set_02Z.append((Attrs))
        cmds.select(d=True)
        set_01ZMain.append(set_01Z)
        set_02ZMain.append(set_02Z)
    for o in range(polyCount):
        x1 = float(set_01ZMain[0][o])
        y1 = float(set_01ZMain[1][o])
        z1 = float(set_01ZMain[2][o])
        x2 = float(set_02ZMain[0][o])
        y2 = float(set_02ZMain[1][o])
        z2 = float(set_02ZMain[2][o])
        findis = math.sqrt(((x1 - x2) * (x1 - x2)) + ((y1 - y2) * (y1 - y2)) + ((z1 - z2) * (z1 - z2)))
        finlDist.append(findis)
    for R in range(polyCount):
        cmds.setAttr(Meeshjnts[0] + '.liw', 0)
        if finlDist[R] != 0.0:
            cmds.skinPercent(SkinClustor(transName[0])[0], transName[0] + '.vtx[' + str(R) + ']', tv=(newJnt01[0], finlDist[R]))
    cmds.delete('Get_Test_Mesh')
    sys.stdout.write('You have done a great job. ' " %s seconds " % (time.time() - start_time))


def WrapCurveWireLatticeConvet():
    start_time = time.time()
    findString()
    selection0 = cmds.ls(sl=True)
    cmds.select(d=True)

    def checkWire(NamwireDfm):
        nodes = []
        node = cmds.listHistory(NamwireDfm)
        for damn in node:
            if cmds.nodeType(damn) == 'wire':
                nodes.append(damn)
        return nodes

    rotVal = []
    if checkWire(selection0[1]) != []:
        rotVal2 = cmds.getAttr(checkWire(selection0[1])[0] + ".rotation")
        rotVal.append(rotVal2)
        if rotVal != 0.0:
            cmds.setAttr(checkWire(selection0[1])[0] + ".rotation", 0.0)

    def SkinClustor(NamSkinClust):
        nodes = []
        node = cmds.listHistory(NamSkinClust)
        for damn in node:
            if cmds.nodeType(damn) == 'skinCluster':
                nodes.append(damn)
        return nodes

    meshClust = SkinClustor(selection0[1])
    wireClust = SkinClustor(selection0[0])
    if len(SkinClustor(selection0[0])) == 0:
        cmds.error("<<<<<(no skin on wire)>>>>>")
    if len(SkinClustor(selection0[0])) == 1:
        if wireClust[0] in meshClust:
            meshClust.remove(wireClust[0])
    if SkinClustor(selection0[0]) != 0:
        for n in SkinClustor(selection0[0]):
            if n in meshClust:
                meshClust.remove(n)
    if meshClust == []:
        if cmds.objExists("New_Vishu_Jnt") is False:
            cmds.joint(n="New_Vishu_Jnt")
        cmds.skinCluster('New_Vishu_Jnt', selection0[1])

    Meeshjnts = cmds.skinCluster(selection0[1], inf=True, q=True)
    cmds.setAttr(Meeshjnts[0] + '.liw', 1)
    Aljnts = cmds.skinCluster(selection0[0], inf=True, q=True)
    for gfs in Aljnts:
        if gfs not in Meeshjnts:
            cmds.select(selection0[1])
            cmds.skinCluster(edit=True, ai=gfs, lw=1)
    for xx in Aljnts:
        whichVer = []
        verName = cmds.select(xx, r=True)
        cmds.move(1, xx + '.rotatePivot', y=True, r=True)
        whichVer.append(xx)
        cmds.select(selection0[1])
        cmds.duplicate(n='Get_Test_Mesh')
        cmds.move(-1, xx + '.rotatePivot', y=True, r=True)
        cmds.select(selection0[1])
        polyCount = cmds.polyEvaluate(v=True)
        set_01ZMain = []
        set_02ZMain = []
        finlDist = []
        for x in range(3):
            set_01Z = []
            set_02Z = []
            for d in range(polyCount):
                Attr = '%.3f' % cmds.xform(selection0[1] + '.vtx[' + str(d) + ']', q=True, ws=True, t=True)[x]
                set_01Z.append((Attr))
            for b in range(polyCount):
                Attrs = '%.3f' % cmds.xform('Get_Test_Mesh' + '.vtx[' + str(b) + ']', q=True, ws=True, t=True)[x]
                set_02Z.append((Attrs))
            cmds.select(d=True)
            set_01ZMain.append(set_01Z)
            set_02ZMain.append(set_02Z)
        for o in range(polyCount):
            x1 = float(set_01ZMain[0][o])
            y1 = float(set_01ZMain[1][o])
            z1 = float(set_01ZMain[2][o])
            x2 = float(set_02ZMain[0][o])
            y2 = float(set_02ZMain[1][o])
            z2 = float(set_02ZMain[2][o])
            findis = math.sqrt(((x1 - x2) * (x1 - x2)) + ((y1 - y2) * (y1 - y2)) + ((z1 - z2) * (z1 - z2)))
            finlDist.append(findis)
        for R in range(int(polyCount)):
            cmds.setAttr(Meeshjnts[0] + '.liw', 0)
            if finlDist[R] != 0.0:
                cmds.skinPercent(SkinClustor(selection0[1])[0], selection0[1] + '.vtx[' + str(R) + ']', tv=(whichVer[0], finlDist[R]))
        cmds.delete('Get_Test_Mesh')
    if checkWire(selection0[1]) != []:
        cmds.setAttr(checkWire(selection0[1])[0] + ".rotation", rotVal[0])
    sys.stdout.write('You have done a great job. ' " %s seconds " % (time.time() - start_time))


def BlendShapeConvert():
    start_time = time.time()
    findString()
    transName = cmds.ls(sl=True)
    cmds.listHistory(transName[0])
    cmds.select(d=True)

    def BlendShape(NamBlensSHape):
        nodes = []
        node = cmds.listHistory(NamBlensSHape)
        for damn in node:
            if cmds.nodeType(damn) == 'blendShape':
                nodes.append(damn)
        return nodes

    WeightName = cmds.listAttr(BlendShape(transName[0])[0] + '.w', m=True)

    def SkinClustor(NamSkinClust):
        nodes = []
        node = cmds.listHistory(NamSkinClust)
        for damn in node:
            if cmds.nodeType(damn) == 'skinCluster':
                nodes.append(damn)
        return nodes

    if len(SkinClustor(transName[0])) == 0:
        if cmds.objExists("New_Vishu_Jnt") is False:
            cmds.joint(n="New_Vishu_Jnt")
        cmds.skinCluster('New_Vishu_Jnt', transName[0])
    MeshJnt = cmds.skinCluster(transName[0], inf=True, q=True)
    cmds.setAttr(MeshJnt[0] + '.liw', 1)
    cmds.setAttr(BlendShape(transName[0])[0] + '.' + WeightName[0], 1)
    cmds.duplicate(transName[0], n='Get_Test_Mesh')
    cmds.setAttr(BlendShape(transName[0])[0] + '.' + WeightName[0], 0)
    cmds.select(transName[0])
    polyCount = cmds.polyEvaluate(v=True)
    cmds.select(d=True)
    if cmds.objExists("NewVish_01_Jnt") is False:
        cmds.joint(n="NewVish_01_Jnt")
    else:
        NewJnt((0.0, 0.0, 0.0))
    NwJnt = cmds.ls(sl=True)
    cmds.select(transName[0])
    cmds.skinCluster(edit=True, ai=NwJnt[0], lw=1)
    set_01ZMain = []
    set_02ZMain = []
    finlDist = []
    finlDistGetBig = []
    for x in range(3):
        set_01Z = []
        set_02Z = []
        for d in range(polyCount):
            Attr = '%.3f' % cmds.xform(transName[0] + '.vtx[' + str(d) + ']', q=True, ws=True, t=True)[x]
            set_01Z.append((Attr))
        for b in range(polyCount):
            Attrs = '%.3f' % cmds.xform('Get_Test_Mesh' + '.vtx[' + str(b) + ']', q=True, ws=True, t=True)[x]
            set_02Z.append((Attrs))
        cmds.select(d=True)
        set_01ZMain.append(set_01Z)
        set_02ZMain.append(set_02Z)
    for o in range(polyCount):
        x1 = float(set_01ZMain[0][o])
        y1 = float(set_01ZMain[1][o])
        z1 = float(set_01ZMain[2][o])
        x2 = float(set_02ZMain[0][o])
        y2 = float(set_02ZMain[1][o])
        z2 = float(set_02ZMain[2][o])
        findis = math.sqrt(((x1 - x2) * (x1 - x2)) + ((y1 - y2) * (y1 - y2)) + ((z1 - z2) * (z1 - z2)))
        finlDist.append(findis)
        finlDistGetBig.append(findis)
    finlDistGetBig.sort()
    finlDistGetBigNum = finlDistGetBig[-1]
    for R in range(polyCount):
        cmds.setAttr(MeshJnt[0] + '.liw', 0)
        if finlDist[R] != 0.0:
            cmds.skinPercent(SkinClustor(transName[0])[0], transName[0] + '.vtx[' + str(R) + ']', tv=(NwJnt[0], finlDist[R] / finlDistGetBigNum))
    cmds.delete('Get_Test_Mesh')
    sys.stdout.write('You have done a great job. ' " %s seconds " % (time.time() - start_time))


def latticeButton():
    selectedo = cmds.ls(sl=True)
    if len(selectedo) < 2:
        cmds.error("Select lattice source first, then mesh.")
    listo = cmds.listHistory(selectedo[1])
    allObjecto = []
    for s in listo:
        if cmds.nodeType(s) == 'lattice':
            allObjecto.append(s)
    if len(allObjecto) != 0:
        WrapCurveWireLatticeConvet()
        print('Lattice', allObjecto)
    else:
        cmds.error("No_Lattice")


def wireButton():
    selectedo = cmds.ls(sl=True)
    if len(selectedo) < 2:
        cmds.error("Select wire source first, then mesh.")
    listo = cmds.listHistory(selectedo[1])
    allObjecto = []
    for s in listo:
        if cmds.nodeType(s) == 'wire':
            allObjecto.append(s)
    if len(allObjecto) != 0:
        WrapCurveWireLatticeConvet()
        print('Wire', allObjecto)
    else:
        cmds.error("No_Wire")


def wrapButton():
    selectedo = cmds.ls(sl=True)
    if len(selectedo) < 2:
        cmds.error("Select source mesh first, then wrapped mesh.")
    listo = cmds.listHistory(selectedo[1])
    allObjecto = []
    for s in listo:
        if cmds.nodeType(s) == 'wrap':
            allObjecto.append(s)
    if len(allObjecto) != 0:
        WrapCurveWireLatticeConvet()
        print('Wrap', allObjecto)
    else:
        cmds.error("No_Wrap")


def blendShapeButton():
    selectedo = cmds.ls(sl=True)
    if len(selectedo) < 1:
        cmds.error("Select a mesh with blendShape history.")
    listo = cmds.listHistory(selectedo[0])
    allObjecto = []
    for s in listo:
        if cmds.nodeType(s) == 'blendShape':
            allObjecto.append(s)
    if len(allObjecto) != 0:
        BlendShapeConvert()
        print('BlendShape', allObjecto)
    else:
        cmds.error("No_BlendShape")


def clusterButton():
    selectedo = cmds.ls(sl=True)
    if len(selectedo) < 1:
        cmds.error("Select cluster handle(s) and then mesh.")
    listo = cmds.listHistory(selectedo[-1])
    allObjecto = []
    for s in listo:
        if cmds.nodeType(s) == 'cluster':
            allObjecto.append(s)
    if len(allObjecto) != 0:
        ClusterConvert()
        print('Cluster', allObjecto)
    else:
        cmds.error("No_Cluster")


def SoftButton():
    checkSoft = cmds.softSelect(q=True, sse=True)
    selectedo = cmds.ls(sl=True)
    if len(selectedo) < 1:
        cmds.error("Select a mesh component with soft selection enabled.")
    if cmds.nodeType(selectedo[0]) == 'mesh' and checkSoft == 1:
        SoftConvert()
        print('SoftSelection', selectedo)
    else:
        cmds.error("No_SoftSelection")


def CurveButton():
    cmds.pickWalk(d='down')
    selectedo = cmds.ls(sl=True)
    cmds.pickWalk(d='up')
    if len(selectedo) < 2:
        cmds.error("Select curve first and mesh second.")
    if cmds.nodeType(selectedo[0]) == 'nurbsCurve' and cmds.nodeType(selectedo[1]) == 'mesh':
        SimpleCurveConvert()
        print('Curve')
    else:
        cmds.error("No_Curve")


# RigX wrappers used by Modules/Utility UIs
def run_wire():
    wireButton()


def run_lattice():
    latticeButton()


def run_wrap():
    wrapButton()


def run_blendshape():
    blendShapeButton()


def run_cluster():
    clusterButton()


def run_soft_selection():
    SoftButton()


def run_curve():
    CurveButton()

