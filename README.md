# Agentic Material Design

Local finite-element impact and compression simulations for TPMS structures.

The [DDP Project report](reports/ddp_report/DDP_Project_Report_Akshat_Kumar.pdf)
documents the agent architecture, FEM formulation, ten-run impact study,
mechanics checks, literature comparisons and limitations in a two-column
academic format. [LaTeX source and rebuild instructions](reports/ddp_report/README.md)
are included with the figures, references and evidence audit.

The local pipeline uses Python and the open-source OpenCourant explicit solver for
Gyroid, Diamond, and Primitive specimens with selectable material inputs. It generates a mesh,
runs the physics solver, extracts real deformation frames and force/energy
histories, and presents an offline interactive report. Abaqus is not required
for this workflow. The localhost research website exposes parameter controls,
actual deformation/stress playback, force and energy curves, and numerical
checks. Setup is a separate guided page: case and loading, geometry, material,
test conditions, contact/integration, then Review & run. Back and Next retain
your edits. Results have separate tabs; **View selected inputs** opens the saved
definition and **Show terminal** opens logs on demand. **Cancel & reset** stops an
active job before resetting the setup, while preserving its archived evidence.
The **Agent** page adds Gemini chat, editable Markdown memory, recorded-run
analysis, on-demand sourced research and bounded adaptive optimisation campaigns.

The model dropdown also supports **Qwen3.5 4B · Local (Q4_K_M)**, with memory,
file imports, plots, real simulations and bounded optimisation through Ollama.
Install it once with `powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup_local_llm.ps1`.
Then use the same Windows startup command below; it starts the local runtime
when needed. Local requests have no cloud fallback; web research is unavailable
for this model. See the [local model setup and demo prompts](docs/local_llm.md).

Chat now uses **agent-led investigations**. The model supplies the exact baseline,
uses evidence/reference/plot/preview tools, and chooses each subsequent complete
configuration itself. There is no finite design grid or automatic search fallback.
The supervisor enforces material identity/properties and simulation count, node,
triangle, time, output and disk budgets. Numerical/loading departures are visible
warnings; the agent is instructed to preserve them. Geometry changes can include
any supported topology, dimensions, cell counts, phase and thickness **or** density,
subject to the task. Model failure pauses the study without a replacement design.
Older bounded-grid studies remain readable as historical records.

