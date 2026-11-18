# SEQR — Sequence Render

Light a sequence once in Houdini 20.5 Solaris, render every shot of it with Karma on
Deadline. Modelled on MPC's Katana-based SQR. Design and phases: [`docs/PLAN.md`](docs/PLAN.md).

**Status: core, UI and Houdini side are built.** The sequence hip uses two ZHDA assets,
`ZebuFX SEQR Shot Input` and `ZebuFX SEQR Shot Switch` (see ZHDA `docs/hda/zebuSeqr.md`),
and `seqr/houdini/export.py` is the real farm export. **Preview and Submit stay disabled**
until the first real Deadline submit (phase 3).

```bash
cd Standalone/SequenceRender
python app.py                            # shot grid (or: run_dev.bat)
python app.py ui --show A6 --sequence PVZ
python app.py manifest A6 PVZ            # preview the sequence manifest
python app.py manifest A6 PVZ --write    # write Shots/PVZ/_seq/lighting/publish/seqr/seqr_manifest.json
python app.py plan A6 PVZ --shot SPG_4541 --hip <seq hip>   # print farm jobs, submit nothing
python -m pytest tests -q
hython tests/hython_itest.py       # real Houdini 20.5: HDAs + export end to end
```

| Module | Role |
|---|---|
| `seqr.core.paths` | Every path. Mirrors METAL's `dept_master_path` / `dept_contract_path` / `stage_layout_path` (checked by `test_metal_contract.py`) |
| `seqr.core.status` | File-only master verdict: missing / unknown / behind / current. USD Super is the authority |
| `seqr.core.manifest` | Pure builder + atomic write of `seqr_manifest.json`, the only thing Houdini reads |
| `seqr.core.jobgraph` | Deadline jobs as data: hython export -> husk Karma per pass, 1 frame per task |
| `seqr.core.session` | Qt-free operations behind the window (load / toggle / write / plan) over a `Source` (`MetalSource` wraps metal_api) |
| `seqr.core.renders` | Last render per shot: newest `v###`, EXR count per pass vs frame range |
| `seqr.launch` | Open the sequence hip in Houdini 20.5 on a shot (METAL job vars + `SEQR_SHOT`/`SEQR_MANIFEST`) |
| `seqr.ui` | PySide6 grid; all reads on `TaskRunner` workers |
| `seqr.houdini.bridge` | Everything the two HDAs do (they hold only a bootstrap): resolve the shot's master, the Shot menu, switch rules |
| `seqr.houdini.export` | hython farm export: install lighting HDAs, set `shot`, check `/Render/{pass}`, write the render USD + `.seqr.json` |
| `seqr.farm.deadline` | Submits the graph via `deadlinecommand`, wiring dependencies to JobIDs |

Environment: `SEQR_ROOT` (production root override), `SEQR_FARM_ROOT` (where farm nodes find
SEQR, default `Q:/METAL/tools/PIPELINETOOLS/Standalone/SequenceRender`), `DEADLINE_COMMAND`,
`METAL_API_PATH` / `DEV_METAL_API_PATH`.
