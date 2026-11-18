import os
import re
import nuke


MOVIE_EXTENSIONS = {
    ".mov", ".mp4", ".avi", ".mxf", ".mkv", ".wmv", ".mpg", ".mpeg"
}


def is_sequence(path):
    """Return True if the path contains sequence padding."""
    return bool(re.search(r"(#+|%0\d+d|%d)", path))


def create_read_from_write():
    """Create Read node(s) from selected Write node(s)."""

    writes = nuke.selectedNodes("Write")
    if not writes:
        nuke.message("Please select one or more Write nodes.")
        return

    grid = int(nuke.toNode("preferences")["GridHeight"].value())

    for write in writes:

        filepath = write["file"].value()
        if not filepath:
            continue

        ext = os.path.splitext(filepath)[1].lower()
        sequence = is_sequence(filepath)
        movie = ext in MOVIE_EXTENSIONS

        read = nuke.createNode("Read", inpanel=False)

        # Let Nuke parse the filename/sequence correctly
        read["file"].fromUserText(filepath)

        # ------------------------------------------------------------
        # Frame range
        # ------------------------------------------------------------

        if sequence:
            try:
                first = int(read["first"].value())
                last = int(read["last"].value())
            except Exception:
                first = int(nuke.root().firstFrame())
                last = int(nuke.root().lastFrame())

            # read["first"].setValue(first)
            # read["last"].setValue(last)
            # read["origfirst"].setValue(first)
            # read["origlast"].setValue(last)

        elif movie:
            # Preserve movie duration but start at frame 1000
            read["frame_start"].setValue("start at")
            read["frame"].setValue("1000")

        else:
            # Single image
            first = int(nuke.root().firstFrame())
            last = first


        # ------------------------------------------------------------
        # Copy matching knobs from Write
        # ------------------------------------------------------------

        copy_knobs = (
            "file",
            "colorspace",
            "raw",
            "proxy",
        )

        for knob in copy_knobs:
            if knob in write.knobs() and knob in read.knobs():
                try:
                    read[knob].setValue(write[knob].value())
                except Exception:
                    pass

        # Position below Write
        read.setXYpos(write.xpos(), write.ypos() + grid * 2)