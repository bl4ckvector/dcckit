import os
for key, value in os.environ.items():
    print(f"{key}: {value}")



import sys
nuke.pluginAddPath("Q:/METAL/api")

import metal_api
print(metal_api.__version__)
job = metal_api.current_job()

print (job.flow  )          # "asset" or "shot"
print (job.show       )     # "A6"
print (job.department  )    # "model", "anim", ...
print (job.asset     )      # asset flow only, else None
print (job.sequence  )      # shot flow only, else None
print (job.shot      )      # shot flow only, else None

print (job.job_path   )     # Path(".../Assets/charDragon/model")
print (job.entity_root  )   # job_path minus department
print (job.production_path) # Path(".../projects/A6/Production")
print (job.publish_dir  )   # job_path / "publish"
print (job.release_dir )    # job_path / "release"
print (job.work_dir  )      # job_path / "work"
print (job.as_dict()  )     # plain-dict form for JSON/logging

print (metal_api.get_projects())                 # [{id, name, thumbnail}, ...]
print (metal_api.get_project("A6"))              # one project or None
print (metal_api.get_assets("A6"))               # [{id, name, status, asset_type, ...}]
print (metal_api.get_assets("A6", include_unsynced=False))  # drop disk-only assets (NULL id)
print (metal_api.get_asset("A6", "charDragon"))  # one asset or None
print (metal_api.get_sequences("A6"))            # [{id, name, status, ...}]
print (metal_api.get_shots("A6", "EP001"))       # shots of one sequence
print (metal_api.get_shots("A6"))                # every shot in the project
print (metal_api.get_departments("asset", "A6")) # [{name, abbreviation, defaultTasks}]

print (metal_api.is_available())                 # DB file exists on the share?
print (metal_api.synced_at())                    # ISO timestamp of last METAL sync


## Folder templates
'''
      "comp": {
        "level": "shot",
          "folders": [
            "comp/nuke/scripts/{user}",
            "comp/nuke/precomps",
            "comp/nuke/reference",
            "comp/Release/output",
            "comp/Release/ClientSends",
            "comp/mocha",
            "comp/Sillhoutte",
            "publish/comp/output",
            "publish/comp/dmp",
            "publish/comp/prep",
            "publish/comp/roto",
            "publish/comp/ClientSends",
            "publish/comp/Retime",
            "publish/plates/Original",
            "publish/plates/IP",
            "publish/plates/IPR",
            "publish/plates/DN",
            "publish/plates/DNR",
            "publish/plates/MM",
            "publish/plates/MMR",
            "publish/plates/MMRT",
            "publish/plates/NG",
            "publish/plates/NGR",
            "publish/plates/editRef"
          ]
        },
      "paintPrep": {
        "level": "shot",
          "folders": [
            "paintPrep/nuke/scripts/{user}",
            "paintPrep/nuke/precomps",
            "paintPrep/nuke/reference",
            "paintPrep/nuke/output",
            "paintPrep/mocha",
            "paintPrep/Sillhoutte"
          ]
        },
      "rotoScope": {
        "level": "shot",
          "folders": [
            "rotoScope/nuke/scripts/{user}",
            "rotoScope/nuke/precomps",
            "rotoScope/nuke/reference",
            "rotoScope/nuke/output",
            "rotoScope/mocha",
            "rotoScope/Sillhoutte"
          ]
        },
      "2DDMP": {
        "level": "shot",
          "folders": [
            "2DDMP/nuke/scripts/{user}",
            "2DDMP/nuke/precomps",
            "2DDMP/nuke/reference",
            "2DDMP/nuke/output",
            "2DDMP/Photoshop/toNuke"
            "2DDMP/Photoshop/fromNuke"
            "2DDMP/Photoshop/PSD"
          ]
        }

'''








'''
comp presets

precomp
demoise
premult
contactsheet
retime
repo
slap
lineup
despill
shoco

prep:

precomp
paint
cleanframe
retime denoise

DMP:

qc
slap
comp
contactsheet
wedge
precom
utility
latlong
base
shoco


'''