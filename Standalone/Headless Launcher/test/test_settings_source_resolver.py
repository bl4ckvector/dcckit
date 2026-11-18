"""test/test_settings_source_resolver.py

Guards the per-pass settings-source resolver (inside HYTHON_INSPECT_SCRIPT) so
the SPG_6320 v019 bug cannot come back.

THE BUG. A ZebuFX pass can be wired two ways: the RenderSettings node straight
into the ROP (so it is the NEAREST ancestor), OR upstream of the ZebuFX
RenderPass HDA (so the RenderPass wrapper is nearest). Both the RenderSettings
and the RenderPass classify as family 'zebu', and the resolver used to keep the
FIRST zebu node in inputAncestors() -- so the second wiring picked the RenderPass
HDA, which has NO Output Picture parm, and the pass showed "No render settings
node found" though a RenderSettings was attached.

THE FIX. Within the zebu family the RenderSettings must WIN over the RenderPass
regardless of ancestry order. This test drives the REAL functions (extracted
from the inspect script by ast) against stub nodes in BOTH orders.

    python -m test.test_settings_source_resolver

ASCII only. No hou, no Houdini -- the functions are pure node-introspection.
"""
import ast
import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)


def _extract(*names):
    """exec just the named function defs out of HYTHON_INSPECT_SCRIPT."""
    import func.hython_scripts as H
    src = H.HYTHON_INSPECT_SCRIPT
    tree = ast.parse(src)
    ns = {}
    want = set(names)
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name in want:
            seg = ast.get_source_segment(src, node)
            exec(seg, ns)
    missing = want - set(ns)
    assert not missing, "did not find %s in HYTHON_INSPECT_SCRIPT" % sorted(missing)
    return ns


class _Type:
    def __init__(self, name):
        self._name = name

    def name(self):
        return self._name


class _Node:
    def __init__(self, typename, nodename, ancestors=None):
        self._t = _Type(typename)
        self._n = nodename
        self._anc = list(ancestors or [])

    def type(self):
        return self._t

    def name(self):
        return self._n

    def inputAncestors(self):
        return list(self._anc)


RS = "zebufx::ZebuFX.RenderSettings::1.0"
RP = "zebufx::ZebuFX.RenderPass::1.0"


def test_settings_source_prefers_rendersettings_either_order():
    ns = _extract("_rs_source_family", "_zebu_is_render_settings",
                  "_rop_ancestry_settings_source")
    resolve = ns["_rop_ancestry_settings_source"]

    rset = _Node(RS, "ZebuFX.RenderSettings2")
    rpass = _Node(RP, "beauty_volume_atmos_010")

    # Wiring A (the BROKEN case, volume_atmos): RenderPass is nearest, the
    # RenderSettings is behind it.
    rop_a = _Node("usdrender_rop", "beauty_volume_atmos_010_render",
                  ancestors=[rpass, rset])
    node, fam = resolve(rop_a)
    assert fam == "zebu", "family should be zebu, got %r" % fam
    assert node is rset, (
        "RenderPass-first wiring must still resolve to the RenderSettings "
        "(the SPG_6320 v019 bug), got %r" % (node and node.name()))

    # Wiring B (the working case, colloseum): RenderSettings is nearest.
    rop_b = _Node("usdrender_rop", "beauty_env_colloseum_010_render",
                  ancestors=[rset, rpass])
    node, fam = resolve(rop_b)
    assert node is rset, "RenderSettings-first must keep resolving to it"
    print("[OK] a RenderSettings behind the RenderPass HDA still wins (both orders)")

    # No RenderSettings in the flow -> the RenderPass wrapper is the source
    # (its output is blank, which is the correct "no settings attached" note).
    rop_c = _Node("usdrender_rop", "beauty_fx_debris_010_render",
                  ancestors=[rpass])
    node, fam = resolve(rop_c)
    assert node is rpass and fam == "zebu", \
        "with no RenderSettings, the RenderPass wrapper is the fallback source"
    print("[OK] with no RenderSettings attached, the RenderPass wrapper is the fallback")

    # Two RenderSettings -> keep the first (nearest) RenderSettings, not a later one.
    rset2 = _Node(RS, "ZebuFX.RenderSettings9")
    rop_d = _Node("usdrender_rop", "x_render", ancestors=[rpass, rset, rset2])
    node, _ = resolve(rop_d)
    assert node is rset, "two RenderSettings -> the nearest one wins"
    print("[OK] two RenderSettings -> the nearest one wins")


if __name__ == "__main__":
    test_settings_source_prefers_rendersettings_either_order()
    print("[OK] settings-source resolver tests passed")