In **Agent**, choose a model, select **Run within limits**, set **Limits** (start
with three simulations), and describe the objective plus any fixed inputs. The
study runs independently of the initial reply. Its chat journal retains tool
exchanges, measured results, inline graphs, proposed changes, failure messages and
a Markdown research notebook. See [agent-led workflow](docs/local_website.md#agent-led-investigations)
and the [investigation reference](docs/agent_investigation.md).

You can send more prompts while an Agent reply is running. They appear in a
**queued** list above the input and run in order after earlier replies. Expand
the list to remove a prompt or clear waiting prompts. Each prompt keeps its
selected model, effort, files, saved run and simulation permissions. There is
no fixed prompt-count limit. Stopping a reply, a provider error or restarting
the server pauses waiting prompts; click **Resume queue** to continue. A
simulation study already started continues independently of the reply queue.

Agent replies stream into the chat as they are generated, with live Markdown,
a writing indicator and reduced-motion support. Refreshing or reopening a chat
reconnects to the same response. **Stop response** retains any partial text and
marks it incomplete; tool calls execute only after the complete model response
has been received and validated. See [streaming behaviour](docs/local_llm.md#streaming-in-chat).
For the supplied small professor-demo cases, append `-Threads 1` to the startup
command; this was faster than four solver threads on this machine.
The [mechanical interpretation reference](docs/agent_mechanics.md) is loaded
automatically for every agent response and can be maintained as a Markdown file.

Before starting, **Review & run** automatically checks exact sampled nodes and
shell triangles, requested outputs, workload warnings and available CPU/RAM/disk
resources. Expand the mesh guidance for starting settings. For the default
50 mm, three-cell-per-axis Gyroid, 8 samples per cell gives 8,688 nodes and
16,416 triangles; 10 gives 13,800 nodes and 26,352 triangles. Finer meshes can
also require smaller stable time steps, so triangle ratios are not runtime
ratios. Matching saved runs can supply measured engine timing or a clearly
labelled projection of earlier partial progress. Results explain the recorded
stable step, integration-step count and compute pace. See the
[workload guide](docs/local_website.md#preflight-on-review) for estimate limits.

> **Research status:** PLA is uncalibrated. Read each report's numerical quality
> gates before interpreting its curves. Independent elastic benchmarks check
> solver units, force, energy and shell bending; they do not establish experimental accuracy.
> The older Abaqus study used a coarse mesh and is retained as historical data.

## Server website (Linux workstation)

On the server, start the complete website and server LLM with one command:

```bash
bash ~/Agentic_Material_Design/scripts/start_server.sh
```

This uses **16 CPU solver threads** and the server's **Qwen3.5 35B-A3B**
through Ollama on the GPU. It checks readiness, reuses healthy services, and
keeps both running in tmux after SSH logout. It does not start a simulation or
restart an active service. For a fresh installation, add `--setup` while the
website is stopped; installation requires internet access. Access from the
laptop still uses the SSH tunnel documented below.

The simulation website is also installed on `akshat@10.110.1.54`, with native
Linux CPU execution and saved server results. On this laptop open
**http://localhost:8876** while the SSH tunnel is running. Agent chat uses
**Qwen3.5 35B-A3B (Q4_K_M)** on the server GPU through Ollama; manual
simulations do not require an LLM. Open **http://localhost:8876/agent** to chat.
See [server access, startup and the first verified simulation](docs/server_setup.md)
for reconnect commands, tmux usage, logs and the recorded test result.

The [detailed eight-thread comparison PDF](results/server_comparison_20261018/Gyroid_Server_Comparison_8_Threads.pdf)
records the titanium-gyroid stiffness comparison and its 53.04-minute Engine
runtime. [Benchmark data and raw evidence](results/server_comparison_20261018/README.md)
are preserved for later thread-scaling tests. The measured modulus is 32.80%
below the digitised literature reference; this is a conditional comparison,
not an experimental validation claim.

## Windows quick start

### Start this already-configured Windows machine with one command

Paste this single command into PowerShell from any folder:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "C:\Users\AKSHAT\OneDrive\Desktop\DDP_Work\Agentic_Material_Design\scripts\start_windows.ps1"
```

Then open **http://localhost:8765**. This starts the website in your terminal,
uses the existing `.venv` automatically and connects the installed native solver
with four CPU threads. No separate frontend command or environment activation
is needed. Simulations start when you select Run in the website. Keep this
terminal open while working; Ctrl+C stops the server (an active worker is allowed
to finish). The normal run archive is in `runs/web/`.

The command reuses an already-running website. An idle older server without the
Agent API is restarted automatically. After other backend updates, append
`-Restart` to the same command; restart is refused while a simulation, Agent
response, research request or campaign is active.

From another checkout's repository root, use the portable equivalent:
`powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start_windows.ps1`.

### First-time installation

Install **Git for Windows** and **64-bit Python 3.13**. Use ordinary PowerShell;
the setup creates a project-local Python environment and downloads the pinned,
checksum-verified native Windows solver.

```powershell
git clone --branch main https://github.com/RGlodAkshat/Agentic_Material_Design.git
cd Agentic_Material_Design
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup_windows.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start_windows.ps1
```

Open **http://localhost:8765**. The saved Gyroid impact and four verification
references are included, so results appear immediately. Set your parameters,
prepare a mesh, then run a simulation. The Victus uses the native CPU solver;
start with four threads. The RTX GPU draws the browser's 3D viewer.

For later sessions, run only `scripts/start_windows.ps1`. The
[Windows setup guide](docs/windows_setup.md) includes manual commands, updating
an existing clone, custom solver locations and common setup issues. Website
development needs only the three packages in `requirements-local.txt`.

For reporting, notebook support and optional browser checks, install the full
development environment with `scripts/setup_windows.ps1 -IncludeDevTools`.
The [codebase guide](docs/codebase_guide.md) maps the current application and
the historical Abaqus scripts. Run `scripts/test_windows.ps1` for dependency
and automated checks; add `-WithSolver` for new reference and small TPMS solves.
The `gyroid_quick_impact` and `gyroid_quick_compression` website examples use a
small one-cell specimen for setup testing, without claiming convergence.

## Local research website

Open **[Research handbook → Validation & evidence](http://localhost:8765/guide/validation)**
for four newly executed literature stiffness comparisons, four independent
elastic verification cases, sensitivity checks, comparison graphs and downloadable
native logs, inputs and histories. The tables report the measured values and
percentage differences as obtained. See [the study record](docs/validation_study.md)
for sources, scope and reproduction commands.

From the repository root, using the environment installed below:

```powershell
.\.venv\Scripts\python.exe -m local_sim.web
```

On Mac, use `.venv/bin/python -m local_sim.web`. Open
**http://localhost:8765**. The interface includes all case parameters, actual 3D
deformation/stress playback, force and energy curves, numerical checks, saved
runs, and four analytical reference cases. Your IIT Bombay project details are
included. It runs entirely locally with no frontend build or hosted services.

Mesh preparation and saved results work without a running solver. Windows uses
the native solver; the Mac reuses the existing solver VM when it is running.
See [website setup and controls](docs/local_website.md) for both platforms.

## Research Agent: analysis, research and bounded optimisation

Open **http://localhost:8765/agent** after starting the same website command.
The Windows startup command automatically replaces an idle pre-Agent server.
For later backend updates, append `-Restart` to load the updated Python code.
No second frontend or agent process is required.

Use **LLM model** and **Thinking effort** in the chat composer before
sending a message or starting research. Choose Gemini 3.6 Flash (the configured
default), Gemini 3.8 Flash, Gemini 3.1 Pro (preview), or Gemini 3.5 Flash-Lite.
Effort options are **Auto**, **Low**, **Medium**, and **High**. Your browser
remembers your selection, and each response records the settings actually used.
Higher effort can take longer and consume more tokens. These controls apply to
LLM reasoning; they do not change solver speed or campaign limits.

- **One chat workspace:** select **Chat**, **Research** or **Run analysis** in
  the composer. Research and follow-ups remain in the same conversation;
  **View research sources** opens the retained evidence over your chat.
  **Add files** uploads or reuses local documents; **Saved run** attaches
  existing inputs/results. Remove any context chip before sending if needed.
- **Your chats:** search the sidebar and use a chat's three-dot menu to rename
  or delete it. Deletion offers **Undo** and preserves saved runs, source files
  and project memory. An active response must stop before its chat is deleted.
  **New chat** creates a local draft; no empty saved conversation is created
  until you send. Draft text and the last selected chat survive browser reloads.
- **Chat:** choose optional run/file context, ask for recorded metrics, input
  comparisons, numerical checks, log diagnosis or a force/energy-history chart.
  Conversations persist across reloads. **Stop response** stops further agent
  work after its current provider request or tool returns.
- **Files & memory** in the sidebar: import JSON, JSONL, CSV, TXT or Markdown files (up to
  256 KiB each). Configuration rows are validated against the existing input
  schema. Edit project preferences in `runs/web/_agent/memory.md`; older versions
  are retained, and new conversations use this same memory.
- **Campaigns:** create a draft from an import, pasted JSON or a chat request.
  Inspect each candidate's resolved inputs, click **Check all workloads**, review
  exact sampled nodes/triangles and limits, tick the approval checkbox, then
  approve once. Candidates run sequentially through the existing Windows solver.
  **Pause queue** lets the current case finish; **Cancel campaign** stops its
  active worker and skips the rest. Runs and logs remain available.
- **Tools → Run evidence:** overlay recorded force, energy, displacement or compression
  stress–strain curves; inspect metric tables, all resolved input differences
  and evidence-based diagnosis. Reads start no simulation and require no LLM.
- **Research:** ask a public literature question through Gemini with Google
  Search grounding. Reports retain actual provider source links, claim-support
  metadata and search queries. Select **Research** mode when web access is
  needed, or **Chat** for local evidence. Research changes no material law or
  approved search automatically.
- **Optimise a design:** select the objective for this study, a starting request,
  finite allowed design values, constraints, numerical policy and budgets. Review
  and approve once. Adaptive coordinate search uses measured results to choose
  further candidates, keeping loading and numerical settings fixed; dimensions
  also stay fixed unless resizing is included in the approved design domain.
  Inspect eligible/excluded outcomes, best-so-far scores and objective trade-offs.

**Run studies directly in chat:** choose **Run within limits** beside the
composer and review **Limits** before sending a simulation command. The default
message envelope is 3 cases, 120 seconds per case, 300 total active seconds,
5,000 nodes, 10,000 triangles and 121 animation frames per case. The model cannot
increase these limits or start a second campaign from the same message. Permissions
start in **Review before running** after a page reload. Research and Run analysis
modes cannot launch work.

Each attached study has a live card in the conversation: case counts, sampled
meshes, native stage progress and engine ETA when available, **Show terminal**,
recorded results, inputs and limits, and **Cancel study**. A study keeps running
when the model finishes answering; reload the chat to reconnect. **Stop response**
stops model calls; **Cancel study** stops the simulation worker and pending cases.
**Actions & observations** shows public plans, tools and outcomes, not private
model reasoning. Unknown progress stays indeterminate rather than inventing an ETA.

Import the quick batch below, select **Run within limits**, then send:

> Run both configurations in my attached file as actual simulations. Keep the
> inputs unchanged, start now within the selected limits, and show progress here.

For iterative screening using the first imported configuration as baseline:

> Minimise peak_contact_force_n. Vary only specimen.shell_wall_thickness_mm over
> [0.5, 0.45, 0.4]. Stop when peak force is at most 100 N or after 3 simulations.
> Constrain maximum_compression_mm to at most 0.5 mm. Use allow_incomplete explicitly
> for exploratory screening. Keep loading, material, mesh and solver settings fixed.
> Start now within my selected limits and track every case here.

Choose an objective for each new search. A strict search needs passed numerical
checks before any candidate can meet a target. Exploratory results are provisional;
failed checks, missing metrics and constraint violations never qualify. The search
also stops when its design grid or patience is exhausted, its time budget runs
out, or you cancel it. The controller adapts candidates from measured results;
it does not use invented model scores or promise a globally optimal material.

For a small operational test, import
[`examples/agent_batches/quick_impact_batch.json`](examples/agent_batches/quick_impact_batch.json),
select one CPU thread when starting the website, and approve its two cases.
The batch uses a 20 mm, one-cell specimen with 236 nodes and 368 triangles;
it tests the software workflow and is not a converged research study. Each case
has real histories, deformation frames and an offline report. Read numerical
check status separately from execution status.

Gemini chat uses the optional packages and existing Vertex ADC configuration
below. File import, manual campaign creation and execution also work without
Gemini. In Chat mode the model can start one study when you select **Run within
limits** before sending. **Review before running** keeps drafts pending your
approval on their inline cards. The server enforces the captured limits. New designs often lack per-case convergence evidence: strict ranking
may have no winner. The explicit exploratory policy allows incomplete checks
for screening, while failed checks and violated constraints remain excluded.
These rankings do not establish fracture resistance or experimental validity.
See the [Agent workflow and architecture](docs/local_website.md#research-agent)
for file formats, budgets, storage, recovery and a complete test sequence.

Iterative studies now include an **Experiment journal inside the chat**. Each
trial has a unique saved-run name, exact inputs and changes, measured metrics,
an inline force-history plot, numerical checks and a public model-authored
review. The selected model reviews each finished trial before the next design
starts, choosing from a server-validated shortlist inside the approved grid.
The server retains objective/constraint checks, the best eligible tested design
and the actual stop reason. If a review fails, its labelled controller fallback
and error are retained. **Download journal (Markdown)** and **Download full
evidence (JSON)** export the study and its conversation. Reloading the chat
preserves this history; completed runs also appear in **Saved run** automatically.
See [running and presenting a 20-trial study](docs/local_website.md#experiment-journal-and-20-trial-studies).

## Optional Gemini connection through Vertex ADC

Local Gemini settings are read from `.env`, which is excluded from Git. The
configuration selects `GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION` and
`GEMINI_MODEL`. Optional `GENAI_GOOGLE_CLOUD_PROJECT` takes precedence for
inference, allowing the infrastructure and model projects to differ. The
resolved inference project is explicitly passed to the Vertex client.
`GOOGLE_CLOUD_QUOTA_PROJECT` sets request quota attribution and otherwise
defaults to the resolved inference project, without modifying the ADC file.
Authentication uses Application Default Credentials (ADC);
tokens and private keys do not belong in `.env`. See `.env.example` for the
configuration format. Hosted Google Cloud processes can use their attached
service identity; local Windows use requires ADC for the intended user.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-llm.txt
.\.venv\Scripts\python.exe scripts/check_llm_access.py
```

To send an example question and print Gemini's complete answer in the terminal:

```powershell
.\.venv\Scripts\python.exe scripts/test_gemini.py
```

The default question is "What is a neural network?" with a short explanation
and example. To ask something else, use
`scripts/test_gemini.py --prompt "Explain backpropagation simply."` with the
same environment's Python. Both scripts reuse `.env`, the inference-project
override and ADC. Each invocation makes one bounded model request.

If ADC is missing, complete local Google sign-in:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\login_vertex_adc.ps1
```

The helper uses the repo-local Google Cloud CLI when available, or an installed
`gcloud`, sets the ADC quota project and runs the access check. It requires
interactive browser sign-in. The access check makes one short, bounded request
to the exact configured model, with no fallback. It reports missing credentials,
refresh errors and provider rejections separately. `--adc-only` skips inference;
an ADC refresh alone does not establish model access. Live inference can incur
Google Cloud usage charges. These optional scripts check the same connection used
by Agent chat. They do not launch simulations or change cloud administration.

If the provider returns `403` with `Lightning dunning decision is deny`, ask
the project billing administrator or Google Cloud Support to investigate that
exact denial. Project billing may still report enabled; local ADC refresh and
successful IAM checks alone do not clear a provider eligibility restriction.
Keep the configured model unchanged until a successful inference establishes
access. After the restriction is resolved, rerun `scripts/check_llm_access.py`;
another browser sign-in is unnecessary unless ADC itself has expired or failed.

## Simulation pipeline and verification

The [parameter workflow](docs/local_simulation_v1.md#parameterized-pipeline)
describes dimensions, cell counts, wall thickness/density, mesh spacing,
material models, X/Y/Z loading, impact velocity/mass and controlled compression.
Six editable examples are in [`params/local_simulation`](params/local_simulation),
including two small cases for setup testing.
The [four reference solves](results/parameter_pipeline/reference_suite/suite.json)
passed: two compression coupons, one impact and one shell-bending case.

```powershell
.\.venv\Scripts\python.exe -m local_sim capabilities
.\.venv\Scripts\python.exe -m local_sim validate params/local_simulation/gyroid_pla_impact.json
.\.venv\Scripts\python.exe -m local_sim run --config params/local_simulation/gyroid_pla_impact.json --output runs/my_impact --solver-root .tools/OpenCourant --threads 4
```

The first specimen is a 50 mm Gyroid cube with three cells per axis and nominal
30% shell density. The impact uses a 1 kg guided platen at the velocity of a
100 mm drop: 0.981 J initial kinetic energy. The same workflow can generate
displacement-controlled compression cases; a slow, converged 50% crushing test
still requires verification.

On the Windows Victus, use Python 3.12 or 3.13 from the repository root:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-local.txt
.\.venv\Scripts\python.exe -m local_sim setup
.\.venv\Scripts\python.exe -m local_sim benchmark --kind compression --output runs/local_v1/cube_compression --solver-root .tools/OpenCourant --threads 4
.\.venv\Scripts\python.exe -m local_sim benchmark --kind impact --output runs/local_v1/cube_impact --solver-root .tools/OpenCourant --threads 4
.\.venv\Scripts\python.exe -m local_sim benchmark --kind shell --output runs/local_v1/shell_bending --solver-root .tools/OpenCourant --threads 4
.\.venv\Scripts\python.exe -m local_sim run --test impact --resolution 6 --output runs/local_v1/impact_s6 --solver-root .tools/OpenCourant --threads 4
Start-Process runs/local_v1/impact_s6/report.html
```

Use a new output directory for every run. The solver runs on the CPU; this
workflow does not use the RTX GPU. The Mac runs the Linux ARM64 solver through
an existing Lima VM. Native Windows execution should be checked with all three
benchmarks on the Victus before relying on its results.

See [the simulation guide](docs/local_simulation_v1.md) for setup, compression, mesh and
time-step checks, energy interpretation, and the model's contact limitations.
The curated [impact report](results/local_v1/impact/report.html) and
[verification record](results/local_v1/verification.json) retain the delivered
simulation evidence.

The `verify` command compares completed runs at fixed wall thickness: one mesh
refinement and a smaller time step on the coarse mesh. Its 10% mesh and 5% time
step screens include the full force curve over a completed collision. Passing
this finite sensitivity check does not establish asymptotic convergence.

## Historical study

The immediate study compares Gyroid, Schwarz Diamond, and Schwarz Primitive
sheet-TPMS structures in a fixed 50 x 50 x 50 mm envelope at 15%, 30%, and 45%
target relative density. The key response quantities are:

- compressive stiffness and effective modulus;
- engineering stress, strain, and peak stress;
- absorbed energy, energy density, and specific energy absorption; and
- estimated peak reaction under a 1 kg, 100 mm equivalent drop-impact condition.

The eventual workflow will use validated simulation and lab data to propose the
next topology, density, wall thickness, print settings, and impact condition.

## Repository layout

```text
.
├── params/                       # Single source of truth for the design matrix
├── local_sim/                    # OpenCourant geometry, decks, execution and reports
├── web/                          # Local academic website, 3D viewer and charts
├── scripts/                      # Windows setup/start helpers and report checks
├── tests/                        # Geometry and numerical-analysis checks
├── notebooks/                    # Short professor/demo walkthrough
├── results/                      # Curated CSV outputs and numerical audit
├── docs/
│   ├── windows_setup.md          # Windows installation and daily workflow
│   ├── source_documents/         # All original workspace PDFs
│   ├── plans/                    # Original TPMS experiment plan
│   ├── reports/                  # Curated professor-facing simulation report
│   └── research_brief.md         # Initial research scope and hardware context
├── legacy/tpms_pipeline/         # Preserved earlier pipeline source/configuration
├── examples/solid_block_baseline # Minimal Abaqus/Explicit impact example
├── generate_tpms_surface.py      # TPMS implicit surface generation
├── prepare_virtual_matrix.py     # Creates geometry and Abaqus case definitions
├── run_tpms_drop_impact.py       # Abaqus/Explicit drop-impact model
├── run_tpms_static_compression.py# Abaqus/Explicit quasi-static compression model
├── audit_odb_energy.py           # Numerical energy and quasi-static checks
└── build_professor_report.py     # Reproducible PDF report generator
```

Large Abaqus job products, generated meshes, ODBs, and recovery files are
intentionally ignored by Git. They can be regenerated locally from the tracked
code and `params/design_matrix.json`.

The upload includes all current source, website assets, notebooks, tests,
editable configurations, project PDFs and curated simulation/verification
evidence. Original PDFs are also retained by filename in
[`docs/source_documents`](docs/source_documents). The earlier pipeline source
snapshot is in [`legacy/tpms_pipeline`](legacy/tpms_pipeline).
Local environments, downloaded solver binaries, credentials and scratch jobs
stay outside version control. Saved reference data under `results/` is included.

## Legacy Abaqus requirements

- Windows with Abaqus/CAE (Abaqus Learning Edition 2026 was used for the
  preliminary runs)
- Python 3.10+
- `numpy`, `scikit-image`, `matplotlib`, `pandas`, and `reportlab`

Install the normal-Python dependencies:

```powershell
python -m pip install -r requirements.txt
```

## Run the legacy Abaqus pipeline

From the repository root:

```powershell
# Generate TPMS geometry and case definitions, run Abaqus, collect results,
# perform the ODB audit, and build the reports.
powershell -ExecutionPolicy Bypass -File .\run_full_pipeline.ps1
```

To regenerate result tables and reports without re-running the Abaqus jobs:

```powershell
powershell -ExecutionPolicy Bypass -File .\run_full_pipeline.ps1 -SkipSolvers
```

## Legacy simulation methods

### Dynamic drop impact

Each TPMS specimen is placed between rigid plates. A 1 kg point mass is assigned
the velocity corresponding to a 100 mm vertical drop, giving an initial impact
energy of 0.981 J. Abaqus/Explicit advances the dynamic force balance using
central-difference time integration and general contact.

### Quasi-static compression

The lower platen is fixed and the upper platen is moved 25 mm, corresponding to
50% engineering strain for the 50 mm specimen. The simulation is quality-gated
using `max(ALLKE) / max(ALLIE)` so that results dominated by inertia are not
treated as slow compression data.

## Included outputs

- [`results/virtual_impact_matrix.csv`](results/virtual_impact_matrix.csv)
- [`results/virtual_compression_matrix.csv`](results/virtual_compression_matrix.csv)
- [`results/numerical_audit.csv`](results/numerical_audit.csv)
- [`docs/reports/TPMS_Virtual_Simulation_Report_Akshat_Kumar.pdf`](docs/reports/TPMS_Virtual_Simulation_Report_Akshat_Kumar.pdf)
- [`docs/plans/TPMS_Experiment_Plan.pdf`](docs/plans/TPMS_Experiment_Plan.pdf)
- [All original project PDFs](docs/source_documents)

## Validation gates before optimisation

Before using results to select a design or train an AI surrogate, complete:

1. Mesh, time-step, and contact convergence with the local solver.
2. PLA control printing and material calibration.
3. Physical compression and instrumented drop-impact validation.
4. Comparison of simulated and measured force-displacement/energy curves.
5. Storage of validated print, simulation, and test data under one specimen ID.

## Hardware context

- **3D printer:** Bambu Lab H2S AMS Combo
- **Robotic arm:** Elephant Robotics MyCobot 280 with Jetson Nano

The hardware will be integrated only after the simulation and experimental
workflow is validated manually.

### Chat study limits

New Agent chat studies expose three limits: maximum simulations (default 20), nodes per simulation (100,000) and triangles per simulation (200,000). There is no default simulation/campaign time, disk or animation-frame budget. Geometry and topology remain agent choices; the study material stays fixed. Stop and Cancel remain available. Existing studies retain their approved budgets; start a new message after refreshing the page to use the new defaults. Optional legacy budget fields use `0` to mean disabled. Model context, response size, per-request networking timeouts and tool-loop bounds still apply independently of simulation limits.

### Agent preparation and evidence tools

`preview_configuration` reports counts only. `validate_mesh` performs full projection, connectivity/quality checks and deck preparation without submitting a solver job. Matching successful preparations are retained under the agent store, verified by configuration/implementation/mesh hashes and reused during execution; exact solver inputs and deck hashes are regenerated for each named run. Failed preparations return stage-specific facts and are recorded separately from submitted-job limits.

The researcher can use `list_experiments`, `read_experiment`, `compare_configurations` and `study_report`. Proposals include `declared_values` matching every actual changed input; contradictory declarations are returned to the model. Intentional duplicate experiments require `repeat_reason`. No replacement design is chosen by the controller. Seven- and twenty-run history overlays are supported. The journal/export includes an automatic measured-results table, checks and worker/engine timing. The guide topic `failures` explains parameter dependencies and topology-specific phase defaults. Old studies remain readable and keep their original evidence.

### Experiments and Results ? handbook chapter 05

Open `/guide/experiments` (server tunnel: http://localhost:8876/guide/experiments). Experiment 1 explains the PLA TPMS impact investigation, geometric inputs, material law, explicit FEM, contact, forces, energies and numerical checks, followed by all ten completed runs and the baseline/Run 9 comparison. It records the pause at 10 of 13 requested attempts without implying a completed campaign or experimental validation. The chapter includes original-history SVG figures, downloadable inputs/logs/CSV, checks and a SHA256 evidence manifest. Its frozen snapshot remains readable without the live study records. Rebuild explicitly with `.venv/bin/python scripts/publish_experiment_1.py --base-url http://127.0.0.1:8765` on the server (Matplotlib is needed only for publication generation).


Agent study iteration limits
---------------------------

The chat no longer has a fixed 20-simulation ceiling. Open the composer
**Simulation limits**, enter a positive whole-number **Maximum simulations**
(for example 50 or 100), then request the same count in your prompt. Choose
**Run within limits** to authorise the study, or review its draft before starting.
The default remains 20; the model cannot exceed the limit captured with your
message. Existing studies retain their original approved limits.

Candidates still run sequentially. Node, triangle, material and any explicitly
approved legacy resource limits remain enforced. A larger iteration allowance
does not guarantee that the model will complete every iteration: it may reach
the goal, stop with a reason, or pause on an error. Saved results and the study
journal remain available. Configuration batches may also exceed 20 entries,
subject to their approved case count and the existing import/request byte limits.


### On-demand 3D printing geometry packages

Open a prepared or completed run in **Results**, then use **3D printing package → Generate printing ZIP**. The isolated exporter produces solid STL/3MF geometry, previews, a manufacturing report and source parameters. The agent can generate the same live download card when asked. See [printing export instructions](docs/printing_export.md) for geometry assumptions, H2S nozzle options and the Bambu Studio review workflow.
