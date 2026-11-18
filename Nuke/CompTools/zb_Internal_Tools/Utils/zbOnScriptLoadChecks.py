import nuke
import os
import re

def check_shot_context():
    try:
        ctx_show = os.environ.get("METAL_SHOW")
        ctx_seq = os.environ.get("METAL_SEQ")
        ctx_shot = os.environ.get("METAL_SHOT")

        if not (ctx_show and ctx_seq and ctx_shot):
            nuke.message("METAL context variables are not set (METAL_SHOW, METAL_SEQ, METAL_SHOT).")
            return

        context = "{}/{}/{}".format(ctx_show, ctx_seq, ctx_shot)

        script_path = nuke.root().name()

        # Skip unsaved script
        if not script_path or script_path == "Root":
            return

        script_path = script_path.replace("\\", "/")

        # -----------------------------
        # Extract from PATH
        # -----------------------------
        path_pattern = r"projects/([^/]+)/Production/Shots/([^/]+)/([^/]+)/"
        path_match = re.search(path_pattern, script_path, re.IGNORECASE)

        if not path_match:
            nuke.message("Could not extract context from path:\n{}".format(script_path))
            return

        path_show, path_seq, path_shot = path_match.groups()

        # -----------------------------
        # Extract from FILENAME
        # -----------------------------
        filename = os.path.basename(script_path)

        # Starts with optional <show>_ followed by <seq>_<shot> and ends with .nk
        name_pattern = r"^(?:{}_)?{}_{}.*\.nk$".format(
            re.escape(ctx_show), re.escape(ctx_seq), re.escape(ctx_shot)
        )
        name_match = re.match(name_pattern, filename, re.IGNORECASE)

        # -----------------------------
        # Final validation
        # -----------------------------
        if not (
            ctx_show.lower() == path_show.lower() and
            ctx_seq.lower() == path_seq.lower() and
            ctx_shot.lower() == path_shot.lower() and
            name_match
        ):
            nuke.message(
                "⚠️ Shot Context (Job In) Mismatch!\n\n"
                "Current Context (Job In):\n{}\n\n"
                "Script Context (Path):\n{}/{}/{}\n\n"
                "Filename:\n{}\n\n"
                "Expected Pattern:\n[{}_]{}_{}*.nk\n\n"
                "Full Path:\n{}"
                .format(
                    context,
                    path_show, path_seq, path_shot,
                    filename,
                    ctx_show, ctx_seq, ctx_shot,
                    script_path
                )
            )
            return
    except Exception as e:
        nuke.message("Error checking context:\n{}".format(e))


if nuke.GUI:
    nuke.addOnScriptLoad(check_shot_context)
else:
    nuke.tprint('Skipped context check (no GUI)')