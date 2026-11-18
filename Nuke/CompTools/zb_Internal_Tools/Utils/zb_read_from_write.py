import nuke
import os
import re

def get_frame_range_from_disk(file_path):
    """
    Detects first/last frame for a file sequence on disk.
    Supports both %04d and #### style placeholders.
    Returns (first, last) or (None, None) if no frames found.
    """
    folder = os.path.dirname(file_path)
    base_name = os.path.basename(file_path)

    # Convert either %04d or #### to a regex capture group
    pattern = re.escape(base_name)
    pattern = re.sub(r"(%0?\d+d|#+)", r"(\\d+)", pattern)
    regex = re.compile(f"^{pattern}$")

    frames = []
    if os.path.isdir(folder):
        for f in os.listdir(folder):
            match = regex.match(f)
            if match:
                frames.append(int(match.group(1)))

    return (min(frames), max(frames)) if frames else (None, None)

def create_proper_read_from_write():
    """Create a Read node from selected Write node(s) inheriting settings."""
    writes = nuke.selectedNodes("Write")
    if not writes:
        nuke.message("No Write node selected!")
        return
    for w in writes:
        path = w["file"].value()
        if not path:
            continue
        first, last = get_frame_range_from_disk(path) or (
            int(nuke.root().firstFrame()), int(nuke.root().lastFrame()))
        r = nuke.createNode("Read", inpanel=False)
        r["file"].setValue(path)
        r["first"].setValue(first); r["last"].setValue(last)
        r["origfirst"].setValue(first); r["origlast"].setValue(last)
        for k in ("format", "file_type", "proxy", "raw"):
            if k in w.knobs():
                r[k].setValue(w[k].value())
        cs = w["colorspace"].value() if "colorspace" in w.knobs() else "scene_linear"
        r["colorspace"].setValue(cs)
        r.setXYpos(w.xpos(), w.ypos() + 50)
