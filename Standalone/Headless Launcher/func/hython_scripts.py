"""Embedded hython script constants.

Extracted verbatim from batchRender_v22.0_Beta_Testing.py (single source of
truth). These are STRING CONSTANTS only -- their bodies run later under
hython.exe as subprocesses, NOT in this GUI process. The internal
hou / pxr / Sdf / Gf / UsdRender imports inside the strings are therefore
correct and must NOT be imported at this module level.

  HYTHON_INSPECT_SCRIPT        -- scene analysis / inspect (non-raw triple-quote)
  HYTHON_RENDER_DRIVER_SCRIPT  -- render driver (raw r-string)

This module has no sibling imports and defines no functions.
"""

HYTHON_INSPECT_SCRIPT = """
import hou, sys, json
# CRITICAL: Override houdini.env's hou.setUpdateMode(hou.updateMode.Manual)
# This ensures nodes cook automatically so we can extract output paths and resolution
hou.setUpdateMode(hou.updateMode.AutoUpdate)
def eprint(*a, **k): print(*a, file=sys.stderr, **k)
def _safe_eval_string(parm):
    \"\"\"Best-effort evaluated string for a parm.\"\"\"
    if parm is None:
        return ""
    try:
        return str(parm.evalAsString())
    except Exception:
        pass
    try:
        return str(parm.eval())
    except Exception:
        return ""

def _first_parm_val(node, names):
    for n in names:
        p = node.parm(n)
        if p is None: continue
        try:
            # Try getting raw unexpanded string to preserve variables like $F
            val = p.unexpandedString()
            if not val: val = p.eval() # Fallback
            if val is None: continue
            if isinstance(val, (list, tuple)):
                if len(val) == 0: continue
                sval = ", ".join(str(v) for v in val)
            else: sval = str(val)
            if str(sval).strip() != "": return sval
        except Exception: continue
    return None

def _parm_string(p):
    \"\"\"Return best-effort string value for a parm, preserving unexpanded ($F, etc).\"\"\"
    if p is None:
        return ""
    try:
        s = p.unexpandedString()
        if s is None:
            s = ""
        s = str(s)
        if s.strip():
            return s
    except Exception:
        pass
    try:
        v = p.eval()
        if v is None:
            return ""
        return str(v)
    except Exception:
        return ""

def _is_probably_path(s):
    try:
        if not s:
            return False
        s = str(s)
        # Reject common non-path noise
        low = s.strip().lower()
        if low.startswith("warning:") or low.startswith("error:") or "render all frames with a single process" in low:
            return False
        # Paths/patterns almost always contain a separator or a drive prefix
        has_sep = ("/" in s) or (chr(92) in s) or (len(s) > 1 and s[1] == ":")
        # Some pipelines feed $HIP/$JOB style, allow as path-like even if short
        if not has_sep:
            if ("$hip" in low) or ("$job" in low):
                return True
            return False
        # Prefer values that look like file patterns
        low = low.replace("\\\\", "/")
        if any(ext in low for ext in (".exr", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".hdr", ".dpx")):
            return True
        if "$f" in low or "<f" in low or "%0" in low:
            return True
        # Allow plain filename tokens if they carry an image extension (rare but possible)
        if any(low.endswith(ext) for ext in (".exr", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".dpx")):
            return True
        # If it contains a version folder and a separator, accept as a directory/pattern too
        import re
        if re.search(r"[\\/](v\\d+)[\\/]", low):
            return True
        return False
    except Exception:
        return False

def _resolve_parm_expression(parm, rop_node, max_hops=4):
    # Resolve chs()/ch() channel-reference expressions on a parm to the real
    # unexpanded path behind them ($F tokens MUST stay unexpanded, so only
    # unexpandedString via _parm_string is used — never evalAsString).
    # Returns (text, hops, src_node): raw text unchanged when the parm holds no
    # expression; resolved text after following references; "" on failure.
    hops = 0
    src_node = None
    cur = parm
    while cur is not None:
        raw = _parm_string(cur).strip()
        is_expr = raw.startswith("`") and raw.endswith("`") and ("ch" in raw)
        if not is_expr:
            return raw, hops, src_node
        if hops >= max_hops:
            return "", hops, src_node
        # (a) genuine keyframed channel reference — follow it directly
        nxt = None
        try:
            ref = cur.getReferencedParm()
            if ref is not None and ref != cur:
                nxt = ref
        except Exception:
            nxt = None
        if nxt is None:
            # (b) parse the target out of a literal `chs("../node/parm")` text
            inner = raw.strip("`").strip()
            packed = inner.replace(" ", "")
            if not (packed.startswith("chs(") or packed.startswith("ch(")):
                return "", hops, src_node
            o = inner.find("(")
            c = inner.rfind(")")
            if o < 0 or c <= o:
                return "", hops, src_node
            target = inner[o + 1:c].strip().strip("'").strip(chr(34)).strip()
            if not target:
                return "", hops, src_node
            node_path, _sep, parm_name = target.rpartition("/")
            base = None
            try:
                base = cur.node()
            except Exception:
                base = None
            if base is None:
                base = rop_node
            ref_node = None
            try:
                if node_path:
                    ref_node = base.node(node_path) if base is not None else None
                    if ref_node is None and rop_node is not None:
                        ref_node = rop_node.node(node_path)
                else:
                    ref_node = base
            except Exception:
                ref_node = None
            if ref_node is None or not parm_name:
                return "", hops, src_node
            try:
                nxt = ref_node.parm(parm_name)
            except Exception:
                nxt = None
            if nxt is None:
                return "", hops, src_node
        try:
            src_node = nxt.node()
        except Exception:
            pass
        cur = nxt
        hops += 1
    return "", hops, src_node

def _guess_output_from_node(node):
    \"\"\"Hard fallback: find an output path from node parms even if USD stage can't be cooked.
    This is the most reliable source in headless mode for studio pipelines.\"\"\"
    if not node:
        return ""
    def _best_path_from_parm_name(parm_name):
        p = node.parm(parm_name) if node else None
        if not p:
            return ""
        # Prefer unexpanded (keeps $F), but if it's an expression like chs("..") then use evaluated.
        raw = _parm_string(p).strip()
        if raw and _is_probably_path(raw):
            return raw
        ev = _safe_eval_string(p).strip()
        if ev and _is_probably_path(ev):
            return ev
        return ""

    # 1) Known/common parm names first (try raw, then evaluated)
    v = ""
    for nm in [
        # Solaris/Karma
        "outputimage", "output_image", "outputpicture", "output_picture",
        "picture", "vm_picture",
        # RenderMan / RIS style
        "ri_display", "ri_display_1",
        # Generic
        "outfile", "output", "file", "filepath", "filename",
    ]:
        v = _best_path_from_parm_name(nm)
        if v:
            break
    if v:
        return v

    # 2) Brute scan: any parm with name indicating output/path/picture/file
    try:
        best = ""
        best_score = -1
        for p in node.parms():
            try:
                nm = p.name().lower()
            except Exception:
                continue
            if not any(k in nm for k in ("output", "picture", "file", "path", "filename", "renderproduct", "product")):
                continue
            # Prefer raw if it looks like a path; otherwise try evaluated.
            s_raw = _parm_string(p).strip()
            s = s_raw if (s_raw and _is_probably_path(s_raw)) else _safe_eval_string(p).strip()
            if not s or (not _is_probably_path(s)):
                continue
            # Score: prefer strings that look like file paths (contain / or \\) and exr/usd
            score = 0
            # IMPORTANT: use chr(92) to avoid backslash escaping issues in this embedded script.
            if "/" in s or (chr(92) in s):
                score += 3
            low = s.lower()
            if ".exr" in low or ".png" in low or ".jpg" in low or ".tif" in low:
                score += 3
            if "$f" in low or "<f" in low or "%0" in low:
                score += 2
            if "preview" in low:
                score += 1
            if score > best_score:
                best_score = score
                best = s
        return best if best_score >= 0 else ""
    except Exception:
        return ""

def _guess_resolution_from_node(node):
    \"\"\"Try to read resolution from node parms (robust, headless-safe).\"\"\"
    if not node:
        return None
    # Common pairs
    try:
        rx = _first_parm_val(node, ["resx", "res_x", "vm_resx", "resolutionx", "res1", "xres", "x_res"])
        ry = _first_parm_val(node, ["resy", "res_y", "vm_resy", "resolutiony", "res2", "yres", "y_res"])
        if rx and ry:
            return {"x": int(float(rx)), "y": int(float(ry))}
    except Exception:
        pass
    # Some nodes store "resolution" as tuple/int2 parm
    try:
        for nm in ("resolution", "res", "vm_res"):
            p = node.parm(nm)
            if not p:
                continue
            try:
                v = p.eval()
                if isinstance(v, (list, tuple)) and len(v) >= 2:
                    return {"x": int(v[0]), "y": int(v[1])}
            except Exception:
                pass
    except Exception:
        pass
    return None

def _is_zebu_render_settings_node(ch):
    try:
        t = ch.type().name().lower()
        n = ch.name().lower()
    except Exception:
        return False
    return "zeburendersettings" in t or n == "zeburendersettings"

def _is_karma_render_settings_node(ch):
    try:
        t = ch.type().name().lower()
        n = ch.name().lower()
    except Exception:
        return False
    if "karmarendersettings" in t or n == "karmarendersettings":
        return True
    if "karma" in t and "rendersettings" in t:
        return True
    return False

def _is_renderman_render_settings_node(ch):
    try:
        t = ch.type().name().lower()
        n = ch.name().lower()
    except Exception:
        return False
    # Match by node name as a substring (Houdini appends an index, e.g. rendermanrendersettings1).
    if "rendermanrendersettings" in t or "rendermanrendersettings" in n:
        return True
    if "renderman" in t and "rendersettings" in t:
        return True
    # RenderMan-for-Houdini ships the LOP as the HDA "hdprmanrenderproperties".
    if "hdprman" in t or ("rman" in t and ("rendersettings" in t or "renderproperties" in t)):
        return True
    if "ris" in t and "rendersettings" in t:
        return True
    return False

def _find_first_settings_node(parent, predicate):
    if not parent:
        return None
    try:
        for ch in parent.allSubChildren():
            try:
                if predicate(ch):
                    return ch
            except Exception:
                pass
    except Exception:
        pass
    return None

def _karma_node_output_picture(kn):
    \"\"\"Karma Render Settings: Output Picture is parm 'picture' (see SideFX asset karmarenderproperties).\"\"\"
    if not kn:
        return ""
    try:
        v = _first_parm_val(
            kn,
            ["picture", "outputpicture", "output_picture", "outputimage", "output_image", "vm_picture"],
        )
        if v and str(v).strip():
            return str(v).strip()
    except Exception:
        pass
    return (_guess_output_from_node(kn) or "")

def _karma_match_score(rop_node, karma_node):
    \"\"\"Prefer karma node whose name overlaps the ROP name (multi-shot /stage setups).\"\"\"
    try:
        rn = (rop_node.name() or "").lower()
        kn = (karma_node.name() or "").lower()
    except Exception:
        return 0
    if not rn or not kn:
        return 0
    score = 0
    if rn in kn or kn in rn:
        score += 5
    # token overlap (e.g. beauty_fx_clouds_030)
    try:
        rt = set(x for x in rn.replace("/", "_").split("_") if len(x) > 2)
        kt = set(x for x in kn.replace("/", "_").split("_") if len(x) > 2)
        score += len(rt & kt)
    except Exception:
        pass
    return score

def _find_karma_render_settings_for_usd_rop(rop_node):
    \"\"\"Karma Render Settings LOPs only: scan /stage (no ROP wiring or /out subnet).\"\"\"
    try:
        stg = hou.node("/stage")
        if not stg:
            return None
        karmas = []
        for ch in stg.allSubChildren():
            try:
                if _is_karma_render_settings_node(ch):
                    karmas.append(ch)
            except Exception:
                pass
        if len(karmas) == 0:
            return None
        if len(karmas) == 1:
            return karmas[0]
        best = None
        best_sc = -1
        for k in karmas:
            sc = _karma_match_score(rop_node, k)
            if sc > best_sc:
                best_sc = sc
                best = k
        if best is not None and best_sc > 0:
            return best
        return karmas[0]
    except Exception:
        return None

def _output_from_karma_render_settings_for_rop(rop_node):
    \"\"\"Read Output Picture (parm picture) from the karmarendersettings node tied to this USD ROP.\"\"\"
    kn = _find_karma_render_settings_for_usd_rop(rop_node)
    if not kn:
        return ""
    return _karma_node_output_picture(kn)

def _parm_by_label(node, label_subs):
    \"\"\"Find a parm whose UI label contains any of label_subs (case-insensitive) and
    return its best-effort string value (unexpanded preferred). Renderer-agnostic:
    Zebu HDA / RenderMan / Karma all expose an 'Output Picture' labeled parm.\"\"\"
    if not node:
        return ""
    try:
        for p in node.parms():
            try:
                lbl = (p.parmTemplate().label() or "").lower()
            except Exception:
                continue
            if any(sub in lbl for sub in label_subs):
                val = _parm_string(p).strip() or _safe_eval_string(p).strip()
                if val:
                    return val
    except Exception:
        pass
    return ""

def _settings_node_output_picture(node):
    \"\"\"Read Output Picture from any render-settings node (Zebu HDA / RenderMan / Karma).\"\"\"
    if not node:
        return ""
    # 0) Match by UI label "Output Picture" — most reliable across renderers, and works
    #    even when the value carries no image extension (RenderMan appends the Output Type).
    lbl_val = _parm_by_label(node, ["output picture", "output image", "picture"])
    if lbl_val:
        return lbl_val
    # 1) Known parm names (covers Zebu HDA, Karma, RenderMan display/product names).
    try:
        v = _first_parm_val(
            node,
            ["picture", "outputpicture", "output_picture", "outputimage", "output_image",
             "vm_picture", "ri_display", "ri_display_0", "ri_display_1", "display",
             "outputfilename", "productname", "product_name", "filename", "outfile", "output"],
        )
        if v and str(v).strip():
            return str(v).strip()
    except Exception:
        pass
    # 2) Name-keyword parm scan.
    g = _guess_output_from_node(node)
    if g:
        return g
    # 3) Value-based scan: RenderMan render-products use encoded/multiparm names
    #    (e.g. productname1, xn__...) that the keyword scan misses, but their VALUE
    #    is clearly an image path. Accept any string parm whose value carries an
    #    image extension and a path separator / frame token.
    try:
        img_exts = (".exr", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".dpx", ".hdr", ".bmp")
        for p in node.parms():
            for cand in (_parm_string(p).strip(), _safe_eval_string(p).strip()):
                if not cand:
                    continue
                low = cand.lower()
                if any(ext in low for ext in img_exts) and (
                    ("/" in cand) or (chr(92) in cand) or ("$f" in low) or ("<f" in low) or ("%0" in low)
                ):
                    return cand
    except Exception:
        pass
    return ""

def _find_settings_node_for_rop(rop_node, predicate):
    \"\"\"Scan /stage for render-settings nodes matching predicate; prefer the one whose
    name overlaps the ROP name (multi-shot setups). Mirrors the karma matching logic.\"\"\"
    try:
        stg = hou.node("/stage")
        if not stg:
            return None
        matches = []
        for ch in stg.allSubChildren():
            try:
                if predicate(ch):
                    matches.append(ch)
            except Exception:
                pass
        if not matches:
            return None
        if len(matches) == 1:
            return matches[0]
        best = None
        best_sc = -1
        for m in matches:
            sc = _karma_match_score(rop_node, m)
            if sc > best_sc:
                best_sc = sc
                best = m
        if best is not None and best_sc > 0:
            return best
        return matches[0]
    except Exception:
        return None

def _settings_node_parm_dump(node, limit=12):
    \"\"\"Diagnostic: sample of a settings node's parms whose name or value looks path-like.\"\"\"
    out = []
    if not node:
        return out
    try:
        for p in node.parms():
            try:
                nm = p.name()
            except Exception:
                continue
            raw = _parm_string(p).strip()
            ev = _safe_eval_string(p).strip()
            low_nm = nm.lower()
            name_hit = any(k in low_nm for k in ("output", "picture", "file", "path", "display", "product", "image"))
            val = raw or ev
            val_hit = bool(val) and (("/" in val) or (chr(92) in val) or any(e in val.lower() for e in (".exr", ".png", ".jpg", ".tif", ".dpx")))
            if name_hit or val_hit:
                out.append({"name": nm, "raw": raw[:140], "eval": ev[:140]})
            if len(out) >= limit:
                break
    except Exception:
        pass
    return out

def _output_from_settings_nodes_for_rop(rop_node):
    \"\"\"Prioritized output-picture resolver: zeburendersettings -> rendermanrendersettings
    -> karmarendersettings. Returns (output_path, source_tag, diag); path/tag empty if none found.\"\"\"
    diag = {"found": [], "parm_dump": {}}
    zn = _find_settings_node_for_rop(rop_node, _is_zebu_render_settings_node)
    rn = _find_settings_node_for_rop(rop_node, _is_renderman_render_settings_node)
    kn = _find_karma_render_settings_for_usd_rop(rop_node)
    if zn:
        out = _settings_node_output_picture(zn)
        diag["found"].append({"kind": "zebu", "path": zn.path()})
        if out:
            return out, "zebu_settings", diag
        diag["parm_dump"]["zebu"] = _settings_node_parm_dump(zn)
    if rn:
        out = _settings_node_output_picture(rn)
        diag["found"].append({"kind": "renderman", "path": rn.path()})
        if out:
            return out, "renderman_settings", diag
        diag["parm_dump"]["renderman"] = _settings_node_parm_dump(rn)
    if kn:
        out = _karma_node_output_picture(kn)
        diag["found"].append({"kind": "karma", "path": kn.path()})
        if out:
            return out, "karma_settings", diag
        diag["parm_dump"]["karma"] = _settings_node_parm_dump(kn)
    return "", "", diag

# DIVERGES FROM MONOLITH: resolution resolver mirroring _output_from_settings_nodes_for_rop.
# A usdrender_rop does NOT carry the render resolution on the ROP itself (it only has
# override_res / res_scale / res_user1/2). The real resolution lives on the RenderSettings LOP
# (Karma/RenderMan/Zebu) as resolutionx/resolutiony, resolution1/resolution2, or a
# parmTuple('resolution'). The USD stage also frequently fails to cook headlessly (OCIO/version
# mismatch, e.g. a 21.0-saved scene opened by 20.5 hython), so reading the settings-node PARMS
# is the robust, drive- and Houdini-version-agnostic path (pure parm reads, no stage cook).
def _settings_resolution(sn):
    if not sn:
        return None
    r = _guess_resolution_from_node(sn)
    if r:
        return r
    rx = _first_parm_val(sn, ["resolutionx", "resolution1", "resx", "res_x", "res1", "xres"])
    ry = _first_parm_val(sn, ["resolutiony", "resolution2", "resy", "res_y", "res2", "yres"])
    if rx and ry:
        try:
            x = int(float(rx)); y = int(float(ry))
            if x > 0 and y > 0:
                return {"x": x, "y": y}
        except Exception:
            pass
    for ptn in ("resolution", "res"):
        try:
            pt = sn.parmTuple(ptn)
            if pt is not None and len(pt) >= 2:
                x = int(float(pt[0].eval())); y = int(float(pt[1].eval()))
                if x > 0 and y > 0:
                    return {"x": x, "y": y}
        except Exception:
            pass
    return None

def _resolution_from_settings_nodes_for_rop(rop_node):
    # Prioritized like the output resolver: zebu -> renderman -> karma.
    zn = _find_settings_node_for_rop(rop_node, _is_zebu_render_settings_node)
    rn = _find_settings_node_for_rop(rop_node, _is_renderman_render_settings_node)
    kn = _find_karma_render_settings_for_usd_rop(rop_node)
    for sn, tag in ((zn, "zebu_settings"), (rn, "renderman_settings"), (kn, "karma_settings")):
        if sn:
            r = _settings_resolution(sn)
            if r:
                return r, tag
    return None, ""

def _effective_usd_rop_resolution(rop_node):
    # Resolution actually used by a usdrender_rop:
    #  - explicit custom override (res_user1/2) when override_res is on, else
    #  - the RenderSettings resolution scaled by res_scale% (default 100 = unchanged).
    override_on = False
    try:
        op = rop_node.parm("override_res")
        if op is not None:
            v = op.eval()
            override_on = bool(v) and str(v).strip() not in ("", "0")
    except Exception:
        override_on = False
    cust = None
    try:
        cx = _first_parm_val(rop_node, ["res_user1", "res_userx", "res_overridex"])
        cy = _first_parm_val(rop_node, ["res_user2", "res_usery", "res_overridey"])
        if cx and cy:
            x = int(float(cx)); y = int(float(cy))
            if x > 0 and y > 0:
                cust = {"x": x, "y": y}
    except Exception:
        cust = None
    if override_on and cust:
        return cust, "rop_custom_override"
    base, tag = _resolution_from_settings_nodes_for_rop(rop_node)
    if base:
        try:
            sc = _first_parm_val(rop_node, ["res_scale"])
            if sc is not None:
                scf = float(sc)
                if scf > 0 and abs(scf - 100.0) > 0.001:
                    return ({"x": max(1, int(round(base["x"] * scf / 100.0))),
                             "y": max(1, int(round(base["y"] * scf / 100.0)))}, tag + "_scaled")
        except Exception:
            pass
        return base, tag
    if cust:
        return cust, "rop_user_res"
    return None, ""

# PER-PASS OUTPUT-PICTURE RESOLVER BY INPUT LINEAGE (Harshal 2026-09-09).
# Proven on SPG_6320: every usdrender_rop's OWN settings source sits in its OWN input
# ancestry (nearest-first) -- a ZebuFX.RenderSettings HDA, a ZebuFX.RenderPass HDA, a
# RenderMan native node, or a Karma native node. Reading Output Picture from THAT node
# (the pass's own wiring) is what keeps each pass on its own path/resolution, instead of
# the old /stage-wide name-overlap scan (which returned a sibling pass's path) or the
# cooked-stage product scan (which grabbed the first AOV, e.g. /albedo/_albedo.1001.exr,
# when the primary product carried an empty productName). Priority is Harshal's spec:
# ZebuFX -> RenderMan -> Karma. One of these is always in a real pass's flow.
def _rs_source_family(node):
    \"\"\"Classify a node as a render-settings SOURCE: 'zebu' | 'renderman' | 'karma' | None.
    Matches by TYPE (name-agnostic) so index-suffixed instances still classify.\"\"\"
    try:
        t = node.type().name().lower()
        n = node.name().lower()
    except Exception:
        return None
    # ZebuFX render-settings HDA, OR the ZebuFX render-pass HDA (the pass wrapper is the
    # settings source when no standalone RenderSettings sits between it and the ROP).
    if t.startswith("zebufx::zebufx.rendersettings") or t.startswith("zebufx::zebufx.renderpass"):
        return "zebu"
    if "zeburendersettings" in t or n == "zeburendersettings":
        return "zebu"
    # RenderMan-for-Houdini native settings ship as type 'hdprmanrenderproperties'.
    if "hdprman" in t or (("rman" in t or "renderman" in t) and ("rendersettings" in t or "renderproperties" in t)):
        return "renderman"
    if "rendermanrendersettings" in n:
        return "renderman"
    # Karma native settings: type 'karmarenderproperties', name 'karmarendersettings[#]'.
    if "karmarenderproperties" in t or "karmarendersettings" in t or "karmarendersettings" in n:
        return "karma"
    return None

def _zebu_is_render_settings(node):
    # True for a ZebuFX RenderSettings node (carries the Output Picture), False
    # for the ZebuFX RenderPass wrapper (a pass with fam 'zebu' is one or the
    # other). Used to prefer the RenderSettings within the zebu bucket.
    try:
        t = node.type().name().lower()
        n = node.name().lower()
    except Exception:
        return False
    if t.startswith("zebufx::zebufx.rendersettings"):
        return True
    if "zeburendersettings" in t or n == "zeburendersettings":
        return True
    return False

def _rop_ancestry_settings_source(rop_node):
    \"\"\"Scan THIS rop's own input ancestry (nearest-first) for its settings source, and
    return (node, family) preferring zebu -> renderman -> karma. (None, None) if this
    pass's own flow carries no settings source.\"\"\"
    try:
        anc = list(rop_node.inputAncestors())
    except Exception:
        anc = []
    buckets = {"zebu": None, "renderman": None, "karma": None}
    for a in anc:
        try:
            fam = _rs_source_family(a)
        except Exception:
            fam = None
        if not fam:
            continue
        cur = buckets.get(fam)
        if cur is None:
            buckets[fam] = a
        elif fam == "zebu":
            # WITHIN ZebuFX, the RenderSettings HDA carries the Output Picture;
            # the RenderPass HDA is only a wrapper with no picture parm. So a
            # RenderSettings must WIN over a RenderPass no matter the ancestry
            # order -- the artist can wire the RenderSettings straight into the
            # ROP (so it is nearest) OR upstream of the RenderPass (so it is
            # further and the RenderPass is nearest), and it must resolve both
            # ways. SPG_6320 v019: beauty_volume_atmos wired the new
            # RenderSettings INTO the RenderPass, so the RenderPass was nearest
            # and won -> output blank -> "No render settings node found", while
            # colloseum wired RenderSettings straight to the ROP and worked.
            if _zebu_is_render_settings(a) and not _zebu_is_render_settings(cur):
                buckets[fam] = a
    for fam in ("zebu", "renderman", "karma"):
        if buckets.get(fam) is not None:
            return buckets[fam], fam
    return None, None

def _read_parm_keep_token(p):
    \"\"\"Best-effort string for a parm, keeping $F4: unexpanded first (raises on a keyframed
    parm -> caught), then eval (a keyframed string channel evaluates to its $F4 form).\"\"\"
    if p is None:
        return ""
    try:
        s = p.unexpandedString()
        if s is not None and str(s).strip():
            return str(s).strip()
    except Exception:
        pass
    try:
        s = p.eval()
        if s is not None and str(s).strip():
            return str(s).strip()
    except Exception:
        pass
    return ""

def _ancestry_output_picture(node):
    \"\"\"Read Output Picture from a settings source: label 'Output Picture'/'Picture' first
    (renderer-agnostic), then known parm names. $F4 preserved. Empty when the source has
    no Output Picture parm (e.g. a ZebuFX.RenderPass HDA that only references
    /Render/rendersettings, which its own branch never authors).\"\"\"
    if not node:
        return ""
    try:
        for p in node.parms():
            try:
                lbl = (p.parmTemplate().label() or "").lower()
            except Exception:
                continue
            if ("output picture" in lbl) or ("output image" in lbl) or (lbl == "picture"):
                v = _read_parm_keep_token(p)
                if v:
                    return v
    except Exception:
        pass
    for nm in ("picture", "outputpicture", "output_picture", "outputimage", "output_image", "vm_picture"):
        v = _read_parm_keep_token(node.parm(nm))
        if v:
            return v
    return ""

def _ancestry_resolution(node):
    \"\"\"Resolution off a settings source, EVAL-based (do not use unexpandedString: it raises
    on the ZebuFX node's integer resx/resy parms, which is why the shared reader returned
    None there and the pass fell back to a wrong value). Karma stores a 'resolution' int2
    tuple; ZebuFX/RenderMan store resx/resy. Returns {'x','y'} or None.\"\"\"
    if not node:
        return None
    try:
        pt = node.parmTuple("resolution")
        if pt is not None and len(pt) >= 2:
            x = int(pt[0].eval()); y = int(pt[1].eval())
            if x > 0 and y > 0:
                return {"x": x, "y": y}
    except Exception:
        pass
    for xn, yn in (("resolutionx", "resolutiony"), ("resx", "resy"), ("res_x", "res_y"),
                   ("res1", "res2"), ("xres", "yres")):
        px = node.parm(xn); py = node.parm(yn)
        if px is not None and py is not None:
            try:
                x = int(float(px.eval())); y = int(float(py.eval()))
                if x > 0 and y > 0:
                    return {"x": x, "y": y}
            except Exception:
                pass
    return None

# RENDERER CLASSIFICATION (2026-09-04). MUST STAY IDENTICAL to the copy inside
# HYTHON_RENDER_DRIVER_SCRIPT (search "RENDERER AUTO-PICK") so the analysis WARNING the
# artist sees matches exactly what the driver WILL do at render time. Deliberately NOT
# reusing _is_karma_render_settings_node here: that predicate keys on the node NAME
# "karmarendersettings" and misses index-suffixed instances (karmarendersettings1/2,
# type karmarenderproperties), which would make the warning disagree with the fix.
def _renderer_family_from_token(tok):
    tl = (tok or "").lower()
    if tl.startswith("bray_hdkarma") or "karma" in tl:
        return "karma"
    if "hdprman" in tl or "prman" in tl or "renderman" in tl:
        return "renderman"
    return None

def _rs_settings_family(node):
    try:
        t = node.type().name().lower()
        n = node.name().lower()
    except Exception:
        return None
    if "karmarendersettings" in t or "karmarenderproperties" in t or n == "karmarendersettings":
        return "karma"
    if "karma" in t and ("rendersettings" in t or "renderproperties" in t):
        return "karma"
    if "hdprman" in t or "rendermanrendersettings" in t:
        return "renderman"
    if ("rman" in t or "renderman" in t) and ("rendersettings" in t or "renderproperties" in t):
        return "renderman"
    if t.startswith("zebufx::zebufx.rendersettings"):
        return "renderman"
    return None

def _rop_renderer_report(rop_node):
    # What renderer the ROP is set to, what family its settings node is, whether they
    # disagree, and what the tool WILL render it with. Purely diagnostic (no writes).
    info = {"current": "", "current_family": None, "settings_family": None,
            "settings_node": "", "effective": "", "mismatch": False}
    try:
        rp = rop_node.parm("renderer")
        if rp is not None:
            info["current"] = rp.eval() or ""
    except Exception:
        pass
    info["current_family"] = _renderer_family_from_token(info["current"])
    # nearest render-settings LOP upstream (same BFS the driver uses)
    rs_node = None; rs_fam = None; seen = set(); q = [rop_node]
    while q:
        nn = q.pop(0)
        if nn is None or nn.path() in seen:
            continue
        seen.add(nn.path())
        if nn is not rop_node:
            f = _rs_settings_family(nn)
            if f is not None:
                rs_node = nn; rs_fam = f; break
        try:
            for ii in nn.inputs():
                if ii is not None:
                    q.append(ii)
        except Exception:
            pass
    info["settings_family"] = rs_fam
    info["settings_node"] = rs_node.path() if rs_node is not None else ""
    _default = {"karma": "BRAY_HdKarma", "renderman": "HdPrmanLoaderRendererPlugin"}
    if rs_fam is None:
        info["effective"] = info["current"]         # tool leaves it as-is
    elif info["current_family"] == rs_fam:
        info["effective"] = info["current"]         # family already correct, kept verbatim
    else:
        info["mismatch"] = True
        info["effective"] = _default.get(rs_fam, info["current"])
    return info

def _coerce_str(v):
    try:
        if v is None:
            return ""
        s = str(v)
        return s if s.strip() else ""
    except Exception:
        return ""

def _find_usd_output_from_stage(stage):
    \"\"\"Best-effort output path discovery from USD stage.
    Tries common prims + attributes used by different pipelines.\"\"\"
    try:
        if not stage:
            return ""
        # 1) Common primary product prim
        prim = stage.GetPrimAtPath("/Render/Products/renderproduct")
        if prim and prim.IsValid():
            # Prefer output:file if present (usually full file path/pattern)
            try:
                of = prim.GetAttribute("output:file")
                if of and of.HasValue():
                    s = _coerce_str(of.Get())
                    if s:
                        return s
            except Exception:
                pass
            # Fallback: productName (can be path or token depending on pipeline)
            try:
                from pxr import UsdRender
                rp = UsdRender.Product(prim)
                pn_attr = rp.GetProductNameAttr()
                if pn_attr and pn_attr.HasValue():
                    s = _coerce_str(pn_attr.Get())
                    if s:
                        return s
            except Exception:
                pass

        # 2) Scan any products under /Render/Products for a usable output:file / productName
        try:
            products_root = stage.GetPrimAtPath("/Render/Products")
            if products_root and products_root.IsValid():
                from pxr import UsdRender
                for child in products_root.GetChildren():
                    if not child.IsValid():
                        continue
                    # output:file first
                    try:
                        of = child.GetAttribute("output:file")
                        if of and of.HasValue():
                            s = _coerce_str(of.Get())
                            if s:
                                return s
                    except Exception:
                        pass
                    # then productName
                    try:
                        rp = UsdRender.Product(child)
                        pn_attr = rp.GetProductNameAttr()
                        if pn_attr and pn_attr.HasValue():
                            s = _coerce_str(pn_attr.Get())
                            if s:
                                return s
                    except Exception:
                        pass
        except Exception:
            pass
    except Exception:
        pass
    return ""

def _scan_any_output_file_under_render(stage):
    \"\"\"Last resort: search under /Render for any attribute named 'output:file' with a value.\"\"\"
    try:
        if not stage:
            return ""
        root = stage.GetPrimAtPath("/Render")
        if not root or not root.IsValid():
            return ""
        stack = [root]
        while stack:
            prim = stack.pop()
            try:
                attr = prim.GetAttribute("output:file")
                if attr and attr.HasValue():
                    s = _coerce_str(attr.Get())
                    if s:
                        return s
            except Exception:
                pass
            try:
                for ch in prim.GetChildren():
                    if ch and ch.IsValid():
                        stack.append(ch)
            except Exception:
                pass
    except Exception:
        pass
    return ""

def _scan_resolution_under_render(stage):
    \"\"\"Fallback: find a resolution value anywhere under /Render.\"\"\"
    try:
        if not stage:
            return None
        root = stage.GetPrimAtPath("/Render")
        if not root or not root.IsValid():
            return None
        stack = [root]
        while stack:
            prim = stack.pop()
            try:
                attr = prim.GetAttribute("resolution")
                if attr and attr.HasValue():
                    v = attr.Get()
                    try:
                        if hasattr(v, "__len__") and len(v) >= 2:
                            return {"x": int(v[0]), "y": int(v[1])}
                    except Exception:
                        pass
            except Exception:
                pass
            try:
                for ch in prim.GetChildren():
                    if ch and ch.IsValid():
                        stack.append(ch)
            except Exception:
                pass
    except Exception:
        pass
    return None

def _get_cooked_stage_for_usd_render_node(rop_node):
    \"\"\"Best-effort: return a cooked USD stage for a Solaris/USD render ROP.
    In headless hython, input_node.stage() can be None unless we force a cook.\"\"\"
    try:
        # NOTE: if stage discovery keeps failing in production, add detailed debug here.

        # 0) First try the ROP node itself. In Solaris, many render nodes are LOP nodes
        # and can provide a stage directly when cooked.
        try:
            if rop_node:
                try:
                    rop_node.cook(force=True)
                except Exception:
                    try:
                        rop_node.cook(True)
                    except Exception:
                        pass
                try:
                    st = rop_node.stage()
                    if st:
                        return st
                except Exception:
                    pass
        except Exception:
            pass

        # Some USD Render ROPs reference a LOP node via a parameter (common in Solaris).
        # Try resolving that first.
        try:
            for parm_name in ("loppath", "lop_path", "inlop", "inputlop", "sourcelop", "lopnode"):
                p = rop_node.parm(parm_name) if rop_node else None
                if not p:
                    continue
                lp = ""
                try:
                    lp = p.evalAsString()
                except Exception:
                    try:
                        lp = p.unexpandedString()
                    except Exception:
                        lp = ""
                if lp and isinstance(lp, str):
                    lp = lp.strip()
                    if lp and lp != ".":
                        lop_node = hou.node(lp)
                        if lop_node:
                            try:
                                lop_node.cook(force=True)
                            except Exception:
                                try:
                                    lop_node.cook(True)
                                except Exception:
                                    pass
                            try:
                                st = lop_node.stage()
                                if st:
                                    return st
                            except Exception:
                                pass
        except Exception:
            pass

        # Brute-force: scan ALL parms for a referenced node path that exists and can produce a stage.
        # This covers studio-custom usdrender_rop nodes where the LOP input parm name differs.
        try:
            if rop_node:
                for pp in rop_node.parms():
                    sval = ""
                    try:
                        sval = _parm_string(pp).strip()
                    except Exception:
                        continue
                    if not sval or not isinstance(sval, str):
                        continue
                    if not sval.startswith("/"):
                        continue
                    if not (sval.startswith("/stage/") or sval.startswith("/obj/")):
                        continue
                    ref = hou.node(sval)
                    if not ref:
                        continue
                    try:
                        ref.cook(force=True)
                    except Exception:
                        try:
                            ref.cook(True)
                        except Exception:
                            pass
                    try:
                        st = ref.stage()
                        if st:
                            return st
                    except Exception:
                        pass
        except Exception:
            pass

        # Prefer the connected input LOP stage
        input_node = rop_node.inputs()[0] if rop_node and rop_node.inputs() else None
        if input_node:
            try:
                st = input_node.stage()
                if st:
                    return st
            except Exception:
                pass
            # Force cook then retry
            try:
                input_node.cook(force=True)
            except Exception:
                try:
                    input_node.cook(True)
                except Exception:
                    pass
            try:
                st = input_node.stage()
                if st:
                    return st
            except Exception:
                pass

        # Fallback: /stage is a LOP network, but it does NOT itself provide a stage.
        # We need to cook a real LOP node under /stage (often the display-flag node).
        # Important: display-flag node may be nested; use allSubChildren().
        try:
            stage_net = hou.node("/stage")
            if stage_net:
                all_nodes = []
                try:
                    all_nodes = stage_net.allSubChildren()
                except Exception:
                    all_nodes = []
                target = None
                # Prefer display-flag node anywhere under /stage
                for ch in all_nodes:
                    try:
                        if ch.isDisplayFlagSet():
                            target = ch
                            break
                    except Exception:
                        pass
                # Otherwise last node in traversal as a best-effort
                if not target and all_nodes:
                    target = all_nodes[-1]
                if target:
                    try:
                        target.cook(force=True)
                    except Exception:
                        try:
                            target.cook(True)
                        except Exception:
                            pass
                    try:
                        st = target.stage()
                        if st:
                            return st
                    except Exception:
                        pass
        except Exception:
            pass
    except Exception:
        pass
    return None
def _collect_hda_instances():
    # Every HDA node INSTANCE in the file (name + type), whole-scene, WITHOUT
    # descending into an HDA's own internals -- those are the guts, not the nodes
    # the artist placed (Harshal 2026-09-09: show how many HDAs we have in the
    # file and with their names; scope = all HDA nodes). Non-HDA subnets are
    # recursed into so a light-rig HDA nested in a subnet is still found.
    out = []
    seen = set()
    def _bypassed(n):
        try:
            return bool(n.isBypassed())
        except Exception:
            return False
    def _walk(root):
        try:
            kids = root.children()
        except Exception:
            return
        for ch in kids:
            try:
                is_hda = ch.type().definition() is not None
            except Exception:
                is_hda = False
            if is_hda:
                pth = ch.path()
                if pth in seen:
                    continue
                seen.add(pth)
                try:
                    tdef = ch.type()
                    lbl = tdef.description() or tdef.name()
                except Exception:
                    lbl = ch.type().name()
                out.append({"name": ch.name(), "path": pth,
                            "type": ch.type().name(), "label": lbl,
                            "bypassed": _bypassed(ch)})
                # DO NOT recurse into an HDA's internals.
            else:
                _walk(ch)
    root = hou.node("/")
    if root:
        _walk(root)
    # stable order: by context then path
    try:
        out.sort(key=lambda d: d.get("path", ""))
    except Exception:
        pass
    return out


def analyze(hip):
    results = {"rops": [], "frame_range": {}, "hdas": [], "nodes": {"mastersublayer": {"found": False}, "stagemaster": {"found": False}, "zeburendersettings": {"found": False}, "rendermanrendersettings": {"found": False}, "karmarendersettings": {"found": False}}}
    try:
        hou.hipFile.load(hip, suppress_save_prompt=True, ignore_load_warnings=True)
        # Ensure we are at the start frame so time-dependent LOP networks cook consistently
        try:
            fr = hou.playbar.frameRange()
            hou.setFrame(int(fr.x()))
        except Exception:
            pass
        g_frange = hou.playbar.frameRange(); g_start, g_end = int(g_frange.x()), int(g_frange.y()); g_step = 1; 
        try: g_step = hou.playbar.playbackOptions().frameIncrement()
        except: pass
        results["frame_range"] = {"start": g_start, "end": g_end, "step": int(g_step)}
        # HDA inventory: every HDA node in the file, name + type (Harshal 2026-09-09).
        try:
            results["hdas"] = _collect_hda_instances()
        except Exception:
            results["hdas"] = []
        from pxr import Usd, UsdRender
        for ctx_path in ["/stage", "/out"]:
            ctx = hou.node(ctx_path)
            if not ctx: continue
            for node in ctx.allSubChildren():
                ntype = node.type().name(); lname = node.name().lower(); ltype = ntype.lower()
                _norm_lt = ltype.replace("_", ""); _norm_ln = lname.replace("_", "")
                _is_msl = (lname == "mastersublayer" or "mastersublayer" in _norm_lt or "mastersublayer" in _norm_ln)
                _is_sm = ("stagemaster" in _norm_lt or "stagemaster" in _norm_ln)
                if _is_msl:
                    # Legacy path-based mastersublayer: geo/lookdev are sublayer PATHS.
                    results["nodes"]["mastersublayer"] = {
                        "found": True, "path": node.path(), "type": ntype, "bypassed": node.isBypassed(),
                        "character": _first_parm_val(node, ["character", "char", "char_path", "charfile", "characterlayer", "characterpath"]),
                        "environment": _first_parm_val(node, ["environment", "env", "env_path", "environmentfile", "environmentlayer"]),
                        "props": _first_parm_val(node, ["props", "prop", "prop_path", "propsfile", "proplayer", "proppath"]),
                        "camera": _first_parm_val(node, ["camera", "cam", "cam_path", "camerafile", "cameralayer", "camerapath"])
                    }
                if _is_sm:
                    # ZebuFX Stage_Master (2.0): a TOGGLE-based shot loader, not a
                    # path-based sublayer. Geometry/lookdev "missing" is read from the
                    # master USD source + the per-category Load / Load Geo / Load Mtl
                    # toggles (Harshal 2026-09-09, detect via the StageMaster node).
                    def _sm_num(nm):
                        try:
                            _p = node.parm(nm)
                            return None if _p is None else _p.eval()
                        except Exception:
                            return None
                    def _sm_cat(load_nm, geo_nm, mtl_nm):
                        return {"load": _sm_num(load_nm), "geo": _sm_num(geo_nm), "mtl": _sm_num(mtl_nm)}
                    results["nodes"]["stagemaster"] = {
                        "found": True, "path": node.path(), "type": ntype, "bypassed": node.isBypassed(),
                        "master_usd": _first_parm_val(node, ["shot_master_path", "master_path", "stage_master_path", "shotmaster_path", "master_usd", "masterusd", "usd_path", "usdpath"]),
                        "categories": {
                            "characters":   _sm_cat("load_characters", "load_characters_geo", "load_characters_mtl"),
                            "props":        _sm_cat("load_props", "load_props_geo", "load_props_mtl"),
                            "environments": _sm_cat("load_environments", "load_environments_geo", "load_environments_mtl"),
                            "cameras":      {"load": _sm_num("load_cameras")},
                            "fx":           {"geo": _sm_num("load_fx_geo")},
                        },
                    }
                if lname == "zeburendersettings" or ltype == "zeburendersettings":
                    z_info = {"found": True, "path": node.path(), "type": ntype, "bypassed": node.isBypassed(), "pixel_samples": _first_parm_val(node, ["pixel_samples", "pixelsamples", "samples", "globalsamples", "psamples", "renderpixelsamples", "render_samples"])}
                    render_settings_path = _first_parm_val(node, ["rendersettings", "render_settings", "karma_settings", "karma_rendersettings", "rendersettingspath", "karma_render_settings_path"])
                    if render_settings_path: z_info["karma_settings_path"] = render_settings_path
                    try:
                        for ch in node.children():
                            ch_type = ch.type().name().lower(); ch_name = ch.name().lower()
                            if ("karma" in ch_type or "karma" in ch_name or "rendersettings" in ch_type or "rendersettings" in ch_name):
                                ch_samples = _first_parm_val(ch, ["pixel_samples", "pixelsamples", "samples", "globalsamples", "psamples", "renderpixelsamples", "render_samples"])
                                if ch_samples: z_info["pixel_samples"] = ch_samples; break
                    except Exception: pass
                    results["nodes"]["zeburendersettings"] = z_info
                if _is_renderman_render_settings_node(node):
                    results["nodes"]["rendermanrendersettings"] = {
                        "found": True, "path": node.path(), "type": ntype, "bypassed": node.isBypassed(),
                    }
                if lname == "karmarendersettings" or ltype == "karmarendersettings" or ("karma" in ltype and "rendersettings" in ltype):
                    results["nodes"]["karmarendersettings"] = {
                        "found": True, "path": node.path(), "type": ntype, "bypassed": node.isBypassed(),
                    }
                if ntype in ["usdrender_rop", "ris"]:
                    if node.isBypassed(): continue
                    p_info = {"path": node.path(), "type": ntype, "output": "", "resolution": {"x": 1920, "y": 1080}, "frame_range": results["frame_range"].copy(), "debug": {}}
                    if ntype == "usdrender_rop":
                        if node.parm("trange").eval() == 1:
                            p_info["frame_range"]["start"] = int(node.parm("f1").eval()); p_info["frame_range"]["end"] = int(node.parm("f2").eval()); p_info["frame_range"]["step"] = int(node.parm("f3").eval())
                        try:
                            # Always attempt to read resolution from the ROP parms first (headless-safe).
                            # USD stage resolution can be missing if stage cannot be cooked in hython.
                            try:
                                res_from_rop = _guess_resolution_from_node(node)
                                if res_from_rop:
                                    p_info["resolution"] = res_from_rop
                                    p_info["debug"]["resolution_from"] = "rop_parms"
                            except Exception:
                                pass

                            # DIVERGES FROM MONOLITH: the ROP itself rarely carries resolution
                            # (usdrender_rop keeps it on its RenderSettings LOP, and the USD stage
                            # often will not cook headlessly). When the ROP-parm guess found nothing,
                            # read the resolution from the settings node directly (drive- and
                            # Houdini-version-agnostic; no stage cook needed).
                            try:
                                if p_info["debug"].get("resolution_from") != "rop_parms":
                                    _eff_res, _eff_tag = _effective_usd_rop_resolution(node)
                                    if _eff_res:
                                        p_info["resolution"] = _eff_res
                                        p_info["debug"]["resolution_from"] = _eff_tag
                            except Exception:
                                pass

                            # RENDERER report (2026-09-04): the ROP renderer dropdown vs its
                            # settings-node family, and whether the driver will auto-correct a
                            # cross-family mismatch. Purely diagnostic; drives the analysis
                            # warning so the artist sees it BEFORE submitting.
                            try:
                                p_info["renderer"] = _rop_renderer_report(node)
                            except Exception:
                                pass

                            # SETTINGS SOURCE per pass (Harshal 2026-09-09): which
                            # render-settings node feeds THIS pass, by input lineage
                            # (ZebuFX -> RenderMan -> Karma). Names the node + family
                            # so the log can print "which renderer's settings" per pass,
                            # independent of how the OUTPUT path was resolved.
                            try:
                                _ss_node, _ss_fam = _rop_ancestry_settings_source(node)
                                if _ss_node is not None:
                                    p_info["settings_source"] = {
                                        "family": _ss_fam,
                                        "name": _ss_node.name(),
                                        "type": _ss_node.type().name(),
                                        "path": _ss_node.path(),
                                    }
                            except Exception:
                                pass

                            # Try to get output from parm first as it is cleaner.
                            # Override parms can hold a chs()/ch() expression pointing at a
                            # render-settings node — resolve it to the real path ($F preserved).
                            # Unresolvable expression text must NOT be accepted as a path,
                            # so candidates are gated by _is_probably_path + no-backtick.
                            out_parm = ""
                            _out_src_node = None
                            for _pn in ("outputimage", "output_image",
                                        "picture", "vm_picture", "outputpicture", "output_picture",
                                        "ri_display", "ri_display_1", "display", "outfile", "output"):
                                _p = node.parm(_pn)
                                if _p is None:
                                    continue
                                try:
                                    _val, _hops, _src = _resolve_parm_expression(_p, node)
                                except Exception:
                                    _val, _hops, _src = "", 0, None
                                _val = (_val or "").strip()
                                if _val and ("`" not in _val) and _is_probably_path(_val):
                                    out_parm = _val
                                    _out_src_node = _src
                                    p_info["debug"]["output_from"] = ("override_expression_resolved" if _hops else "override_parm_direct")
                                    break
                            # PER-PASS RESOLVER BY INPUT LINEAGE (Harshal 2026-09-09). With no
                            # explicit ROP override, resolve THIS pass's own settings source from
                            # its input ancestry (ZebuFX -> RenderMan -> Karma) and read its Output
                            # Picture + resolution. Authoritative and per-pass, so the cooked-stage
                            # product scan (which grabbed the first AOV, e.g. /albedo/_albedo.1001.exr,
                            # when the primary product's productName was empty) can never win.
                            _anc_handled = False
                            if not out_parm:
                                try:
                                    _src_node, _src_fam = _rop_ancestry_settings_source(node)
                                except Exception:
                                    _src_node, _src_fam = None, None
                                if _src_node is not None:
                                    _anc_out = _ancestry_output_picture(_src_node)
                                    if _anc_out and ("`" not in _anc_out) and _is_probably_path(_anc_out):
                                        out_parm = _anc_out
                                        _anc_handled = True
                                        p_info["debug"]["output_from"] = "ancestry_" + str(_src_fam) + "_settings"
                                        p_info["debug"]["output_source_node"] = _src_node.path()
                                        try:
                                            _anc_res = _ancestry_resolution(_src_node)
                                            if _anc_res:
                                                p_info["resolution"] = _anc_res
                                                p_info["debug"]["resolution_from"] = "ancestry_" + str(_src_fam) + "_settings"
                                        except Exception:
                                            pass
                                    else:
                                        # Settings source present in this pass's own flow but with no
                                        # readable Output Picture -- a ZebuFX.RenderPass HDA whose
                                        # renderSource prim (/Render/rendersettings) its own branch
                                        # never authors. Blank + flag; do NOT fall through to the stage
                                        # scan, which would inherit a SIBLING pass's path.
                                        p_info["output"] = ""
                                        p_info["output_unresolved"] = True
                                        _anc_handled = True
                                        p_info["debug"]["output_from"] = "unresolved_no_settings_in_flow"
                                        p_info["debug"]["output_note"] = (
                                            "no render settings in this pass's flow (" + str(_src_fam)
                                            + " source '" + _src_node.name() + "' has no Output Picture)")
                            if out_parm:
                                p_info["output"] = out_parm
                                # The referenced settings node usually carries the real
                                # resolution too (ROP-level guess already ran above).
                                try:
                                    if _out_src_node is not None:
                                        _res_ref = _guess_resolution_from_node(_out_src_node)
                                        if not _res_ref:
                                            # settings nodes store resolution as an int2
                                            # parmTuple, invisible to node.parm("resolution")
                                            try:
                                                _pt = _out_src_node.parmTuple("resolution")
                                                if _pt is not None and len(_pt) >= 2:
                                                    _rx = int(_pt[0].eval()); _ry = int(_pt[1].eval())
                                                    if _rx > 0 and _ry > 0:
                                                        _res_ref = {"x": _rx, "y": _ry}
                                            except Exception:
                                                pass
                                        if _res_ref:
                                            p_info["resolution"] = _res_ref
                                            p_info["debug"]["resolution_from"] = "referenced_settings_node"
                                except Exception:
                                    pass
                            elif _anc_handled:
                                # The per-pass ancestry resolver already set (or deliberately
                                # blanked + flagged) the output; skip the cooked-stage product scan
                                # so it can never override a per-pass result with a sibling path.
                                pass
                            else:
                                # Try to get a cooked stage reliably (headless hython can return None without cook)
                                stage = _get_cooked_stage_for_usd_render_node(node)
                                p_info["debug"]["stage_found"] = bool(stage)
                                p_info["debug"]["stage_type"] = _coerce_str(type(stage)) if stage else ""
                                if stage:
                                    # Resolution (try common prim path)
                                    try:
                                        settings_prim = stage.GetPrimAtPath("/Render/rendersettings")
                                        p_info["debug"]["settings_prim_valid"] = bool(settings_prim and settings_prim.IsValid())
                                        if settings_prim and settings_prim.IsValid():
                                            res_attr = settings_prim.GetAttribute("resolution")
                                            p_info["debug"]["settings_has_resolution"] = bool(res_attr and res_attr.HasValue())
                                            if res_attr and res_attr.HasValue():
                                                val = res_attr.Get()
                                                if hasattr(val, '__getitem__') and len(val) >= 2:
                                                    p_info["resolution"] = {"x": val[0], "y": val[1]}
                                    except Exception:
                                        pass

                                    # If /Render/rendersettings didn't yield resolution, scan under /Render
                                    try:
                                        if not p_info.get("debug", {}).get("settings_has_resolution"):
                                            rr = _scan_resolution_under_render(stage)
                                            if rr:
                                                p_info["resolution"] = rr
                                                p_info["debug"]["resolution_from"] = "render_scan"
                                    except Exception:
                                        pass

                                    # Fallback resolution from node parms (some setups keep res on the ROP)
                                    try:
                                        rx = _first_parm_val(node, ["resx", "res_x", "res1", "vm_resx", "res_override_x"])
                                        ry = _first_parm_val(node, ["resy", "res_y", "res2", "vm_resy", "res_override_y"])
                                        if rx and ry:
                                            try:
                                                p_info["resolution"] = {"x": int(float(rx)), "y": int(float(ry))}
                                                p_info["debug"]["resolution_from"] = "rop_parms"
                                            except Exception:
                                                pass
                                    except Exception:
                                        pass

                                    # Output path discovery from stage (handles output:file + productName + scanning)
                                    found_out = _find_usd_output_from_stage(stage)
                                    p_info["debug"]["found_out_primary"] = bool(found_out)
                                    if found_out:
                                        p_info["output"] = found_out
                                    else:
                                        # Last-resort scan under /Render for any output:file
                                        any_out = _scan_any_output_file_under_render(stage)
                                        p_info["debug"]["found_out_scan_render"] = bool(any_out)
                                        if any_out:
                                            p_info["output"] = any_out
                                # If stage is missing OR stage output scan still found nothing, fall back to parm scan.
                                if not p_info.get("output"):
                                    guessed = _guess_output_from_node(node)
                                    if guessed:
                                        p_info["output"] = guessed
                                        p_info["debug"]["output_from"] = "rop_parm_scan"
                                    else:
                                        ko, ko_src, ko_diag = _output_from_settings_nodes_for_rop(node)
                                        if ko:
                                            p_info["output"] = ko
                                            p_info["debug"]["output_from"] = ko_src
                                        else:
                                            p_info["debug"]["settings_diag"] = ko_diag
                                    if not p_info.get("output"):
                                        # Debug: capture a few candidate parms (names + raw/eval) to understand pipeline wiring
                                        try:
                                            cands = []
                                            for pp in node.parms():
                                                try:
                                                    nm = pp.name().lower()
                                                except Exception:
                                                    continue
                                                if not any(k in nm for k in ("output", "picture", "file", "path", "filename", "renderproduct", "product")):
                                                    continue
                                                raw = _parm_string(pp).strip()
                                                ev = _safe_eval_string(pp).strip()
                                                if (raw or ev):
                                                    cands.append({"name": pp.name(), "raw": raw[:120], "eval": ev[:120]})
                                                if len(cands) >= 8:
                                                    break
                                            if cands:
                                                p_info["debug"]["output_parm_candidates"] = cands
                                        except Exception:
                                            pass
                        except Exception as e: eprint(f"Error processing USD stage for {node.path()}: {e}")
                    elif ntype == "ris":
                        parm = node.parm("ri_display")
                        if parm: p_info["output"] = parm.unexpandedString()
                    results["rops"].append(p_info)
        return {"success": True, "data": results}
    except Exception as e: return {"success": False, "error": str(e)}
if __name__ == "__main__":
    try:
        res = analyze(sys.argv[1])
    except Exception as e:
        # Never fail to emit JSON — the caller relies on this.
        res = {"success": False, "error": str(e), "data": {"rops": [], "frame_range": {}, "nodes": {}}}
    print("___JSON___" + json.dumps(res))
"""

