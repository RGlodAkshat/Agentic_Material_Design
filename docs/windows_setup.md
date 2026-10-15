# Windows setup and daily workflow

The HP Victus runs the FE solver natively on Windows 11. The website and
simulation pipeline use Python 3.13, with a browser interface at
`http://localhost:8765`. No Node build, VM or Abaqus installation is needed for
the current local workflow.

## 1. Install prerequisites

Install [Git for Windows](https://git-scm.com/install/windows) and
[64-bit Python 3.13](https://www.python.org/downloads/windows/) from their official
download pages. Choose a Python 3.13 Windows installer (64-bit). Include the Python
launcher (`py`) during installation, then reopen PowerShell. Confirm:

```powershell
git --version
py -3.13 --version
```

Use the normal Python installation, separately from any Python bundled with
Abaqus. A short checkout path such as `C:\Projects\Agentic_Material_Design` is
convenient. Initial setup needs internet for Python wheels and the solver ZIP;
normal website use is local.

## 2. Clone the branch containing the complete website

```powershell
New-Item -ItemType Directory -Force C:\Projects | Out-Null
cd C:\Projects
git clone --branch main https://github.com/RGlodAkshat/Agentic_Material_Design.git
cd Agentic_Material_Design
```

If you already cloned the repository, enter that checkout and use:

```powershell
git fetch origin
git switch main
git pull --ff-only
```

Keep your own edits committed or stashed before switching branches. The `main` branch contains the complete website, parameterized simulation
pipeline and Windows setup helpers.

## 3. Set up once

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup_windows.ps1
```

This creates `.venv`, installs the three pinned packages in
`requirements-local.txt`, and installs the pinned OpenCourant Windows package
into `.tools/OpenCourant` after verifying its SHA256. It does not run simulations
or a long test campaign. The execution-policy override applies to this process.

If you only want the UI, saved results and mesh preparation initially, append
`-SkipSolver`; install the solver later using the manual command below.

To include the historical plotting/PDF dependencies, use `-IncludeReports`.
For the full development environment, including those packages, a notebook
kernel, Playwright and its Chromium browser, use:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup_windows.ps1 -IncludeDevTools
```

`requirements-local.txt` is the minimal website/solver environment;
`requirements.txt` includes it plus plotting/reporting packages;
`requirements-dev.txt` includes both plus development tools. None installs
Abaqus or its proprietary Python modules. The core numerical versions stay
pinned when installing the larger requirement sets.

Equivalent manual setup:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements-local.txt
.\.venv\Scripts\python.exe -m local_sim setup
```

## 4. Start the website

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start_windows.ps1
```

Open **http://localhost:8765** in Edge, Chrome or Firefox. Keep PowerShell open.
The website initially displays the included verified Gyroid impact, including
real frames and recorded histories. The archive, four reference cases and all
project PDFs/source code are present in the checkout.

The solver indicator should show a ready native solver after setup. Enter your
parameters, choose **Validate inputs**, **Prepare mesh**, then **Solve prepared
case**, or use **Run simulation** to prepare and solve a new case. New jobs are
stored under `runs/web/` and appear in the archive.

Start with four CPU threads. The FE engine uses the CPU; the RTX 5060 renders
the browser's 3D viewer. Optional startup settings:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start_windows.ps1 -Threads 8 -Port 8766
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start_windows.ps1 -SolverRoot "D:\Simulation Tools\OpenCourant"
```

The direct command is:

```powershell
.\.venv\Scripts\python.exe -m local_sim.web --threads 4
```

Stop the website with Ctrl+C. An active worker is allowed to finish. Starting
the website again retains your jobs; it does not automatically rerun a solve.
Use one server per checkout so only one worker manages its saved jobs.

### Windows compute checks on this machine

Operational checks on 14 October 2026 used the Core 7 240H (10 cores, 16 logical
CPUs) and RTX 5060 Laptop GPU (8 GB). Both installed Edge and Chrome selected
the NVIDIA Direct3D 11 WebGL renderer automatically, with GPU compositing enabled
and no lost context. The browser GPU draws the 3D result; this repository's native
solver executes on CPU threads and has no CUDA execution path.

Fresh website-submitted quick impact and compression cases completed normally
in about 10 and 74 seconds of engine time with one thread. Both produced 31
frames, 2,000 history samples, working CSV downloads and preserved archive entries.
During these small solves the engine used roughly one full CPU core and peaked
near 80 MB resident memory. All 16 logical CPUs were available to the process;
its affinity was not restricted.

A separate short execution-timing check used the default 8,688-node / 16,416-shell
mesh, keeping geometry and test controls fixed across thread counts:

| CPU threads | Engine time | Native execution |
| --- | --- | --- |
| 1 | 27.87 s | Normal termination |
| 2 | 17.99 s | Normal termination |
| 4 | 15.14 s | Normal termination |
| 8 | 21.99 s | Normal termination |
| 16 | 27.01 s | Normal termination |

Four threads remain the startup default for the research mesh. One is faster for
the tiny quick examples. Higher CPU utilization alone does not imply faster
completion on this hybrid CPU. These are single operational timing observations,
not a universal optimum or an evaluation of simulation accuracy. Larger meshes
can have a different best thread count. Do not change physics settings to tune
CPU utilization.

Raw operational and timing evidence is under `runs/windows_runtime/`; the
`operations.json` and `thread_profile.json` files retain the observed resources
and execution records. The website was also checked after a normal server
restart, including both new saved runs, in Edge and Chrome at desktop/mobile
sizes with no application console errors.

### First hands-on check

For these small cases, start the website with one CPU thread:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start_windows.ps1 -Threads 1
```

On this Victus, the same quick impact engine run took about 111 seconds with
four threads and 12 seconds with one, with identical recorded peak force.
Thread synchronization dominates tiny meshes; benchmark thread counts again
for larger research cases. Stop the existing server before changing its thread
setting, and let its active job finish first.

1. Open `http://localhost:8765`. Confirm the native solver is ready and the
   included Gyroid baseline has real frames and force/energy plots.
2. Under **Load a starting case**, select **Gyroid quick impact**. This is a
   20 mm one-cell specimen with 236 nodes and 368 triangles, rather than the
   larger research baseline.
3. Click **Validate inputs**, then **Prepare mesh**. A static mesh should appear;
   playback and solved response curves stay unavailable at this stage.
4. Click **Solve prepared case**. Wait for completion, then exercise playback,
   the stress field selector and **Download histories CSV**.
5. Select **Gyroid quick compression**, validate, and click **Run simulation**
   to exercise the combined prepare/solve path. Find both completed jobs in
   **Run archive**. Their artifacts are in `runs/web/<id>/run/`.

Explicit solves can take minutes even for milliseconds of simulated time.
Compression includes a loading and hold period and can take longer than impact.
These quick cases test the installation, not mesh/time-step convergence or
calibration. `checks_incomplete` is expected when convergence is unavailable;
inspect every failed numerical check separately. The original four reference
cards show saved evidence; run the command below for fresh checks on this CPU.

## 5. Work on the code

Open this checkout in VS Code and select `.venv\Scripts\python.exe` as its
Python interpreter. The interface is in `web/`; physics/configuration code is
in `local_sim/`; editable case examples are in `params/local_simulation/`.
Browser refresh picks up frontend edits. Restart the Python server after
changing Python code.

For later sessions, start the website without reinstalling anything. To obtain
new commits, stop the server and run `git pull --ff-only`. Run setup again only
if the dependency list or solver installation changes.

Run the dependency checks and test suite:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\test_windows.ps1
```

Add `-WithSolver` to run four fresh analytical references plus both small TPMS
cases. Results go to a unique `runs/verification/<timestamp>_<id>/` directory;
existing evidence is preserved. The helper uses one thread for these small
checks; use `-Threads 4` to select another setting.

Equivalent individual test commands:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m local_sim reference-suite --output runs/windows_reference_01 --solver-root .tools/OpenCourant --threads 4
```

The reference suite runs exactly four coupon cases. It is optional for getting
the website started. Passing numerical checks does not calibrate the assumed
material presets or validate every new TPMS configuration.

To check an offline report in a real headless browser after installing the
development tools:

```powershell
.\.venv\Scripts\python.exe scripts/check_local_report.py results/local_v1/impact/report.html
```

For `notebooks/professor_demo.ipynb`, select this checkout's `.venv` as the VS Code
notebook kernel. It reads the included historical CSVs and requires no solver.
Do not run the historical collectors against an empty `runs/` directory: they
can replace those curated CSVs with empty tables. See the
[codebase guide](codebase_guide.md) for the two workflows and module boundaries.

## Common setup issues

| Symptom | Action |
| --- | --- |
| `git` or `py` is not recognised | Install the prerequisite and reopen PowerShell. Verify `py -3.13 --version`. |
| Python environment uses another version or 32-bit Python | Use 64-bit Python 3.13; create a fresh `.venv` for this checkout. |
| Website starts but solver is unavailable | Run `.\.venv\Scripts\python.exe -m local_sim setup`, or supply `-SolverRoot` pointing to a directory containing `exec/` and `extlib/`. |
| Port 8765 is occupied | Start with `-Port 8766` and open `http://localhost:8766`. |
| Download fails or checksum differs | Check connectivity; remove only the failed `.tools/OpenCourant_win64.zip` and retry setup. |
| Solver exits or Windows reports a missing runtime DLL | Preserve the complete downloaded package, including `extlib/`. Review the case's `engine.stderr.log` and `engine.log`; the solver wrapper adds the bundled runtime directories to PATH. |
| 3D viewer is unavailable | Enable browser hardware acceleration; numerical curves and downloads remain accessible. |
| You see old Abaqus-only code | Check `git branch --show-current`; switch to `main` and pull. |

See [website controls](local_website.md) and the
[simulation definitions and limits](local_simulation_v1.md) for interpretation.
