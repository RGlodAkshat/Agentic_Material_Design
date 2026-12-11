<div align="center">

# Agentic Material Design

### An Agentic AI Framework for Autonomous Computational Experimentation

An AI agent that plans engineering experiments, runs real simulations,<br>
reads the measured results, and decides what to investigate next.

**Akshat Kumar · Dual Degree Project · IIT Bombay**<br>
Supervised by **Prof. Alankar Alankar**, Department of Mechanical Engineering

![Python](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)
![Solver](https://img.shields.io/badge/FEM-OpenCourant-007F83)
![Research](https://img.shields.io/badge/Status-research_prototype-B8860B)

**[Read the report](reports/ddp_report/DDP_Project_Report_Akshat_Kumar.pdf)** ·
**[View the presentation](reports/ddp_report/presentation/DDP_Project_Presentation_Akshat_Kumar.pdf)** ·
**[Run it locally](#run-it-locally)** ·
**[Explore the results](#a-real-investigation-ten-impact-simulations)**

</div>

![Three simulated lattice designs: Gyroid baseline, Diamond candidate and Primitive Run 9, with their recorded mesh counts](reports/ddp_report/figures/designs.png)

*Actual specimen meshes from the recorded investigation. These repeating, curved-sheet lattices are called triply periodic minimal surface (TPMS) structures.*

## What is this project?

Designing a protective insert means making trade-offs: transmit less impact force, limit how far it compresses, and keep its mass low. Testing a design usually means choosing a geometry, preparing a mesh, running a solver and interpreting the outputs—then repeating the process.

This project connects those steps to a language-model agent. You give it an objective, fixed conditions and a simulation allowance. The agent uses tools to inspect evidence, propose complete experiments, run finite-element analysis (FEM), compare measurements and choose the next experiment. Its requests, public decision notes, inputs, logs and results remain available for review.

**The first working application is computational materials design:** compression and equivalent drop-impact tests on Gyroid, Diamond and Primitive lattices. The broader aim is an agent framework for computational investigations; other scientific domains would require additional tools and validation.

> **Research scope:** this is a simulation research prototype. The PLA material is uncalibrated, and the model does not include validated damage or fracture. Successful execution and favourable curves do not establish physical safety or experimental accuracy.

## How an investigation works

![Agent architecture: user brief, Qwen decisions, tool dispatch, admission and mesh audit, native CPU FEM, and persistent evidence feeding the next decision](reports/ddp_report/figures/architecture.png)

1. **Define the question.** Set the objective, constraints, fixed material/loading and allowed compute.
2. **Plan with tools.** The agent reads references and previous experiments, previews a configuration and validates its mesh.
3. **Run real physics.** A supervisor checks the request before submitting it to the native OpenCourant CPU solver.
4. **Read the evidence.** The pipeline extracts force, displacement, energy and actual deformation frames.
5. **Choose the next step.** The agent compares outcomes, updates its notebook and proposes another experiment or finishes. Errors are recorded; no replacement design is silently chosen when the model fails.

### What you can do

| Capability | What the workspace provides |
| --- | --- |
| **Manual simulations** | Guided geometry, material, loading, contact and integration setup; mesh preparation and native solver execution. |
| **Agent-led studies** | Local Qwen or optional Gemini chooses experiments through tools within the permissions and limits you approve. |
| **Evidence inspection** | Interactive 3D deformation/stress playback, force/displacement and energy plots, numerical checks and downloadable histories. |
| **Persistent research** | Saved chats, imported files, editable Markdown memory, study notebooks and experiment journals. |
| **Execution controls** | Mesh preflight, material/count/resource checks, progress, terminal logs and separate response/study cancellation. |
| **Printing geometry** | On-demand STL/3MF ZIP packages with previews, provenance and manufacturing checks. Slicing and trial printing remain separate. |
| **Independent review** | Offline HTML run reports, frozen study data, source hashes and the project report/presentation. |

<details>
<summary><strong>See the current results interface</strong></summary>

![Completed quick Gyroid impact simulation with real deformation playback and measured response metrics](docs/images/results-preview.png)

This screenshot is the small **quick impact setup check**, not the 50 mm optimisation study below. Its recorded 103.51 N peak belongs to that smaller test. The website also has separate setup, agent, archive, response, energy and numerical-check views.

</details>

## A real investigation: ten impact simulations

**Question:** can the agent reduce peak transmitted contact force while keeping maximum compression at or below **2.5 mm** and specimen mass at or below **50 g**?

The recorded study used **Qwen3.5 35B-A3B through Ollama** and the native CPU solver with 16 configured threads. The 50 × 50 × 50 mm envelope, assumed PLA material, 1 kg impactor, 100 mm equivalent drop height and 6 ms observation window stayed fixed. The agent varied topology, cell counts, wall thickness and phase offsets.

| Recorded outcome | Value |
| --- | --- |
| **Peak-force reduction from baseline to Run 9** | **83.99%** |
| Completed simulations | **10 of 13 allowed** |
| Best tested feasible candidate | **Run 9 · Primitive · 2 × 2 × 2 cells · 0.6 mm walls** |
| Full recorded study elapsed time | **84.64 minutes** |

### Baseline versus best tested candidate

| Measurement | Run 1 · Gyroid baseline | Run 9 · Primitive |
| --- | ---: | ---: |
| Peak contact force | 5,310.00 N | **850.02 N** |
| Maximum compression | 0.3771 mm | 1.8610 mm |
| Estimated specimen mass | 45.221 g | **8.810 g** |
| Specimen nodes / shell triangles | 16,554 / 31,644 | 3,936 / 7,264 |

![Measured force versus time and force versus compression for the Gyroid baseline and the best tested Primitive candidate](reports/ddp_report/figures/force_response.png)

*These curves come from saved solver histories. The overall improvement includes changes in topology, thickness, cell count and mass; it is not an equal-mass comparison or proof of a global optimum.*

<details>
<summary><strong>All ten completed runs</strong></summary>

| Run | Topology | Cells per axis | Wall (mm) | Peak force (N) | Compression (mm) | Mass (g) |
| ---: | --- | --- | ---: | ---: | ---: | ---: |
| 1 | Gyroid | 3 × 3 × 3 | 1.554 | 5,310.00 | 0.3771 | 45.221 |
| 2 | Diamond | 2 × 2 × 2 | 1.000 | 4,228.13 | 0.4683 | 24.301 |
| 3 | Primitive | 2 × 2 × 2 | 1.000 | 1,534.63 | 1.2113 | 14.683 |
| 4 | Primitive | 2 × 2 × 2 | 1.200 | 1,802.78 | 1.0501 | 17.619 |
| 5 | Primitive | 2 × 2 × 2 | 0.600 | 862.34 | 1.8296 | 8.810 |
| 6 | Primitive | 3 × 3 × 3 | 0.600 | 1,591.49 | 1.1709 | 13.214 |
| 7 | Diamond | 3 × 3 × 3 | 0.600 | 4,115.49 | 0.4866 | 21.868 |
| 8 | Primitive | 2 × 2 × 2 | 0.600 | 1,107.11 | 1.6276 | 8.807 |
| **9** | **Primitive** | **2 × 2 × 2** | **0.600** | **850.02** | **1.8610** | **8.810** |
| 10 | Primitive | 2 × 2 × 2 | 0.600 | 1,078.91 | 1.6740 | 8.812 |

Runs 1–7 used phase [0.2, 0.4, 1.0] rad. Runs 8, 9 and 10 used [0, 0, 0], [1, 1, 1] and [0.5, 0.5, 0.5] rad respectively. Displayed thickness is rounded; exact inputs remain in the evidence.

</details>

All ten completed runs passed the available internal consistency checks, but **convergence evidence was unavailable**, so their numerical status remains `checks_incomplete`. Three later mesh proposals failed preparation, and the study paused after exhausting a decision-action budget. It did not complete all thirteen allowed simulations.

Read the [13-page report](reports/ddp_report/DDP_Project_Report_Akshat_Kumar.pdf), [34-slide presentation](reports/ddp_report/presentation/DDP_Project_Presentation_Akshat_Kumar.pdf), [frozen study snapshot](web/guides/experiment-1/snapshot.json) and [evidence audit](reports/ddp_report/evidence_audit.md) for the full context. Once the app is running, `/guide/experiments` presents the study with plots and evidence downloads.

## Run it locally

**You do not need access to the IITB server.** Run your own copy on Windows or Linux. Manual simulations do not require an LLM, API key, GPU, Node.js or Abaqus.

| Requirement | Purpose |
| --- | --- |
| Git and 64-bit Python **3.13** | Clone the project and create its Python environment. |
| Windows x86-64 or Linux x86-64 | Native solver workflow; both platforms are covered by the CI workflow. |
| Internet for initial setup | Download Python packages and the pinned, checksum-verified solver. Local simulation then works offline. |
| A browser with WebGL | Display specimen meshes and recorded deformation. |
| Optional model runtime | Enable agent chat; local Qwen uses Ollama, while Gemini requires your own Vertex configuration. |

### Windows · PowerShell

```powershell
git clone https://github.com/RGlodAkshat/Agentic_Material_Design.git
cd Agentic_Material_Design
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup_windows.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start_windows.ps1 -Threads 1
```

Setup creates `.venv`, installs the pinned numerical packages and downloads OpenCourant into `.tools/OpenCourant`. One solver thread is a starting point for the tiny demo cases; benchmark larger meshes separately. The launcher defaults to four threads when `-Threads` is omitted.

### Linux · Bash

Install Git, Python 3.13 and its venv support through your operating system first, then:

```bash
git clone https://github.com/RGlodAkshat/Agentic_Material_Design.git
cd Agentic_Material_Design
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements-local.txt
.venv/bin/python -m local_sim setup
.venv/bin/python -m local_sim.web --threads 1
```

**Open http://localhost:8765** for the workspace, or **http://localhost:8765/agent** for chat. Keep the terminal open while using the app. Ctrl+C shuts down the website after allowing an active simulation worker to finish.

To start again, run only the Windows startup command or the final Linux command. New runs are saved in `runs/web/`. Use one website process per saved-job directory.

<details>
<summary><strong>Browse results without installing the solver, or use macOS</strong></summary>

On Windows, add `-SkipSolver` to the setup helper. On Linux, omit `python -m local_sim setup`. The website still supports included saved results, input validation and mesh preparation; new physics solves require the native solver.

macOS can serve the website, but solver execution requires a configured Linux ARM64 VM with the project and solver mounted. It is not a native macOS solver installation. See the [Mac workflow](docs/local_website.md#start-on-mac).

</details>

### Try your first simulation

1. Open **New simulation** and select **Gyroid quick impact** as the starting example.
2. Follow the six setup steps to **Review & run**. Inspect the preflight counts: **236 specimen nodes and 368 shell triangles**.
3. Select **Run simulation**. Watch progress or open **Show terminal** for solver logs.
4. Inspect deformation playback, mechanical-response curves, energy and numerical checks. Download the histories or reopen the run from the archive.
5. Try **Gyroid quick compression** to exercise the other loading procedure.

These are small workflow checks, not converged research models. To inspect the main ten-run investigation without launching another study, open **Research handbook → Experiments and results**.

### Enable the agent · optional

The evaluated study used **Qwen3.5 35B-A3B** on a GPU workstation. The Windows local setup uses **Qwen3.5 4B (Q4_K_M)** as a smaller alternative; running that model does not reproduce the larger model's decisions automatically.

**Windows: install local Qwen once**

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup_local_llm.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start_windows.ps1 -Restart -Threads 1
```

The helper installs/verifies Ollama, pulls the model and checks a real tool-call round trip. No cloud API key is required. See [local model setup](docs/local_llm.md) for download sizes and troubleshooting.

**Linux: use an installed Ollama runtime**

In one terminal, run `ollama serve` if it is not already running. In another terminal:

```bash
ollama pull qwen3.5:4b-q4_K_M
export LLM_PROVIDER=ollama
export OLLAMA_BASE_URL=http://127.0.0.1:11434
export OLLAMA_MODEL=qwen3.5:4b-q4_K_M
export OLLAMA_CONTEXT_LENGTH=16384
export OLLAMA_TIMEOUT_SECONDS=180
.venv/bin/python -m local_sim.web --threads 1
```

Stop the earlier website instance before starting it with these settings. Keep Ollama on loopback. For a suitably provisioned GPU server, `qwen3.5:35b` with a 32,768-token context is the evaluated configuration; the [server setup guide](docs/server_setup.md) documents that installation and its tmux launcher. The 35B model needs substantially more memory than the 4B model.

In **Agent**, select the available local model. First attach a saved run and ask:

> Read the attached run. Plot contact force against time, report the measured peak force and maximum compression, and explain the numerical checks. Do not start another simulation.

To run an investigation, choose **Run within limits**, set a small **Maximum simulations** value such as **3**, and describe the objective and fixed inputs. **Review before running** instead keeps proposed work pending approval. Local Qwen does not perform web research or silently fall back to a cloud model.

<details>
<summary><strong>Gemini through Vertex AI · optional cloud provider</strong></summary>

This path requires your own Google Cloud project, enabled Vertex access, an available model and billing/quota permissions. Cloud usage may incur charges.

1. Install `requirements-llm.txt` using your `.venv` Python.
2. Copy `.env.example` to `.env` and configure your project, region and model. Set `LLM_PROVIDER=gemini` for the cloud default.
3. With Google Cloud CLI installed, configure Application Default Credentials:

   ```bash
   gcloud auth application-default login
   gcloud auth application-default set-quota-project YOUR_PROJECT_ID
   ```

4. Run `scripts/check_llm_access.py` using your `.venv` Python to test the configured model. On Windows, `scripts/login_vertex_adc.ps1` combines sign-in and the access check.
5. Start/restart the website and choose the configured model in Agent. Search-grounded research is available only through a provider that supports it.

Keep `.env` and credential files local; they are excluded from Git. Model availability is checked against your configuration, not guaranteed by a model name in the interface.

</details>

## Use the pipeline from the terminal

From the repository root on Linux, after installing the solver:

```bash
.venv/bin/python -m local_sim validate params/local_simulation/gyroid_quick_impact.json
.venv/bin/python -m local_sim run --config params/local_simulation/gyroid_quick_impact.json --output runs/my_first_impact --solver-root .tools/OpenCourant --threads 1
```

On Windows, replace `.venv/bin/python` with `.\.venv\Scripts\python.exe`. Always choose a new output directory for a new run. A completed run preserves:

```text
request.json      Original inputs       execution.json    Solver build, hashes and exit codes
case.json         Resolved inputs       history.csv       Recorded response histories
mesh.json         Specimen mesh         summary.json      Metrics and numerical checks
starter.log       Input-stage output    animation.json.gz Actual deformation/stress frames
engine.log        Solver output         report.html       Standalone interactive report
```

Use `python -m local_sim --help` for preparation, solving, reference benchmarks, status and report commands. Printing exports are available from a prepared/completed run's **3D printing package** card; see the [printing guide](docs/printing_export.md) for geometry assumptions and Bambu Studio review.

## Verification and limitations

The [CI workflow](.github/workflows/local-simulation.yml) defines Windows/Linux unit checks, pinned solver installation, analytical compression/impact benchmarks and a small Gyroid integration solve. Tests cover geometry, units, extraction, storage, cancellation, HTTP boundaries, agent permissions and printing exports.

To run the unit suite on Linux:

```bash
.venv/bin/python -m pip check
.venv/bin/python -m unittest discover -s tests -v
```

On Windows:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\test_windows.ps1
```

Append `-WithSolver` to the Windows command to execute four analytical reference cases plus fresh quick impact and compression runs. This starts real compute; the normal unit suite uses controlled fixtures/mocks instead of a live LLM or native FEM solve. To check local inference separately, run `scripts/test_local_llm.py` with your `.venv` Python.

**What remains unproven:**

- **Physical accuracy:** printed PLA calibration, experimental impact/compression comparisons, print anisotropy, damage and fracture remain future work.
- **Convergence:** internal checks are distinct from mesh/time-step convergence. The ten-run study has no convergence evidence.
- **Optimisation reliability:** one recorded study does not establish superiority over experts, random search or conventional optimisers. The model made inaccurate estimates and paused before using its full simulation allowance.
- **Manufacturability:** STL/3MF export is geometry preparation; slicer review, trial printing and mechanical testing are still required.
- **Hosting:** the app currently accepts localhost traffic and uses a shared workspace. Public hosting and access control require additional deployment work; a GitHub clone does not include access to the research server.

## Explore the repository

| Path | Start here for |
| --- | --- |
| [`local_sim/`](local_sim) | Agent orchestration, geometry, FEM decks, solver execution, extraction and evidence storage. |
| [`web/`](web) | Browser UI, WebGL viewer, plots, streaming chat and frozen experiment handbook. |
| [`params/local_simulation/`](params/local_simulation) | Editable impact/compression examples. |
| [`tests/`](tests) | Unit, HTTP and failure-path checks. |
| [`scripts/`](scripts) | Setup, startup, model checks and publication helpers. |
| [`reports/ddp_report/`](reports/ddp_report) | Detailed report, editable LaTeX, audited data, figures and presentation. |
| [`results/`](results) | Curated reference runs, verification records and historical evidence. |
| [`docs/`](docs) | Installation, mechanics, agent workflow and manufacturing guides. |
| [`legacy/`](legacy) | Earlier Abaqus workflow, kept as historical context. |

The active application is `local_sim`; root-level Abaqus scripts are a separate historical workflow and require a licensed Abaqus installation. `.venv/`, downloaded tools, new runs and credentials are not committed.

### Documentation and project files

| Resource | Contents |
| --- | --- |
| [Project report](reports/ddp_report/DDP_Project_Report_Akshat_Kumar.pdf) | 13 pages covering motivation, architecture, FEM, the ten-run study and limitations. |
| [Presentation PDF](reports/ddp_report/presentation/DDP_Project_Presentation_Akshat_Kumar.pdf) · [editable PowerPoint](reports/ddp_report/presentation/DDP_Project_Presentation_Akshat_Kumar.pptx) | 34 slides; results on slides 26–30, with presenter notes in the PPTX. |
| [Report build guide](reports/ddp_report/README.md) · [presentation build guide](reports/ddp_report/presentation/README.md) | Rebuild the documents from their source and frozen evidence. |
| [Codebase guide](docs/codebase_guide.md) | Follow a simulation through the Python and browser layers. |
| [Windows setup](docs/windows_setup.md) · [website guide](docs/local_website.md) | Installation, controls and detailed workflows. |
| [Agent investigation](docs/agent_investigation.md) · [mechanical reference](docs/agent_mechanics.md) | Tool semantics, study rules and interpretation guidance. |
| [Verification study](docs/validation_study.md) · [server comparison](results/server_comparison_20261018/README.md) | Separate analytical/literature comparisons and their scope. |

---

**Built by [Akshat Kumar](https://github.com/RGlodAkshat)** as a Dual Degree Project at IIT Bombay, under the supervision of **Prof. Alankar Alankar**. The framework connects pretrained model services and scientific Python tools to the external OpenCourant solver; it does not train its own language model or implement a new FEM engine.
