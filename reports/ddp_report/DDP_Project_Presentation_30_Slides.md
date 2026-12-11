# 01 · An Agentic AI Framework for Autonomous Computational Experimentation

**DDP Project — 1 | Indian Institute of Technology Bombay**

**Akshat Kumar · 22B4513**
Department of Mechanical Engineering
Supervisor: **Prof. Alankar Alankar**

**Project aim:** An AI agent that independently investigates mechanical-engineering problems.

**Visual direction:** A clean cover with one short project-aim subtitle. Place the official, unmodified IIT Bombay logo/wordmark on a white panel, with the project title, author and supervisor. Retain the undeformed TPMS specimen as a project image. No motivation, workflow, experiment results or body paragraphs on the cover.

---

# 02 · An Agent That Pursues an Engineering Problem

**Give it an engineering problem. Let it investigate independently.**

The aim is to build an AI agent that can pursue a user-defined mechanical-engineering problem. It should plan and conduct computational experiments, study the evidence and choose what to investigate next towards the goal.

The user provides the objective and constraints. The agent uses the available engineering tools to investigate the problem and adapt its experiment choices as evidence becomes available.

**Personal motivation, briefly:** I am interested in AI agents and wanted to combine that interest with mechanical engineering.

**Visual direction:** Make autonomous engineering investigation the main message. Retain the AI-agents and mechanical-engineering panels. Keep personal motivation to one short footer line. Leave detailed tool workflows and study outcomes to later slides.

---

# 03 · User Story: Protect a Delicate Instrument During Transport

**A practical need**

Imagine transporting a delicate laboratory instrument inside a protective case. We need a lightweight insert that cushions an impact, fits inside the available space and does not compress too far.

> “I need a light, compact insert that cushions a drop without compressing too far.”

**Why lower the force peak?**

A stiff insert can stop motion abruptly and produce a large force spike. A more compliant lattice can spread the impact over greater time and deformation. The design challenge is to reduce the peak while keeping compression and mass within the chosen limits.

**The design task**

Design a PLA lattice cushion inside a 50 × 50 × 50 mm envelope. Minimise peak contact force in the prescribed impact test, with maximum compression no greater than 2.5 mm and specimen mass no greater than 50 g.

These are the selected study requirements. The transport-case story illustrates a possible application; it is not a completed product test or certification.

**Visual direction:** Show a sectioned transport case, a generic measurement instrument and a cellular insert. Animate a small, exaggerated compression of the insert to explain its role. Label the visual as a concept illustration. Keep the agent workflow, unattended execution and measured study outcome for the later slides.

**Static fallback:** The PDF shows the undeformed instrument-and-insert illustration. The PowerPoint includes the illustrative compression GIF and subtle fades.

---

# 04 · Research and Industrial Context

**Three research directions inform the project:**

- **TPMS mechanics:** Maskery et al. studied polymer TPMS properties; Sychov et al. studied energy-absorbing PLA structures; Zhang et al. examined metallic TPMS sheet compression.
- **Tool-using LLMs:** ReAct describes a loop in which the model acts, receives an observation and chooses another action.
- **Autonomous science:** LLMatDesign and AtomAgents connect language models to materials calculations; Coscientist and A-Lab demonstrate automated scientific workflows.

**Industrial context:** nTop demonstrates automated lattice simulation/ranking; SIMULIA Isight connects engineering applications; Carbon’s adidas 4DFWD illustrates manufactured lattice cushioning.

**Our focus:** Connect an LLM’s experiment choices to executable FEM tools and preserve the full study record.

