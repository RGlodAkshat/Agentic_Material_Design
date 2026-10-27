# Local TPMS research website

## Agent-led investigations

New chat investigations use `run_agent_study` (or `plan_agent_study` for a draft).
The chat model supplies the exact complete baseline JSON. The persistent researcher
then reads actual evidence, retrieves references, plots histories, previews complete
configurations, writes a notebook, and proposes each subsequent experiment. There
is no design grid, automatic ranking, neighbour selection or fallback experiment
in this mode. Historical bounded-grid studies retain their original semantics.

The supervisor enforces fixed material identity/properties, maximum native launches,
nodes, triangles, output frames, per-case/total time, study disk usage and a free
disk reserve. Failed/retried submitted jobs consume the count budget. Preflight
does not consume a launch. One shared native worker preserves the configured
server thread count. Disk observations are periodic, not filesystem quotas; output
can overshoot between observations. Bare animation bytes are only a minimum output
estimate, so admission checks are followed by runtime monitoring.

The agent is instructed to preserve numerical/sampling/loading settings for geometry
comparisons. Departures are advisory warnings, not extra scientific stop rules.
Geometry changes can legitimately change node counts with the same sampling policy.
Supported topology, dimensions, cell counts, phase and wall definition are available
without historical variable/grid limits. The simulator input schema and preparation
memory guard still apply. Unmodelled slicer/process settings are not simulated knobs.

Each tool exchange, proposal, actual input fingerprint, run ID, measured result and
public explanation stays in the chat journal. Full requests/histories remain
retrievable; the model receives a compact trial table, current evidence, notebook
and bounded recent tool responses. Notebook Markdown also lives in the agent
workspace's `notebooks/<study-id>.md`. Named references are maintained in
`docs/agent_{mechanics,geometry,impact,investigation}.md`. They supply guidance,
not training or calibrated material allowables.

Invalid tool requests return corrective feedback to the model. Repeated model
response failure or the per-decision tool budget pauses the study without a
replacement experiment. Resource/material violations stop further work. Pause,
resume and cancel remain in chat; restart preserves evidence and requires explicit
resume. Agent-selected preferred results are model assessments, not certifications.

For a first functional test, select **Run within limits**, set a maximum of three
simulations with a small mesh and finite time/node/triangle budgets, and describe
the objective plus fixed inputs. Inspect the agent's decisions and actual results.
This verifies orchestration, not convergence or experimental accuracy.

The website runs on `http://localhost:8765` and calls the existing Python
simulation pipeline. It uses a small loopback-only Python HTTP server, browser
JavaScript, WebGL for actual mesh/field rendering and SVG for recorded curves.
It needs no Node installation, frontend build, CDN, database or hosted service.

## Start on Windows

For cloning the correct branch and installing the native solver, follow the
[Windows setup guide](windows_setup.md). The `scripts/setup_windows.ps1` and
`scripts/start_windows.ps1` helpers automate the commands below.

