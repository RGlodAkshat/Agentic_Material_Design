# Local TPMS research website

The website runs on `http://localhost:8765` and calls the existing Python
simulation pipeline. It uses a small loopback-only Python HTTP server, browser
JavaScript, WebGL for actual mesh/field rendering and SVG for recorded curves.
It needs no Node installation, frontend build, CDN, database or hosted service.

## Start on Windows

For cloning the correct branch and installing the native solver, follow the
[Windows setup guide](windows_setup.md). The `scripts/setup_windows.ps1` and
`scripts/start_windows.ps1` helpers automate the commands below.

Run PowerShell from the repository root. If the Python environment is already
installed, only the final command is needed:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-local.txt
.\.venv\Scripts\python.exe -m local_sim.web
```

Open `http://localhost:8765` in Chrome, Edge, Safari or Firefox. Stop the server
with Ctrl+C. An active simulation worker is allowed to finish before shutdown.
Use `--port 8766` if the default port is occupied.

For new solves, use the previously installed native OpenCourant package. The
server finds `.tools/OpenCourant` or `OPENCOURANT_PATH`; a custom path and CPU
thread count can also be provided:

```powershell
.\.venv\Scripts\python.exe -m local_sim.web --solver-root C:\path\to\OpenCourant --threads 4
```

If no solver is installed, the existing pinned installation command is
`.\.venv\Scripts\python.exe -m local_sim setup`. Saved results, parameter
validation and mesh preparation remain usable without installing the solver.
The FE engine runs on the CPU; WebGL uses browser graphics to draw results.

## Start on Mac

Use the existing simulation Python environment, or create `.venv` with Python
3.13 and install `requirements-local.txt` as above:

```bash
.venv/bin/python -m local_sim.web
```

On the current workspace, the website detects the installed solver at
`/tmp/ddp-v1-tools/solver/OpenCourant` and its existing `ddp-v1` VM. It does not
create or start a VM. To enable new physics solves, start the existing VM:

```bash
/tmp/ddp-v1-tools/lima/bin/limactl start ddp-v1
```

The website updates availability while it is open. Stop the VM when no solver
job is running using `limactl stop ddp-v1`. Different existing installations
can be selected explicitly:

```bash
.venv/bin/python -m local_sim.web --solver-root /path/to/OpenCourant --lima-instance your-existing-instance --limactl /path/to/limactl --threads 2
```

## Use the workspace

The first view loads the existing numerically verified Gyroid/PLA impact. Draft
inputs and the selected result are separate: changing a field does not alter
an old response curve or its animation.

1. Choose an example or set topology, dimensions, cells, wall and mesh controls.
2. Select material inputs and impact or displacement-controlled compression.
3. **Validate inputs** checks the physical input contract without starting a solve.
4. **Prepare mesh** creates a unique case, audits geometry and shows its static
   initial mesh. Force/energy curves and playback stay unavailable until solved.
5. **Run simulation** prepares and solves a new case when the engine is available.
   **Solve prepared case** runs the saved prepared inputs, independently of draft edits.
6. Review frame playback, displacement/scalar stress, mechanical response,
   energy components, all metrics, numerical checks and refinement evidence.
7. Export input JSON or download the complete recorded history and result files.

Mouse drag or touch rotates the viewer; the wheel zooms; reset fits the specimen.
Frames use actual recorded displacements at physical scale 1×. Field colours
use a fixed range across the selected run. Fixture drawings come from exported
solver geometry. Missing fields stay unavailable; no response is generated from
a mesh preview. Browser graphics availability does not affect saved numerical data.

The archive includes the curated Gyroid baseline, its two comparison runs and
every website job. Reference checks show the four saved analytical coupon
comparisons and their original checks. Project details reproduce the author,
roll number, supervisor, department, institution, report date and preliminary
material-calibration statement provided for the project.

The parameter/physics definitions and model limits remain in the
[simulation guide](local_simulation_v1.md). Changing material or geometry still
requires appropriate numerical sensitivity and experimental calibration.

## Local files and API

New jobs live in `runs/web/<id>/`: `job.json` keeps the submitted action and
inputs, while `run/` contains the original pipeline artifacts and `status.json`.
Prepared jobs and results survive a server restart. The server processes one
job at a time to keep local memory use bounded. Interrupted jobs are visibly
failed; they are not resumed or labelled as successful results. Curated
`results/` files remain read-only.

| Route | Purpose |
| --- | --- |
| `GET /api/bootstrap` | Project details, input schema, materials, examples, runs and solver availability |
| `POST /api/validate` | Validate `{request}` and return resolved settings |
| `POST /api/jobs` | Submit `{request, action: "prepare" or "run"}` |
| `GET /api/runs` | List saved cases and worker availability |
| `GET /api/runs/<id>` | Inputs, state, metrics, checks and download links |
| `POST /api/runs/<id>/solve` | Execute prepared inputs once |
| `GET /api/runs/<id>/mesh` | Audited original mesh |
| `GET /api/runs/<id>/history` | Actual recorded column arrays |
| `GET /api/runs/<id>/animation` | Compressed actual field frames |
| `GET /api/references` | Four preserved analytical reference cases |

The service binds to loopback, checks local host/origin, and serves result files
through a fixed artifact list. It is intended for a local researcher session.
No GitHub, publishing or remote account operations run from the website.
