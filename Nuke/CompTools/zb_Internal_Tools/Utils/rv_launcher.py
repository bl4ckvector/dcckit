import os
import subprocess
import nuke
def open_in_rv():
    rv_path = r"C:\METAL\TOOLS\RV\OpenRV\bin\rv.exe"

    if not os.path.isfile(rv_path):
        nuke.message("RV executable not found:\n%s" % rv_path)
        return

    selected_reads = [n for n in nuke.selectedNodes("Read")]

    if not selected_reads:
        nuke.message("Please select Read nodes to open in RV.")
        return

    file_paths = []

    for node in selected_reads:
        try:
            path = node["file"].value()
            if path:
                # normalize slashes
                path = os.path.normpath(path)
                file_paths.append('"%s"' % path)
        except Exception:
            pass

    if not file_paths:
        nuke.message("No valid paths found.")
        return

    try:
        # --- Start of Conditional Logic ---
        if len(selected_reads) == 2:
            # Two nodes selected: use -wipe argument
            command = '"%s" -wipe -play %s' % (
                rv_path,
                " ".join(file_paths)
            )
            print("\nLaunching RV (WIPE mode for 2 files):\n")
        else:
            # One or 3+ nodes selected: skip -wipe argument
            command = '"%s" -play %s' % (
                rv_path,
                " ".join(file_paths)
            )
            print("\nLaunching RV:\n")
        # --- End of Conditional Logic ---

        print(command)
        subprocess.Popen(command, shell=True)
    except Exception as e:
        nuke.message("Failed launching RV:\n%s" % e)

#open_in_rv() # Uncomment this line to test