Run PowerShell from the repository root. Set up once, then use the startup
helper for daily work:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup_windows.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start_windows.ps1
```

Open `http://localhost:8765` in Edge, Chrome or Firefox. Keep PowerShell open;
Ctrl+C stops the server. An active simulation worker is allowed to finish before
shutdown. The helper uses four CPU threads by default. Use `-Threads 1` for the
tiny quick demonstrations. Running the helper again reuses a current website;
an idle older server missing the Agent API is replaced automatically. Add
`-Restart` after backend updates or to apply changed options. Restart refuses
active simulations, model responses, research requests and campaigns. Other
applications using the port are left running. For an independent server, choose a new
port **and a separate saved-job folder**; each folder has its own run archive:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start_windows.ps1 -Threads 1 -Port 8766 -JobsRoot .\runs\web_ui
```

For new solves, use the previously installed native OpenCourant package. The
server finds `.tools/OpenCourant` or `OPENCOURANT_PATH`; a custom path and CPU
thread count can also be provided:

```powershell
.\.venv\Scripts\python.exe -m local_sim.web --solver-root C:\path\to\OpenCourant --threads 4
```

The equivalent helper option is `-SolverRoot C:\path\to\OpenCourant`.
The Python equivalent of `-JobsRoot` is `--jobs-root`. Stop an existing instance
before starting another against the same saved-job folder. Restart the server
after Python/API updates; an active solver can finish before that restart.

If no solver is installed, the existing pinned installation command is
`.\.venv\Scripts\python.exe -m local_sim setup`. Saved results, parameter
validation and mesh preparation remain usable without installing the solver.
The FE engine runs on the CPU; WebGL uses browser graphics to draw results.

## Start on Mac

Use the existing simulation Python environment. For a new environment, create
`.venv` with Python 3.13 and install the local requirements first:

```bash
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements-local.txt
.venv/bin/python -m local_sim.web
```

On the previously configured Mac setup, the website can detect the installed
solver at `/tmp/ddp-v1-tools/solver/OpenCourant` and its existing `ddp-v1` VM.
It does not create or start a VM. To enable new physics solves there, start the
existing VM:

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

The input setup and Results are separate views. Define a new experiment through
five input steps, then check the sixth **Review & run** step. Back and Next keep
your edits: the same controls stay mounted throughout the wizard. The selected
saved result remains independent of those editable draft inputs.

1. **Case & loading.** Name the case, choose a starting configuration, select
   impact or compression and choose the loading axis. For a small operational
   check, start with **Gyroid quick impact** or **Gyroid quick compression**.
2. **Lattice geometry.** Enter dimensions, topology, unit-cell counts, wall
   definition and sampling. Alternative modes show only their active inputs.
3. **Material.** Select a reference material or custom constitutive inputs.
4. **Test conditions.** Enter the active procedure's impact or compression
   controls; the other procedure's values do not define this experiment.
5. **Contact & integration.** Check friction, self-contact, integration and
   output settings. Advanced controls remain part of the experiment when their
   disclosure is closed. Invalid active fields are revealed before continuing.
6. **Review & run.** Inspect the complete draft. Use Back or a numbered step to
   make changes. Reaching Review does not start a native solver. The final
   actions are **Check inputs**, **Prepare mesh only** and **Run simulation**.
7. **Check inputs.** Check the complete physical request and inspect resolved
   values and warnings. Validation neither generates geometry nor starts the
   solver. For example, drop height resolves to an initial speed and compression
   strain resolves to platen travel.
8. **Prepare mesh only.** Create a unique saved case, audit its actual geometry and
   inspect its static mesh in Results. Response curves and deformation playback
   require a solved case. Preparation errors retain their record and logs.
9. **Solve this prepared case** executes its saved inputs independently of later
   draft edits. Alternatively, **Run simulation** on Review prepares and solves a
   new case together when the engine is available.
10. **Follow execution in Results.** The progress panel shows lifecycle stages,
    available intermediate outputs and any failure message. The terminal starts
    hidden; turn it on when you want detailed events and native logs.
11. **Inspect recorded results.** Review playback, displacement/scalar stress,
    response curves, energies, metrics, numerical checks and refinement evidence.
    Execution completion and numerical acceptance remain distinct statuses.
12. **Keep or reproduce the case.** Export draft input JSON, download recorded
    histories and artifacts, or reopen a saved record from the archive.
    **View selected inputs** opens the saved input definition for the displayed
    result, independently of later draft edits. Using those inputs for a new run
    creates a separate record.

### Back, Next and cancellation

Only the current input group is shown. Next checks active fields in that step,
including active advanced settings inside a closed disclosure. Hidden
alternative modes and disabled controls do not block progress. Back preserves
all values; jumping forward also checks earlier steps. Backend validation on
Review checks the complete physical request and derived relationships.

When no job is active, **New simulation** on Results returns to a clean setup;
**Reset setup** on the input page resets that draft. During an active job, the
control reads **Cancel & reset**: it sends a real stop request and returns the
editable setup to its initial state after the backend confirms work has stopped.
Native execution is stopped by the backend; preparation and processing
can stop at cancellation checkpoints. The archived record and available inputs,
logs and outputs are retained with the cancellation state, rather than deleted
or relabelled as a successful result. Resetting a draft does not erase existing
saved simulations.

### Preflight on Review

The Review page previews the sampled mesh and output workload before a native
solve. Its four compact metrics are **Specimen nodes**, **Shell triangles**,
**Requested animation frames** and **Bare animation numbers**. A separate
heuristic resource badge summarizes workload flags. The main card shows any
matching recorded timing or pace, up to two actionable warnings and **Edit mesh
settings**. Further warnings, **Which mesh settings should I start with?** and
**Compute, output budget & assumptions** stay collapsed to keep Review readable.
The compute details include the sampling grid, shell degrees of freedom,
thickness quadrature, history records and current CPU/RAM/disk observations.

Node and triangle counts come from the same raw marching-cubes topology used by
preparation. Later projection/smoothing preserve those counts, but preparation
must still pass its full mesh audit. Preflight does not start OpenCourant,
create a saved run, or establish that the sampled surface passes all checks.

Shell degrees of freedom are approximately `6 * specimen_nodes` before
constraints. Thickness quadrature sites are `5 * shell_triangles` per mesh;
they are not time-integration steps. Requested frames and history records are
their respective interval counts plus an initial record. The actual native
periodic output can differ slightly.

The animation-data estimate covers only explicitly counted numeric arrays:
`8 * (frames * (4 * nodes + triangles) + 3 * nodes + 3 * triangles)` bytes.
It excludes Python/JSON overhead, native/converter memory, fixtures, additional
fields and compression. It predicts neither peak RAM nor actual saved bytes.
Available memory and free job-volume disk space are current snapshots that can
change while other applications work.

The resource badge combines heuristic mesh-size, output-count and current
resource screens; it is not a duration or speedup claim. Reference mesh ratios
compare node/triangle counts only. Timing evidence has three distinct meanings:

- A completed matching run can supply its **previous measured Engine time**.
- A partial matching native record, including a cancelled run, can supply a
  **projection of earlier recorded pace**: elapsed Engine time divided by the
  fraction of physical time reached. Matching requires the same resolved inputs
  apart from the case name and a verified matching native thread count.
- After a new run starts, its **current ETA** comes from its own native Engine
  progress, rather than from the earlier projection.

For the saved 13,800-node / 26,352-triangle, four-thread case, 120.29 seconds of
recorded compute reached about 2.92% of its requested physical window. That
recorded pace projects to approximately **69 minutes in the Engine**. It is
an extrapolation of that earlier partial record, not a current ETA or a
promise for every mesh with those counts. Contact, changing stable time steps
and machine load can change the pace. Preparation, conversion and reporting
add time. Without matching evidence, no new solve time is inferred from mesh
counts alone.

For Gyroid with the default phase, use these as starting points:

| Purpose and specimen | Samples per cell | Nodes / triangles | CPU starting point |
| --- | --- | --- | --- |
| Separate setup check: 20 mm cube, 1 cell per axis | 6 | 236 / 368 | 1 thread |
| Full specimen: 50 mm cube, 3 cells per axis | 8 | 8,688 / 16,416 | 4 threads |
| Finer full-specimen mesh | 10 | 13,800 / 26,352 | Measure at 4 threads |
| Substantial full-specimen refinement | 20 | 53,976 / 104,976 | Benchmark before a long run |

The quick check changes the physical specimen; it does not replace the full
experiment. For mesh comparisons, retain the required dimensions, cell counts,
physical wall definition, material and loading. Eight samples is a practical
starting mesh, not a universal convergence choice. Ten or twenty samples add
triangles and can reduce the stable integration step, increasing both work per
step and the number of steps. More threads can add overhead, especially for
tiny meshes; the listed counts are starting points, not guaranteed speed optima.
Reducing animation intervals cuts output work but does not enlarge the solver's
stable time step. The in-app [preflight guide](http://localhost:8765/guide/inputs#preflight)
explains the quantities and their limitations.

### Progress, logs and intermediate results

The terminal is hidden by default in Results. Select **Show terminal** to open
the native **Simulation terminal** dialog. **Hide terminal**, its close button
or Escape closes the dialog without stopping work. When open, the panel
provides readable, timestamped stage events and available raw logs. Events
record preparation and native-tool transitions;
native logs retain the solver's own diagnostic text. Their downloadable source
files remain attached to the run. Log previews read bounded tails (up to 64 KiB
per raw file), so use the complete download when earlier output has scrolled
outside the preview. The event response is also bounded. Legacy archived cases
may have native logs but no newly introduced lifecycle event file.

During Engine integration, percentage is calculated from the latest actual
cycle record:

```text
Engine progress (%) = 100 × simulated physical time / requested duration
```

It describes advancement through the physical simulation, not a prediction of
how much total wall-clock work is finished. Preparation, Starter processing,
conversion and extraction use an indeterminate loading indicator when no
measurable fraction is available. A prepared case can show preparation at 100%
without having a solved response. When integration reaches its end, conversion
and report generation may still be active.

An ETA is shown only when the active Engine log supplies a remaining-time
estimate associated with its latest cycle record. It is labelled as an
**Engine estimate that excludes conversion and reporting**. Missing timing
stays unavailable; no guessed total ETA or simulated percentage is substituted.
The estimate can change as contact, deformation and the stable time step change.
Physical model time, stage elapsed wall-clock time and Engine ETA are separate
quantities. Results also exposes the actual recorded stable step in
nanoseconds, cycle count, approximate total integration steps at that step, and
recorded compute pace. Expand **Why can this take time? Mesh & compute guidance**
for the source quantities and starting-profile advice. Those step/pace estimates
can change with contact and deformation; they help explain a long run without
claiming a fixed completion time.

Native executables can buffer their output. An unchanged log or percentage does
not imply that the worker has stopped. Stage events and newly written files
provide additional evidence while the next native cycle record is pending.
The panel reports available node/triangle counts, the number of converted VTK
frames written, and whether normalized history and the report have been saved.
Prepared metadata includes actual edge statistics, shell thickness, density and
mass estimates. Response curves and derived metrics appear after extraction;
they are not invented while an incomplete native history is still being written.

If execution fails, read the stage error and corresponding stdout/stderr files.
The failed case stays in the archive with its evidence. Retry as a new case;
failed inputs or outputs are not relabelled as a successful simulation.

### Detailed in-app guides

The help pages are served by the same localhost application and use no external
JavaScript, font service, math renderer or CDN:

| Page | Contents |
| --- | --- |
| [`/guide/inputs`](http://localhost:8765/guide/inputs) | Every form control, mutually exclusive modes, all six starting configurations, workflow stages, playback, charts, statuses and downloads |
| [`/guide/mathematics`](http://localhost:8765/guide/mathematics) | Implemented TPMS fields, units, sampling and thickness, constitutive laws, explicit dynamics, loading, contact, response measures, energies, exact numerical screens and worked examples |
| [`/guide/implementation`](http://localhost:8765/guide/implementation) | Project versus external software, source modules, geometry and solver algorithms, execution lifecycle, provenance, result extraction and Windows operation |

The mathematics page uses native MathML and readable equations. Guide links open
the relevant explanation without changing a saved simulation. With a custom
port, use the same routes on that port.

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

## Research Agent

The chat layout keeps the conversation in view. Collapse or reopen chat history
with the menu icon beside the conversation title; desktop browsers remember this
choice. On phones the same button opens history as a drawer. The chevron beside
the tools icon hides or reveals the institution header and navigation. That header
also hides after a short idle period or when you scroll down through messages;
scroll up to bring it back.

The compact input has three menus below the message: **Chat** for conversation
mode, files and saved runs; the **model name** for model and thinking effort; and
**Review / Auto run / Read only** for simulation permissions and limits. Selected
attachments stay visible as removable chips. Auto run remains visibly highlighted.
The send arrow submits the message; **Ctrl+Enter** (or **Cmd+Enter**) also sends it.
The input grows while typing, and Stop response appears during generation.

The dropdown also supports **Qwen3.5 4B · Local (Q4_K_M)** through Ollama.
Its memory, file, evidence and simulation tools run on this machine, with no
automatic cloud fallback. Web research is disabled for local Qwen. Follow
[local installation and demo prompts](local_llm.md); the normal Windows launcher
starts the local runtime when needed. Every chat loads the editable
[mechanical interpretation guide](agent_mechanics.md). The following thinking
level details apply to Gemini; local Auto/Fast disable extended thinking and
local Reasoning enables it with a larger bounded output budget.

The **LLM model** and **Thinking effort** selectors apply to the next chat or
on-demand research request. Supported choices are Gemini 3.6 Flash, Gemini 3.8
Flash, Gemini 3.1 Pro (`gemini-3.1-pro-preview`) and Gemini 3.5 Flash-Lite.
Availability depends on the configured Vertex inference project; a provider
error is reported without silently switching models. The browser remembers
your choices for that project. The `.env` model remains the initial default;
optional `GEMINI_EFFORT=auto` sets its initial effort.

**Auto** leaves the thinking level to the model. **Low** uses less thinking for
quicker replies, **Medium** balances reasoning with latency, and **High** permits
more reasoning for complex tasks. These options use Gemini's actual
`ThinkingConfig.thinking_level`, according to the
[Google Cloud thinking reference](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/thinking).
High effort can use more tokens and take longer. Medium requests allow at least
60 seconds and High at least 90 seconds per provider call (up to the configured
120-second maximum). Thinking and answer tokens share a bounded output allowance.
The existing model/tool-request limits and campaign compute budgets still apply.

Selections are saved on each turn, user/assistant message and research report.
Changing the selectors while a response runs affects the next request; all tool
iterations and any grounded research within the current response keep its
original model and effort. Simultaneous conversations keep independent settings.
Older saved messages without these fields remain readable. The controls change
LLM reasoning; native finite-element simulations continue to run on the CPU.

The **Agent** navigation link opens `/agent`, a single chat workspace with a
conversation sidebar and a composer that stays in view. **Chat**, **Research**
and **Run analysis** are composer modes, not separate pages. **Tools** opens
optional run-evidence controls; **Campaigns** and **Files & memory** remain
available in the sidebar. Recorded charts render inside the conversation and can
be expanded; source reports and optional evidence tools open over it.
It shares the
same server and native worker as ordinary simulations. It supports existing-run
analysis, exact imported batches, on-demand sourced research and bounded adaptive
optimisation. It gives the model no general shell or unrestricted solver access.

### Chat, evidence and memory

For Gemini, install `requirements-llm.txt` and configure Vertex ADC using the README's Gemini
instructions. For local chat, use `scripts/setup_local_llm.ps1`. The provider reads `.env` for each request, explicitly selects the
inference project, and never uses a model/project fallback. Local file import and
manually reviewed campaigns remain available if Gemini is unconfigured.

Use **Saved run** to select existing inputs/results and **Add files** to upload
or reuse documents. Context chips show exactly what will accompany the next
message and can be removed individually. You can also drop files onto the
composer. Up to five supported text/configuration files can be attached.
**Run analysis** requires a selected run. **Research** permits public web
searches while retaining conversation context; **Chat** uses local tools without
web access. Model and effort controls sit beside Send. Useful first requests:

- “Read this run's inputs, metrics and checks. What is supported by its results?”
- “Compare baseline-gyroid and comparison-coarse; flag differing test settings.”
- “Plot contact_force_n against time_s for baseline-gyroid.”
- “Read this failed run's recorded logs and explain the likely cause.”
- “Remember that impact resistance is my first priority.”

Run quantities come from saved JSON and CSV artifacts. Chart attachments use real
recorded rows: display samples can be reduced to 600 points, while reported
minimum/maximum/first/last statistics use the full history. The agent can read
inputs, metrics, numerical checks, native log tails and material/input capabilities.
Prepared meshes are labelled as geometry, not mechanical results.

Chat records persist across page reloads and restarts. Each message permits up to
six model requests and fourteen tool calls; each provider request has the `.env`
timeout, and evidence/context reads have size limits. Activity is visible while
working and remains available afterwards with reported token counts. **Stop
response** prevents additional calls/tools after the current request/tool returns;
it does not undo already-saved notes or drafts or cancel an approved campaign.

The sidebar supports search and a three-dot menu for **Rename** and **Delete**.
Custom names survive later replies and restarts. Active chats can be renamed;
stop their response before deletion. Delete marks a conversation as removed
from the chat list, retaining a local recovery copy for **Undo**. It does not
remove independently saved research, imports, campaigns, solver runs or memory.
Deleted conversations cannot receive new messages until restored. This is
undoable removal, not secure erasure of local files.

**New chat** stays as an unsent local draft until the first message, avoiding
empty rows in the chat list. The browser remembers draft text, mode, attachments
and selected run separately for each chat, as well as the last opened chat.
The shared Markdown memory continues into new conversations. On phones the
chat history opens as a drawer, with the composer remaining visible. Responses
can be copied. Requested history and comparison charts render directly above
the explanation in the same chat, including while the reply is streaming.
Existing saved chart messages use the same inline layout after refresh.
Each card includes units, recorded min/max statistics, sample-count/source notes,
and **Expand chart**, **Download SVG** and **Download data** controls. Legends and
keyboard sample inspection remain interactive. Source reports are available
without leaving chat.

Memory is ordinary Markdown at `runs/web/_agent/memory.md`, editable in **Files
& memory** or your editor. Previous versions are retained in `memory_history/`.
Saving a stale browser copy asks you to reload rather than overwriting a newer
note. Every conversation receives project memory, plus its twelve most recent
messages. Memory longer than 16,000 characters is supplied as the beginning and
latest notes; the original file remains intact. Older conversation messages are
retained locally but are not all sent on every request. Imported research and
memory are evidence/context, not executable instructions.

### Import configuration files

Supported files are UTF-8 JSON, JSONL, CSV, TXT and Markdown, up to 256 KiB each,
with at most twenty configurations per import. No upload is executed as code.
Original contents, a SHA-256 fingerprint and row validation are retained. Uploaded
claims remain labelled as user supplied. PDF extraction is not connected; import
extracted text/notes. Web literature searches use Research mode in chat.

JSON accepts a single simulation request, a list of requests, or a
`{"configurations": [...]}` envelope. JSONL uses one complete request per line.
The same input schema/default resolution is used for manual and agent cases;
check the resolved inputs to see every default before approval. The small sample
[`quick_impact_batch.json`](../examples/agent_batches/quick_impact_batch.json)
contains two complete one-cell Gyroid requests. The UI can also download the two
existing quick examples.

CSV configuration fields use dotted names. Quote JSON arrays containing commas:

```csv
name,test_type,specimen.topology,specimen.dimensions_mm,specimen.cells_per_axis,specimen.samples_per_cell,specimen.shell_wall_thickness_mm
case_1,impact,gyroid,"[20,20,20]","[1,1,1]",6,0.5
```

TXT configuration files use dotted assignments, with `---` between cases:

```text
name = case_1
test_type = impact
specimen.topology = gyroid
specimen.dimensions_mm = [20, 20, 20]
specimen.cells_per_axis = [1, 1, 1]
specimen.samples_per_cell = 6
specimen.shell_wall_thickness_mm = 0.5
---
name = case_2
test_type = compression
specimen.topology = diamond
```

Unstructured TXT/Markdown and CSV measurements are available as knowledge.
Invalid configuration rows display their errors and cannot be silently launched
as a complete imported campaign. Fix/reimport the file, or paste explicitly
reviewed valid requests into the draft builder. CSV/TXT examples above demonstrate
the format and use resolved defaults for omitted fields; they are not the complete
small operational batch.

### Review, approve and control a campaign

Create a draft from an import, paste JSON, or ask Chat to create one. A draft
contains an exact ordered list, an objective you supplied, an action (run or
prepare only) and execution limits. It creates no simulation job. Inspect each
candidate's original request and resolved inputs using **Inputs**.

**Check all workloads** samples each candidate and reports exact raw specimen
nodes/triangles, requested frames, a heuristic workload screen and any matching
historical engine timing. The full mesh quality audit still happens during
preparation. Estimates are not promised completion times. Approval is blocked
until every candidate is checked and mesh/output caps are satisfied. Rechecks
also happen before each candidate starts.

The default limits are ten cases, fifteen minutes per case, sixty active minutes
for the campaign, 20,000 nodes, 40,000 triangles and 121 requested frames per case.
Set them in the draft builder. Wall-clock case time includes preparation, solver
and conversion. Campaign active time also includes waiting for the shared worker
and workload checks. Paused/server-off time is excluded; resume retains previously
used time. A time limit cancels an active owned run and can leave incomplete
results. It cannot guarantee completion within that time.

Tick the approval checkbox, then **Approve & run** or **Approve & prepare**.
Approval binds the exact cases and budgets; duplicate approval cannot enqueue
them again. In Chat mode, an explicitly selected **Run within limits** message
can also approve one campaign through the server-checked execution envelope.
The model cannot increase that message's caps. One candidate runs at a time using the existing CPU solver's thread setting; waiting campaigns
do not cancel independent manual runs. Cases link to the ordinary Results screen,
including its terminal, recorded curves and artifact downloads.

**Pause queue** lets the current case finish, then waits before the next. **Resume
remaining queue** runs only the remaining approved cases within the unused budget.
**Cancel campaign** stops its active native process tree and never submits its
remaining cases; the cancelling state lasts until the worker actually stops.
Completed/failed/cancelled evidence is retained. A failed case is recorded and
the next approved case may run. Per-case timeout is recorded separately. An
unexpected coordinator failure stops its owned worker and closes the campaign.
Use **Copy with new limits** to create a new draft when changing cases/budgets;
the new draft needs its own approval.

After a server restart, unfinished campaigns are marked interrupted. They require
explicit resume; no new job starts automatically. Committed submission IDs are
reconciled so a finished/previously submitted case is not repeated. An interrupted
native case is retained as failed rather than restarted inside the same campaign.
Inspect it and create a fresh reviewed campaign if a retry is appropriate.

### Live studies inside chat

The composer selects **Review before running** or **Run within limits**. Review
is the default on page load and for API calls omitting `execution`. The selected
settings are stored on the user message and its turn before any model tool runs.
The compact tools are `run_simulations` (exact import/example/JSON source),
`plan_optimisation` (baseline, one supported variable, explicit objective, target
in native metric units and maximum evaluations), `start_campaign`, and
`cancel_campaign`. Complex multi-variable drafts remain supported by
`create_optimisation` and the manual builder.

An execution-enabled message permits at most one campaign, bounded by all six
message caps. A search may use fewer evaluations than the composer cap. Exact
input revision checks, workload sampling and the single shared solver worker
remain authoritative. Identical compact-tool retries reuse their saved draft;
repeated starts do not create duplicate native submissions. Cancelling the model
during preflight prevents admission. Cancelling an already launched simulation
requires **Cancel study**, which stops only that campaign's worker and queue.
Research and Run analysis cannot grant execution or control it through model tools.

Cards appear as soon as a tool attaches a study, while the model may still be
answering. They independently poll genuine campaign records and native progress,
and reconnect when the conversation is reloaded. No additional model calls are
spent waiting for the solver. Exact meshes and per-case measured results appear
in expandable sections. Native log tails can follow the current run or a selected
recorded run. Inputs, objective, target, constraints, quality policy, fixed design
grid, all limits and stop reasons stay inspectable. Pause finishes the current
case before waiting; Cancel stops current work and prevents subsequent cases.

**Actions & observations** retains public model action updates and server tool
outcomes. Raw provider thought parts and thought signatures are not displayed or
saved as chat explanations. Progress and ETA are reported only when actual native
output supports them. The engine percentage measures simulated physical time,
not total wall time. A generic model request-limit answer no longer hides the
last validation error or the attached campaign controls.

Chat execution defaults are three cases, 120 seconds per case, 300 seconds total,
5,000 nodes, 10,000 triangles and 121 frames. The advanced campaign builder retains
its larger defaults; such a draft cannot silently exceed a message envelope.
To change approved inputs or limits, make a new draft and approve it. Unfinished
campaigns never resume themselves after a server restart.

### Architecture and local records

```mermaid
flowchart LR
    UI[Agent workspace] --> API[Local HTTP API]
    API --> Chat[Bounded local Qwen or Gemini tool loop]
    Chat --> Evidence[Run artifacts and catalogue]
    Chat --> Records[Markdown memory and JSON records]
    Chat --> Draft[Campaign draft]
    UI --> Review[Workload check and approval]
    Draft --> Review
    Review --> Queue[Persistent sequential campaign]
    Queue --> Worker[Existing preparation and Windows solver]
    Worker --> Evidence