**Sources:** [Maskery](https://doi.org/10.1016/j.polymer.2017.11.049) · [Sychov](https://doi.org/10.1016/j.actaastro.2017.12.034) · [Zhang](https://doi.org/10.1016/j.addma.2018.08.007) · [ReAct](https://arxiv.org/abs/2210.03629) · [LLMatDesign](https://arxiv.org/abs/2406.13163) · [AtomAgents](https://doi.org/10.1073/pnas.2414074122) · [Coscientist](https://doi.org/10.1038/s41586-023-06792-0) · [A-Lab](https://doi.org/10.1038/s41586-023-06734-w)

**Visual direction:** Three columns: “Structures”, “Agents”, “Automated research”; connect them to the present framework. Keep references in a small footer.

---

# 05 · Project Objectives and Scope

1. Translate a user’s engineering goal into a sequence of computational experiments.
2. Let the agent select multiple supported geometric parameters together.
3. Execute real simulations and return measured results to the model.
4. Provide tools for inspection, diagnosis, comparison and plotting.
5. Retain memory, research notes, exact inputs, outcomes and decision history.
6. Enforce the approved simulation count, material and resource boundaries.
7. Present the entire investigation through a browser-based research workspace.

**Implemented application domain:** Gyroid, Diamond and Primitive shell lattices under impact and compression, with supported catalogue or custom material inputs selected for a study.

**Visual direction:** Seven compact capability cards surrounding a central “Autonomous investigation” heading.

---

# 06 · What We Built: An Integrated Research Workspace

| Layer | Main responsibility |
|---|---|
| Browser interface | Chat, input wizard, attached files/runs, live study cards and inline plots |
| LLM integration | Local model selection, generation settings and streamed public responses |
| Agent tool interface | Checked arguments and structured tool results |
| Investigation worker | Sequential execution, state updates, pause/cancel and persistent records |
| Simulation pipeline | Geometry, mesh audit, solver decks, native execution and extraction |
| Evidence and guidance | Saved runs, numerical checks, Markdown references, notebook and memory |

**Custom implementation:** Python orchestration, tools, geometry preparation, input generation, analysis, records and web interface.

**External foundations:** Qwen, Ollama, OpenCourant and scientific Python libraries.

**Visual direction:** A six-layer stack with clear ownership labels for custom code and external software.

---

# 07 · System Architecture: How Everything Connects

**Main path:**

**User brief → Browser → Python agent → Ollama/Qwen → Tool dispatcher → Mesh checks → OpenCourant → Saved results → Agent**

- The browser supplies the task, attachments and execution permission.
- Qwen reads the task and evidence, selects a tool and supplies its arguments.
- Python validates and dispatches the requested action.
- Accepted experiment requests enter the background simulation worker.
- The solver produces histories, metrics, checks and logs.
- Saved evidence and notebook entries feed the next model decision.

**Use existing figure:** `figures/architecture.png` or `figures/architecture.pdf`.

**Visual direction:** Make this architecture diagram the main content. Reveal the request path first, then the result-feedback path.

---

# 08 · Server Infrastructure and Compute Allocation

**Recorded Linux workstation:**

| Component | Configuration |
|---|---|
| Operating system | Ubuntu 24.04 LTS, x86-64 |
| Processors | 2 × AMD EPYC 9335, 32 physical cores per socket |
| Total CPU capacity | 64 physical cores / 128 logical CPUs |
| Memory | Approximately 251 GiB usable RAM, previously inspected |
| GPUs | 2 × NVIDIA RTX PRO 5000, approximately 48 GiB each, previously inspected |
| Study solver allocation | 16 configured CPU threads per native simulation |
| LLM allocation | GPU-backed Ollama; launcher selects GPU 0 by default |

- FEM calculations run on the CPU; model inference runs on the GPU.
- One candidate simulation executes at a time within the investigation.
- These specifications describe the inspected deployment; availability depends on other workstation activity.

**Evidence:** `results/server_comparison_20261018/hardware.json` records CPU topology; deployment notes record the local-model setup. RAM/GPU values reflect the earlier workstation inspection.

**Visual direction:** Two hardware lanes: “GPU → LLM decisions” and “CPU → FEM calculations”.

---

# 09 · How the Website Runs Remotely

1. The server hosts the Python website on loopback port **8765**.
2. Ollama serves the local model privately on port **11434**.
3. Separate `tmux` sessions keep the website and LLM service running after SSH logout.
4. An SSH tunnel forwards the website to laptop port **8876**.
5. The laptop browser displays chat, progress, graphs and deformation animations.
6. Simulation execution and study records remain on the server when the laptop disconnects.

**Server startup:** `bash ~/Agentic_Material_Design/scripts/start_server.sh`

**Laptop address after connecting the tunnel:** `http://localhost:8876/agent`

**Visual direction:** Laptop → SSH tunnel → server diagram. Put the web app, Ollama, CPU solver and saved jobs inside the server boundary.

---

# 10 · The LLM: Qwen3.5-35B-A3B

| Property | Recorded setup |
|---|---|
| Model | Qwen3.5-35B-A3B |
| Architecture | Mixture-of-Experts, or MoE |
| Total parameters | Approximately 35 billion |
| Active parameters | Approximately 3 billion per token |
| Weight format | Q4_K_M quantisation |
| Serving software | Ollama, model tag `qwen3.5:35b` |
| Application context | 32,768 tokens |
| Execution | Server GPU |

- An MoE model activates selected expert networks for each token.
- Q4_K_M stores weights at reduced precision to reduce memory requirements.
- The model interprets the brief, requests tools, forms hypotheses and explains results.
- Direct and extended-reasoning settings are available; public answer text streams to chat.

**Source:** [Official Qwen model card](https://huggingface.co/Qwen/Qwen3.5-35B-A3B). Quantisation/context values come from the recorded deployment.

**Visual direction:** Model specification card plus a simple “selected experts” graphic.

---

# 11 · What the Agent Receives Before Each Decision

The application constructs a structured context containing:

- **Task:** original user request, objective and study instructions.
- **Limits:** approved budgets, launched-run count and whether another launch is available.
- **Configurations:** baseline request and current experiment request.
- **Evidence:** current run ID, measured result, history preview and diagnostics.
- **Study history:** compact trial table and mesh-validation ledger.
- **Recent problems:** current failure and the latest rejected attempts.
- **Research state:** notebook, attached-file identifiers and available reference topics.

**Why this matters:** Each decision receives a compact record of the investigation, including measured outcomes and remaining capacity.

**Implementation:** `local_sim/agent_study.py`, `AgentResearcher.context()`.

**Visual direction:** A central context packet with six labelled input streams. Show actual field names as small annotations.

---

# 12 · Knowledge, Memory and Notebook: Different Roles

| Source | Information it provides |
|---|---|
| `agent_mechanics.md` | Units, force, energy, stiffness, material assumptions and interpretation |
| `agent_geometry.md` | Topology, dimensions, cell counts, wall thickness and geometry constraints |
| `agent_impact.md` | Impact loading, contact response and interpretation of histories |
| `agent_investigation.md` | Experiment planning, comparable conditions and evidence-based iteration |
| `agent_failures.md` | Failure interpretation and recovery guidance |
| Project memory | Persistent user preferences shared across conversations |
| Study notebook | Evolving findings, hypotheses and next steps for one investigation |
| Experiment ledger | Authoritative requests, run IDs, results, checks and timings |

**Example knowledge:** “Lower peak force can be useful for cushioning when compression remains within the chosen limit.”

**Visual direction:** Four distinct shelves: references, preferences, research notes and measured evidence.

---

# 13 · The Data Retrieval and Context Pipeline

**Question → Select source → Read through a tool → Summarise/validate → Return structured data → Update context**

- Saved run IDs connect the agent to exact inputs, metrics, histories and logs.
- `read_reference(topic)` retrieves a selected Markdown guide and its content hash.
- `list_imports` and `read_import` expose uploaded text and parsed configurations.
- `read_history` returns requested recorded columns with bounded rows and summary information.
- Plot tools use saved histories to create inline chat charts and return numerical summaries.
- A concise notebook and trial table carry the findings into the next decision.
- Full exchanges remain saved while transient tool messages are bounded for the model’s context window.

**Current approach:** Explicit, tool-based retrieval from local files and records. A vector-search RAG knowledge base is planned future work.

**Visual direction:** A pipeline with branches for “Guides”, “Uploaded files”, “Saved runs” and “Notebook”, all feeding the context builder.

---

# 14 · Agent Tools: Inspect, Diagnose and Explain

| Tools | Typical purpose |
|---|---|
| `get_capabilities`, `get_example` | Discover supported inputs and retrieve an editable example |
| `list_runs`, `read_run` | Locate a saved simulation and inspect its actual settings/results |
| `list_experiments`, `read_experiment` | Review study iterations and their recorded states |
| `read_history`, `read_logs` | Retrieve time histories and native solver messages |
| `diagnose_run` | Explain numerical checks and recorded failures |
| `plot_history`, `plot_histories`, `compare_runs` | Create graphs and compare measured runs |
| `read_reference`, `read_memory` | Retrieve guidance and persistent preferences |
| `list_imports`, `read_import` | Inspect attached documents and configurations |

**Example request:** “Read Run 9, plot contact force against time, and explain the compression and numerical checks.”

**Visual direction:** Group the tools into evidence, knowledge and visualisation. Use one small force-history example beside the table.

---

# 15 · Agent Tools: Design and Execute the Next Experiment

| Tool | Input | Returned or saved output |
|---|---|---|
| `compare_configurations` | Complete proposed request | Exact changes, duplicates and relevant previous failures |
| `preview_configuration` | Proposed geometry/configuration | Node/triangle counts, output estimates and resource flags |
| `validate_mesh` | Complete proposed configuration | Full preparation audit, pass/fail and failure details |
| `propose_experiment` | Request, changes, reason, expected outcome and observations | Checked proposal; worker launches the accepted case |
| `write_notebook` | Compact Markdown findings | Updated persistent study notes |
| `study_report` | Study context | Factual results table and current study state |
| `finish_study` | Conclusion and optional measured best-run ID | Recorded finish decision |

**23 study tools in total**, including the inspection tools on the previous slide.

**Key distinction:** A preview supplies counts; full mesh validation checks geometry quality before admission to the solver.

**Visual direction:** A left-to-right sequence: compare → preview → audit → propose → execute → record.

---

# 16 · How the Agent Decides What to Do Next

1. Read the goal, current result, trial table and notebook.
2. Request additional information when a metric or failure needs explanation.
3. Form a hypothesis and identify the geometric changes to test.
4. Submit a complete request with its reason and expected outcome.
5. Receive validation feedback or an executed simulation result.
6. Keep, revise, investigate further or finish based on that evidence.

**Model response structure:** `tool` + `arguments_json` + public `message`.

**Division of responsibility:** The LLM chooses the candidate. The supervisor checks approved material and resource boundaries. OpenCourant computes the mechanical response.

**Use existing figure:** `figures/agent_decision_flow.png` or `.pdf`.

**Visual direction:** Use the flowchart with visible branches for evidence reading, proposal, validation failure and study completion.

---

# 17 · The Research Journal: What the User Can Inspect

- The chat shows the task, model responses, public decision notes and tool activity.
- Study cards display the active simulation, progress, engine ETA and stage.
- Terminal logs can be opened while the simulation runs.
- Each completed case becomes a saved run with its exact name, ID and configuration.
- Metrics and graphs remain attached to the investigation for later review.
- Notebook entries explain observations and the purpose of proposed changes.
- Pause and cancellation actions update the saved study state.
- Reconnecting to the server restores access to the recorded investigation.

**Saved evidence chain:** User task → model action → validated request → native job → history/metrics → next decision.

**Visual direction:** A vertical chat timeline: proposal card, progress card, force plot, result metrics and next proposal. Use a real interface screenshot when preparing the deck.

---

# 18 · The Design Space: What Is a TPMS Lattice?

- A lattice is a repeating architecture that combines solid walls with empty space.
- Our structures use connected curved sheets defined through periodic surface equations.
- The supported topologies are **Gyroid, Diamond and Primitive**.
- The overall dimensions are (L_x,L_y,L_z); repeat counts are (n_x,n_y,n_z).
- Cell pitch follows (a_x=L_x/n_x), with equivalent expressions for Y and Z.
- A 50 mm cube with three cells per axis contains 27 cells; each has a pitch of approximately 16.67 mm.
- With two cells per axis it contains eight cells, with a 25 mm pitch.
- Wall thickness and phase offsets control material amount and boundary cuts.

**Main design controls:** topology, cell counts, dimensions, wall thickness or target relative density, and phase offsets.

**Use existing figure:** `figures/designs.png` or `.pdf`.

**Visual direction:** Show the three topologies side by side and enlarge one repeating cell.

---

# 19 · Turning the Geometry into a Finite-Element Mesh

**Implicit surface → Sampling grid → Marching cubes → Projection/smoothing → Quality audit → Solver mesh**

- Samples per cell controls the resolution of the implicit-surface sampling grid.
- Marching cubes extracts surface vertices and triangular faces.
- The preparation code improves the surface representation and consistent orientation.
- Audits check connectivity, loading-face paths, triangle shape, small edges/areas and surface residual.
- The production FEM model uses **three-node DKT18 triangular thin-shell elements**.
- Each element uses **five through-thickness integration positions** and an assigned physical thickness.

| Quantity | Starting Gyroid | Best tested Run 9 |
|---|---:|---:|
| Samples per cell | 11 | 11 |
| Nodes | 16,554 | 3,936 |
| Shell triangles | 31,644 | 7,264 |

**Source:** [Shell formulation reference](https://2025.help.altair.com/2025/hwsolvers/rad/topics/solvers/rad/prop_type1_shell_starter_r.htm).

**Visual direction:** A magnified surface patch showing nodes, triangular elements and wall thickness.

---

# 20 · Material Model and Geometry–Mass Relationships

**Assumed PLA inputs for the recorded study:**

- Density: **1,240 kg/m³**.
- Young’s modulus: **3,000 MPa**.
- Poisson’s ratio: **0.36**.
- Isotropic elastic–plastic law: **`/MAT/LAW36 (PLAS_TAB)`**.
- Plastic strain/stress points: **(0, 52), (0.02, 55), (1, 55)**, with stress in MPa.

**Useful relationships:**


\[
m_s \approx \rho A_s t, \qquad \bar\rho \approx A_s t/V
\]

\[
D=\frac{Et^3}{12(1-\nu^2)}
\]

- Surface area and thickness determine the thin-sheet mass estimate.
- Plate bending rigidity scales with the cube of thickness, motivating thickness changes during the search.

**Source:** [LAW36 material reference](https://help.altair.com/hwsolvers/rad/topics/solvers/rad/mat_law36_plas_tab_starter_r.htm).

**Visual direction:** Material response curve beside thin/thick wall illustrations; highlight the (t^3) term.

---

# 21 · Solving the Impact: Explicit Finite-Element Dynamics

**Initial conditions:** A guided upper impactor moves toward the lattice, supported by a fixed lower plane.

\[
v_0=\sqrt{2gh},\qquad K_0=\tfrac12mv_0^2=mgh
\]

For **1 kg** and **100 mm equivalent drop height**:

- Initial velocity: approximately **1.4007 m/s**.
- Initial kinetic energy: approximately **0.981 J**.
- Initial gap: **0.5 mm**; simulated event: **6 ms**; gravity during the solve: **disabled**.

**Dynamics:** (M\ddot u=f_{ext}+f_{contact}-f_{int}-f_{damp}).

OpenCourant advances acceleration, velocity and displacement using explicit integration. The stable time step depends on element size, material response and contact; the study uses a **0.3 time-step scale**.

**Contact:** Platen friction 0.2; shell self-contact enabled with friction 0.2.

**Source:** [OpenCourant](https://github.com/OpenCourant/OpenCourant).

**Visual direction:** Annotated impactor–specimen–platen schematic and a three-step acceleration → velocity → displacement update.

---

# 22 · What the Solver Returns to the Agent

| Output | Meaning | Use in the investigation |
|---|---|---|
| Peak contact force | Largest upper-impactor contact force | Main objective in the case study |
| Maximum compression | Greatest gap-corrected compression | Checks available travel |
| Specimen mass | Estimated material mass | Checks the lightweight-design constraint |
| Force/time history | Contact evolution during the event | Shows peak timing and pulse shape |
| Force/compression history | Mechanical response along the loading path | Explains compliance and contact work |
| Internal energy and rebound | Energy response and returned impactor speed | Supports interpretation of the event |
| Numerical checks and logs | Completion, geometry and consistency measures | Supports diagnosis and admission of results |

**Core measures:** (F_{pk}=\max F_c(t)), (J=\int F_c\,dt), (W_c=\int F_c\,d\delta).

Raw outputs are converted into saved CSV histories, summary JSON and animation data for the agent and browser.

**Visual direction:** A result card with three large metrics, a force plot and a check-status strip.

---

# 23 · Experiment 1: The Agent-Led Optimisation Problem

**Goal:** Minimise peak impact contact force while satisfying:

- Maximum compression **≤ 2.5 mm**.
- Specimen mass **≤ 50 g**.
- Envelope **≤ 50 × 50 × 50 mm**; every completed design used this full envelope.

**Design freedom:** The agent explored topology, wall thickness, cell counts and phase offsets. PLA, impact loading and numerical settings stayed fixed in the completed runs.

**Common conditions:** 1 kg impactor, 100 mm equivalent drop height, 6 ms event, 11 samples per cell, 16 CPU threads.

**Recorded outcome:** **10 completed simulations out of 13 allowed**. Three later mesh-validation attempts failed; the study subsequently paused at the model’s decision-action limit.

**Study ID:** `4cf3d7f4a412`.

**Visual direction:** One objective card, three constraint gauges and a strip of the explored topologies.

---

# 24 · All Ten Completed Simulations

| Run | Topology | Cells per axis | Wall (mm) | Peak force (N) | Compression (mm) | Mass (g) |
|---:|---|---|---:|---:|---:|---:|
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

Runs 1–7 use phase [0.2, 0.4, 1.0]; Runs 8, 9 and 10 use [0, 0, 0], [1, 1, 1] and [0.5, 0.5, 0.5] radians respectively. All ten meet the chosen mass and compression limits.

**Visual direction:** Use the whole slide for the table, with Run 1 and Run 9 highlighted. Colour topology labels consistently with the plots.

---

# 25 · A Real Decision: What Happened Between Runs 4 and 5?

**Observation:** Run 4 returned **1,802.78 N** peak force and **1.0501 mm** compression for a two-cell Primitive with **1.2 mm walls**.

**Agent’s stated hypothesis:** Reduce the wall to **0.6 mm** to lower stiffness and force, while accepting more compression.

**Recorded action sequence:**

`write_notebook` → `preview_configuration` → `validate_mesh` → `propose_experiment`

- Preview/audit: **3,944 nodes and 7,360 triangles**, with mesh validation passed.
- Saved Run 5: **862.34 N**, **1.8296 mm**, **8.810 g**.
- Compared with Run 4, force fell by approximately **52.2%**, while compression increased.
- The model’s approximate mass prediction was 14 g; the measured model mass was 8.81 g.

**Key point:** The next decision receives the measured response, including evidence that corrects the agent’s prediction.

**Use existing figure:** `figures/agent_worked_example.png` or `.pdf`.

---

# 26 · Best Tested Design: Run 9

**Primitive · 2 × 2 × 2 cells · 0.6 mm walls · phase [1, 1, 1] rad**

| Measure | Starting design | Run 9 |
|---|---:|---:|
| Peak contact force | 5,310.00 N | **850.02 N** |
| Specimen mass | 45.221 g | **8.810 g** |
| Maximum compression | 0.3771 mm | **1.8610 mm** |
| Surface nodes | 16,554 | 3,936 |
| Shell triangles | 31,644 | 7,264 |

**83.99% lower peak force · 80.52% lower mass**

- The candidate stays below the 2.5 mm compression and 50 g mass limits.
- The improvement combines topology, cell-count, thickness and mass changes.
- Run 9 is the lowest-force eligible design among the ten completed cases.

**Visual direction:** Side-by-side baseline and Run 9 geometry, with large force/mass reduction figures. Include compression so the trade-off remains clear.

---

# 27 · What the Graphs Reveal About the Search

**Search trajectory:**

- The agent explores Diamond and Primitive after the starting Gyroid.
- Thinner two-cell Primitive designs lower force and use more compression travel.
- The three-cell candidates increase force, prompting a return to the two-cell Primitive.
- Phase exploration changes boundary cuts and leads to Run 9.
- Between otherwise similar Runs 5 and 9, the phase change reduces peak force by approximately **1.43%**.

**Response histories:**

- Baseline peak: approximately **0.726 ms**.
- Run 9 peak: approximately **1.985 ms**.
- Run 9 shows a lower, broader force pulse and greater compression.

**Use existing figures:** `figures/search_tradeoff.png` and `figures/force_response.png`.

**Visual direction:** Two large plots with brief annotations at the topology changes and the best result. Put exact measurements beside the curves.

---

# 28 · Numerical Checks, Runtime and Study Outcome

**All ten simulations completed and passed the available internal checks.**

| Quantity | Recorded study value |
|---|---:|
| Largest energy-balance error | Approximately 0.0525% |
| Largest artificial/peak-internal-energy ratio | Approximately 0.00350% |
| Largest force–acceleration error | Approximately 0.1699% |
| Full study elapsed time | 84.643 min |
| Sum of native engine runtimes | 76.549 min |
| Sum of per-run worker times | 81.286 min |
| Baseline / Run 9 engine runtime | 18.299 / 1.942 min |

- Every completed case used **16 configured CPU threads**.
- Geometry, mesh count and stable time step contributed to runtime differences.
- Final study state: **paused after ten completed cases**, with three simulations still available in the approved budget.

**Use existing figure:** `figures/mass_runtime.png` or `.pdf`.

**Visual direction:** Check-status strip, compact timing table and runtime bars. Label overall, worker and engine time distinctly.

---

# 29 · Limitations: Physical Model and Agent Reliability

**Physical model:**

- A real PLA wall can crack, delaminate or fail while the current elastic–plastic model continues computing deformation.
- The agent cannot reliably detect a physical fracture absent from its solver outputs.
- PLA inputs are assumed; printed properties depend on process, orientation, defects and strain rate.
- Independent impact mesh convergence and matched physical validation remain to be completed.
- Low upper-impactor force and internal numerical consistency do not establish fracture survival or product protection.

**Agent:**

- Qwen is a general-purpose model with project guidance, rather than specialist mechanical fine-tuning.
- It can hallucinate values, misinterpret mechanics and select weak experiments.
- The recorded study exposed mass-estimation errors, run-count confusion and decision-budget exhaustion.
- Larger models, stronger retrieval and clearer evidence tools will require comparative evaluation.

**Visual direction:** Two balanced columns: “Physical prediction” and “Scientific decision-making”, each with three grouped limitation cards.

---

# 30 · Future Work: Close the Loop with Knowledge and Real Specimens

**Stronger scientific decisions**

- Evaluate a larger LLM using the same objectives, limits and simulation budgets.
- Build a mechanical-engineering RAG collection: material data, equations, solver guidance, manufacturing rules and previous experiments.
- Retrieve source-linked information with units and applicable conditions for each decision.
- Improve experiment summaries, run counting, failure recovery and finish decisions.

**Laboratory validation**

- Generate closed, finite-thickness print geometry linked to each saved design.
- Prepare selected specimens for the lab’s Bambu Lab H2S AMS Combo after nozzle, filament and slicing checks.
- Print baseline and selected agent designs, measure dimensions/mass and test repeat specimens.
- Compare force histories, compression, rebound and observed cracking with corresponding simulations.
- Calibrate material/failure behaviour and evaluate predictions on additional specimens.

**Visual direction:** A future closed loop: knowledge → agent → simulation → printable geometry → physical test → calibrated evidence.

---

# 31 · Conclusions and Discussion

**We built a working agent-led computational experimentation system.**

- The agent connects a user’s goal to tools for geometry, meshing, FEM, graphs, diagnosis and saved evidence.
- Structured context, Markdown guidance, a notebook and an experiment ledger support the investigation.
- The recorded case study completed **ten simulations** and found a feasible tested candidate with **83.99% lower peak force** and **80.52% lower mass** than the baseline.
- The record also reveals where model judgement and long-study reliability need improvement.
- The next stage is stronger knowledge support and matched laboratory printing/testing.

**Main contribution:** An inspectable connection between AI decisions, executed experiments and measured outcomes.

**Thank you — Questions and discussion**

**Project evidence:** `reports/ddp_report/main.tex`, `references.bib`, `web/guides/experiment-1/snapshot.json`, `campaign-record.json`, and the preserved baseline/Run 9 histories. Full references are available in the report.

**Visual direction:** Finish with the architecture loop and one specimen image. Highlight the three takeaways: “Agent”, “Evidence”, “Experiment”.
