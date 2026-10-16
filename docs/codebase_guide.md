# Codebase guide

The active application is a local finite-element research workspace. Its Python
HTTP server serves static JavaScript/CSS, accepts parameterized cases, and runs
OpenCourant in a single background worker. There is no frontend build, database,
hosted backend, AI API or GPU compute dependency for manual simulations. The
optional Agent can use local Qwen through GPU-accelerated Ollama or Gemini
through Vertex ADC. `local_sim/local_llm.py` routes explicit model selections;
`agent.py` dispatches tools and loads `docs/agent_mechanics.md` as a reference.

## Follow a simulation through the code

1. `web/app.js` builds the input form from `/api/bootstrap`, keeps draft inputs
   separate from selected results, submits jobs, and polls their status.
2. `local_sim/web.py` serves localhost HTTP routes, checks origins and artifact
   paths, archives jobs in `runs/web/<id>/`, and allows one worker job at a time.
   Restarting the server retains jobs and marks interrupted work as failed.
3. `local_sim/config.py` validates schema-2 JSON and resolves dimensions, sampling,
   loading direction, velocities, displacement, timing and contact controls.
   `materials.py` resolves reference presets or custom constitutive properties.
4. `local_sim/geometry.py` samples the Gyroid, Diamond or Primitive implicit
   surface, applies phase offsets, projects/smooths the mesh, and checks element
   quality, connectivity, orientation and loading paths. Mesh JSON uses one-based
   node IDs. Thickness/density uses the thin-shell area-times-thickness estimate.
5. `local_sim/deck.py` exports OpenCourant Starter/Engine decks: DKT18 shells,
   material cards, guided rigid nodal platens, optional TYPE25 self-contact,
   explicit time stepping, histories and actual field-frame output. Inputs use
   mm, N, s and tonne internally; external material inputs use kg and kg/m³.
6. `local_sim/pipeline.py` saves original/resolved inputs and their hashes,
   manages `preparing -> prepared -> solving -> extracting -> completed/failed`,
   prevents overwriting previous runs, and permits one solve per prepared case.
   Atomic JSON replacement retries brief Windows file-sharing locks.
7. `local_sim/solver.py` executes native tools, sets bundled runtime paths and CPU
   thread count, checks warnings/termination/input hashes, and converts genuine
   binary histories and animation files. It also supports an existing Linux VM
   on macOS; Windows does not need one.
8. `local_sim/conversion.py` handles the specifically identified native history
   converter defect using matching title identities. It preserves raw evidence
   and hashes; unknown affected fields are rejected rather than guessed.
9. `local_sim/extract.py` maps original node/element identities to real VTK
   frames, verifies connectivity, converts history units/signs, and retains field
   and energy provenance. Stress colors are projections of exported scalar
   stress; they are not a calibrated failure prediction.
10. `local_sim/results.py` calculates force, displacement, work, engineering
    compression metrics, rebound and energy checks. Execution completion and
    numerical acceptance are separate. Missing convergence evidence remains
    `checks_incomplete`; failed physics remains `checks_failed`.
11. `local_sim/report.py` creates an offline HTML report with embedded recorded
    data. `web/viewer.js` renders actual geometry/deformation in WebGL, while
    `web/charts.js` draws recorded curves in SVG. `web/styles.css` and
    `web/index.html` provide the layout.

## Other active modules and entry points