```

`local_sim/agent.py` owns conversations and the allowlisted tool dispatcher;
`agent_execution.py` captures message permissions and adapts compact run/import/optimisation tools to the real campaign worker; `agent_llm.py` is the optional Vertex adapter and model catalogue. `local_llm.py` routes explicit selections and adapts loopback Ollama tool calls; it never silently falls back to cloud. `docs/agent_mechanics.md` supplies an automatically loaded interpretation reference. `agent_storage.py` handles atomic
JSON records/versioned memory; `agent_imports.py` parses files;
`agent_analysis.py` reads numerical evidence; `campaigns.py` owns approval,
budgets, scheduling and recovery. The existing `web.py`, pipeline, monitoring
and cancellation code remain responsible for actual jobs. No general shell,
arbitrary-path reader or generated-code execution is given to the model.

Agent state lives under the selected job root's `_agent/`: `sessions/`, `turns/`,
`imports/`, `campaigns/`, `memory.md` and `memory_history/`. Ordinary solver jobs
keep their existing `<run-id>/run/` artifacts. `runs/` and `.env` remain excluded
from Git. A separate `--jobs-root` creates an independent memory/archive.
With local Qwen, chat context stays on this machine. Selecting Gemini sends
selected context to the configured Vertex project. Simulation execution and
archived records remain on this machine.

### Test chat, imports and exact batches

1. Restart the website with the README's single PowerShell command and open
   `http://localhost:8765/agent`.