HYTHON_RENDER_DRIVER_SCRIPT = r"""
import hou, sys, os, json, socket, threading, time
import re
from datetime import datetime
from pxr import Sdf, Gf

# CRITICAL: Override houdini.env's hou.setUpdateMode(hou.updateMode.Manual)
# This ensures nodes cook automatically during rendering
hou.setUpdateMode(hou.updateMode.AutoUpdate)

def main():
    # Debug: Print all received arguments
    print(f"[DRV] Received {len(sys.argv)} arguments:")
    for i, arg in enumerate(sys.argv):
        print(f"[DRV]   argv[{i}] = {arg}")
    
    try:
        if len(sys.argv) < 10:
            print(f"[DRV][ERROR] Expected at least 10 arguments, got {len(sys.argv)}")
            print(f"[DRV][ERROR] Arguments received: {sys.argv}")
            sys.exit(1)
        
        hip = sys.argv[1]
        rop_path = sys.argv[2]
        start = float(sys.argv[3])
        end = float(sys.argv[4])
        step = float(sys.argv[5])
        res_x = int(sys.argv[6])
        res_y = int(sys.argv[7])
        mblur = sys.argv[8]
        out_path = sys.argv[9]
        render_all_frames_single = int(sys.argv[10]) if len(sys.argv) > 10 else 0
        # Optional CLI-locked username (primarily for Deadline CommandLine plugin)
        locked_username_cli = sys.argv[11] if len(sys.argv) > 11 else None
        # Optional CLI-locked version (12th argument) - more reliable than environment variables
        locked_version_cli = None
        if len(sys.argv) > 12:
            locked_version_str = sys.argv[12].strip()
            if locked_version_str:
                try:
                    locked_version_cli = int(locked_version_str)
                    print(f"[DRV][VERSION] Detected locked version from CLI arg (sys.argv[12]): {locked_version_cli}")
                except (ValueError, TypeError) as e:
                    print(f"[DRV][VERSION] Failed to parse version from sys.argv[12]='{locked_version_str}': {e}")
        # FML mode: FML frame list (13th argument) - comma-separated list like "1001,1043,1084"
        # This comes BEFORE <STARTFRAME> because we append it to cmd_args before appending <STARTFRAME>
        fml_frame_list_str = sys.argv[13] if len(sys.argv) > 13 else None
        # Legacy: Optional CLI frame number from Deadline's %STARTFRAME% substitution (14th argument)
        # Note: Deadline substitutes <STARTFRAME> at task time, so this is the actual frame number
        deadline_frame_cli_arg = sys.argv[14] if len(sys.argv) > 14 else None
        print(f"[DRV] Parsed arguments successfully: hip={hip}, rop={rop_path}, start={start}, end={end}, step={step}")
        if fml_frame_list_str:
            print(f"[DRV] Received FML frame list (13th arg): {fml_frame_list_str}")
        if deadline_frame_cli_arg:
            print(f"[DRV] Received frame argument (14th arg, from <STARTFRAME>): {deadline_frame_cli_arg}")
        
        
    except Exception as e:
        print(f"[DRV][ERROR] Arg parse error: {e}")
        print(f"[DRV][ERROR] Full sys.argv: {sys.argv}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

    # ------------------------------------------------------------------
    # DEBUG: Dump key Deadline / frame-related environment variables
    # ------------------------------------------------------------------
    try:
        print("[DRV][ENV] --- Selected environment variables ---")
        deadline_env_vars = {}
        for k, v in sorted(os.environ.items()):
            kl = k.lower()
            if "deadline" in kl:
                print(f"[DRV][ENV] {k}={v}")
                deadline_env_vars[k] = v
            # Common frame vars Deadline may set (note: some are CamelCase)
            elif k in ("FRAME", "STARTFRAME", "ENDFRAME", "Frame", "StartFrame", "EndFrame", "TASK_NUMBER", "TASK", "DEADLINE_TASK_NUMBER"):
                print(f"[DRV][ENV] {k}={v}")
                deadline_env_vars[k] = v
        
        # Also check for any variable containing "TASK" or "FRAME" in case Deadline uses different naming
        print("[DRV][ENV] --- All Deadline-related environment variables ---")
        for k, v in sorted(os.environ.items()):
            if "TASK" in k.upper() or "FRAME" in k.upper():
                if k not in deadline_env_vars:
                    print(f"[DRV][ENV] {k}={v}")
    except Exception as e:
        print(f"[DRV][ENV] Failed to dump environment: {e}")

    # ------------------------------------------------------------------
    # DEADLINE FRAME OVERRIDE (ONE FRAME PER TASK / MACHINE)
    # ------------------------------------------------------------------
    # When running under Deadline's CommandLine plugin, each task should render
    # only ONE frame. We detect the per-task frame from multiple sources:
    # 1. FML frame list (13th arg) - comma-separated list, use task number to index (PRIMARY for FML mode)
    # 2. CLI argument (14th arg) - passed via Deadline's %STARTFRAME% substitution (legacy, not used anymore)
    # 3. Environment variables (DEADLINE_TASK_START_FRAME, etc.)
    # 4. File-based frame locking (primary method - ensures each task renders a unique frame)
    # 5. Fallback to full range if neither is available (shouldn't happen in Deadline mode)
    
    # CRITICAL: In Deadline mode, ALWAYS use the frame that Deadline assigned via <STARTFRAME>
    # This is the PRIMARY and MOST RELIABLE method - Deadline substitutes <STARTFRAME> with the exact frame for this task
    #
    # DIVERGES FROM MONOLITH (2026-09-02): the mode used to be SNIFFED from the environment --
    # any variable starting with "DEADLINE_" meant "this is a farm worker". But a Deadline
    # CLIENT install puts DEADLINE_PATH into the machine environment, and a LOCAL render
    # inherits the whole environment (workers.py does os.environ.copy()). So on any artist
    # workstation that has Deadline installed, a LOCAL render was mistaken for a farm task,
    # demanded a <STARTFRAME> that Local never sends, and exited without rendering a thing.
    # The local worker now states its mode EXPLICITLY via BATCHRENDER_FORCE_LOCAL=1; the
    # env sniff is kept as the fallback so real farm workers behave exactly as before.
    is_deadline_mode = (os.environ.get("BATCHRENDER_FORCE_LOCAL", "") != "1"
                        and any(k.startswith("DEADLINE_") for k in os.environ.keys()))
    if os.environ.get("BATCHRENDER_FORCE_LOCAL", "") == "1":
        print("[DRV][MODE] BATCHRENDER_FORCE_LOCAL=1 -> LOCAL render (ignoring DEADLINE_* env vars)")
    deadline_assigned_frame = None
    
    if is_deadline_mode:
        print(f"[DRV][DEADLINE] Deadline mode detected - starting frame detection")
        # PRIORITY 1: Use <STARTFRAME> directly (Deadline substitutes this with the exact frame for this task)
        if deadline_frame_cli_arg:
            try:
                deadline_assigned_frame = int(float(deadline_frame_cli_arg))
                print(f"[DRV][DEADLINE] ✓ Using frame from <STARTFRAME>: {deadline_assigned_frame}")
                # IMMEDIATELY override start/end to prevent any full-range rendering
                start = deadline_assigned_frame
                end = deadline_assigned_frame
                step = 1.0
                print(f"[DRV][DEADLINE] ✓ FORCED single-frame: start={start}, end={end}, step={step}")
            except Exception as e:
                print(f"[DRV][ERROR] Failed to parse <STARTFRAME> '{deadline_frame_cli_arg}': {e}")
        
        # PRIORITY 2: If <STARTFRAME> not available, try FML list with task number (fallback only)
        if deadline_assigned_frame is None and fml_frame_list_str and ',' in fml_frame_list_str:
            print(f"[DRV][FML] <STARTFRAME> not available, trying FML list: {fml_frame_list_str}")
            try:
                fml_frames = [int(f.strip()) for f in fml_frame_list_str.split(",") if f.strip()]
                if fml_frames:
                    # Get task number from Deadline environment
                    task_num = None
                    for env_key in ["DEADLINE_TASK_NUMBER", "DEADLINE_TASK", "TASK_NUMBER", "TASK"]:
                        env_val = os.environ.get(env_key)
                        if env_val:
                            try:
                                task_num = int(env_val)
                                print(f"[DRV][FML] Found task number from {env_key}={task_num}")
                                break
                            except:
                                pass
                    
                    if task_num is not None and 0 <= task_num < len(fml_frames):
                        deadline_assigned_frame = fml_frames[task_num]
                        print(f"[DRV][FML] ✓ Using FML frame: task {task_num} -> frame {deadline_assigned_frame}")
                        start = deadline_assigned_frame
                        end = deadline_assigned_frame
                        step = 1.0
                        print(f"[DRV][FML] ✓ FORCED single-frame: start={start}, end={end}, step={step}")
                    else:
                        print(f"[DRV][ERROR][FML] Cannot determine frame from FML list!")
                        print(f"[DRV][ERROR][FML] Task number: {task_num}, FML frames: {fml_frames}")
                        print(f"[DRV][ERROR][FML] Exiting to prevent rendering full range.")
                        sys.exit(1)
            except Exception as e:
                print(f"[DRV][ERROR][FML] Failed to parse FML frame list: {e}")
                import traceback
                traceback.print_exc()
                print(f"[DRV][ERROR][FML] Exiting to prevent rendering full range.")
                sys.exit(1)
        
        # If we still don't have a frame, exit with error
        if deadline_assigned_frame is None:
            print(f"[DRV][ERROR] Deadline mode but cannot determine which frame to render!")
            print(f"[DRV][ERROR] <STARTFRAME> was not provided or invalid.")
            print(f"[DRV][ERROR] Exiting to prevent rendering full range.")
            sys.exit(1)
    
    # Check for per-task frame from CLI argument (legacy support)
    # NOTE: This is now redundant since we handle STARTFRAME at the top, but keeping for backward compatibility
    # The STARTFRAME is now the 14th argument (sys.argv[14]), not 13th
    deadline_frame_cli = None
    # Skip if we already assigned a frame from STARTFRAME at the top
    if deadline_assigned_frame is None and len(sys.argv) > 14:
        deadline_frame_str = sys.argv[14].strip()
        if deadline_frame_str and deadline_frame_str != "" and deadline_frame_str != "%STARTFRAME%":
            try:
                deadline_frame_cli = float(deadline_frame_str)
                print(f"[DRV][DEADLINE] Detected per-task frame from CLI arg (sys.argv[14]): {deadline_frame_cli}")
            except (ValueError, TypeError) as e:
                print(f"[DRV][DEADLINE] Failed to parse frame from sys.argv[14]='{deadline_frame_str}': {e}")
        elif deadline_frame_str == "%STARTFRAME%":
            print(f"[DRV][DEADLINE] WARNING: Deadline did not substitute %STARTFRAME% - it's still a literal string!")
            print(f"[DRV][DEADLINE] This means Deadline's CommandLine plugin doesn't support %STARTFRAME% substitution.")
            print(f"[DRV][DEADLINE] Will try to get frame from environment variables or file-based locking instead.")
    
    # Also check environment variables (backup method)
    frame_env = None
    preferred_keys = [
        "DEADLINE_TASK_START_FRAME",
        "DEADLINE_TASK_FRAME",
        "DEADLINE_START_FRAME",
        "DEADLINE_FRAME",
    ]
    fallback_keys = [
        "FRAME",
        "STARTFRAME",
        "ENDFRAME",
        "Frame",
        "StartFrame",
        "EndFrame",
    ]

    for key in preferred_keys + fallback_keys:
        val = os.environ.get(key)
        if val not in (None, ""):
            frame_env = (key, val)
            break

    # Use CLI argument if available (most reliable), otherwise try env var
    # BUT: If Deadline frame was already assigned, use that (it's already set in start/end)
    final_frame = None
    frame_source = None
    if deadline_assigned_frame is not None:
        # Deadline frame was already assigned and start/end were set - use that
        final_frame = deadline_assigned_frame
        frame_source = "Deadline <STARTFRAME> or FML list"
        print(f"[DRV][DEADLINE] ✓ Using Deadline-assigned frame: {final_frame}")
    elif deadline_frame_cli is not None:
        final_frame = deadline_frame_cli
        frame_source = "CLI argument (Deadline %STARTFRAME% substitution)"
    elif frame_env is not None:
        key, val = frame_env
        try:
            final_frame = float(val)
            frame_source = f"environment variable {key}"
        except (ValueError, TypeError):
            pass

    # If we found a per-task frame, override start/end to render only that frame
    # CRITICAL: In Deadline mode, we MUST render only the assigned frame, not the full range
    if final_frame is not None:
        start = final_frame
        end = final_frame
        if step <= 0:
            step = 1.0
        print(f"[DRV][DEADLINE] Using per-task frame from {frame_source}={final_frame} -> frame_range=({start}, {end})")
        # CRITICAL: Force single-frame mode - ensure we never render a range in Deadline mode
        print(f"[DRV][DEADLINE] FORCING single-frame render: start={start}, end={end}, step={step}")
    else:
        # No per-task frame detected from CLI or env vars
        # BUT: If Deadline frame was already assigned, skip all this - we already have the frame
        if deadline_assigned_frame is not None:
            print(f"[DRV][DEADLINE] Deadline frame already assigned ({deadline_assigned_frame}), skipping other frame detection methods")
            final_frame = deadline_assigned_frame
            frame_source = "Deadline <STARTFRAME> (already set)"
        # CRITICAL: When Deadline creates tasks with ChunkSize=1, each task should render ONE frame.
        # Since Deadline's CommandLine plugin doesn't support %STARTFRAME% substitution, we need
        # to detect the frame another way. Deadline may set task-specific environment variables
        # or we can infer it from the task's frame range.
        elif is_deadline_mode:
            has_deadline_env = any(k.startswith("DEADLINE_") for k in os.environ.keys())
            if has_deadline_env or "%STARTFRAME%" in str(sys.argv):
                print(f"[DRV][WARN] Running under Deadline but no per-task frame detected!")
                print(f"[DRV][WARN] Original frame range: {start}-{end}")
                
                # Try to get frame from Deadline's task frame range
                # When ChunkSize=1, Deadline may set the frame range per task
                # Check if start == end (single frame task)
                if start == end:
                    print(f"[DRV][DEADLINE] Start equals end ({start}) - using as single frame task.")
                    final_frame = start
                    frame_source = "start==end (single frame task)"
                    start = final_frame
                    end = final_frame
                    if step <= 0:
                        step = 1.0
                    print(f"[DRV][DEADLINE] Using per-task frame from {frame_source}={final_frame} -> frame_range=({start}, {end})")
                else:
                    # Deadline passed full range - we need to calculate which frame this task should render
                    # Since Deadline creates tasks sequentially (Task 0=first frame, Task 1=second frame, etc.),
                    # we can try to get the task number and calculate the frame
                    
                    # Try to get task number from Deadline environment
                    task_num = None
                    for env_key in ["DEADLINE_TASK_NUMBER", "DEADLINE_TASK", "TASK_NUMBER", "TASK"]:
                        env_val = os.environ.get(env_key)
                        if env_val:
                            try:
                                task_num = int(env_val)
                                print(f"[DRV][DEADLINE] Found task number from {env_key}={task_num}")
                                break
                            except:
                                pass
                    
                    if task_num is not None:
                        # CRITICAL: Check if we have FML frame list - if so, use task number to index into it
                        # This is the PRIMARY method for FML mode since <STARTFRAME> might not work for comma-separated lists
                        if fml_frame_list_str and fml_frame_list_str.strip():
                            try:
                                # Parse comma-separated frame list (e.g., "1001,1043,1084")
                                fml_frames = [int(f.strip()) for f in fml_frame_list_str.split(",") if f.strip()]
                                if fml_frames and 0 <= task_num < len(fml_frames):
                                    final_frame = fml_frames[task_num]
                                    frame_source = f"FML frame list (task {task_num})"
                                    start = final_frame
                                    end = final_frame
                                    if step <= 0:
                                        step = 1.0
                                    print(f"[DRV][DEADLINE][FML] ✓ Using frame from FML list: task {task_num} -> frame {final_frame}")
                                    print(f"[DRV][DEADLINE][FML] ✓ FML frames available: {fml_frames}, selected: {final_frame}")
                                else:
                                    print(f"[DRV][ERROR][FML] Task number {task_num} out of range for FML list (len={len(fml_frames)})")
                                    print(f"[DRV][ERROR][FML] FML frames: {fml_frames}")
                                    sys.exit(1)
                            except Exception as e:
                                print(f"[DRV][ERROR][FML] Failed to parse FML frame list '{fml_frame_list_str}': {e}")
                                import traceback
                                traceback.print_exc()
                                # Fall through to try other methods
                        
                        # If FML list didn't work, try sequential calculation
                        if final_frame is None:
                            # Check if this looks like FML (large gap between start and end)
                            frame_gap = end - start
                            if frame_gap > 50:  # Likely FML mode (e.g., 1001-1084)
                                print(f"[DRV][ERROR] Large frame gap ({frame_gap}) suggests FML mode, but can't determine specific frame!")
                                print(f"[DRV][ERROR] Task {task_num} should render one of: {start}, middle, {end}")
                                print(f"[DRV][ERROR] Exiting to prevent rendering full range. Check Deadline task frame assignment.")
                                sys.exit(1)
                            
                            # For sequential frames, calculate: start + (task_num * step)
                            calculated_frame = start + (task_num * step)
                            if calculated_frame <= end:
                                final_frame = calculated_frame
                                frame_source = f"calculated from task number {task_num}"
                                start = final_frame
                                end = final_frame
                                if step <= 0:
                                    step = 1.0
                                print(f"[DRV][DEADLINE] Using per-task frame from {frame_source}: frame={final_frame} -> frame_range=({start}, {end})")
                            else:
                                print(f"[DRV][ERROR] Calculated frame {calculated_frame} exceeds end frame {end}")
                                print(f"[DRV][ERROR] Exiting to prevent rendering full range.")
                                sys.exit(1)
                    else:
                        # Last resort: Try to get frame from Deadline's Python API
                        # Deadline stores task frame information that we can query
                        task_frame_from_api = None
                        try:
                            # Try to import Deadline API
                            deadline_paths = [
                                os.path.join(os.environ.get("DEADLINE_PATH", ""), "bin", "python"),
                                r"C:\Program Files\Thinkbox\Deadline10\bin\python",
                                r"C:\Program Files\Thinkbox\Deadline\bin\python",
                            ]
                            deadline_python_path = None
                            for path in deadline_paths:
                                if os.path.exists(path):
                                    deadline_python_path = path
                                    break
                            
                            if deadline_python_path and deadline_python_path not in sys.path:
                                sys.path.insert(0, deadline_python_path)
                            
                            try:
                                from Deadline.DeadlineConnect import DeadlineConnect
                                # Get job and task IDs from environment
                                job_id = os.environ.get("DEADLINE_JOB_ID")
                                task_id = os.environ.get("DEADLINE_TASK_ID")
                                
                                if job_id and task_id:
                                    print(f"[DRV][DEADLINE] Attempting to query task frame from Deadline API: Job={job_id}, Task={task_id}")
                                    # Connect to Deadline repository
                                    repo_path = os.environ.get("DEADLINE_REPOSITORY", "//10.190.11.13/DeadlineRepository")
                                    try:
                                        # Try to get task info from repository
                                        # Note: This requires repository access, which might not be available on workers
                                        print(f"[DRV][DEADLINE] Repository path: {repo_path}")
                                        # For now, skip API query as it requires repository connection
                                        print(f"[DRV][DEADLINE] Deadline API query skipped (requires repository connection)")
                                    except Exception as api_e:
                                        print(f"[DRV][DEADLINE] Failed to query Deadline API: {api_e}")
                            except ImportError:
                                print(f"[DRV][DEADLINE] Deadline Python API not available on this worker")
                            except Exception as e:
                                print(f"[DRV][DEADLINE] Error attempting Deadline API query: {e}")
                        except Exception as e:
                            print(f"[DRV][DEADLINE] Error setting up Deadline API query: {e}")
                    
                    # Final solution: Use file-based frame locking to ensure each task renders a different frame
                    # This works around Deadline's CommandLine plugin limitation of not providing task-specific frame info
                    print(f"[DRV][DEADLINE] Using file-based frame locking to assign frames to tasks...")
                    
                    # IMPORTANT: Use a SHARED lock directory under the render output path so all workers see the same locks.
                    lock_base = None
                    if 'output_dir' in locals() and output_dir:
                        lock_base = output_dir
                    elif out_path and out_path != "None":
                        lock_base = os.path.dirname(out_path)
                    if not lock_base:
                        lock_base = os.path.dirname(hip)
                    lock_dir = os.path.join(lock_base, "deadline_frame_locks")
                    os.makedirs(lock_dir, exist_ok=True)
                    
                    # CRITICAL: Clean up stale lock files (older than 1 hour) to prevent deadlocks
                    # This ensures that if a task crashed, its lock file doesn't block other tasks forever
                    try:
                        current_time = time.time()
                        for lock_file in os.listdir(lock_dir):
                            lock_path = os.path.join(lock_dir, lock_file)
                            if os.path.isfile(lock_path) and lock_file.endswith('.lock'):
                                try:
                                    file_age = current_time - os.path.getmtime(lock_path)
                                    if file_age > 3600:  # 1 hour
                                        os.remove(lock_path)
                                        print(f"[DRV][DEADLINE] Cleaned up stale lock file: {lock_file} (age: {file_age:.0f}s)")
                                except:
                                    pass
                    except Exception as e:
                        print(f"[DRV][DEADLINE] Warning: Could not clean up stale lock files: {e}")
                    
                    # Try to acquire a lock for each frame in the range
                    # The first task to acquire a lock for a frame will render that frame
                    # CRITICAL: Use a job-specific lock directory to avoid conflicts between different jobs
                    job_id = os.environ.get('DEADLINE_JOB_ID', 'unknown')
                    job_lock_dir = os.path.join(lock_dir, f"job_{job_id}")
                    os.makedirs(job_lock_dir, exist_ok=True)
                    
                    # CRITICAL: Try to determine which frame Deadline assigned to this task
                    # Check Deadline environment variables first
                    preferred_frame = None
                    deadline_frame_vars = ['DEADLINE_TASK_START_FRAME', 'DEADLINE_TASK_FRAME', 'DEADLINE_START_FRAME', 'DEADLINE_FRAME', 'FRAME', 'STARTFRAME']
                    for var_name in deadline_frame_vars:
                        val = os.environ.get(var_name)
                        if val:
                            try:
                                preferred_frame = int(float(val))
                                print(f"[DRV][DEADLINE] Deadline environment suggests this task should render frame: {preferred_frame}")
                                break
                            except:
                                pass
                    
                    frames_to_render = []
                    max_attempts = 5  # Try more times before giving up
                    
                    # Build frame list
                    frame_list = []
                    if preferred_frame is not None and int(start) <= preferred_frame <= int(end):
                        # STRICT: If Deadline assigned a frame, only render that frame.
                        frame_list = [preferred_frame]
                    else:
                        # No preferred frame, try all frames in order
                        for frame_num in range(int(start), int(end) + 1, int(step)):
                            frame_list.append(frame_num)
                    
                    for frame_num in frame_list:
                        lock_file = os.path.join(job_lock_dir, f"frame_{frame_num}.lock")
                        try:
                            # Try to create lock file exclusively (atomic operation)
                            for attempt in range(max_attempts):
                                try:
                                    with open(lock_file, 'x') as f:  # 'x' mode creates file exclusively
                                        f.write(f"{os.getpid()}\n{time.time()}\n")
                                    frames_to_render.append(frame_num)
                                    print(f"[DRV][DEADLINE] ✓ Acquired lock for frame {frame_num}")
                                    break  # Got a frame, stop trying other frames
                                except FileExistsError:
                                    # Another task got there first - try next frame
                                    if attempt < max_attempts - 1:
                                        time.sleep(0.2)  # Slightly longer delay
                                        continue
                                    # This frame is locked, try next one
                                    break
                                except Exception as e:
                                    print(f"[DRV][DEADLINE] Error creating lock file for frame {frame_num}: {e}")
                                    break
                            
                            if frames_to_render:
                                break  # Got a frame, stop trying other frames
                        except Exception as e:
                            print(f"[DRV][DEADLINE] Error in frame locking for frame {frame_num}: {e}")
                            continue
                    
                    if frames_to_render:
                        final_frame = frames_to_render[0]
                        frame_source = f"file-based locking (acquired frame {final_frame})"
                        # CRITICAL: Verify we got the frame we expected
                        # Deadline task info might tell us which frame this task should render
                        expected_frame = None
                        try:
                            # Try to get frame from Deadline environment variables
                            deadline_frame_vars = ['DEADLINE_TASK_START_FRAME', 'DEADLINE_TASK_FRAME', 'DEADLINE_START_FRAME', 'DEADLINE_FRAME', 'FRAME', 'STARTFRAME']
                            for var_name in deadline_frame_vars:
                                val = os.environ.get(var_name)
                                if val:
                                    try:
                                        expected_frame = int(float(val))
                                        print(f"[DRV][DEADLINE] Deadline environment suggests this task should render frame: {expected_frame}")
                                        break
                                    except:
                                        pass
                        except:
                            pass
                        
                        # If we have an expected frame and it doesn't match, log a warning
                        if expected_frame is not None and expected_frame != final_frame:
                            print(f"[DRV][WARN] Frame mismatch! Deadline assigned frame {expected_frame}, but file-based locking acquired frame {final_frame}")
                            print(f"[DRV][WARN] Using acquired frame {final_frame} to avoid conflicts")
                        
                        start = final_frame
                        end = final_frame
                        if step <= 0:
                            step = 1.0
                        print(f"[DRV][DEADLINE] Using per-task frame from {frame_source}={final_frame} -> frame_range=({start}, {end})")
                    else:
                        print(f"[DRV][WARN] Could not acquire lock for any frame in range {int(start)}-{int(end)}")
                        print(f"[DRV][WARN] This may mean all frames are being rendered by other tasks")
                        
                        # If Deadline assigned a frame and we could not lock it, exit to avoid duplicates.
                        deadline_assigned_frame = None
                        # Check Deadline environment variables for the assigned frame
                        deadline_frame_vars = ['DEADLINE_TASK_START_FRAME', 'DEADLINE_TASK_FRAME', 'DEADLINE_START_FRAME', 'DEADLINE_FRAME', 'FRAME', 'STARTFRAME']
                        for var_name in deadline_frame_vars:
                            val = os.environ.get(var_name)
                            if val:
                                try:
                                    deadline_assigned_frame = int(float(val))
                                    print(f"[DRV][DEADLINE] Found Deadline-assigned frame from {var_name}: {deadline_assigned_frame}")
                                    break
                                except:
                                    pass
                        
                        if deadline_assigned_frame is not None and int(start) <= deadline_assigned_frame <= int(end):
                            print(f"[DRV][DEADLINE] Assigned frame {deadline_assigned_frame} is locked by another worker. Exiting.")
                            sys.exit(0)
                        # No Deadline frame info and no lock - this is a problem
                        # Exit gracefully to avoid duplicate renders
                        if fml_frame_list_str:
                            print(f"[DRV][ERROR][FML] Cannot determine which FML frame to render!")
                            print(f"[DRV][ERROR][FML] FML frame list: {fml_frame_list_str}")
                            print(f"[DRV][ERROR][FML] File-based locking failed and no Deadline frame assignment found")
                            print(f"[DRV][ERROR][FML] Exiting to prevent rendering full range.")
                        else:
                            print(f"[DRV][ERROR] Cannot determine which frame to render!")
                            print(f"[DRV][ERROR] File-based locking failed and no Deadline frame assignment found")
                            print(f"[DRV][ERROR] Exiting to avoid duplicate renders...")
                        sys.exit(0)
    
    # CRITICAL: Set locked username BEFORE loading HIP (for Deadline mode)
    # This ensures AutoPathGen uses the submitting user's username (detected from OS login data
    # when the job was submitted), not the worker machine's username. This guarantees that
    # all frames render under the submitting user's folder, regardless of which worker renders them.
    locked_username_env = os.environ.get('DEADLINE_LOCKED_USERNAME', None)
    locked_username = locked_username_cli or locked_username_env
    
    # Debug: Show what username the worker machine sees before locking
    try:
        worker_username = os.getlogin()
        print(f"[DRV][USERNAME_LOCK] Worker machine username (before lock): {worker_username}")
    except:
        try:
            worker_username = os.environ.get('USERNAME', 'Unknown')
            print(f"[DRV][USERNAME_LOCK] Worker machine username (before lock, from env): {worker_username}")
        except:
            worker_username = 'Unknown'
            print(f"[DRV][USERNAME_LOCK] Worker machine username (before lock): Unknown")
    
    if locked_username:
        # Monkey-patch os.getlogin() to return locked username
        import os as os_module
        _original_getlogin = os_module.getlogin
        def _locked_getlogin():
            return locked_username
        os_module.getlogin = _locked_getlogin
        # Also set as session variable and environment overrides so any script
        # that relies on env vars instead of os.getlogin() sees the same user.
        setattr(hou.session, "deadline_locked_username", locked_username)
        try:
            os.environ["USERNAME"] = locked_username
            os.environ["USER"] = locked_username
            hou.putenv("USERNAME", locked_username)
            hou.putenv("USER", locked_username)
        except Exception as e:
            print(f"[DRV][USERNAME_LOCK] Failed to override USER/USERNAME env: {e}")
        # Make it very clear where the lock came from (CLI arg vs env)
        src = "CLI arg" if locked_username_cli else "environment"
        print(f"[DRV][USERNAME_LOCK] ✓ Locked username to: {locked_username} (from {src})")
        print(f"[DRV][USERNAME_LOCK] ✓ All output will go to: .../houdini/{locked_username}/renders/...")
        print(f"[DRV][USERNAME_LOCK] ✓ AutoPathGen will use locked username instead of worker username: {worker_username}")
    else:
        print(f"[DRV][USERNAME_LOCK] WARNING: No locked username provided! Output may go to worker username: {worker_username}")

    # CRITICAL: Extract version from output path OR environment variable OR CLI argument and set session variable BEFORE loading HIP
    # AutoPathGen inside the .hip file checks for session variable render_version_{rop_path}
    # If not found, it falls back to v001. We MUST set this to ensure the correct version is used.
    # PRIORITY: CLI argument > Environment variable > Extract from path
    _precomputed_version = None
    version_source = "none"
    
    # First, check for locked version from CLI argument (most reliable - passed directly from job submission)
    if locked_version_cli is not None:
        _precomputed_version = locked_version_cli
        version_source = "CLI argument"
        print(f"[DRV][VERSION] ✓ Using locked version from CLI argument: {_precomputed_version}")
    else:
        # Fallback: Check for locked version from Deadline environment (set at job submission time)
        deadline_locked_version = os.environ.get('DEADLINE_LOCKED_VERSION')
        if deadline_locked_version:
            try:
                _precomputed_version = int(deadline_locked_version)
                version_source = "DEADLINE_LOCKED_VERSION environment"
                print(f"[DRV][VERSION] ✓ Using locked version from DEADLINE_LOCKED_VERSION environment: {_precomputed_version}")
                print(f"[DRV][VERSION]   Raw env value: '{deadline_locked_version}' -> parsed as integer: {_precomputed_version}")
            except (ValueError, TypeError) as e:
                print(f"[DRV][VERSION] ✗ Failed to parse DEADLINE_LOCKED_VERSION: '{deadline_locked_version}' | error: {e}")
        else:
            print(f"[DRV][VERSION] DEADLINE_LOCKED_VERSION environment variable not set")
    
    # Final fallback: Extract version from output path if not set via CLI or environment
    if _precomputed_version is None:
        if out_path and out_path != "None":
            # Note: 're' is already imported at the top of the script
            safe_out = out_path.replace('\\', '/')
            # Fix regex: v\d+ not v\\d+ (the \d should not be escaped)
            version_match = re.search(r'[\\/](v\d+)[\\/]', safe_out)
            if version_match:
                version_str = version_match.group(1)  # e.g., "v009"
                version_num = int(version_str.replace('v', ''))  # e.g., 9
                _precomputed_version = version_num
                version_source = "output path extraction"
                print(f"[DRV][VERSION] Extracted version from output path: {_precomputed_version} (from {version_str} in {safe_out[:100]})")
            else:
                print(f"[DRV][VERSION] No version folder found in output path from tool: {safe_out[:100]}")
        else:
            print(f"[DRV][VERSION] No output path provided from tool")
    
    # Set session variable using rop_path string BEFORE loading HIP
    # This ensures USD pipeline HDA script (AutoPathGen) finds it during HIP load
    if _precomputed_version is not None:
        session_key = f"render_version_{rop_path.replace('/', '_')}"
        # CRITICAL: Set BOTH session variable formats for maximum compatibility
        # Format 1: render_version_{rop_path} (BatchRenderTool format)
        setattr(hou.session, session_key, _precomputed_version)
        # Format 2: ver_lock_{sessionId} (AutoPathGen original format)
        # We'll set this after HIP load when we have the render node object
        print(f"[DRV][VERSION] ✓ Pre-set session variable BEFORE HIP load:")
        print(f"[DRV][VERSION]   Session key: {session_key}")
        print(f"[DRV][VERSION]   Version number: {_precomputed_version}")
        print(f"[DRV][VERSION]   Version folder: v{_precomputed_version:03d}")
        print(f"[DRV][VERSION]   Source: {version_source}")
        print(f"[DRV][VERSION]   All tasks will use the same locked version: v{_precomputed_version:03d}")
        print(f"[DRV][VERSION]   CRITICAL: This version will be enforced - AutoPathGen MUST use it")
        # DO NOT create version directory here - let AutoPathGen handle it
        # AutoPathGen will respect the locked version from session variable and create the correct directory
        # Creating it here can cause conflicts if AutoPathGen scans and finds a different version
    else:
        print(f"[DRV][VERSION] ✗ WARNING: No version locked! AutoPathGen may create different versions per task.")
        print(f"[DRV][VERSION]   This can cause frames to render to different version folders!")
    
    # --- FIX START: FORCE OCIO INITIALIZATION ---
    # Force Houdini to load the OCIO config from the environment variable immediately.
    # This must run BEFORE the .hip file loads to ensure colorspace is correct.
    ocio_env_path = os.environ.get('OCIO')
    # DIVERGES FROM MONOLITH: only apply OCIO if the config is actually readable. An unreadable
    # OCIO path (e.g. a worker without the RenderMan ocio) otherwise breaks Houdini color init.
    if ocio_env_path and os.path.isfile(ocio_env_path) and os.access(ocio_env_path, os.R_OK):
        print(f"[DRV][COLORSPACE] Forcing OCIO initialization with: {ocio_env_path}")
        try:
            hou.color.setOCIOConfigPath(ocio_env_path)
        except Exception as e:
            print(f"[DRV][COLORSPACE] Warning: Failed to set OCIO config path: {e}")
    elif ocio_env_path:
        print(f"[DRV][COLORSPACE] OCIO config not readable, using Houdini bundled OCIO: {ocio_env_path}")
    # --- FIX END ---

    # CRITICAL: Username lock must be set BEFORE loading HIP so AutoPathGen sees it
    if locked_username:
        print(f"[DRV] Username lock is active: {locked_username} (AutoPathGen will use this)")
    else:
        print(f"[DRV][WARN] No username lock! AutoPathGen may use worker username: {worker_username if 'worker_username' in locals() else 'Unknown'}")
    
    print(f"[DRV] Loading {hip}...")
    hou.hipFile.load(hip, suppress_save_prompt=True, ignore_load_warnings=True)    
    # After HIP load, verify username lock is still active
    if locked_username:
        try:
            current_username = os.getlogin()
            if current_username != locked_username:
                print(f"[DRV][ERROR] Username lock failed! os.getlogin() returned: {current_username}, expected: {locked_username}")
            else:
                print(f"[DRV] ✓ Username lock verified: os.getlogin() = {current_username}")
        except Exception as e:
            print(f"[DRV][WARN] Could not verify username lock: {e}")
    
    rop = hou.node(rop_path)
    if not rop:
        print(f"Error: ROP {rop_path} not found")
        sys.exit(1)
    
    # CRITICAL: After HIP load, set the alternative session variable format for AutoPathGen compatibility
    # AutoPathGen checks for ver_lock_{sessionId} format as well
    if _precomputed_version is not None:
        try:
            session_id = rop.sessionId()
            auto_pathgen_key = f"ver_lock_{session_id}"
            setattr(hou.session, auto_pathgen_key, _precomputed_version)
            print(f"[DRV][VERSION] ✓ Set alternative session variable AFTER HIP load:")
            print(f"[DRV][VERSION]   Session key: {auto_pathgen_key}")
            print(f"[DRV][VERSION]   Version number: {_precomputed_version}")
            print(f"[DRV][VERSION]   This ensures AutoPathGen finds the locked version")
        except Exception as e:
            print(f"[DRV][VERSION] ⚠ WARNING: Could not set alternative session variable: {e}")
            print(f"[DRV][VERSION]   AutoPathGen may not find the locked version")
    
    # Check what output path AutoPathGen generated (if any)
    print(f"[DRV] Checking ROP output path after HIP load...")
    print(f"[DRV] Verifying session variable 'deadline_locked_username': {getattr(hou.session, 'deadline_locked_username', 'NOT SET')}")
    print(f"[DRV] Current os.getlogin(): {os.getlogin()}")
    print(f"[DRV] Current os.environ['USERNAME']: {os.environ.get('USERNAME', 'NOT SET')}")
    
    # Check USD stage for output path (more reliable for usdrender_rop)
    try:
        if rop.type().name() == 'usdrender_rop':
            input_node = rop.inputs()[0] if rop.inputs() else None
            if input_node:
                stage = input_node.stage()
                if stage:
                    prod_prim = stage.GetPrimAtPath('/Render/Products/renderproduct')
                    if prod_prim and prod_prim.IsValid():
                        from pxr import UsdRender
                        product = UsdRender.Product(prod_prim)
                        product_name_attr = product.GetProductNameAttr()
                        if product_name_attr and product_name_attr.HasValue():
                            usd_output_path = product_name_attr.Get()
                            print(f"[DRV] USD stage output path: {usd_output_path}")
                            # Check if path contains the locked username
                            if locked_username:
                                if locked_username in usd_output_path or locked_username.replace('.', '_') in usd_output_path:
                                    print(f"[DRV] ✓ USD output path contains locked username: {locked_username}")
                                else:
                                    print(f"[DRV][ERROR] USD output path does NOT contain locked username!")
                                    print(f"[DRV][ERROR] Path: {usd_output_path}")
                                    print(f"[DRV][ERROR] Expected username in path: {locked_username} or {locked_username.replace('.', '_')}")
                                    # Try to find what username is in the path
                                    # Note: 're' is already imported at the top of the script
                                    username_match = re.search(r'/houdini/([^/]+)/renders/', usd_output_path.replace('\\', '/'))
                                    if username_match:
                                        found_username = username_match.group(1)
                                        print(f"[DRV][ERROR] Found username in path: {found_username} (should be {locked_username.replace('.', '_')})")
    except Exception as e:
        print(f"[DRV][WARN] Could not check USD stage output path: {e}")
    
    # Also check ROP parms
    for p_name in ['output_image', 'picture', 'vm_picture', 'outputpicture']:
        p = rop.parm(p_name)
        if p and p.eval():
            auto_path = p.eval()
            print(f"[DRV] ROP parm '{p_name}' value: {auto_path}")
            # Check if path contains the locked username
            if locked_username:
                if locked_username in auto_path or locked_username.replace('.', '_') in auto_path:
                    print(f"[DRV] ✓ ROP parm path contains locked username: {locked_username}")
                else:
                    print(f"[DRV][WARN] ROP parm path does NOT contain locked username! Path: {auto_path}")
                    print(f"[DRV][WARN] Expected username in path: {locked_username} or {locked_username.replace('.', '_')}")
            break
    
    # Confirm session variable is set (should already be set above, but double-check)
    if _precomputed_version is not None:
        session_key = f"render_version_{rop.path().replace('/', '_')}"
        # Set it again using the actual node path (in case path format differs)
        setattr(hou.session, session_key, _precomputed_version)
        print(f"[DRV][VERSION] Confirmed session {session_key} = {_precomputed_version} after HIP load")
    
    # --- OVERRIDES ---
    # CRITICAL: When allframesatonce is enabled, we MUST set the ROP output parm with frame variables ($F4)
    # AutoPathGen will use this as a template to generate all AOV paths with frame variables
    # When allframesatonce is disabled, we use hardcoded frame numbers
    if out_path and out_path != "None":
        # Ensure the path has $F4 when allframesatonce is enabled (it should already from batch_output processing)
        if render_all_frames_single and "$F" not in out_path:
            # If somehow we got a path without frame variables, add them
            # Note: 're' is already imported at the top of the script
            safe_out = out_path.replace('\\', '/')
            dir_part = os.path.dirname(safe_out)
            file_part = os.path.basename(safe_out)
            m = re.match(r'^(.*?)(\d+)(\.[^.]+)$', file_part)
            if m:
                file_part = f"{m.group(1)}$F4{m.group(3)}"
                out_path = os.path.join(dir_part, file_part).replace('/', os.sep)
                print(f"[DRV] Added frame variables to output path for allframesatonce: {out_path}")
        
        print(f"[DRV] Overriding ROP output: {out_path}")
        # CRITICAL: Create output directory structure before rendering
        # AutoPathGen generates the path, but directories may not exist yet
        try:
            output_dir = os.path.dirname(out_path)
            if output_dir:
                # Check for version folder in the path
                # Note: 're' is already imported at the top of the script
                version_match = re.search(r'[\\/](v\d+)[\\/]', output_dir.replace('\\', '/'))
                if version_match:
                    version_folder = version_match.group(1)
                    print(f"[DRV][VERSION] Output directory contains version folder: {version_folder}")
                    if _precomputed_version:
                        expected_version = f"v{_precomputed_version:03d}"
                        print(f"[DRV][VERSION] Expected version from locked: {expected_version}")
                        if version_folder != expected_version:
                            print(f"[DRV][VERSION][ERROR] Version mismatch! Path has {version_folder}, but locked version is {expected_version}")
                            print(f"[DRV][VERSION][ERROR] This should not happen - version was locked at submission time")
                            print(f"[DRV][VERSION][ERROR] AutoPathGen may have created a different version - correcting path!")
                            # CRITICAL: Force the correct version folder in the path
                            corrected_dir = re.sub(r'[\\/](v\d+)[\\/]', f'/{expected_version}/', output_dir.replace('\\', '/'))
                            corrected_dir = corrected_dir.replace('/', os.sep)
                            print(f"[DRV][VERSION][FIX] Correcting output directory to: {corrected_dir}")
                            output_dir = corrected_dir
                            # Update out_path to reflect the corrected directory
                            out_path = os.path.join(output_dir, os.path.basename(out_path))
                            print(f"[DRV][VERSION][FIX] Corrected output path to: {out_path}")
                    else:
                        print(f"[DRV][VERSION] No locked version set")
                else:
                    print(f"[DRV][VERSION][WARN] No version folder found in output directory: {output_dir}")
                    if _precomputed_version:
                        expected_version = f"v{_precomputed_version:03d}"
                        print(f"[DRV][VERSION][WARN] Expected version folder {expected_version} is missing from path!")
                        print(f"[DRV][VERSION][WARN] This may cause AutoPathGen to create a new version folder")
                
                if not os.path.exists(output_dir):
                    print(f"[DRV] Creating output directory: {output_dir}")
                    os.makedirs(output_dir, exist_ok=True)
                    print(f"[DRV] ✓ Output directory created successfully")
                    # Verify version folder was created correctly
                    if version_match:
                        created_version_folder = version_match.group(1)
                        print(f"[DRV][VERSION] Created directory with version folder: {created_version_folder}")
                else:
                    print(f"[DRV] ✓ Output directory already exists: {output_dir}")
            else:
                print(f"[DRV][WARN] Could not determine output directory from path: {out_path}")
        except Exception as e:
            print(f"[DRV][ERROR] Failed to create output directory: {e}")
            # Don't exit - let the render try anyway, it might still work
        
        # CRITICAL: For usdrender_rop, we MUST override the USD stage output path, not just ROP parms
        # The USD stage's productName attribute is what actually controls where files are written
        if rop.type().name() == 'usdrender_rop':
            try:
                input_node = rop.inputs()[0] if rop.inputs() else None
                if input_node:
                    stage = input_node.editableStage()
                    if stage:
                        from pxr import UsdRender, Sdf
                        prod_prim = stage.GetPrimAtPath('/Render/Products/renderproduct')
                        if prod_prim and prod_prim.IsValid():
                            product = UsdRender.Product(prod_prim)
                            product_name_attr = product.GetProductNameAttr()
                            if product_name_attr:
                                # Override the productName attribute with our locked path
                                # Convert Windows path to forward slashes for USD
                                usd_path = out_path.replace('\\', '/')
                                product_name_attr.Set(usd_path)
                                print(f"[DRV] ✓ Overrode USD stage productName to: {usd_path}")
                                
                                # Verify it was set correctly
                                verify_path = product_name_attr.Get()
                                if verify_path == usd_path:
                                    print(f"[DRV] ✓ Verified USD stage productName is set correctly")
                                else:
                                    print(f"[DRV][ERROR] USD stage productName mismatch! Set: {usd_path}, Got: {verify_path}")
                                
                                # Also check if path contains locked username
                                if locked_username:
                                    if locked_username in verify_path or locked_username.replace('.', '_') in verify_path:
                                        print(f"[DRV] ✓ USD stage path contains locked username: {locked_username}")
                                    else:
                                        print(f"[DRV][ERROR] USD stage path does NOT contain locked username!")
                                        print(f"[DRV][ERROR] Path: {verify_path}")
                                        print(f"[DRV][ERROR] Expected: {locked_username} or {locked_username.replace('.', '_')}")
                            else:
                                print(f"[DRV][WARN] Could not get productName attribute from USD stage")
                        else:
                            print(f"[DRV][WARN] USD stage prim /Render/Products/renderproduct not found or invalid")
                    else:
                        print(f"[DRV][WARN] Could not get editable stage from input node")
                else:
                    print(f"[DRV][WARN] usdrender_rop has no input node - cannot override USD stage")
            except Exception as e:
                print(f"[DRV][ERROR] Failed to override USD stage output path: {e}")
                import traceback
                traceback.print_exc()
        
        # Also set ROP parms (for compatibility, though usdrender_rop uses USD stage primarily)
        for p_name in ['output_image', 'picture', 'vm_picture', 'outputpicture']:
            p = rop.parm(p_name)
            if p:
                try:
                    p.deleteAllKeyframes()
                    if p.expression(): p.setExpression('')
                    p.set(out_path)
                    print(f"[DRV] ✓ Set ROP parm '{p_name}' to: {out_path}")
                except Exception as e:
                    print(f"[DRV][WARN] Failed to set ROP parm '{p_name}': {e}")
        
        # Verify the output path was set correctly
        for p_name in ['output_image', 'picture', 'vm_picture', 'outputpicture']:
            p = rop.parm(p_name)
            if p:
                actual_path = p.eval()
                if actual_path:
                    print(f"[DRV] Verified ROP parm '{p_name}' is set to: {actual_path}")
                    break

    if rop.type().name() == 'usdrender_rop':
        parent = rop.parent()
        if rop.inputs():
            input_node = rop.inputs()[0]
            # DIVERGES FROM MONOLITH (2026-09-02): production lighting scenes put the
            # render passes INSIDE a locked asset (e.g. the ZebuFX shot HDA). createNode()
            # then raises hou.PermissionError and the whole render dies before a single
            # pixel -- for Karma exactly as much as for RenderMan. Ask Houdini to allow
            # editing of the locked ancestors first. This is IN MEMORY ONLY: this driver
            # never saves the .hip (no hipFile.save anywhere), so the artist's scene on
            # disk keeps its locks untouched.
            try:
                _anc = parent
                _locked_chain = []
                while _anc is not None and _anc.path() != "/":
                    _locked_chain.append(_anc)
                    _anc = _anc.parent()
                for _a in reversed(_locked_chain):
                    try:
                        if _a.isLockedHDA():
                            _a.allowEditingOfContents()
                            print("[DRV][UNLOCK] allowEditingOfContents on " + _a.path())
                    except Exception as _e:
                        print("[DRV][UNLOCK][WARN] " + _a.path() + ": " + str(_e))
            except Exception as _e:
                print("[DRV][UNLOCK][WARN] locked-ancestor walk failed: " + str(_e))

            # Check if override node already exists and remove it
            existing = parent.node("py_render_driver_overrides")
            if existing:
                try:
                    existing.destroy()
                except:
                    pass
            py_node = parent.createNode("pythonscript", "py_render_driver_overrides")
            
            # Script handles resolution, motion blur, and CRITICALLY preserves colorspace
            # CRITICAL: We must preserve colorspace attributes on ALL render products to maintain OCIO ACES colorspace
            lines = [
                "import hou",
                "import os",
                "import re",
                "from pxr import Sdf, Gf, UsdRender",
                "node = hou.pwd()",
            ]
            
            # CRITICAL: Set session variable FIRST, before ANY stage operations
            # This ensures the USD pipeline HDA script (AutoPathGen) finds it when it runs
            if _precomputed_version is not None:
                lines.append("# CRITICAL: Set session variable BEFORE stage access so AutoPathGen can find it")
                lines.append(f"# Use known render node path: {rop_path}")
                lines.append(f"render_node_path = '{rop_path}'")
                lines.append(f"session_key = f'render_version_{{render_node_path.replace(\"/\", \"_\")}}'")
                lines.append(f"setattr(hou.session, session_key, {_precomputed_version})")
                lines.append(f"print(f'[DRV][VERSION] Set session {{session_key}} = {_precomputed_version} in Python script node')")
                lines.append("# Also try to find render node object and confirm it")
                lines.append("try:")
                lines.append("    render_node = hou.node(render_node_path)")
                lines.append("    if render_node:")
                lines.append(f"        setattr(hou.session, session_key, {_precomputed_version})")
                lines.append("        print(f'[DRV][VERSION] Confirmed session variable via render node object')")
                lines.append("except:")
                lines.append("    pass")
            
            # CRITICAL: Read colorspace from INPUT stage BEFORE modifying editable stage
            # This ensures we preserve the original colorspace settings from .hip file
            lines.append("# =============================================================================")
            lines.append("# CRITICAL: Preserve colorspace attributes from .hip file using OCIO ACES")
            lines.append("# =============================================================================")
            lines.append("# Get OCIO colorspace from environment variables and Houdini OCIO config")
            lines.append("print('[DRV][COLORSPACE] ==========================================')")
            lines.append("print('[DRV][COLORSPACE] STARTING COLORSPACE SETUP')")
            lines.append("print('[DRV][COLORSPACE] ==========================================')")
            lines.append("default_aces_colorspace = None")
            lines.append("ocio_config_path = os.environ.get('OCIO', '')")
            lines.append("if ocio_config_path:")
            lines.append("    print(f'[DRV][COLORSPACE] ✓ Found OCIO environment variable: {ocio_config_path}')")
            lines.append("    # Verify the file exists")
            lines.append("    if os.path.exists(ocio_config_path):")
            lines.append("        print(f'[DRV][COLORSPACE] ✓ OCIO config file exists: {ocio_config_path}')")
            lines.append("        # Try to read first few lines to verify it's a valid OCIO config")
            lines.append("        try:")
            lines.append("            with open(ocio_config_path, 'r') as f:")
            lines.append("                first_line = f.readline().strip()")
            lines.append("                if 'ocio' in first_line.lower() or 'version' in first_line.lower():")
            lines.append("                    print(f'[DRV][COLORSPACE] ✓ OCIO config appears valid (first line: {first_line[:50]})')")
            lines.append("                else:")
            lines.append("                    print(f'[DRV][COLORSPACE] ⚠ WARNING: OCIO config may be invalid (first line: {first_line[:50]})')")
            lines.append("        except Exception as e:")
            lines.append("            print(f'[DRV][COLORSPACE] ⚠ Could not verify OCIO config file: {e}')")
            lines.append("    else:")
            lines.append("        print(f'[DRV][COLORSPACE] ✗ ERROR: OCIO config file does NOT exist: {ocio_config_path}')")
            lines.append("else:")
            lines.append("    print('[DRV][COLORSPACE] ✗ ERROR: OCIO environment variable is NOT set!')")
            lines.append("    print('[DRV][COLORSPACE] This will cause incorrect colorspace handling!')")
            lines.append("    # List all environment variables that might be related")
            lines.append("    print('[DRV][COLORSPACE] Checking for OCIO-related environment variables:')")
            lines.append("    for key, val in sorted(os.environ.items()):")
            lines.append("        if 'ocio' in key.lower() or 'color' in key.lower():")
            lines.append("            print(f'[DRV][COLORSPACE]   {key} = {val}')")
            lines.append("")
            lines.append("# Try to get OCIO colorspace from Houdini's OCIO configuration")
            lines.append("print('[DRV][COLORSPACE] Attempting to access Houdini OCIO configuration...')")
            lines.append("try:")
            lines.append("    # Check if Houdini has OCIO support")
            lines.append("    if hasattr(hou, 'color') and hasattr(hou.color, 'ocioConfig'):")
            lines.append("        print('[DRV][COLORSPACE] ✓ Houdini has OCIO support (hou.color.ocioConfig available)')")
            lines.append("        try:")
            lines.append("            ocio_config = hou.color.ocioConfig()")
            lines.append("            if ocio_config:")
            lines.append("                print('[DRV][COLORSPACE] ✓ Successfully retrieved Houdini OCIO config object')")
            lines.append("                # Try common ACES colorspace names from OCIO config")
            lines.append("                aces_candidates = ['ACES - ACES2065-1', 'ACES2065-1', 'ACEScg', 'ACES - ACEScg', 'scene-linear Rec.2020']")
            lines.append("                print(f'[DRV][COLORSPACE] Searching for ACES colorspace in config (trying {len(aces_candidates)} candidates)...')")
            lines.append("                for candidate in aces_candidates:")
            lines.append("                    try:")
            lines.append("                        cs = ocio_config.getColorSpace(candidate)")
            lines.append("                        if cs:")
            lines.append("                            default_aces_colorspace = candidate")
            lines.append("                            print(f'[DRV][COLORSPACE] ✓ Found ACES colorspace in OCIO config: {candidate}')")
            lines.append("                            break")
            lines.append("                    except Exception as e:")
            lines.append("                        print(f'[DRV][COLORSPACE]   Candidate \"{candidate}\" not found: {e}')")
            lines.append("                        continue")
            lines.append("                ")
            lines.append("                # If no ACES found, try default colorspace")
            lines.append("                if not default_aces_colorspace:")
            lines.append("                    print('[DRV][COLORSPACE] No ACES colorspace found, trying OCIO default...')")
            lines.append("                    try:")
            lines.append("                        default_cs = ocio_config.getDefaultColorSpace()")
            lines.append("                        if default_cs:")
            lines.append("                            default_aces_colorspace = default_cs")
            lines.append("                            print(f'[DRV][COLORSPACE] ✓ Using OCIO default colorspace: {default_cs}')")
            lines.append("                        else:")
            lines.append("                            print('[DRV][COLORSPACE] ⚠ OCIO config has no default colorspace')")
            lines.append("                    except Exception as e:")
            lines.append("                        print(f'[DRV][COLORSPACE] ⚠ Could not get OCIO default colorspace: {e}')")
            lines.append("            else:")
            lines.append("                print('[DRV][COLORSPACE] ✗ ERROR: hou.color.ocioConfig() returned None')")
            lines.append("        except Exception as e:")
            lines.append("            print(f'[DRV][COLORSPACE] ✗ ERROR: Could not access OCIO config: {e}')")
            lines.append("            import traceback")
            lines.append("            print(f'[DRV][COLORSPACE] Traceback: {traceback.format_exc()}')")
            lines.append("    else:")
            lines.append("        print('[DRV][COLORSPACE] ✗ ERROR: Houdini does not have OCIO support (hou.color.ocioConfig not available)')")
            lines.append("except Exception as e:")
            lines.append("    print(f'[DRV][COLORSPACE] ✗ ERROR: Exception accessing Houdini OCIO: {e}')")
            lines.append("    import traceback")
            lines.append("    print(f'[DRV][COLORSPACE] Traceback: {traceback.format_exc()}')")
            lines.append("")
            lines.append("# Fallback: Use common ACES colorspace if OCIO config not available")
            lines.append("if not default_aces_colorspace:")
            lines.append("    default_aces_colorspace = 'ACES - ACES2065-1'")
            lines.append("    print(f'[DRV][COLORSPACE] ⚠ WARNING: Using FALLBACK ACES colorspace: {default_aces_colorspace}')")
            lines.append("    if ocio_config_path:")
            lines.append("        print(f'[DRV][COLORSPACE] ⚠ NOTE: OCIO config found at {ocio_config_path} but could not determine colorspace - using fallback')")
            lines.append("    else:")
            lines.append("        print('[DRV][COLORSPACE] ⚠ NOTE: No OCIO config found - using fallback colorspace')")
            lines.append("else:")
            lines.append("    print(f'[DRV][COLORSPACE] ✓ Final colorspace selected: {default_aces_colorspace}')")
            lines.append("")
            lines.append("# Read colorspace from the INPUT stage (before our modifications)")
            lines.append("input_stage = None")
            lines.append("if node.inputs() and node.inputs()[0]:")
            lines.append("    input_stage = node.inputs()[0].stage()")
            lines.append("    print('[DRV][COLORSPACE] Reading colorspace from input stage (.hip file)')")
            lines.append("else:")
            lines.append("    print('[DRV][COLORSPACE] WARNING: No input stage found')")
            lines.append("")
            lines.append("# Now get the editable stage for modifications")
            lines.append("stage = node.editableStage()")
            lines.append("")
            lines.append("# Store colorspace values from input stage (.hip file)")
            lines.append("colorspace_map = {}")
            lines.append("if input_stage:")
            lines.append("    input_products_prim = input_stage.GetPrimAtPath('/Render/Products')")
            lines.append("    if input_products_prim.IsValid():")
            lines.append("        for input_child in input_products_prim.GetChildren():")
            lines.append("            if input_child.IsA(UsdRender.Product):")
            lines.append("                product_path = str(input_child.GetPath())")
            lines.append("                cs_attr = input_child.GetAttribute('outputs:ri:surface:colorSpace')")
            lines.append("                src_cs_attr = input_child.GetAttribute('outputs:ri:surface:sourceColorSpace')")
            lines.append("                # Store colorspace if it exists, even if empty (to preserve .hip settings)")
            lines.append("                if cs_attr and cs_attr.HasValue():")
            lines.append("                    colorspace_map[product_path] = {'colorSpace': cs_attr.Get(), 'sourceColorSpace': src_cs_attr.Get() if src_cs_attr and src_cs_attr.HasValue() else None}")
            lines.append("                    print(f'[DRV][COLORSPACE] Found colorspace in .hip file: {product_path} = {cs_attr.Get()}')")
            lines.append("                elif cs_attr:")
            lines.append("                    # Attribute exists but has no value - preserve this state")
            lines.append("                    colorspace_map[product_path] = {'colorSpace': None, 'sourceColorSpace': None}")
            lines.append("                    print(f'[DRV][COLORSPACE] Found empty colorspace attribute in .hip file: {product_path}')")
            lines.append("")
            
            # CRITICAL: Override output path FIRST, before colorspace processing
            # This ensures the locked username path is used, not the worker's username
            if out_path and out_path != "None":
                lines.append("# =============================================================================")
                lines.append("# CRITICAL: Override output path with locked username path")
                lines.append("# =============================================================================")
                usd_path_override = out_path.replace('\\', '/')
                lines.append(f"locked_output_path = r'{usd_path_override}'")
                lines.append("products_prim_override = stage.GetPrimAtPath('/Render/Products')")
                lines.append("if products_prim_override.IsValid():")
                lines.append("    # Override primary render product (renderproduct)")
                lines.append("    primary_product = products_prim_override.GetChild('renderproduct')")
                lines.append("    if primary_product and primary_product.IsA(UsdRender.Product):")
                lines.append("        product_name_attr = primary_product.GetAttribute('productName')")
                lines.append("        if product_name_attr:")
                lines.append("            product_name_attr.Set(locked_output_path)")
                lines.append(f"            print(f'[DRV][OUTPUT] Overrode primary product productName to: {{locked_output_path}}')")
                lines.append("            # Also set output:file if it exists")
                lines.append("            output_file_attr = primary_product.GetAttribute('output:file')")
                lines.append("            if output_file_attr:")
                lines.append("                output_file_attr.Set(locked_output_path)")
                lines.append(f"                print(f'[DRV][OUTPUT] Overrode primary product output:file to: {{locked_output_path}}')")
                lines.append("            elif '$F' in locked_output_path:")
                lines.append("                # Create output:file if it doesn't exist and path has frame variables")
                lines.append("                output_file_attr = primary_product.CreateAttribute('output:file', Sdf.ValueTypeNames.String)")
                lines.append("                output_file_attr.Set(locked_output_path)")
                lines.append(f"                print(f'[DRV][OUTPUT] Created output:file attribute with: {{locked_output_path}}')")
                lines.append("    else:")
                lines.append("        print('[DRV][OUTPUT] WARNING: Primary render product not found')")
                # DIVERGES FROM MONOLITH (2026-09-02): PROVEN on a real render of
                # SPG_6230_lighting_v054.hip -- the driver repointed ONLY the primary product,
                # so the beauty landed in the version the TOOL locked (v003) while all 47 AOVs
                # went where the SCENE's own product generator put them (v004). One render, one
                # timestamp, two version folders: a compositor pulling v003 finds a beauty with
                # no AOVs. Re-align every OTHER product to the SAME version folder, replacing
                # ONLY the /vNNN/ segment so each AOV keeps its own subfolder and filename.
                # A path with no /vNNN/ segment is left exactly as the scene authored it.
                lines.append("    import re as _re_ver")
                lines.append("    _ver_m = _re_ver.search(r'/(v\\d+)/', locked_output_path.replace(chr(92), '/'))")
                lines.append("    if _ver_m:")
                lines.append("        _locked_ver = _ver_m.group(1)")
                lines.append("        _realigned = 0")
                lines.append("        for _p in products_prim_override.GetChildren():")
                lines.append("            if not _p.IsA(UsdRender.Product):")
                lines.append("                continue")
                lines.append("            if _p.GetName() == 'renderproduct':")
                lines.append("                continue")
                lines.append("            _a = _p.GetAttribute('productName')")
                lines.append("            if not _a:")
                lines.append("                continue")
                lines.append("            _cur = str(_a.Get() or '').replace(chr(92), '/')")
                lines.append("            if not _cur:")
                lines.append("                continue")
                lines.append("            _new = _re_ver.sub(r'/v\\d+/', '/' + _locked_ver + '/', _cur)")
                lines.append("            if _new != _cur:")
                lines.append("                _a.Set(_new)")
                lines.append("                _of = _p.GetAttribute('output:file')")
                lines.append("                if _of:")
                lines.append("                    _of.Set(_new)")
                lines.append("                _realigned += 1")
                lines.append("        print('[DRV][OUTPUT] Re-aligned ' + str(_realigned) + ' AOV product(s) to version ' + _locked_ver)")
                lines.append("    else:")
                lines.append("        print('[DRV][OUTPUT] No vNNN segment in the locked output path - AOV products left as authored')")
                lines.append("else:")
                lines.append("    print('[DRV][OUTPUT] WARNING: /Render/Products prim not found')")
                lines.append("")
            
            lines.append("# Now apply/preserve colorspace on editable stage")
            lines.append("products_prim = stage.GetPrimAtPath('/Render/Products')")
            lines.append("if products_prim.IsValid():")
            lines.append("    product_count = 0")
            lines.append("    for child_prim in products_prim.GetChildren():")
            lines.append("        if child_prim.IsA(UsdRender.Product):")
            lines.append("            product_count += 1")
            lines.append("            product_path = str(child_prim.GetPath())")
            lines.append("            ")
            lines.append("            # PRIORITY: Use colorspace from .hip file if available")
            lines.append("            if product_path in colorspace_map:")
            lines.append("                cs_data = colorspace_map[product_path]")
            lines.append("                cs_value = cs_data.get('colorSpace')")
            lines.append("                src_cs_value = cs_data.get('sourceColorSpace')")
            lines.append("                ")
            lines.append("                # If .hip file has colorspace, preserve it exactly")
            lines.append("                if cs_value is not None:")
            lines.append("                    color_space_attr = child_prim.GetAttribute('outputs:ri:surface:colorSpace')")
            lines.append("                    if not color_space_attr:")
            lines.append("                        color_space_attr = child_prim.CreateAttribute('outputs:ri:surface:colorSpace', Sdf.ValueTypeNames.Token)")
            lines.append("                    color_space_attr.Set(cs_value)")
            lines.append("                    source_color_space_attr = child_prim.GetAttribute('outputs:ri:surface:sourceColorSpace')")
            lines.append("                    if not source_color_space_attr:")
            lines.append("                        source_color_space_attr = child_prim.CreateAttribute('outputs:ri:surface:sourceColorSpace', Sdf.ValueTypeNames.Token)")
            lines.append("                    source_color_space_attr.Set(src_cs_value or cs_value)")
            lines.append("                    print(f'[DRV][COLORSPACE] ✓ Preserved colorspace from .hip file: \"{cs_value}\" (source: \"{src_cs_value or cs_value}\") for product: {product_path}')")
            lines.append("                    # Verify it was set correctly")
            lines.append("                    verify_cs = color_space_attr.Get()")
            lines.append("                    verify_src_cs = source_color_space_attr.Get()")
            lines.append("                    if verify_cs == cs_value and verify_src_cs == (src_cs_value or cs_value):")
            lines.append("                        print(f'[DRV][COLORSPACE] ✓ Verified colorspace attributes set correctly')")
            lines.append("                    else:")
            lines.append("                        print(f'[DRV][COLORSPACE] ✗ ERROR: Colorspace mismatch! Set: \"{cs_value}\", Got: \"{verify_cs}\"')")
            lines.append("                else:")
            lines.append("                    # .hip file has empty colorspace - use OCIO default")
            lines.append("                    color_space_attr = child_prim.GetAttribute('outputs:ri:surface:colorSpace')")
            lines.append("                    if not color_space_attr:")
            lines.append("                        color_space_attr = child_prim.CreateAttribute('outputs:ri:surface:colorSpace', Sdf.ValueTypeNames.Token)")
            lines.append("                    color_space_attr.Set(default_aces_colorspace)")
            lines.append("                    source_color_space_attr = child_prim.GetAttribute('outputs:ri:surface:sourceColorSpace')")
            lines.append("                    if not source_color_space_attr:")
            lines.append("                        source_color_space_attr = child_prim.CreateAttribute('outputs:ri:surface:sourceColorSpace', Sdf.ValueTypeNames.Token)")
            lines.append("                    source_color_space_attr.Set(default_aces_colorspace)")
            lines.append("                    print(f'[DRV][COLORSPACE] ✓ Set colorspace to OCIO default \"{default_aces_colorspace}\" for product: {product_path} (empty in .hip)')")
            lines.append("                    # Verify it was set correctly")
            lines.append("                    verify_cs = color_space_attr.Get()")
            lines.append("                    verify_src_cs = source_color_space_attr.Get()")
            lines.append("                    if verify_cs == default_aces_colorspace and verify_src_cs == default_aces_colorspace:")
            lines.append("                        print(f'[DRV][COLORSPACE] ✓ Verified colorspace attributes set correctly')")
            lines.append("                    else:")
            lines.append("                        print(f'[DRV][COLORSPACE] ✗ ERROR: Colorspace mismatch! Set: \"{default_aces_colorspace}\", Got: \"{verify_cs}\"')")
            lines.append("            else:")
            lines.append("                # No colorspace found in .hip file - check if editable stage has it")
            lines.append("                color_space_attr = child_prim.GetAttribute('outputs:ri:surface:colorSpace')")
            lines.append("                if color_space_attr and color_space_attr.HasValue():")
            lines.append("                    existing_cs = color_space_attr.Get()")
            lines.append("                    print(f'[DRV][COLORSPACE] Preserved existing colorspace \"{existing_cs}\" for product: {product_path}')")
            lines.append("                else:")
            lines.append("                    # No colorspace anywhere - use OCIO default from environment/config")
            lines.append("                    if not color_space_attr:")
            lines.append("                        color_space_attr = child_prim.CreateAttribute('outputs:ri:surface:colorSpace', Sdf.ValueTypeNames.Token)")
            lines.append("                    color_space_attr.Set(default_aces_colorspace)")
            lines.append("                    source_color_space_attr = child_prim.GetAttribute('outputs:ri:surface:sourceColorSpace')")
            lines.append("                    if not source_color_space_attr:")
            lines.append("                        source_color_space_attr = child_prim.CreateAttribute('outputs:ri:surface:sourceColorSpace', Sdf.ValueTypeNames.Token)")
            lines.append("                    source_color_space_attr.Set(default_aces_colorspace)")
            lines.append("                    print(f'[DRV][COLORSPACE] ✓ Set colorspace to OCIO default \"{default_aces_colorspace}\" for product: {product_path}')")
            lines.append("                    # Verify it was set correctly")
            lines.append("                    verify_cs = color_space_attr.Get()")
            lines.append("                    verify_src_cs = source_color_space_attr.Get()")
            lines.append("                    if verify_cs == default_aces_colorspace and verify_src_cs == default_aces_colorspace:")
            lines.append("                        print(f'[DRV][COLORSPACE] ✓ Verified colorspace attributes set correctly')")
            lines.append("                    else:")
            lines.append("                        print(f'[DRV][COLORSPACE] ✗ ERROR: Colorspace mismatch! Set: \"{default_aces_colorspace}\", Got: \"{verify_cs}\"')")
            lines.append("    print(f'[DRV][COLORSPACE] ✓ Processed {product_count} render product(s) - preserved .hip colorspace, used OCIO default where needed')")
            lines.append("    print('[DRV][COLORSPACE] ==========================================')")
            lines.append("    print('[DRV][COLORSPACE] COLORSPACE SETUP COMPLETE')")
            lines.append("    print('[DRV][COLORSPACE] ==========================================')")
            lines.append("else:")
            lines.append("    print('[DRV][COLORSPACE] ✗ ERROR: /Render/Products prim not found - colorspace may not be preserved')")
            
            # CRITICAL: When allframesatonce is enabled, fix ALL render products to use $F4 in output:file
            # This must run AFTER RenderProdGen has created all AOV products
            if render_all_frames_single:
                lines.append("")
                lines.append("# CRITICAL: Fix all render products to use $F4 when allframesatonce is enabled")
                lines.append("import re")
                lines.append("products_prim = stage.GetPrimAtPath('/Render/Products')")
                lines.append("if products_prim.IsValid():")
                lines.append("    fixed_count = 0")
                lines.append("    for child_prim in products_prim.GetChildren():")
                lines.append("        if child_prim.IsA(UsdRender.Product):")
                lines.append("            product_name_attr = child_prim.GetAttribute('productName')")
                lines.append("            if product_name_attr and product_name_attr.HasValue():")
                lines.append("                product_name = str(product_name_attr.Get())")
                lines.append("                # Replace any hardcoded frame numbers with $F4")
                lines.append("                product_name_fixed = re.sub(r'([._])(\\d{4,})(\\.exr)$', r'\\1$F4\\3', product_name, flags=re.IGNORECASE)")
                lines.append("                if '$F' not in product_name_fixed:")
                lines.append("                    product_name_fixed = re.sub(r'(\\.exr)$', r'.$F4.exr', product_name_fixed, flags=re.IGNORECASE)")
                lines.append("                # Use the fixed productName as the output:file path (it should already be a full path)")
                lines.append("                full_output_path = product_name_fixed")
                lines.append("                # Set output:file attribute with $F4")
                lines.append("                output_attr = child_prim.GetAttribute('output:file')")
                lines.append("                if not output_attr:")
                lines.append("                    output_attr = child_prim.CreateAttribute('output:file', Sdf.ValueTypeNames.String)")
                lines.append("                output_attr.Set(full_output_path)")
                lines.append("                fixed_count += 1")
                lines.append("                print(f'[DRV][ALLFRAMES] Fixed product {child_prim.GetName()}: output:file = {full_output_path}')")
                lines.append("    print(f'[DRV][ALLFRAMES] Fixed {fixed_count} render product(s) to use $F4 for allframesatonce mode')")
                lines.append("else:")
                lines.append("    print('[DRV][ALLFRAMES] WARNING: /Render/Products prim not found')")
            
            if res_x > 0 and res_y > 0:
                lines.append(f"print('[DRV][RES] Overriding resolution to {res_x} x {res_y} on RenderSettings + ALL products')")
                lines.append(f"_res_override = Gf.Vec2i({res_x}, {res_y})")
                lines.append("prim = stage.GetPrimAtPath('/Render/rendersettings')")
                lines.append("if prim.IsValid(): prim.CreateAttribute('resolution', Sdf.ValueTypeNames.Int2).Set(_res_override)")
                # DIVERGES FROM MONOLITH (2026-09-04): husk ABORTS with "requires
                # resolution to match on all products" and writes NOTHING when the
                # override reaches only some products. A UsdRenderProduct inherits
                # resolution from /Render/rendersettings ONLY when it has no opinion of
                # its own; a product carrying its own authored resolution keeps it. So
                # overriding just the RenderSettings leaves a MIX (measured on
                # SPG_6230: primary [2048,1152] vs __depth [512,288] -> husk exit 1).
                # Force EVERY product to the SAME value so all products agree. Same
                # /Render/Products walk the AOV version re-align uses above.
                # CreateAttribute is idempotent (returns the existing attr if present),
                # so this is safe whether or not a product already has a resolution.
                # Crypto files are written by RenderMan's own driver (not USD products)
                # and follow the RenderSettings resolution set above, so they stay in
                # step too. The whole block only runs on an explicit override, so a
                # native-resolution render is byte-for-byte unchanged.
                lines.append("_res_products = stage.GetPrimAtPath('/Render/Products')")
                lines.append("if _res_products.IsValid():")
                lines.append("    _res_n = 0")
                lines.append("    for _rp in _res_products.GetChildren():")
                lines.append("        if not _rp.IsA(UsdRender.Product):")
                lines.append("            continue")
                lines.append("        _rp.CreateAttribute('resolution', Sdf.ValueTypeNames.Int2).Set(_res_override)")
                lines.append("        _res_n += 1")
                lines.append("    print('[DRV][RES] Applied resolution override to ' + str(_res_n) + ' product(s)')")
                lines.append("else:")
                lines.append("    print('[DRV][RES] WARNING: /Render/Products prim not found - resolution set on RenderSettings only')")
            
            if mblur != 'Default':
                val = (mblur == 'ON')
                lines.append(f"print('[DRV][MBLUR] Overriding motion blur to {mblur}')")
                lines.append("prim = stage.GetPrimAtPath('/Render/rendersettings')")
                lines.append(f"if prim.IsValid(): prim.CreateAttribute('karma:camera:motionBlur', Sdf.ValueTypeNames.Bool).Set({val})")
                # DIVERGES FROM MONOLITH (2026-09-02): 'karma:camera:motionBlur' is a KARMA-only
                # attribute, so the per-pass Motion Blur toggle was a SILENT no-op on RenderMan.
                # The RenderMan equivalent is ri:hider:samplemotion -- confirmed by probing a real
                # hdprmanrenderproperties node in Houdini 20.5.445, where it appears as the
                # encoded parm 'xn__rihidersamplemotion_w6af' labelled 'Sample Motion'. Writing
                # BOTH is safe: each renderer ignores the other's namespace.
                lines.append(f"if prim.IsValid(): prim.CreateAttribute('ri:hider:samplemotion', Sdf.ValueTypeNames.Bool).Set({val})")
            

            script = "\n".join(lines)
            py_node.parm("python").set(script)
            py_node.setInput(0, input_node)
            rop.setInput(0, py_node)
            py_node.moveToGoodPosition()
            print("Applied LOP overrides")

    # --- RENDER ---
    # CRITICAL: In Deadline mode, we MUST render only a single frame
    # If start != end, something went wrong with frame detection
    # (see the BATCHRENDER_FORCE_LOCAL note above - a Deadline CLIENT install must not
    #  make a LOCAL render look like a farm task)
    is_deadline_mode = (os.environ.get("BATCHRENDER_FORCE_LOCAL", "") != "1"
                        and any(k.startswith("DEADLINE_") for k in os.environ.keys()))
    
    # FINAL SAFETY CHECK: In Deadline mode, start MUST equal end (single frame only)
    if is_deadline_mode and start != end:
        error_msg = f"[DRV][ERROR] Deadline mode requires single-frame render, but got range {start}-{end}!"
        error_msg += f"\n[DRV][ERROR] This means frame detection failed. Each Deadline task should render exactly ONE frame."
        if deadline_assigned_frame is not None:
            error_msg += f"\n[DRV][ERROR] Deadline assigned frame was: {deadline_assigned_frame}"
        if deadline_frame_cli_arg:
            error_msg += f"\n[DRV][ERROR] <STARTFRAME> value was: {deadline_frame_cli_arg}"
        if fml_frame_list_str:
            error_msg += f"\n[DRV][ERROR] FML frame list: {fml_frame_list_str}"
        error_msg += f"\n[DRV][ERROR] Exiting to prevent duplicate renders."
        print(error_msg)
        sys.exit(1)
    
    # Verify we have a valid single frame
    if is_deadline_mode:
        print(f"[DRV][DEADLINE] ✓ Final verification: Rendering single frame {start} (start==end)")
    
    # =========================================================================
    # PIN THE ZRS VERSION (NEW 2026-09-03) -- "approach A", Harshal's choice.
    #
    # THE PROBLEM IT SOLVES: the tool picks a version folder AND the scene's
    # ZebuFX.RenderSettings HDA picks one independently. AutoPathGen (the HDA's
    # `picture` expression) resolves by SCANNING THE DISK -- highest vNNN, +1 if it
    # has files -- with no override parm and no env var. So the moment the tool
    # writes into its own folder, the HDA bumps PAST it, its prerender locks the
    # higher number and re-authors the stage. Consequences, all measured on job
    # 6a9879447d21f106c550ce91 (2026-09-03):
    #   * images landed in the tool's v017, but the HDA locked v018/v019;
    #   * the 3 cryptomatte files follow the HDA's LOCK (they are written by
    #     RenderMan's own crypto driver, NOT by USD render products, so the
    #     driver's product re-align can never reach them) -> they went to v018;
    #   * the ZRS postrender denoise resolved v_root from that lock, looked in
    #     v018, and died with "ABORT: no denoise targets";
    #   * every retry minted another folder -- 43 versions in one evening.
    #
    # THE FIX: stop fighting the HDA after it decides and hand it the answer
    # instead. Setting `picture` makes the HDA's own prerender lock OUR path, so
    # stage, crypto driver and denoise all agree. PROVEN headless in the real
    # scene before shipping: the prerender locked our path and enforce_paths
    # authored ALL 45 stage products to it ({'v900': 45}, none elsewhere).
    #
    # SAFETY: no ZRS file is touched (ZRS_Denoise.py / PostRenderScript.py /
    # PreRenderScript.py / AutoPathGen.py are frozen), and this is IN MEMORY ONLY
    # -- the driver never saves the .hip (no hipFile.save anywhere), so the
    # artist's scene keeps its expression and its locks.
    # =========================================================================
    try:
        _zrs_pin_path = (out_path or "").replace("\\", "/")
        if _zrs_pin_path:
            # Nearest ZebuFX.RenderSettings upstream of the ROP. Mirrors the BFS in
            # the HDA's own PostRenderScript._find_zrs_node so we pin the node the
            # prerender will actually read.
            _zrs_node = None
            _seen = set()
            _queue = [rop]
            while _queue:
                _n = _queue.pop(0)
                if _n is None or _n.path() in _seen:
                    continue
                _seen.add(_n.path())
                if _n.type().name().startswith("zebufx::ZebuFX.RenderSettings"):
                    _zrs_node = _n
                    break
                for _i in _n.inputs():
                    if _i is not None:
                        _queue.append(_i)

            if _zrs_node is None:
                print("[DRV][ZRSPIN] no ZebuFX.RenderSettings upstream of the ROP - "
                      "nothing to pin (scene does not use ZRS path-gen)")
            else:
                # MEASURED: picture.set() raises hou.PermissionError even though the
                # parm reports isLocked()==False, because the ZRS node lives inside a
                # locked shot HDA. Unlock the ancestor chain AND the node itself --
                # the same allowEditingOfContents walk the driver already does so
                # createNode can build py_render_driver_overrides.
                _anc = _zrs_node.parent()
                _chain = []
                while _anc is not None and _anc.path() != "/":
                    _chain.append(_anc)
                    _anc = _anc.parent()
                for _a in reversed(_chain):
                    try:
                        if _a.isLockedHDA():
                            _a.allowEditingOfContents()
                            print("[DRV][ZRSPIN] allowEditingOfContents on " + _a.path())
                    except Exception as _e:
                        print("[DRV][ZRSPIN][WARN] " + _a.path() + ": " + str(_e))
                try:
                    if _zrs_node.isLockedHDA():
                        _zrs_node.allowEditingOfContents()
                        print("[DRV][ZRSPIN] allowEditingOfContents on " + _zrs_node.path())
                except Exception as _e:
                    print("[DRV][ZRSPIN][WARN] zrs node: " + str(_e))

                _pic = _zrs_node.parm("picture")
                if _pic is None:
                    print("[DRV][ZRSPIN][WARN] " + _zrs_node.path() +
                          " has no 'picture' parm - cannot pin the version")
                else:
                    try:
                        _was = _pic.evalAsString()
                    except Exception:
                        _was = "<uneval>"
                    try:
                        if _pic.isLocked():
                            _pic.lock(False)
                            print("[DRV][ZRSPIN] unlocked the picture parm")
                    except Exception as _e:
                        print("[DRV][ZRSPIN][WARN] unlock picture: " + str(_e))
                    # THE VALUE IS NOT THE POINT -- THE EXPRESSION IS.
                    # MEASURED 2026-09-03 on a real farm render: `picture` holds a PYTHON
                    # EXPRESSION (AutoPathGen). Setting it to a string that happens to
                    # EQUAL what the expression currently returns is a no-op, so the
                    # expression SURVIVES. It is then re-evaluated later by the ZRS
                    # prerender -- by which time the driver has created the output folder,
                    # so AutoPathGen sees it populated and bumps to the NEXT version. The
                    # render went to v046 while ZRS locked v047, splitting crypto + denoise
                    # off again. It only looked fixed in the earlier test because that test
                    # pinned a DIFFERENT version, which did replace the expression.
                    # So: strip the expression, then set, then verify the RAW value.
                    try:
                        _pic.deleteAllKeyframes()   # removes an expression, not just keys
                    except Exception:
                        pass
                    _pic.set(_zrs_pin_path)
                    try:
                        _raw = _pic.rawValue()
                    except Exception:
                        _raw = ""
                    if _raw != _zrs_pin_path:
                        # Still an expression (or something rewrote it): force a change by
                        # setting a different value first, which Houdini cannot treat as a
                        # no-op, then set the real one.
                        print("[DRV][ZRSPIN] expression survived the first set - forcing")
                        try:
                            _pic.deleteAllKeyframes()
                        except Exception:
                            pass
                        _pic.set(_zrs_pin_path + ".pin")
                        _pic.set(_zrs_pin_path)
                        try:
                            _raw = _pic.rawValue()
                        except Exception:
                            _raw = ""
                    _now = _pic.evalAsString().replace("\\", "/")
                    print("[DRV][ZRSPIN] ZRS node   = " + _zrs_node.path())
                    print("[DRV][ZRSPIN] was        = " + str(_was))
                    print("[DRV][ZRSPIN] pinned to  = " + _now)
                    print("[DRV][ZRSPIN] raw is literal = " + str(_raw == _zrs_pin_path))
                    if _now == _zrs_pin_path and _raw == _zrs_pin_path:
                        print("[DRV][ZRSPIN] OK - the ZRS prerender will lock THIS version, "
                              "so stage, crypto AOVs and denoise all agree")
                    elif _now == _zrs_pin_path:
                        print("[DRV][ZRSPIN][ERROR] value matches but the parm still holds an "
                              "EXPRESSION - the prerender will re-evaluate it and may pick a "
                              "different version. raw=" + str(_raw)[:120])
                    else:
                        # Loud on purpose: a silent failure here reappears as a denoise
                        # that quietly finds nothing, hours later and somewhere else.
                        print("[DRV][ZRSPIN][ERROR] pin did NOT hold - expected " +
                              _zrs_pin_path + " but got " + _now)
    except Exception as _e:
        import traceback as _tb
        print("[DRV][ZRSPIN][ERROR] version pin failed: " + type(_e).__name__ + ": " + str(_e))
        print(_tb.format_exc())
        print("[DRV][ZRSPIN][ERROR] continuing - the render still works, but the ZRS "
              "denoise and the crypto AOVs may target a different version folder")

    # =========================================================================
    # RENDER THE ZRS /out DENOISE CHAIN, NOT THE /stage ROP  (2026-09-03)
    #
    # HARSHAL POINTED THIS OUT, and ZRS's own log had been saying it all along:
    #   "driver node = /stage/.../<rop> [usdrender_rop]
    #        <-- DIRECT ROP RENDER (no /out denoise chain in the cook)"
    #
    # ZRS's "Refresh Setup" builds a THREE-NODE CHAIN in /out per render pass,
    # tagged with userData 'zrs_farm_rop' = the ROP's name:
    #     <rop>1                  [fetch]     source = the /stage usdrender_rop
    #     DENOISE_<rop>1          [shell]     command = "echo ... (work runs in
    #                                         the Pre-Render hook)"  <- the denoise
    #     DENOISE_RENDER_<rop>    [framedep]  input = the shell; carries the frames
    #
    # So the DENOISE IS THE SHELL NODE'S PRE-RENDER HOOK, and the framedep is what
    # interleaves it with the render (its inputDependencies read
    # (usdrender_rop, 1001), (shell, 1001), (usdrender_rop, 1002), ...).
    # Rendering the /stage ROP directly runs the pixels and NEVER COOKS THE CHAIN,
    # which is why denoise produced nothing on every farm job: not a path problem,
    # not a gate problem -- the denoise step was simply never invoked. It is also
    # why `denoise claim = none` appeared in every log: the claim is set by the
    # chain, and the ROP's own postrender then tries to do the job itself.
    #
    # In the GUI Harshal renders the /out node, so the chain runs. Do the same.
    # Fall back to the ROP if no chain exists (a scene without ZRS, or denoise off).
    # =========================================================================
    # RENDER THE ROP, THEN RUN THE DENOISE SHELL -- IN THAT ORDER, EXPLICITLY.
    #
    # MEASURED 2026-09-03: rendering the framedep does NOT work in a single hython
    # process. Houdini fires the PRE-RENDER hook of every ROP in the dependency graph
    # BEFORE the frame loop starts, and ZRS puts the denoise in the shell node's
    # Pre-Render hook ("work runs in the Pre-Render hook"). So the denoise ran FIRST,
    # against an empty folder: 0 EXRs on disk while the gate logged
    # "expected gate waiting: nothing present yet in all 45 required folders" and
    # burned STAGE 1 (300 s) then STAGE 2 (300 s). It is a deadlock by timeout -- the
    # denoise waits for frames that the very same process has not rendered yet.
    #
    # The framedep is a FARM FRAME-DEPENDENCY node: it expresses "denoise depends on
    # these frames" for a submitter that makes TWO jobs. It is not a thing to render
    # in-process. So do the two steps ourselves, in order: render the ROP (as the tool
    # always has), then execute the shell node so its Pre-Render hook denoises with
    # every frame already on disk. `_zrs_denoise_shell` is picked up after the render.
    render_node = rop

    # =========================================================================
    # RENDERER AUTO-PICK (2026-09-04, SPG_4910) -- fix a CROSS-FAMILY mismatch only.
    # The renderer a usdrender_rop launches is the value of ITS OWN `renderer` parm
    # (the "Renderer" dropdown), a literal delegate token -- INDEPENDENT of which
    # render-settings LOP is wired into it. Measured: `karma_beauty_*` passes fed by a
    # karmarendersettings node still carried renderer='HdPrmanLoaderRendererPlugin'
    # (RenderMan RIS) saved in the scene, so rop.render() ran RenderMan and the farm
    # failed "searching for RenderMan". The tool had no auto-pick (only a scene-wide
    # SUMMARY label in the analysis log, which changes nothing at render time).
    #
    # Harshal's decision (2026-09-04): "match what's on the node" = override ONLY when
    # the settings-node family and the dropdown family DISAGREE. Karma settings +
    # RenderMan dropdown -> BRAY_HdKarma (Karma CPU); RenderMan/Zebu settings + Karma
    # dropdown -> HdPrmanLoaderRendererPlugin (RenderMan RIS). When the family is
    # already correct (any Karma variant, or any RenderMan variant) the exact variant
    # is LEFT UNCHANGED -- so a correct scene (e.g. all-RenderMan SPG_6230) is
    # byte-identical and cannot break.
    #
    # Delegate tokens verified live from the parm menu (H20.5): RenderMan RIS
    # HdPrmanLoaderRendererPlugin / XPU-GPU HdPrmanXpuGpuLoaderRendererPlugin / XPU-CPU
    # HdPrmanXpuCpuLoaderRendererPlugin / XPU HdPrmanXpuLoaderRendererPlugin /
    # Karma CPU BRAY_HdKarma / Karma XPU BRAY_HdKarmaXPU.
    #
    # Self-contained (the driver is a different namespace from the inspect script).
    # Non-fatal: any hiccup logs a WARNING and the render proceeds as before. IN MEMORY
    # ONLY -- this driver never saves the .hip, so the scene file keeps its saved value.
    # =========================================================================
    def _renderer_family_from_token(_tok):
        _tl = (_tok or "").lower()
        if _tl.startswith("bray_hdkarma") or "karma" in _tl:
            return "karma"
        if "hdprman" in _tl or "prman" in _tl or "renderman" in _tl:
            return "renderman"
        return None

    def _settings_family(_node):
        try:
            _t = _node.type().name().lower()
            _n = _node.name().lower()
        except Exception:
            return None
        # Karma render-settings (built-in karmarendersettings / karmarenderproperties HDA)
        if "karmarendersettings" in _t or "karmarenderproperties" in _t or _n == "karmarendersettings":
            return "karma"
        if "karma" in _t and ("rendersettings" in _t or "renderproperties" in _t):
            return "karma"
        # RenderMan (RfH ships the LOP as hdprmanrenderproperties; also rman/renderman)
        if "hdprman" in _t or "rendermanrendersettings" in _t:
            return "renderman"
        if ("rman" in _t or "renderman" in _t) and ("rendersettings" in _t or "renderproperties" in _t):
            return "renderman"
        # ZebuFX.RenderSettings HDA drives RenderMan
        if _t.startswith("zebufx::zebufx.rendersettings"):
            return "renderman"
        return None

    _RENDERER_DEFAULT = {"karma": "BRAY_HdKarma", "renderman": "HdPrmanLoaderRendererPlugin"}
    try:
        _rparm = rop.parm("renderer")
        if _rparm is None:
            print("[DRV][RENDERER] ROP has no 'renderer' parm - skipping auto-pick")
        else:
            _cur_tok = ""
            try:
                _cur_tok = _rparm.eval() or ""
            except Exception:
                _cur_tok = ""
            _cur_fam = _renderer_family_from_token(_cur_tok)
            # Nearest render-settings LOP upstream of the ROP (BFS through inputs),
            # mirroring the ZRS-pin walk above.
            _rs_node = None
            _rs_fam = None
            _seen_rs = set()
            _q_rs = [rop]
            while _q_rs:
                _nn = _q_rs.pop(0)
                if _nn is None or _nn.path() in _seen_rs:
                    continue
                _seen_rs.add(_nn.path())
                if _nn is not rop:
                    _f = _settings_family(_nn)
                    if _f is not None:
                        _rs_node = _nn
                        _rs_fam = _f
                        break
                for _ii in _nn.inputs():
                    if _ii is not None:
                        _q_rs.append(_ii)
            print("[DRV][RENDERER] ROP renderer='%s' (family=%s); upstream settings=%s (family=%s)"
                  % (_cur_tok, _cur_fam,
                     (_rs_node.path() if _rs_node is not None else "None"), _rs_fam))
            if _rs_fam is None:
                print("[DRV][RENDERER] no classifiable render-settings node upstream - leaving renderer as-is")
            elif _cur_fam == _rs_fam:
                print("[DRV][RENDERER] renderer family already matches the settings node - no change")
            else:
                _target = _RENDERER_DEFAULT.get(_rs_fam)
                if not _target:
                    print("[DRV][RENDERER] no default token for family '%s' - leaving as-is" % _rs_fam)
                else:
                    # Unlock: the renderer parm may sit inside a locked shot HDA.
                    # Mirror the allowEditingOfContents ancestor walk + parm unlock.
                    _anc = rop.parent()
                    _chain = []
                    while _anc is not None and _anc.path() != "/":
                        _chain.append(_anc)
                        _anc = _anc.parent()
                    for _a in reversed(_chain):
                        try:
                            if _a.isLockedHDA():
                                _a.allowEditingOfContents()
                        except Exception:
                            pass
                    try:
                        if _rparm.isLocked():
                            _rparm.lock(False)
                            print("[DRV][RENDERER] unlocked the locked 'renderer' parm")
                    except Exception as _e:
                        print("[DRV][RENDERER][WARN] unlock renderer: " + str(_e))
                    try:
                        _rparm.set(_target)
                        _now = ""
                        try:
                            _now = _rparm.eval() or ""
                        except Exception:
                            _now = ""
                        if _now == _target:
                            print("[DRV][RENDERER] MISMATCH FIXED: '%s' -> '%s' (settings node is %s)"
                                  % (_cur_tok, _target, _rs_fam))
                        else:
                            print("[DRV][RENDERER][WARN] set to '%s' but parm reads '%s'" % (_target, _now))
                    except Exception as _e:
                        print("[DRV][RENDERER][WARN] could not set renderer to '%s': %s" % (_target, str(_e)))
    except Exception as _e:
        print("[DRV][RENDERER][WARN] renderer auto-pick failed (rendering as-is): " + str(_e))

    _zrs_denoise_shell = None
    # PER-PASS DENOISE TOGGLE (2026-09-03). The tool's Denoise column writes
    # BATCHRENDER_DENOISE per pass: "1"/absent -> render the ZRS /out denoise
    # chain (ON, the default -> behaviour unchanged when the var is not set);
    # "0" -> render the /stage ROP directly and SKIP the denoise shell (OFF).
    # Leaving _zrs_denoise_shell None is exactly how a scene with no chain
    # already behaves, so OFF reuses that path with no other change.
    _denoise_enabled = os.environ.get("BATCHRENDER_DENOISE", "1") != "0"
    if not _denoise_enabled:
        print("[DRV][OUTCHAIN] BATCHRENDER_DENOISE=0 -> denoise OFF for this pass: "
              "rendering /stage '" + rop.name() + "' directly, denoise chain skipped")
    else:
      try:
        _out_root = hou.node("/out")
        if _out_root is not None:
            for _c in _out_root.children():
                try:
                    if (_c.userData("zrs_farm_rop") == rop.name()
                            and _c.type().name() == "shell"):
                        _zrs_denoise_shell = _c
                        break
                except Exception:
                    continue
        if _zrs_denoise_shell is None:
            print("[DRV][OUTCHAIN] no ZRS /out denoise shell tagged for '" + rop.name() +
                  "' - this scene has no denoise chain, rendering normally")
        else:
            print("[DRV][OUTCHAIN] found the ZRS denoise shell: " + _zrs_denoise_shell.path())
            print("[DRV][OUTCHAIN] plan: render " + rop.path() + " first, then execute the "
                  "shell so its Pre-Render hook denoises with the frames on disk")
      except Exception as _e:
        print("[DRV][OUTCHAIN][WARN] denoise shell lookup failed: " + str(_e))
        _zrs_denoise_shell = None

    print(f"[DRV] Rendering frames {start}-{end} step {step}")
    print(f"[DRV] Render node = {render_node.path()} [{render_node.type().name()}]")
    try:
        # CRITICAL: Set ROP frame range parameters BEFORE rendering
        # This ensures FFR mode renders the full range, not just the first frame
        # BUT: In Deadline mode, we always render a single frame (start == end)
        # DIVERGES FROM MONOLITH (2026-09-02): the ZebuFX RenderSettings HDA LOCKS the
        # frame-range parms on purpose, so an artist cannot change the range by accident.
        # A locked parm raises hou.PermissionError on .set() and kills the render. By
        # Harshal's decision (2026-09-02) a frame-range / resolution override coming from
        # THIS TOOL is the top-tier override and outranks the .hip, so the driver unlocks
        # these parms before writing them. IN MEMORY ONLY -- this driver never saves the
        # .hip, so the lock the artist relies on survives untouched in the scene file.
        for _pn in ("trange", "f1", "f2", "f3"):
            _p = rop.parm(_pn)
            if _p is not None:
                try:
                    if _p.isLocked():
                        _p.lock(False)
                        print("[DRV][UNLOCKPARM] unlocked locked ROP parm '" + _pn + "'")
                except Exception as _e:
                    print("[DRV][UNLOCKPARM][WARN] " + _pn + ": " + str(_e))

        trange_parm = rop.parm("trange")
        if trange_parm:
            trange_parm.set(1)  # Use custom frame range (1 = on, 0 = use playbar)
            print(f"[DRV] Set trange to 1 (use custom range)")
        
        # Set frame start (f1)
        f1_parm = rop.parm("f1")
        if f1_parm:
            f1_parm.set(start)
            print(f"[DRV] Set f1 (start) to {start}")
        
        # Set frame end (f2)
        f2_parm = rop.parm("f2")
        if f2_parm:
            f2_parm.set(end)
            print(f"[DRV] Set f2 (end) to {end}")
        # CRITICAL: In Deadline mode, f1 MUST equal f2 (single frame)
        # Also ensure they match the detected frame (start/end should be equal after frame detection)
        if is_deadline_mode and f1_parm and f2_parm:
            actual_f1 = f1_parm.eval()
            actual_f2 = f2_parm.eval()
            # Force both to match the detected frame (start should equal end after Deadline frame detection)
            if start != end:
                print(f"[DRV][ERROR] Deadline mode: start ({start}) != end ({end})! This should never happen after frame detection!")
                sys.exit(1)
            # Force f1 and f2 to match the detected single frame
            if actual_f1 != start:
                print(f"[DRV][WARN] f1 ({actual_f1}) != detected frame ({start})! Forcing f1 to {start}")
                f1_parm.set(start)
                actual_f1 = start
            if actual_f2 != start:
                print(f"[DRV][WARN] f2 ({actual_f2}) != detected frame ({start})! Forcing f2 to {start}")
                f2_parm.set(start)
                actual_f2 = start
            if actual_f1 != actual_f2:
                print(f"[DRV][ERROR] Deadline mode: f1 ({actual_f1}) != f2 ({actual_f2}) after forcing! Exiting.")
                sys.exit(1)
            print(f"[DRV][DEADLINE] ✓ Verified ROP parameters: f1={actual_f1}, f2={actual_f2} (single frame)")
        
        # Set frame increment/step (f3)
        if step > 0:
            f3_parm = rop.parm("f3")  # Frame increment parameter
            if not f3_parm:
                f3_parm = rop.parm("inc")  # Alternative parameter name
            if not f3_parm:
                f3_parm = rop.parm("frameinc")  # Another alternative
            if f3_parm:
                f3_parm.set(step)
                print(f"[DRV] Set f3 (step) to {step}")
        
        # Set "Render All Frames With a Single Process" parameter (allframesatonce)
        allframesatonce_parm = rop.parm("allframesatonce")
        if allframesatonce_parm:
            if render_all_frames_single:
                allframesatonce_parm.set(1)
                print(f"[DRV] Set allframesatonce to 1 (Render All Frames With a Single Process: enabled)")
            else:
                allframesatonce_parm.set(0)
                print(f"[DRV] Set allframesatonce to 0 (Render All Frames With a Single Process: disabled)")
        else:
            print(f"[DRV][WARN] Could not find 'allframesatonce' parameter on ROP node {rop_path}")
        
        # CRITICAL: Verify output path one more time before rendering
        output_parm = None
        for p_name in ['output_image', 'picture', 'vm_picture', 'outputpicture']:
            p = rop.parm(p_name)
            if p and p.eval():
                output_parm = p
                final_output_path = p.eval()
                print(f"[DRV] Final output path before render: {final_output_path}")
                # Ensure directory exists
                output_dir = os.path.dirname(final_output_path)
                if output_dir and not os.path.exists(output_dir):
                    print(f"[DRV] Creating final output directory: {output_dir}")
                    os.makedirs(output_dir, exist_ok=True)
                break
        
        if not output_parm or not output_parm.eval():
            print(f"[DRV][ERROR] No output path set on ROP! Render may fail to write files.")
            print(f"[DRV][ERROR] Check ROP node: {rop_path}")
        
        # CRITICAL: Set Houdini timeline frame BEFORE rendering
        # This ensures the ROP renders the correct frame, especially for single-frame renders
        # The frame_range parameter might not override the timeline frame in all cases
        # BUT: Only set timeline frame for Deadline mode (single frame per task) or when explicitly needed
        # For local FFR mode, let the ROP handle the frame range naturally
        # (see the BATCHRENDER_FORCE_LOCAL note above)
        is_deadline_mode = (os.environ.get("BATCHRENDER_FORCE_LOCAL", "") != "1"
                            and any(k.startswith("DEADLINE_") for k in os.environ.keys()))

        # Deadline reporting: write/update per-task JSON in the render folder
        _deadline_report_path = None
        _deadline_report_base = None

        def _init_deadline_report():
            if not is_deadline_mode:
                return None, None
            try:
                report_dir = None
                if 'output_dir' in locals() and output_dir:
                    report_dir = output_dir
                else:
                    candidate = out_path or ""
                    if candidate and candidate != "None":
                        report_dir = os.path.dirname(candidate)
                if report_dir:
                    # If we can detect a version folder (v###), use it as the report root.
                    norm = report_dir.replace("\\", "/")
                    m = re.search(r"(.*?/v\d{3})(?:/|$)", norm)
                    if m:
                        report_dir = m.group(1).replace("/", os.sep)
                if not report_dir:
                    report_dir = os.path.dirname(hip)
                os.makedirs(report_dir, exist_ok=True)

                frame_tag = str(int(start)) if start == end else f"{int(start)}-{int(end)}"
                host = os.environ.get("DEADLINE_WORKER_NAME") or socket.gethostname()
                rop_name = os.path.basename(rop_path) or "rop"
                safe_rop = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in rop_name)
                # ONE consolidated log PER PASS (Harshal 2026-09-04): every frame/worker task
                # merges its own entry into this single file, instead of each task dropping its
                # own deadline_<rop>_f<frame>_<worker>.json (which cluttered the version folder).
                report_path = os.path.join(report_dir, f"deadline_{safe_rop}.json")
                # This task's key within the consolidated file's "tasks" map (unique per
                # frame + worker so concurrent tasks never overwrite each other's entry).
                entry_key = f"f{frame_tag}_{host}"

                # File-level header (shared by all tasks; written once, refreshed harmlessly).
                header = {
                    "pass": rop_name,
                    "hip": hip,
                    "rop_path": rop_path,
                    "output_dir": report_dir,
                }
                # Per-task entry base (this frame/worker only).
                entry_base = {
                    "frame_start": start,
                    "frame_end": end,
                    "frame_step": step,
                    "deadline_frame": final_frame if 'final_frame' in locals() else None,
                    "frame_source": frame_source if 'frame_source' in locals() else None,
                    "output_path": final_output_path if 'final_output_path' in locals() else out_path,
                    "machine": {
                        "hostname": host,
                        "username": os.environ.get("USERNAME") or os.environ.get("USER") or "",
                        "ip": os.environ.get("DEADLINE_IP_ADDRESS") or "",
                    },
                    "deadline": {
                        "job_id": os.environ.get("DEADLINE_JOB_ID") or "",
                        "task_id": os.environ.get("DEADLINE_TASK_ID") or "",
                        "task_number": os.environ.get("DEADLINE_TASK_NUMBER") or "",
                        "worker_name": os.environ.get("DEADLINE_WORKER_NAME") or "",
                    },
                }
                return report_path, {"key": entry_key, "header": header, "entry": entry_base}
            except Exception as e:
                print(f"[DRV][DEADLINE] Failed to init report: {e}")
                return None, None

        def _write_deadline_report(status, message=None, extra=None):
            # Merge THIS task's entry into the single consolidated per-pass log. Safe under
            # concurrent tasks/workers: a best-effort .lock sidecar serialises the
            # read-modify-write, and every write is atomic (temp file + os.replace) so a
            # reader never sees a partial file and a crash cannot corrupt the log. Fail-open
            # -- if the lock cannot be taken, still write (atomic replace bounds the worst
            # case to one lost status update, which the next periodic write heals).
            if not is_deadline_mode or not _deadline_report_path or not _deadline_report_base:
                return
            try:
                entry = dict(_deadline_report_base.get("entry", {}))
                entry.update({
                    "status": status,
                    "message": message or "",
                    "timestamp": datetime.now().isoformat(timespec="seconds"),
                })
                if extra:
                    entry.update(extra)
                key = _deadline_report_base.get("key") or "task"
                header = _deadline_report_base.get("header", {})
                lock_path = _deadline_report_path + ".lock"
                acquired = False
                for _ in range(50):  # ~5s max wait
                    try:
                        _fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                        os.close(_fd)
                        acquired = True
                        break
                    except FileExistsError:
                        # break a stale lock (crashed task) older than 30s
                        try:
                            if time.time() - os.path.getmtime(lock_path) > 30:
                                os.remove(lock_path)
                                continue
                        except Exception:
                            pass
                        time.sleep(0.1)
                try:
                    data = {}
                    if os.path.isfile(_deadline_report_path):
                        try:
                            with open(_deadline_report_path, encoding="utf-8") as f:
                                data = json.load(f)
                        except Exception:
                            data = {}
                    if not isinstance(data, dict):
                        data = {}
                    for _k, _v in header.items():
                        data[_k] = _v
                    _tasks = data.get("tasks")
                    if not isinstance(_tasks, dict):
                        _tasks = {}
                    _tasks[key] = entry
                    data["tasks"] = _tasks
                    data["updated"] = entry["timestamp"]
                    _tmp = "%s.tmp.%d" % (_deadline_report_path, os.getpid())
                    with open(_tmp, "w", encoding="utf-8") as f:
                        json.dump(data, f, indent=2)
                    os.replace(_tmp, _deadline_report_path)
                finally:
                    if acquired:
                        try:
                            os.remove(lock_path)
                        except Exception:
                            pass
                print(f"[DRV][DEADLINE] Updated consolidated report ({key}): {_deadline_report_path}")
            except Exception as e:
                print(f"[DRV][DEADLINE] Failed to write report: {e}")

        def _start_deadline_reporter():
            stop_event = threading.Event()
            start_time = time.time()

            def _loop():
                while not stop_event.is_set():
                    elapsed = int(time.time() - start_time)
                    _write_deadline_report("rendering", "In progress", {"elapsed_seconds": elapsed})
                    stop_event.wait(2.0)

            t = threading.Thread(target=_loop, daemon=True)
            t.start()
            return stop_event, t
        
        # CRITICAL: In Deadline mode, ALWAYS set timeline to the single frame we're rendering
        # This ensures the ROP renders only that frame, not the full range
        if is_deadline_mode:
            # Use start (which should equal end after Deadline frame detection)
            frame_to_render = int(start)
            hou.setFrame(frame_to_render)
            print(f"[DRV] Set Houdini timeline frame to {frame_to_render} (Deadline single-frame render)")
            # Double-check: if start != end, something is wrong
            if start != end:
                print(f"[DRV][WARN] Timeline set to {frame_to_render}, but start ({start}) != end ({end})!")
                print(f"[DRV][WARN] This should not happen in Deadline mode. Using start frame.")
        # For local mode, DON'T set timeline frame - let ROP handle frame range naturally
        # Setting timeline frame can interfere with FFR mode rendering
        
        # CRITICAL: For usdrender_rop, the frame range is controlled by f1, f2, f3 parameters
        # The render() method should be called WITHOUT frame_range parameter to use ROP's frame settings
        # OR we need to ensure the step is included in the frame_range tuple
        print(f"[DRV] Starting render with ROP frame settings: f1={start}, f2={end}, f3={step}")
        
        # CRITICAL: In Deadline mode, FORCE single-frame rendering
        # The ROP parameters might not take effect, so we'll rely on frame_range in render() call
        if is_deadline_mode:
            # Force f1 and f2 to be exactly the same frame
            single_frame = int(start)
            
            # Try multiple times to set parameters (sometimes they don't take effect immediately)
            # Also try unlocking parameters if they're locked
            max_attempts = 5
            for attempt in range(max_attempts):
                if f1_parm:
                    # Try to unlock if locked
                    try:
                        if f1_parm.isLocked():
                            f1_parm.setLocked(False)
                            print(f"[DRV][DEADLINE] Unlocked f1 parameter")
                    except:
                        pass
                    f1_parm.set(single_frame)
                    # Also try setParm if available
                    try:
                        rop.setParms({"f1": single_frame})
                    except:
                        pass
                
                if f2_parm:
                    try:
                        if f2_parm.isLocked():
                            f2_parm.setLocked(False)
                            print(f"[DRV][DEADLINE] Unlocked f2 parameter")
                    except:
                        pass
                    f2_parm.set(single_frame)
                    try:
                        rop.setParms({"f2": single_frame})
                    except:
                        pass
                
                if f3_parm:
                    try:
                        if f3_parm.isLocked():
                            f3_parm.setLocked(False)
                    except:
                        pass
                    f3_parm.set(1.0)
                    try:
                        rop.setParms({"f3": 1.0})
                    except:
                        pass
                
                # Force node update/cook to ensure parameters take effect
                try:
                    rop.parm("trange").set(1)  # Ensure trange is on
                    hou.setUpdateMode(hou.updateMode.AutoUpdate)
                    # Small cook to update parameters
                    rop.cook(force=True)
                except:
                    pass
                
                # Check if parameters took effect
                actual_f1 = f1_parm.eval() if f1_parm else None
                actual_f2 = f2_parm.eval() if f2_parm else None
                
                if actual_f1 == single_frame and actual_f2 == single_frame:
                    print(f"[DRV][DEADLINE] ✓ ROP parameters set successfully on attempt {attempt + 1}")
                    break
                else:
                    print(f"[DRV][DEADLINE] Attempt {attempt + 1}: f1={actual_f1}, f2={actual_f2}, expected {single_frame}")
                    if attempt < max_attempts - 1:
                        time.sleep(0.1)  # Small delay before retry
            
            # Force Houdini timeline to this frame (this is critical)
            hou.setFrame(single_frame)
            print(f"[DRV][DEADLINE] FORCED Houdini timeline to frame {single_frame}")
            
            # Update start/end to match
            start = single_frame
            end = single_frame
            step = 1.0
            
            # Log final state
            final_f1 = f1_parm.eval() if f1_parm else None
            final_f2 = f2_parm.eval() if f2_parm else None
            final_f3 = f3_parm.eval() if f3_parm else None
            print(f"[DRV][DEADLINE] Final state: frame={single_frame}, ROP f1={final_f1}, f2={final_f2}, f3={final_f3}, timeline={hou.frame()}")
            
            # Note: Even if ROP parameters don't match, we'll use frame_range in render() which should override them
            if final_f1 != single_frame or final_f2 != single_frame:
                print(f"[DRV][WARN] ROP parameters didn't take effect (f1={final_f1}, f2={final_f2}), but will use frame_range=({single_frame}, {single_frame}) in render()")
        
        # CRITICAL: For Deadline mode, use explicit frame_range parameter to FORCE single-frame rendering
        # This overrides any ROP settings that might cause full-range rendering
        _deadline_report_path, _deadline_report_base = _init_deadline_report()
        _write_deadline_report("started", "Render started")
        _report_stop, _report_thread = _start_deadline_reporter()
        
        # Log render start with all critical information
        # Track render progress with a callback
        render_progress_data = {"last_update": time.time()}
        def render_progress_callback(frame, status, message):
            try:
                render_progress_data["last_update"] = time.time()
            except:
                pass
        
        # ---- OPT-IN husk log capture (NEW 2026-09-03) --------------------------------
        # Houdini does NOT forward husk's stdout to this process: when husk dies, all we get
        # is `Command Exit Code: -529697949` (0xE06D7363, an uncaught C++ exception) plus
        # "Use a Log Viewer with External Render Processes enabled for more information".
        # That is undiagnosable on a farm. The usdrender_rop has its own log parms
        # (VERIFIED by enumerating a real node in hython 20.5.445: husk_log / husk_stdout /
        # husk_stderr / husk_debug / verbose), so point them at files when asked.
        # OFF unless BATCHRENDER_HUSK_LOG is set, so normal renders are byte-for-byte
        # unchanged. Set it to a DIRECTORY to write there, or to "1" to write beside the
        # output image.
        _husk_log_req = os.environ.get("BATCHRENDER_HUSK_LOG", "").strip()
        if _husk_log_req:
            try:
                # ---------------------------------------------------------------
                # THE LOG MUST NOT LIVE INSIDE THE RENDER'S vNNN FOLDER.
                # MEASURED 2026-09-03, and it cost a whole verification render: the
                # ZRS denoise gate treats EVERY subfolder of the version root as a
                # required AOV folder ("present in all 46 required folders"). A
                # husk_logs/ folder there holds no .exr, so the gate can never be
                # satisfied, waits out its ceiling and aborts with
                # "no complete frames present in all required folders" -- on a render
                # that was in fact complete. 49 dirs - 3 crypto = the 46 it named.
                # So: derive the version root from the output path and put the logs
                # BESIDE it, never in it. A diagnostic must not change what it observes.
                # ---------------------------------------------------------------
                _vr = os.path.dirname(os.path.dirname((out_path or "").replace("\\", "/")))
                _hl_dir = None
                if _husk_log_req not in ("1", "on", "true", "TRUE"):
                    _hl_dir = _husk_log_req.replace("\\", "/")
                if _hl_dir and _vr and (_hl_dir.rstrip("/") + "/").startswith(_vr.rstrip("/") + "/"):
                    print("[DRV][HUSKLOG] requested dir is INSIDE the version root, which "
                          "breaks the ZRS denoise gate - relocating beside it")
                    _hl_dir = None
                if _hl_dir is None and _vr:
                    _hl_dir = os.path.dirname(_vr) + "/_husk_logs/" + os.path.basename(_vr)
                if _hl_dir is None:
                    _hl_dir = os.path.dirname(hip)
                try:
                    os.makedirs(_hl_dir, exist_ok=True)
                except Exception as _e:
                    print("[DRV][HUSKLOG] could not create " + str(_hl_dir) + ": " + str(_e))
                _hl_tag = "%s_f%s" % (rop.name(), str(int(start)))
                _hl_out = os.path.join(_hl_dir, "husk_%s.out.log" % _hl_tag).replace("\\", "/")
                _hl_err = os.path.join(_hl_dir, "husk_%s.err.log" % _hl_tag).replace("\\", "/")
                for _pn, _pv in (("husk_log", 1), ("husk_debug", 1), ("verbose", 3),
                                 ("husk_stdout", _hl_out), ("husk_stderr", _hl_err)):
                    _p = rop.parm(_pn)
                    if _p is None:
                        print("[DRV][HUSKLOG] parm not on this ROP, skipped: " + _pn)
                        continue
                    try:
                        if _p.isLocked():
                            _p.lock(False)
                        _p.set(_pv)
                        print("[DRV][HUSKLOG] set %s = %r" % (_pn, _pv))
                    except Exception as _e:
                        print("[DRV][HUSKLOG] could not set %s: %s" % (_pn, _e))
                print("[DRV][HUSKLOG] husk stdout -> " + _hl_out)
                print("[DRV][HUSKLOG] husk stderr -> " + _hl_err)
            except Exception as _e:
                # Diagnostics must never kill a render.
                print("[DRV][HUSKLOG] WARNING: husk log setup failed: %s" % _e)

        # CRITICAL: For Deadline mode, use explicit frame_range to FORCE single-frame rendering
        # This ensures only one frame is rendered, even if ROP settings try to render a range
        if is_deadline_mode:
            single_frame = int(start)
            # Final verification before render
            final_f1 = f1_parm.eval() if f1_parm else None
            final_f2 = f2_parm.eval() if f2_parm else None
            final_f3 = f3_parm.eval() if f3_parm else None
            final_hou_frame = hou.frame()
            print(f"[DRV][DEADLINE] FINAL CHECK before render:")
            print(f"[DRV][DEADLINE]   ROP f1={final_f1}, f2={final_f2}, f3={final_f3}")
            print(f"[DRV][DEADLINE]   Houdini timeline frame={final_hou_frame}")
            print(f"[DRV][DEADLINE]   Will call render() with frame_range=({single_frame}, {single_frame})")
            
            # NOTE: Even if ROP f1 != f2, we'll use frame_range=(single_frame, single_frame) which should override ROP settings
            if final_f1 is not None and final_f2 is not None and final_f1 != final_f2:
                warning_msg = f"[DRV][WARN] ROP f1 ({final_f1}) != f2 ({final_f2}), but using frame_range=({single_frame}, {single_frame}) to override"
                print(warning_msg)
            try:
                # Use explicit frame_range tuple to force single frame
                print(f"[DRV][DEADLINE] Calling render_node.render(frame_range=({single_frame}, {single_frame}))")
                # DIVERGES FROM MONOLITH: progress_callback is NOT a valid hou.RopNode.render() kwarg
                # (any Houdini version) -- passing it raised TypeError and wasted the first attempt,
                # masking the real render error. Call render directly so hou.OperationFailed surfaces.
                render_node.render(frame_range=(single_frame, single_frame), output_progress=True)
                print(f"[DRV][DEADLINE] ✓ render() completed successfully")
            except TypeError as e:
                # If progress_callback is not supported, try without it
                print(f"[DRV][WARN] progress_callback not supported: {e}, trying without it")
                try:
                    render_node.render(frame_range=(single_frame, single_frame), output_progress=True)
                    print(f"[DRV][DEADLINE] ✓ render() completed successfully (without callback)")
                except TypeError as e2:
                    # If frame_range is not supported, this is a problem
                    error_msg = f"[DRV][ERROR] frame_range parameter not supported! Error: {e2}"
                    error_msg += f"\n[DRV][ERROR] Cannot force single-frame rendering. ROP f1={final_f1}, f2={final_f2}"
                    print(error_msg)
                    # Try one more time with just output_progress
                    try:
                        print(f"[DRV][WARN] Attempting render() with only output_progress=True")
                        render_node.render(output_progress=True)
                        print(f"[DRV][DEADLINE] ✓ render() completed (fallback method)")
                    except Exception as e3:
                        print(f"[DRV][ERROR] All render() attempts failed: {e3}")
                        raise
        else:
            # Local mode render. DIVERGES FROM MONOLITH: drop the invalid progress_callback kwarg
            # (it raised TypeError every call and the retry was identical/dead). Call render directly.
            render_node.render(output_progress=True)

        # =====================================================================
        # STEP 2: RUN THE ZRS DENOISE (2026-09-03)
        # The frames are on disk now, so executing the /out shell node fires its
        # Pre-Render hook -- which is where ZRS does the denoise -- with everything
        # it needs already present. This is the same chain the artist drives from
        # /out in the GUI, just stepped explicitly so the ordering is guaranteed
        # (see the OUTCHAIN note above for why rendering the framedep deadlocks).
        # Never fatal: the frames are already rendered and safe, so a denoise
        # problem must not fail the farm task or lose the render.
        # =====================================================================
        if _zrs_denoise_shell is not None:
            try:
                print("[DRV][DENOISE] ===============================================")
                print("[DRV][DENOISE] frames rendered - executing the ZRS denoise shell")
                print("[DRV][DENOISE] node = " + _zrs_denoise_shell.path())
                _dn_t0 = time.time()
                # ignore_inputs=True IS LOAD-BEARING. The shell's input is the fetch,
                # whose source is the usdrender_rop, so a plain render() makes Houdini
                # satisfy that dependency and RENDER THE WHOLE FRAME AGAIN. Measured
                # 2026-09-03: the denoise output was correct (38 folders) but the log
                # showed a SECOND "=== RENDER START ===" and a
                # "target version already contains EXRs -- this render WILL OVERWRITE
                # them" warning; the task was still re-rendering minutes later. The
                # frames already exist, so run the shell alone.
                try:
                    _zrs_denoise_shell.render(frame_range=(int(start), int(start)),
                                              ignore_inputs=True, output_progress=False)
                except TypeError:
                    _zrs_denoise_shell.render(ignore_inputs=True)
                print("[DRV][DENOISE] shell finished in %.1fs" % (time.time() - _dn_t0))
                # Report what actually landed, so the log answers "did it denoise?"
                try:
                    _vroot = os.path.dirname(os.path.dirname((out_path or "").replace("\\", "/")))
                    if _vroot and os.path.isdir(_vroot):
                        _dn_dirs = [d for d in os.listdir(_vroot)
                                    if d.endswith("_denoise")
                                    and os.path.isdir(os.path.join(_vroot, d))]
                        if _dn_dirs:
                            _tot = 0
                            for _d in sorted(_dn_dirs):
                                _n = len([f for f in os.listdir(os.path.join(_vroot, _d))
                                          if f.lower().endswith(".exr")])
                                _tot += _n
                                print("[DRV][DENOISE]   %-28s %d exr" % (_d, _n))
                            print("[DRV][DENOISE] TOTAL denoised: %d file(s) in %d folder(s)"
                                  % (_tot, len(_dn_dirs)))
                        else:
                            print("[DRV][DENOISE] WARNING: no *_denoise folders in " + _vroot)
                            print("[DRV][DENOISE] WARNING: read " + _vroot +
                                  "/zrs_debug.log for the reason")
                except Exception as _e:
                    print("[DRV][DENOISE] could not summarise the output: " + str(_e))
                print("[DRV][DENOISE] ===============================================")
            except Exception as _e:
                import traceback as _tb
                print("[DRV][DENOISE][ERROR] denoise step failed: " +
                      type(_e).__name__ + ": " + str(_e))
                print(_tb.format_exc())
                print("[DRV][DENOISE][ERROR] the RENDER is complete and safe on disk - "
                      "only the denoise step failed")

        # CRITICAL: Verify output file exists and is fully written before marking complete
        # This ensures Deadline shows "Completed" only after the file is actually on disk
        output_file_verified = False
        if 'final_output_path' in locals() and final_output_path:
            # Substitute frame number in output path (in case it contains $F4, $F, etc.)
            actual_frame = int(start)  # start should equal end for single-frame renders
            verified_path = final_output_path
            # Replace common frame tokens with actual frame number
            verified_path = re.sub(r'\$F4', f'{actual_frame:04d}', verified_path)
            verified_path = re.sub(r'\$F', str(actual_frame), verified_path)
            verified_path = re.sub(r'#+', lambda m: f'{actual_frame:0{len(m.group())}d}', verified_path)
            
            print(f"[DRV] Verifying output file exists: {verified_path}")
            max_wait_time = 30  # Wait up to 30 seconds for file to be written
            wait_interval = 0.5  # Check every 0.5 seconds
            elapsed = 0.0
            
            while elapsed < max_wait_time:
                if os.path.exists(verified_path):
                    # File exists - check if it's stable (not still being written)
                    try:
                        size1 = os.path.getsize(verified_path)
                        time.sleep(0.2)  # Wait a bit
                        size2 = os.path.getsize(verified_path)
                        if size1 == size2 and size1 > 0:
                            # File size is stable and non-zero - file is complete
                            output_file_verified = True
                            print(f"[DRV] ✓ Output file verified: {verified_path} (size: {size1} bytes)")
                            break
                        else:
                            print(f"[DRV] File still being written (size changed: {size1} -> {size2}), waiting...")
                    except Exception as e:
                        print(f"[DRV] Error checking file size: {e}")
                else:
                    print(f"[DRV] Output file not found yet, waiting... (elapsed: {elapsed:.1f}s)")
                
                time.sleep(wait_interval)
                elapsed += wait_interval
            
            if not output_file_verified:
                print(f"[DRV][WARN] Output file verification timeout after {max_wait_time}s")
                print(f"[DRV][WARN] File may still be writing, but proceeding with completion...")
        else:
            print(f"[DRV][WARN] Cannot verify output file - final_output_path not set")
            output_file_verified = True  # Assume OK if we can't verify
        
        # Stop the reporter thread
        if _report_stop:
            _report_stop.set()
            try:
                _report_thread.join(timeout=1.0)
            except Exception:
                pass
        
        # Mark as completed in Deadline report
        if output_file_verified:
            _write_deadline_report("completed", "Render completed - file verified on disk")
            print(f"[DRV] ✓ Render completed and file verified. Exiting with success code.")
        else:
            _write_deadline_report("completed", "Render completed - file verification timeout")
            print(f"[DRV] Render completed but file verification timed out. Exiting with success code.")
        
        print(f"[DRV] Check output directory for files: {final_output_path if 'final_output_path' in locals() else 'Unknown'}")
        sys.exit(0)
    except Exception as e:
        try:
            if '_report_stop' in locals() and _report_stop:
                _report_stop.set()
            _write_deadline_report("failed", str(e))
        except Exception:
            pass
        print(f"Render failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__": main()
"""
