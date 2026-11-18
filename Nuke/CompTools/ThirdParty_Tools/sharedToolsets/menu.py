# shared_toolsets
# Setup your SharedToolSets folder here

import sys
import os

if nuke.GUI:

  import shared_toolsets
  
  sharedToolSetsPaths = {
    "linux"  : r"/mnt/some/nice/place/SharedToolSets",   #LINUX (Python 3)
    "linux2" : r"/mnt/some/nice/place/SharedToolSets",   #LINUX (Python 2)
    "win32"  : r"Q:\METAL\library\comp\SharedToolSets",     #WINDOWS
    "darwin" : r"/Volume/some/nice/place/SharedToolSets" #MACOS
  }

  def toolSetsFilenameFilter(filename):
      if nuke.env['MACOS']:
          # uppercase
          filename = filename.replace( 'P:', '/Volumes/Project' )
          # lowercase
          filename = filename.replace( 'p:', '/Volumes/Project' )
      elif nuke.env['WIN32']:
          # lowercase
          filename = filename.replace( 'D:', 'C:' )
          filename = filename.replace( '/Volumes/Project', 'P:' )
      elif nuke.env['LINUX']:
          filename = filename.replace( 'P:', '/mnt/project' )
          filename = filename.replace( '/Volumes/Project', '/mnt/project' )
      return filename

  platform = sys.platform

  # Get path for current platform, fallback to win32 if not found
  sharedToolSetsPath = sharedToolSetsPaths.get(platform, sharedToolSetsPaths["win32"])
  # Normalize path for the current OS
  sharedToolSetsPath = os.path.normpath(sharedToolSetsPath)

  shared_toolsets.setSharedToolSetsPath(sharedToolSetsPath)
  shared_toolsets.addFileFilter(toolSetsFilenameFilter)

  toolbar = nuke.menu("Nodes")
  shared_toolsets.createToolsetsMenu(toolbar)