2. Select **Verified Gyroid** in Chat; ask for metrics, numerical limitations and
   a recorded force-time plot. Open the attached chart.
3. Ask it to remember a preference. Check the Markdown editor, then open
   **New chat +** and ask for that saved preference.
4. Import `examples/agent_batches/quick_impact_batch.json`. Verify two valid rows.
   Ask Chat to create a draft, or click **Create draft**. Confirm no case has run
   before approval.
5. Check workloads. Each sample has 236 nodes, 368 triangles and five requested
   frames. Inspect both inputs, review time limits, approve once and follow the
   sequential cases. Open each completed run's curves, playback and report.
6. Create another draft to exercise pause/resume or cancellation. Cancel an
   active case; confirm the queue stops, the second case has no run, and the first
   run retains its cancellation status/logs. Do not interpret it as a completed
   mechanical result.
7. Reload the page/restart the server and confirm conversations, memory and
   finished campaign records remain. Interrupted queues wait for explicit resume.

Automated backend checks: `.\.venv\Scripts\python.exe -m unittest discover -s tests`.
The Agent tests use fake providers/workers for deterministic lifecycle checks
and incur no cloud inference fees. Live Gemini and native-solver/browser checks
must be exercised separately. Tiny batches test installation/operations only;
they do not establish mesh convergence, calibrated fracture or experimental
accuracy.

