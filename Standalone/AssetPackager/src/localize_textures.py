"""
localize_textures.py  (copied into every relocatable package by AssetPackager)
-------------------------------------------------------------------------------
Run once after the package lands on its new server:

    localize_textures.bat              # UDIM texture paths -> absolute, here
    localize_textures.bat --relative   # back to relative, before moving again

Why: the package's USD paths are relative so it works under any root, but a
relative UDIM texture path only resolves when USD can anchor it, and USD
anchors a <UDIM> pattern only if one of its tiles is 1001-1100. Textures
whose tiles all sit higher (eyes at 1125, 1147, ...) then render missing in
Karma. Absolute paths always resolve, which is why METAL's lookdev publish
writes them absolute; this does the same at the package's new location.

Self-contained on purpose: needs only a USD python (Houdini's hython is
easiest), not AssetPackager or METAL.
"""

import os
import re
import sys

UDIM = re.compile(r"<udim>", re.IGNORECASE)
LAYER_EXTS = (".usd", ".usda", ".usdc")
# Quotes excluded so an "@" inside a doc string cannot pair with a real path.
_ASSET_REF = re.compile(r"@([^@\n\"']+)@")


def _is_abs(p):
    p = p.replace("\\", "/")
    return bool(re.match(r"^[A-Za-z]:/", p)) or p.startswith("/")


def to_absolute(ref, layer_dir, root):
    if not UDIM.search(ref) or _is_abs(ref):
        return ref
    path = os.path.normpath(os.path.join(layer_dir, ref)).replace("\\", "/")
    return UDIM.sub("<UDIM>", path)


def to_relative(ref, layer_dir, root):
    if not UDIM.search(ref) or not _is_abs(ref):
        return ref
    path = os.path.normpath(ref)
    if not os.path.normcase(path).startswith(os.path.normcase(root) + os.sep):
        return ref  # not ours: leave it alone
    rel = os.path.relpath(path, layer_dir).replace("\\", "/")
    return rel if rel.startswith("../") else "./" + rel


def _is_text_layer(path):
    with open(path, "rb") as fh:
        return fh.read(5) == b"#usda"


def _rewrite_text(path, fn):
    # surrogateescape + newline="" round-trip every byte and line ending.
    with open(path, encoding="utf-8", errors="surrogateescape", newline="") as fh:
        text = fh.read()
    count = [0]

    def sub(m):
        new = fn(m.group(1))
        count[0] += new != m.group(1)
        return "@" + new + "@"

    new_text = _ASSET_REF.sub(sub, text)
    if count[0]:
        with open(path + ".tmp", "w", encoding="utf-8", errors="surrogateescape", newline="") as fh:
            fh.write(new_text)
        os.replace(path + ".tmp", path)
    return count[0]


def localize(root, relative=False):
    """Rewrite every UDIM texture path in the package's layers. Returns the count."""
    from pxr import Sdf, Tf, UsdUtils

    root = os.path.normpath(os.path.abspath(root))
    convert = to_relative if relative else to_absolute
    total = 0
    for dirpath, _dirs, files in os.walk(root):
        for name in files:
            if not name.lower().endswith(LAYER_EXTS):
                continue
            path = os.path.join(dirpath, name)

            def fn(ref, d=dirpath):
                return convert(ref, d, root)

            try:
                layer = Sdf.Layer.FindOrOpen(path)
            except Tf.ErrorException:
                layer = None
            if layer is None:  # invalid USD on the source: handled as text
                total += _rewrite_text(path, fn) if _is_text_layer(path) else 0
                continue
            layer.Reload(force=True)
            changed = [0]

            def counted(ref):
                new = fn(ref)
                changed[0] += new != ref
                return new

            UsdUtils.ModifyAssetPaths(layer, counted)
            if changed[0]:
                layer.Save()
            total += changed[0]
    return total


def main(argv):
    try:
        import pxr  # noqa: F401
    except ImportError:
        print("Run this with a USD python, e.g. Houdini's hython - 'pxr' was not found.")
        return 1
    root = os.path.dirname(os.path.abspath(__file__))
    relative = "--relative" in argv
    n = localize(root, relative=relative)
    print("[localize_textures] %d UDIM texture path(s) -> %s under %s"
          % (n, "relative" if relative else "absolute", root))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