| File/directory | Purpose |
| --- | --- |
| `local_sim/__main__.py`, `cli.py` | `python -m local_sim`: setup, capabilities, validate, prepare, solve, run, status, result, report, benchmark, reference-suite and verify |
| `local_sim/__init__.py` | Public Python backend functions for integrating other local tools |
| `local_sim/benchmarks.py` | Analytical elastic compression, free impact and slender shell-bending coupons |
| `local_sim/reference_suite.py` | Exactly four independent parameterized coupon solves, with preserved failures and no retries |
| `local_sim/verification.py` | Compare completed impact runs at fixed physical thickness; separate mesh and time-step sensitivity |
| `params/local_simulation/` | Editable input examples; the two `gyroid_quick_*` cases are small setup checks |
| `params/local_v1.json` | Earlier input format supported by the current backend |
| `tests/` | Geometry, parameter, solver/converter safeguards, extraction, mechanics, reporting, HTTP worker and storage tests |
| `scripts/setup_windows.ps1` | Install pinned local requirements and solver; optional report/dev dependencies |
| `scripts/start_windows.ps1` | Start localhost server with selectable port, threads and solver directory |
| `scripts/test_windows.ps1` | Dependency checks/tests; optional fresh analytical suite and small TPMS solves |
| `scripts/check_local_report.py` | Optional Playwright check of offline reports, playback and faithful downloads |
| `.github/workflows/local-simulation.yml` | Windows/Linux CI for tests, solver installation, coupon and Gyroid solves |
| `results/local_v1/` | Curated baseline, comparisons and original verification evidence |
| `results/parameter_pipeline/reference_suite/` | Four saved analytical reference results shown in the website |
| `runs/` | Ignored local job products and setup evidence; preserve logs when diagnosing a failure |
| `.tools/OpenCourant/` | Ignored downloaded solver and installation checksum manifest |

## Historical Abaqus workflow

The root-level Abaqus scripts predate `local_sim` and are a separate execution
path. Normal pip packages cannot provide `abaqus`, `abaqusConstants` or
`odbAccess`; these require an installed, licensed Abaqus distribution.

| File | Purpose |
| --- | --- |
| `params/design_matrix.json` | Historical 3-topology × 3-density study definition |
| `generate_tpms_surface.py` | Original coarse implicit-surface generator |
| `prepare_virtual_matrix.py` | Nine geometry files plus impact/compression case JSONs |
| `run_tpms_drop_impact.py` | Abaqus/CAE shell/rigid-plate impact model and ODB extraction |
| `run_tpms_static_compression.py` | Abaqus/CAE prescribed compression and engineering metrics |
| `run_virtual_impact_matrix.ps1`, `run_virtual_compression_matrix.ps1` | Batch case execution using a fixed Abaqus installation path |
| `collect_virtual_results.py`, `collect_virtual_compression_results.py` | Collect legacy `runs/` summaries into historical CSVs |
| `audit_odb_energy.py` | Abaqus-only ODB global-energy audit |
| `generate_virtual_report.py` | Historical Markdown screening report from collected CSVs |
| `build_professor_report.py` | Matplotlib figures and ReportLab PDF from historical CSVs |
| `run_full_pipeline.ps1` | Orchestrates the old pipeline; it is not the website launcher |
| `examples/solid_block_baseline/` | Minimal historical Abaqus solid-block impact example |
| `legacy/tpms_pipeline/` | Preserved older source snapshot, including its own scripts/configs/notebook |
| `notebooks/professor_demo.ipynb` | Pandas walkthrough of saved historical CSVs |
| `docs/source_documents/`, `docs/plans/`, `docs/reports/` | Original PDFs, experiment plan and curated report |
| `docs/research_brief.md`, `docs/local_simulation_research.md` | Research goals and the preimplementation audit/roadmap |

The legacy collectors can overwrite historical CSVs with empty tables when
their original raw jobs are absent. Use the included CSVs for the notebook/report
and the current `local_sim` workflow for new simulations. Rebuilding saved reports
does not recreate missing Abaqus ODBs.

## Working on the project

Use `.venv/Scripts/python.exe` directly; shell activation is optional. Frontend
edits need a browser refresh; Python edits need a server restart. Keep new cases
under a unique `runs/` directory. Mesh comparisons must keep thickness fixed;
density-controlled meshing recalculates thickness from surface area.

See [Windows setup](windows_setup.md), [website controls](local_website.md), and
[simulation definitions](local_simulation_v1.md). The current project implements
simulation and numerical checks. Material calibration, physical experiments,
repeated-impact damage, AI optimization and printer/robot control remain future
work.