### Graphs, comparisons and diagnosis

Open **Tools → Run evidence** and select the saved runs. **Recorded curves** overlays up to
eight curves from at most four completed runs. Y fields must have the same units;
use separate force and energy charts. Each run retains its native sampling grid,
without resampling between runs. Display selection preserves endpoints and
extrema when the point budget permits; full-history statistics include peak
times. Missing/nonfinite pairs remain gaps rather than becoming zeros. Legends
toggle curves and hovering reports the nearest actual sample for each curve.
Download evidence JSON or the displayed samples as CSV. Chat attachments also
support chart JSON and SVG export.
Short time axes display milliseconds while raw JSON/CSV keeps seconds. Charts
include visible curve ranges and a keyboard inspection path (focus the chart,
then use Left/Right or Home/End). SVG export includes labels and its source/caveat
description and can be opened independently of the website.

Compression adds engineering strain = recorded platen displacement / recorded
specimen height and engineering stress = contact force / recorded footprint
area (N/mm² = MPa). These are explicitly derived engineering quantities, matching
the existing result definitions. They are not local shell stresses or damage.
Native stress/strain fields, when present, take precedence over derived fields.

**Metrics & input differences** shows recorded quantities, their execution and
numerical status, and all differing resolved inputs. Loading, dimensions,
material or numerical differences stay visible; a displayed comparison does not
make incompatible tests equivalent. **Run diagnosis** identifies recorded
failed/missing checks, retained execution errors, bounded native log signatures
and performance observations. Proposed causes are labelled hypotheses and carry
their evidence. Diagnosis starts no retry and never silently modifies physics.
The same tools are available in Chat, with comparison and diagnosis attachments.

### On-demand literature research

