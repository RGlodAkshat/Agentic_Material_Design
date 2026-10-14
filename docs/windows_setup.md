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
git clone --branch codex/local-simulation-v1 https://github.com/RGlodAkshat/Agentic_Material_Design.git
cd Agentic_Material_Design
```

If you already cloned the repository, enter that checkout and use:

```powershell
git fetch origin
git switch codex/local-simulation-v1
git pull --ff-only
```

Keep your own edits committed or stashed before switching branches. The
`codex/local-simulation-v1` branch contains the website and parameterized local
pipeline; use it rather than the older `main` snapshot for this handoff.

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

## 5. Work on the code

Open this checkout in VS Code and select `.venv\Scripts\python.exe` as its
Python interpreter. The interface is in `web/`; physics/configuration code is
in `local_sim/`; editable case examples are in `params/local_simulation/`.
Browser refresh picks up frontend edits. Restart the Python server after
changing Python code.

For later sessions, start the website without reinstalling anything. To obtain
new commits, stop the server and run `git pull --ff-only`. Run setup again only
if the dependency list or solver installation changes.

Future test commands, when you choose to use them:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m local_sim reference-suite --output runs/windows_reference_01 --solver-root .tools/OpenCourant --threads 4
```

The reference suite runs exactly four coupon cases. It is optional for getting
the website started. Passing numerical checks does not calibrate the assumed
material presets or validate every new TPMS configuration.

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
| You see old Abaqus-only code | Check `git branch --show-current`; switch to `codex/local-simulation-v1` and pull. |

See [website controls](local_website.md) and the
[simulation definitions and limits](local_simulation_v1.md) for interpretation.
