# ThirdParty_Gizmos — deployed separately (not in git)

The third-party Nuke gizmo library (~204 MB of binary `.gizmo`/`.png`) is **not**
committed to this repo. Binary asset libraries bloat git history; they are delivered
to the workstation as part of the DCCKIT deploy payload (share / LFS / rez package
data), landing back at `Nuke/CommonTools/ThirdParty_Gizmos/` on disk.

`init.py` adds that folder to Nuke's plugin path when present; when absent (a lean
dev checkout) the common comp tools still load, only the third-party gizmos are missing.