Choose **Research** in the chat composer's mode selector and send a scientific
question. Queries, replies and follow-ups stay in the selected conversation,
including its saved run and file context. Fresh literature questions use the
research tool; follow-ups can read already saved reports. Change back to
**Chat** to use local evidence without fresh web access. The selected mode is
visible and remembered for that chat. Research uses the selected
Gemini model/project through a separate Google Search-grounded request, without
mixing native Search and the local function declarations in one provider call.
The [Google grounding documentation](https://cloud.google.com/vertex-ai/generative-ai/docs/multimodal/ground-with-google-search)
describes returned sources, claim support and Search suggestions.

Reports preserve the question, timestamp, generated text, actual grounding source
links, supported text segments, provider search queries and Search suggestions.
Source links come from provider metadata rather than guessed model URLs. Search
suggestions render inside a sandboxed frame. No citation metadata is explicitly
labelled **ungrounded**; sources without claim support are labelled separately.
Grounded does not mean every claim was independently checked. Review the original
publication, specimen, manufacturing direction, density, strain rate and material
calibration before applying a published value. Retrieved text is untrusted evidence,
and no material law/catalogue/search domain is modified automatically.

Direct Research uses one provider request. Chat permits at most two research
requests, included in its six-total-model-request limit. The provider chooses
its internal Google queries; a prompt requests a narrow search but cannot impose
a hard count on those internal queries. Query counts and usage metadata are
retained. Google usage charges can apply. Stop waits for the current bounded
request to return, then prevents further calls; an already-returned source report
remains saved. Model/provider rejections are displayed without a model fallback.
Saved reports under `_agent/research/` can be read again without another web call.

### Historical bounded iterative optimisation

In **Campaigns**, select **Optimise a design**. The two-step builder separates
the design/objective from numerical policy and compute limits. Choose a baseline
from an example, saved run or first valid imported case. Inspect/edit its request
if needed. You must select an objective for each study; none is inferred from
memory or silently chosen by default.

Approve 1–4 design fields, each with 2–20 explicit values including the baseline
value, with at most 5,000 total grid combinations. Supported fields are:
`specimen.shell_wall_thickness_mm` OR `specimen.relative_density`,
`specimen.topology`, `specimen.cells_per_axis` and catalogue `material.id`.
Cell-count choices use full X/Y/Z vectors. Custom material laws remain fixed;
catalogue material-ID searches require a catalogue baseline. Default topology
phases follow the topology when the baseline did not explicitly specify them.

The baseline's defaults are resolved and pinned. Specimen dimensions, applied
loading, contact, sampling controls, integration and requested outputs remain
fixed. All finite-grid requests are schema-validated before the draft is saved;
no grid is launched at this stage. **Check baseline workload** gives exact baseline
node/triangle counts. Future candidates can have different counts and are checked
individually against the approved caps before native admission. A rejected
candidate consumes an evaluation slot but starts no solver.

Select 1–3 supported objectives with min/max directions, positive weights and
positive scale values in the metric's units. Optional constraints use `<=` or
`>=` and measured quantities. The weighted score is
`sum(sign × weight × metric / scale)`, where sign is +1 for minimisation and −1
for maximisation; lower is better. Scaling makes the intended weighting explicit.
Pareto nondominance also compares the original measured objectives independently
of the weights. For example, minimising peak force alone may prefer a weak design;
use compression/work limits suited to your application. Loading work and impactor
energy loss are not automatically irreversible structural absorption.

The first evaluation is the baseline. After every recorded outcome, the controller
recomputes eligibility and selects an unvisited coordinate neighbour of the best
eligible measured design, falling back to the nearest untested approved design.
If none qualifies yet it explores around the baseline. This is deterministic
adaptive finite-grid search, with no surrogate, generated-code execution or LLM
invented score. Gemini can help draft and explain the specification/results; the
numeric controller owns candidate selection and execution.

**Require passed checks** is the default. New designs often lack independent
per-case convergence evidence, so this strict policy can finish with no ranked
winner. **Exploratory: allow incomplete checks** permits provisional screening
only. Recorded failed checks, nonfinite/missing objective or constraint values,
uncompleted jobs and violated constraints never qualify under either policy.
The screen retains every evaluated case, exclusion reasons, proposal rationale,
weighted score, measured best-so-far progression and the Pareto set. With multiple
objectives, the trade-off scatter plots recorded feasible points without drawing
invented designs between them.

Approval binds the baseline, domain, objectives, constraints, policy, stopping
rules and compute budgets. The dynamically generated case list is an audit trail,
not permission to expand the search. Every candidate is checked against the pinned
request/domain before submission. Stop occurs at the evaluation/time budget,
grid exhaustion, approved target score, approved no-improvement patience or user
cancellation. Small improvements can update the actual best while still counting
against the selected meaningful-improvement patience threshold.

Pause lets the current case finish and blocks the next proposal/submission.
Resume retains used time, completed evaluations and tried designs. Cancellation
stops the owned native process tree and produces no future candidate. Existing
submission-key recovery prevents duplicate evaluations after restart; interrupted
queues require explicit resume. Copy creates a new independently approved study.
The displayed winner is **best feasible tested**, potentially provisional; it
is not a proof of survival, fracture resistance or global physical optimality.

For an operational test:

1. In Analysis, overlay the verified Gyroid and a coarse saved run; inspect
   full-history statistics, input differences and the numerical caveats.
2. Diagnose a saved cancelled/failed run and open its recorded evidence.
3. Ask Research for original experimental PLA gyroid studies. Open actual source
   links and inspect retained queries/supports. Confirm ordinary Chat needs the
   Research mode before a fresh web search.
4. Create an optimisation with the quick impact baseline, thickness values
   `[0.45, 0.5, 0.55]`, your selected objective, three evaluations and appropriate
   limits. For a small installation check, explicitly select exploratory ranking
   and constrain maximum compression (e.g. `<= 0.5 mm`). Do not treat this tiny
   mesh as converged research evidence.
5. Check baseline workload, review and approve. Follow the adaptive queue, inspect
   proposal/evaluation reasons, open the best run and its measured progression.
6. Exercise pause/resume or cancel a separate approved test. Confirm the current
   worker stops on cancel and no further design is admitted. Reload/restart and
   inspect the retained campaign and research records.

`local_sim/optimisation.py` validates the design domain, evaluates objectives,
computes Pareto membership and proposes candidates. `agent_research.py` preserves
grounding provenance. `web/agent-evidence.js` renders comparisons/diagnosis and
independent-grid curves; `agent-extensions.js` owns Analysis, Research and the
optimisation builder. The existing campaign manager still owns approval,
timeouts, admission, pause/resume, cancellation and persisted submission keys.
Tests in `tests/test_agent_stage34.py` exercise these paths without cloud fees.

## Test the complete interface

1. In setup, load **Gyroid quick impact** at Case & loading. Select Next through
   geometry, material, test conditions and contact/integration. Change a field,
   use Back, and confirm the edit remains when you return. Check that an invalid
   active number blocks Next and reveals its field, then correct it.
2. At **Review & run**, select **Check inputs** and expand **Validated settings
   and warnings** to inspect the resolved request. Validation completes the input
   stage only and does not start a solver.
3. Select **Prepare mesh only**. In Results, check the node/triangle counts, static
   geometry preview and preparation events. Histories and playback remain
   unavailable until a solve finishes.
4. Select **Solve this prepared case**. Follow the stage indicator and select
   **Show terminal** to open the **Simulation terminal** dialog. Inspect
   `engine.log` or native `.out` diagnostics in **Activity and logs**.
   Select **Hide terminal** or press Escape and confirm progress
   continues. Reopen it with **Show terminal**. Pause reading
   to hold terminal text; resume to catch up or download the complete saved log.
5. After completion, play the frames, switch the displayed field, inspect curves
   and download the CSV and report. Confirm the archive contains the run. Open
   **View selected inputs** and confirm it belongs to that recorded case rather
   than any later edited draft.
6. Repeat with **Gyroid quick compression**. To exercise the combined route,
   select **Run simulation** on Review rather than preparing first. Refreshing
   during a run restores monitoring of that instance's active job.
7. Start a separate case and select **Cancel & reset** while it is active.
   Confirm the backend records cancellation, setup returns to its first step
   and the cancelled case remains in the archive with available evidence.
8. Open each handbook chapter. Try search, a contents link and a narrow browser
   window. Equations and wide tables scroll within their own blocks.

These steps check operation and presentation. Completion and numerical acceptance
are displayed separately. The quick presets are small execution demonstrations.

For the Python and HTTP checks, run this from the repository root:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\test_windows.ps1
```

The helper's optional `-WithSolver -Threads 1` also runs the native reference suite
and quick impact/compression cases, saving evidence in `runs/verification/`.

## Local files and API

New jobs live in `runs/web/<id>/`: `job.json` keeps the submitted action and
inputs, while `run/` contains the original pipeline artifacts and `status.json`.
Prepared jobs and results survive a server restart. The server processes one
job at a time to keep local memory use bounded. Interrupted jobs are visibly
failed; they are not resumed or labelled as successful results. Curated
`results/` files remain read-only.

| Route | Purpose |
| --- | --- |
| `GET /setup` | Five input steps plus the final Review & run step |
| `GET /results` | Separate progress, saved-input inspection, recorded results and optional terminal |
| `GET /agent` | Chat, campaigns, imported files and editable project memory |
| `POST /api/agent/analysis` | Local `{operation: plot/compare/diagnose, run_ids/run_id, x_field, y_fields}` analysis without a cloud call or simulation |
| `GET /api/agent/historyfields/<run>` | Recorded/derived available fields for a completed run |
| `POST /api/agent/research` | Start one grounded request for `{query}`; poll its returned turn ID |
| `GET /api/agent/research`, `/research/<id>` | Retained literature reports and actual source/support metadata |
| `POST /api/agent/optimisations` | Create `{title, specification, budgets}` as a bounded optimisation draft; ordinary campaign controls approve and execute it |
| `GET /api/agent/bootstrap` | Agent configuration, session/import/campaign summaries and memory |
| `POST /api/agent/chat` | Start a contextual bounded response with `mode: chat/research/analysis`, optional `session_id`, `run_id`, `import_ids`, `llm` and `execution: {policy: review/run, budgets: {...}}`; poll `GET /api/agent/turns/<id>` |
| `POST /api/agent/sessions/<id>/rename` | Rename with `{title}`; custom names survive subsequent messages |
| `POST /api/agent/sessions/<id>/delete`, `/restore` | Undoable removal from the chat list; deletion refuses an active response and preserves independent evidence |
| `POST /api/agent/turns/<id>/cancel` | Stop subsequent agent calls after the current request/tool returns |
| `POST /api/agent/imports` | Import `{filename, text}` and retain original source/row validation |
| `GET, POST /api/agent/memory` | Read or update `{text, revision}` with previous versions retained |
| `POST /api/agent/campaigns` | Create `{requests, title, action, budgets, source_ids}` as a draft |
| `GET /api/agent/campaigns/<id>` | Exact inputs, limits, preflight, trial outcomes, public model reviews, decisions, provenance and saved events |
| `GET /api/agent/campaigns/<id>/journal` | Export snapshot: full campaign, original conversation and readable Markdown journal |
| `POST /api/agent/campaigns/<id>/preview` | Workload checks before approval; creates no solver job |
| `POST /api/agent/campaigns/<id>/approve` | Approve the reviewed `{revision}` and begin sequential execution |
| `POST /api/agent/campaigns/<id>/pause`, `/resume`, `/cancel` | Control this campaign's queue and owned native worker |
| `GET /guide/inputs` | Detailed screen, workflow and input reference |
| `GET /guide/mathematics` | Source-grounded equations, definitions, checks and examples |
| `GET /guide/implementation` | Code, algorithms, dependencies and execution explanation |
| `GET /api/bootstrap` | Project details, input schema, materials, examples, runs and solver availability |
| `POST /api/validate` | Validate `{request}` and return resolved settings |
| `POST /api/preflight` | Count sampled mesh nodes/triangles and preview output workload and machine resources for `{request}` without creating a job or starting the solver |
| `POST /api/jobs` | Submit `{request, action: "prepare" or "run"}` |
| `GET /api/runs` | List saved cases and worker availability |
| `GET /api/runs/<id>` | Inputs, state, metrics, checks and download links |
| `GET /api/runs/<id>/progress` | Read-only progress snapshot: stage, actual Engine time/percentage, optional Engine ETA, events, bounded log tails, errors and intermediate artifact availability |
| `POST /api/runs/<id>/solve` | Execute prepared inputs once |
| `POST /api/runs/<id>/cancel` | Request cancellation and retain inputs, logs and available output; active jobs report cancelling until the worker stops |
| `GET /api/runs/<id>/mesh` | Audited original mesh |
| `GET /api/runs/<id>/history` | Actual recorded column arrays |
| `GET /api/runs/<id>/animation` | Compressed actual field frames |
| `GET /api/references` | Four preserved analytical reference cases |

The progress route reads preserved files; polling it does not start a solver,
advance a case or modify its input. Raw previews include available
`starter.log`, `engine.log`, their stderr logs, converter diagnostics and the
available native Starter/Engine `.out` files.
Lifecycle records are saved in `run/events.jsonl` alongside `status.json` and
the pipeline artifacts. The artifact links expose only the allowed files and
do not provide a general filesystem browser.

The service binds to loopback, checks local host/origin, and serves result files
through a fixed artifact list. It is intended for a local researcher session.
No GitHub, publishing or remote account operations run from the website.


## Experiment journal and 20-trial studies

An iterative study follows this order inside one chat:

1. The agent creates a bounded study with an explicit objective, baseline,
   allowed design values, response constraints, numerical-quality policy and
   compute budgets. Review it, or select **Run within limits** before sending.
2. The unchanged baseline runs first. Each trial receives a unique name containing
   the study name, short campaign ID and trial number. It is a normal saved run
   with native logs, inputs, histories, deformation frames and reports.
3. Its measured summary, all recorded metrics/checks and an inline recorded
   force-time preview appear in the chat's Experiment journal. Preview samples
   are labelled; reported statistics use all recorded rows. Unknown outputs
   remain unavailable. Solver-worker time is shown separately from review time.
4. The selected LLM receives the current inputs, actual results and numerical
   checks, previous objective/constraint measurements, the measured incumbent,
   mechanical interpretation guide and up to eight approved untested designs.
   It supplies a concise public review, observations, a next-option selection,
   the reason for that selection, a hypothesis about its outcome and uncertainties.
   These are public decision summaries, not access to private model reasoning.
5. The controller validates the selected option, checks workload and budgets
   again, records exactly what changed, then starts the next trial. The model
   cannot change loading, resolution or other pinned inputs, invent measured
   scores, repeat an evaluated design, override quality rules or increase limits.
   A failed/unavailable model review uses a clearly labelled deterministic
   controller fallback; its error stays in the journal.
6. Repeat until the target is reached, the run/time cap or patience is exhausted,
   the approved grid is exhausted, or you pause/cancel. The last run also receives
   a review and the real stop reason is retained. Improvement on every individual
   trial is not guaranteed; the best eligible measured design is retained.

The model/effort selection and original task are captured with the study.
Each review keeps its exact supplied evidence, model selection, timestamps,
usage, input-context hash and accepted next decision. Durable JSON records live
under `runs/web/_agent/campaigns/<id>.json`; chat messages link to the campaign.
`read_campaign` also exposes the public reviews and decisions for later chat
questions. Original solver data remains under each saved run directory.

Use **Download journal (Markdown)** for a readable professor-facing chronology,
or **Download full evidence (JSON)** for the full record plus conversation.
Exports can be made while running and accurately describe that partial state.
Open the same chat after reload to see all retained trials, plots, reviews and
links again. A server restart marks active work interrupted; review it before
resuming. Run IDs and committed submissions prevent duplicate simulations.

For a small 20-trial operational demo on the GPU server, open
**http://localhost:8876/agent**, choose **Qwen3.5 35B-A3B**, **Auto**, **Chat**,
then **Auto run / Run within limits**. In **Limits**, set maximum simulations to
20, seconds per simulation to 180 and total active seconds to 1800. The run cap
includes the baseline, and the total time budget includes model reviews. Keep
node/triangle caps sufficient for the quick example (236 nodes, 368 triangles).
Paste:

```text
Start a bounded iterative study using gyroid_quick_impact as the unchanged
baseline. Minimise peak_contact_force_n. Vary only
specimen.shell_wall_thickness_mm over
[0.40,0.42,0.44,0.46,0.48,0.50,0.52,0.54,0.56,0.58,
 0.60,0.62,0.64,0.66,0.68,0.70,0.72,0.74,0.76,0.78].

Keep maximum_compression_mm <= 0.30 as an assumed demo constraint, not a
validated safety limit. Use allow_incomplete as an explicitly exploratory
numerical-quality policy; failed checks must never qualify. Keep all other
physical inputs, loading, resolution and solver settings fixed.

Run up to 20 simulations within my selected limits. Do not set an early
objective target. After each run show its measured results, numerical checks,
public agent review, selected input changes and reason in the experiment
journal. Preserve every run and decision, retain the best eligible tested
design and report the actual stop reason. Do not claim fracture safety or
experimental validation. Do not browse.
```

Use a selected `target_value` instead when you want the study to stop as soon
as an eligible tested design reaches a specific goal. Large research meshes
need budgets based on their measured runtime, not the quick demo's limits.
The 6-sample quick geometry demonstrates operation and is not a converged
research study.

Verification on 19 October 2026 included a 20-trial controlled worker test,
cancellation during review, enforced targets/time budgets, invalid-choice
fallbacks and reload/export checks. A separate real three-trial server study
(`53ebd796f425`) used eight CPU solver threads and Qwen GPU reviews. It tested
0.50, 0.45 and 0.55 mm walls with measured peak forces 103.5075, 93.36235 and
113.1949 N. The best eligible provisional case was the 0.45 mm wall. All three
runs, all three model reviews, plots, automatic saved-run refresh, exports and
mobile layout were checked. These operational observations do not establish
experimental accuracy. Evidence is in `results/agent_journal_20261019/`.


## Queue follow-up prompts

Keep typing while the agent responds and click the **+** send button (or
Ctrl+Enter) to queue another prompt. The queue has no fixed message-count cap.
Expand **queued** above the input to inspect waiting prompts, remove an item,
or clear all waiting prompts. Conversations run one response at a time;
other conversations wait when both response slots are occupied.

Each prompt captures its model and effort, mode, selected run, imported files,
and simulation execution policy and budgets when sent. It sees earlier replies
when its turn starts; future queued questions are not sent early to the model.
Saved run data and project memory are read when the prompt starts, so they can
include newly completed results. Prompt order is preserved across page refresh
or browser disconnect. A server restart preserves waiting prompts in a paused
state; **Resume queue** starts them again. Stopping a response or a model error
also pauses follow-ups. Clearing waiting prompts does not stop the active reply
or an already running simulation; use their separate Stop controls.

This is a reply queue. A study's simulations can continue after its initiating
reply finishes. Follow-up questions can inspect that live study, but are not
implicitly delayed until all its simulations finish.


## Historical multi-parameter agent studies

Both local Qwen and Gemini chat can plan/start searches over up to nine independent
physical design controls with `variables_json`. Single-variable prompts using
`design_field` and `values_json` still work. Use one form, not both.

For a fixed PLA study, eight possible geometry controls are:

| Design control | Approved path |
| --- | --- |
| Shell thickness (or target relative density) | `specimen.shell_wall_thickness_mm` (or `specimen.relative_density`) |
| Topology | `specimen.topology` |
| X cell count | `specimen.cells_per_axis.0` |
| Y cell count | `specimen.cells_per_axis.1` |
| Z cell count | `specimen.cells_per_axis.2` |
| X specimen size (mm), if resizing permitted | `specimen.dimensions_mm.0` |
| Y specimen size (mm), if resizing permitted | `specimen.dimensions_mm.1` |
| Z specimen size (mm), if resizing permitted | `specimen.dimensions_mm.2` |

Each axis maps into the actual saved `[X,Y,Z]` cell or dimension vector; axes are independent. User-pinned geometry fields must be omitted from the search domain.
Changing physical cell counts changes the geometry and resulting mesh counts,
but cannot change approved sampling settings. Every trial is checked against
the node, triangle, output and time caps before native execution. A catalogue
material search may use `material.id` as a ninth control only when material variation is requested and the manufacturing method supports the material.
Never tune assumed elastic/plastic constants to manufacture a better design.

Thickness and density are alternative wall definitions and cannot both vary.
Full `specimen.cells_per_axis` or `specimen.dimensions_mm` vectors cannot be
combined with their respective individual axes. Each control needs 2-20 unique allowed values including its
baseline value. The joint domain is limited to 5,000 combinations, with at most
20 actual evaluations. A missing objective still requires user clarification;
the user may delegate design-domain choices to the agent.

The initial tool accepts, for example:

```json
{"variables_json":"[{\"path\":\"specimen.shell_wall_thickness_mm\",\"values\":[0.4,0.5]},{\"path\":\"specimen.topology\",\"values\":[\"gyroid\",\"diamond\"]}]"}
```

`constraints_json` can encode multiple supported metric constraints such as
`[{"metric":"maximum_compression_mm","op":"<=","value":0.5}]`.
Campaign approval fixes this domain, objectives, constraints and limits.

After every result, the selected model receives all previous evaluated design
values, measured objective/constraint results, current checks and approved
bounds. It can select a nearby suggested design, or propose a complete map in
`next_design_values_json` choosing any untested combination inside that domain.
Several controls may change simultaneously. The controller reconstructs and
validates the native request; it rejects unknown/missing paths, changed pinned
inputs, repeated combinations and out-of-domain values. Invalid/unavailable
model reviews produce a labelled controller fallback, never invented evidence.

These are CAD/part design controls, not slicer-process optimisation. Layer height, nozzle diameter, infill, print orientation, print temperatures and process-dependent anisotropy are not represented by a calibrated process model here and are not offered as optimisation variables. Geometry and finite-element checks do not establish slicer feasibility; minimum feature sizes and build envelope should be supplied by the user and checked on the exported geometry.

The chat journal displays each individual X/Y/Z change, measured results,
public rationale, failed/incomplete checks, best eligible tested design and
actual stop reason. Markdown/JSON exports retain full inputs and decisions.
A joint change is a design hypothesis; it does not identify the causal effect
of each parameter separately, guarantee improvement, or establish convergence.


Local per-trial reviews use [Ollama schema-constrained JSON](https://docs.ollama.com/capabilities/structured-outputs), rather than its XML function-call parser. Every field and proposed design is still validated before execution. Normal chat tool calls and streaming remain unchanged. Suggested designs include joint moves across different numbers of controls; the model can also propose any complete untested combination within the approved domain.
