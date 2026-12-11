<!-- APPROVED PRESENTATION SOURCE: 34 slides.
Former slide 8 (topology, overall size and cell-count controls) was removed.
Keep --- between slide blocks. Visual notes guide the layout; full slide content
is preserved in presenter notes. Original measured results and figures are retained.
-->

# Slide 01 — An Agentic AI Framework for Autonomous Computational Experimentation

![iitb-logo](../../web/iitb-logo.png)

DUAL DEGREE PROJECT · 1

An AI agent that independently investigates  
mechanical-engineering problems.

Akshat Kumar · 22B4513  
Department of Mechanical Engineering, IIT Bombay

Under the supervision of Prof. Alankar Alankar

![specimen 1](presentation/assets/specimen_1.png)

---

# Slide 02 — An agent that pursues an engineering problem

**Section:** 01 / PROJECT AIM

Give it an engineering problem.  
Let it investigate independently.

Build an AI agent that plans and conducts  
computational experiments, studies the  
evidence and decides what to investigate  
next towards a user-defined goal.

Autonomous investigation in mechanics.

AI agents

Tool use · autonomy · memory

+

Mechanical engineering

Materials · geometry · simulation

Personal motivation: combine my interest in AI agents with mechanical engineering.

---

# Slide 03 — From the chat interface to an engineering investigation

**Section:** SYSTEM OVERVIEW / THE BIG PICTURE

**A user explains a mechanical-engineering problem. The agent turns it into an investigation through connected engineering tools.**

```mermaid
flowchart LR
    U["User + chat interface<br/>Problem, goal and constraints"] --> C["Study context<br/>Task + inputs + available evidence"]
    C --> L["Qwen research agent<br/>Choose what to investigate"]
    L --> T["Engineering tools<br/>Prepare and execute the request"]
    T --> S["Simulation<br/>Compute the mechanical response"]
    S --> R["Recorded results<br/>Measurements, checks and figures"]
    R -->|"Evidence for the next decision"| C
    R -. "Visible in chat" .-> U
```

- The user supplies the goal and approves the study's boundaries.
- The LLM chooses actions; the connected tools perform the computations.
- Results return as evidence for the next decision and remain visible to the user.

Visual notes: One spacious left-to-right system diagram with a single feedback arrow. Use the deck's navy/teal palette; give the chat, model, tools and simulation distinct roles. Reveal the flow in a few stages. Leave detailed validation and failure branches to the next slide.

---

# Slide 04 — Inside the agent loop: read, experiment, revise or finish

**Section:** SYSTEM OVERVIEW / THE DECISION LOOP

**At each decision, the agent can gather evidence, propose an experiment or finish the study.**

![DDP report decision-loop reference](figures/agent_decision_flow.png)

**Diagram specification for the later slide rebuild:**

```mermaid
flowchart TD
    C["Build decision context<br/>Goal + limits + inputs + results + notebook"] --> L["Qwen selects the next action"]
    L --> R["Read / compare / plot<br/>Inspect evidence or guidance"]
    R -->|"Tool result"| L
    L --> P["Propose an experiment<br/>Complete design + reason + expected outcome"]
    P --> V{"Valid request and mesh?<br/>Material and resource boundaries satisfied?"}
    V -->|"No"| E["Save the diagnostic<br/>Agent revises or stops"]
    E --> L
    V -->|"Yes"| S["Run FEM + extract response"]
    S --> O["Save measurements and checks"]
    O -->|"Next decision"| C
    L --> F["Finish<br/>Conclusion + selected measured run + stop reason"]
```

**The model chooses the experiment. The supervisor checks whether that request can run.**

Visual notes: Reuse the report flowchart's visual language, colours and branches. Redraw it in widescreen with larger labels. The reference image and Mermaid are planning sources for one final diagram; do not place both diagrams or a paragraph of explanation on the slide. Keep the reading branch left, experiment path central, finish branch right, and feedback return around the outside.

---

# Slide 05 — Two mechanical tests available to the agent

**Section:** SIMULATION / SUPPORTED TESTS

| Test | How it is applied | What we inspect |
| --- | --- | --- |
| Compression | The upper platen follows a prescribed motion against a fixed lower support | Force–displacement, apparent stress–strain, stiffness and deformation |
| Drop-impact equivalent | A guided impactor starts with a velocity corresponding to an equivalent drop height | Force–time, maximum compression, energies and rebound |

**Both tests return a measured mechanical response that the agent can analyse.**

Visual notes: Use two large side-by-side test illustrations. Show a moving platen for compression and an incident-velocity arrow for impact. Keep the input checklist on the next slide; introduce numerical experiment values only in the later case study.

---

# Slide 06 — What defines one complete simulation?

**Section:** SIMULATION / REQUIRED INPUTS

| Input group | Examples |
| --- | --- |
| Geometry | Topology, dimensions, cells, wall definition and phase |
| Material | Catalogue material or custom constitutive inputs |
| Test conditions | Loading direction; compression motion or impactor mass, height, gap and duration |
| Contact | Platen friction, self-friction and self-contact |
| Numerical settings | Sampling policy, time-step scale and damping |
| Outputs | History and animation intervals |

**One complete configuration defines the geometry, physics and numerical test.** The manual website and the agent use the same experiment format.

Visual notes: Six clean input cards surrounding a small specimen. Put units beside representative inputs; avoid a large configuration dump or a second loading diagram.

---

# Slide 07 — What are TPMS structures, and why use them?

**Section:** SIMULATION / LATTICE ARCHITECTURE

**Triply periodic minimal surfaces** are smooth surface patterns that repeat in three spatial directions. The ideal surfaces have zero mean curvature; this application uses common trigonometric approximations to generate their midsurfaces.

![Gyroid specimen](presentation/assets/specimen_1.png)

**Gyroid**

![Diamond specimen](presentation/assets/specimen_2.png)

**Diamond**

![Primitive specimen](presentation/assets/specimen_9.png)

**Primitive**

- Repeating connected sheets create a lightweight structure with open space between the walls.
- Shape, wall thickness and cell arrangement influence load paths, stiffness and deformation.
- A short parameter list defines many candidate geometries, making them useful for agent-led exploration.
- These geometries can be exported as solid meshes for manufacturing review and 3D printing.

Visual notes: Reuse the existing three specimen renders and topology colours. Add a small highlighted unit cell so the audience sees what repeats. The three saved examples illustrate topology; their mass and wall settings are not matched.

---

# Slide 08 — Geometry controls: wall thickness, density and phase

**Section:** SIMULATION / WALL AND BOUNDARY DESIGN

| Design control | What it specifies | Why it matters |
| --- | --- | --- |
| Physical wall thickness | The assigned thickness of the sheet | Changes material quantity and wall stiffness |
| Target relative density | An alternative way to resolve thickness from surface area and envelope volume | Controls the estimated material fraction |
| Phase offsets | Position of the repeating pattern inside the envelope | Changes boundary cuts and how the walls meet the loading faces |

A study chooses either physical thickness or target relative density as its wall definition.

**The agent can vary several permitted geometric properties together.** The study brief identifies the controls and ranges it may explore.

Visual notes: Three visual callouts: a wall cross-section, a material-volume fraction, and a shifted surface cut. Use geometric illustrations rather than more specimen photographs. These are physical design controls; mesh policy is discussed separately.

---

# Slide 09 — Material and test conditions define the mechanical question

**Section:** SIMULATION / MATERIAL, LOADING AND CONTACT

| Group | Main inputs | Role in the test |
| --- | --- | --- |
| Material | Density, Young's modulus, Poisson's ratio and plastic stress–strain data | Mass and constitutive response |
| Compression | Imposed motion, final compression, loading duration and hold | The deformation history applied to the specimen |
| Impact | Impactor mass, equivalent drop height, initial gap and event duration | Incident momentum/energy and observation window |
| Contact | Friction and self-contact | Interaction with platens and other lattice walls |
| Loading direction | X, Y or Z | Direction in which the architecture is tested |

**A new study starts with its chosen material and test conditions.** Within an approved agent-led study, the material law is fixed. The brief identifies the loading and numerical settings that should stay constant while geometry is compared.

Geometry optimisation and a study of material/loading sensitivity answer different research questions; the user's problem statement determines the investigation.

Visual notes: Use a material card beside the existing loading illustration. Keep PLA's exact numerical values for the material-law example and the later experiment settings.

---

# Slide 10 — From an implicit surface to a validated shell mesh

**Section:** SIMULATION / GEOMETRY PREPARATION

**Surface equation → sampling grid → marching cubes → smoothing/projection → quality audit → solver deck**

- The geometry is represented by an implicit surface, `f(x, y, z) = 0`.
- Samples per cell, or a target sampling-grid spacing, controls how the surface is discretised.
- Marching cubes extracts surface nodes and triangular faces.
- Preparation projects the mesh toward the target surface and checks its geometry and connectivity.
- A passed full audit produces the mesh and native solver inputs.

**Production element:** three-node DKT18 triangular thin shell, with five through-thickness integration positions and an assigned wall thickness.

**Mesh audits:** connected parts, paths between loading faces, consistent orientation, triangle shape, small edges/areas and surface-projection residual.

Visual notes: Reuse the existing mesh-preparation flow and shell-element sketch. Show the node/triangle counts as measured outputs of preparation. Move the baseline/Run 9 count comparison into the later result interpretation instead of introducing those runs here.

---

# Slide 11 — Material behaviour and the role of thickness

**Section:** MATERIAL FORMULATION

| PLA input | Study value |
| --- | --- |
| Density | 1,240 kg/m³ |
| Young’s modulus | 3,000 MPa |
| Poisson’s ratio | 0.36 |
| Material law | LAW36 elastic–plastic |

Mass estimate

m ≈ ρ Aₛ t       Relative density ≈ Aₛ t / V

Bending rigidity

D = E t³ / [12 (1 − ν²)]  
Thickness strongly affects wall bending.

Plastic strain / stress (MPa):  
(0, 52) · (0.02, 55) · (1, 55)

Assumed isotropic PLA material inputs; LAW36 documentation and the report describe the constitutive law.

---

# Slide 12 — FEM turns geometry and material behaviour into forces

**Section:** SIMULATION / EQUATION OF MOTION

The specimen is divided into shell elements. The material law supplies internal resistance, while platen and self-contact interactions contribute contact forces.

$$
M\ddot{u}=F_{ext}+F_{contact}-F_{int}-F_{damp}
$$

**Mass × acceleration = net force.**

- `M`: nodal mass matrix; `u`: nodal displacement.
- Internal forces follow from the deformed elements and material response.
- Loading, contact and damping complete the force balance.

An equivalent drop starts with `v0 = sqrt(2gh)` and energy `K0 = mgh`. A compression test prescribes platen motion instead.

Visual notes: Reuse the impactor/specimen/platen illustration. Put the force balance beside it with short force-arrow labels. Keep the numerical time-update equations for the next slide.

---

# Slide 13 — Explicit dynamics advances the response one small step at a time

**Section:** SIMULATION / TIME INTEGRATION

$$
a_n=M^{-1}R_n
$$

$$
v_{n+1/2}=v_{n-1/2}+\Delta t\,a_n
$$

$$
u_{n+1}=u_n+\Delta t\,v_{n+1/2}
$$

**Net force → acceleration → velocity → displacement → updated forces**

`R` is net nodal force, `a` acceleration, `v` velocity and `Δt` the time step. Velocity is evaluated between displacement steps.

The stable time step depends on element size, material wave speed and contact. A useful scale is `Δtcrit ~ element length / wave speed`; the time-step scale multiplies the solver's calculated stable step.

Visual notes: Use three large equation panels with an explanatory update arrow. A small time-axis inset shows why milliseconds of physical motion can require many integration steps. Keep the force-balance diagram on the preceding slide.

---

# Slide 14 — Measurements turn a simulation into evidence

**Section:** SOLVER OUTPUTS

Peak force

Largest contact force  
Fpk = max Fc(t)

Compression

Gap-corrected travel  
δmax = max δ(t)

Mass

Material mass estimate  
m ≈ ρ Aₛ t

Histories, energy, rebound and numerical checks explain the event.

Impulse: J = ∫ Fc dt       Contact work: W = ∫ Fc dδ  
Outputs are saved as CSV histories, JSON summaries, logs and animation frames.

Source quantities include force in N, displacement in mm, time in s, mass in kg and energy in J.

**Numerical checks returned with the result:** solver completion, geometry quality, energy balance, artificial-energy contribution and force–acceleration consistency. Convergence is reported according to the evidence actually available.

Visual notes: Reuse the existing metric cards and output-format row. This is the end of the simulation component: its returned measurements become input to the agent.

---

# Slide 15 — The model behind the research agent

**Section:** LOCAL LLM

Qwen3.5–35B–A3B

35B

Total parameters

3B

Active per token

32,768

Configured context tokens

Mixture of Experts

Selected expert networks handle each token.

Q4_K_M · Ollama

Quantised weights; GPU inference on the server.

Model architecture: official Qwen card. Quantisation and context: recorded deployment.

**How the application accesses it:** Python sends the model its instructions, decision context and action schema through Ollama's local HTTP interface. Model inference runs on a selected server GPU; finite-element computation runs on the CPU.

Visual notes: Reuse the current dark model-specification slide. Keep 35B total / approximately 3B active, Q4_K_M and the configured 32,768-token context prominent.

---

# Slide 16 — Where the website, LLM and simulations actually run

**Section:** LLM / SERVER DEPLOYMENT

**Laptop browser → private SSH tunnel → server website and Python worker**

| Component | Recorded deployment |
| --- | --- |
| Operating system | Ubuntu 24.04 workstation |
| CPU hardware | 2 × AMD EPYC 9335; 64 physical cores / 128 logical CPUs |
| Solver allocation | 16 configured CPU threads per simulation |
| Memory | Approximately 251 GiB usable RAM at inspection |
| GPU hardware | 2 × RTX PRO 5000, approximately 48 GiB each |
| LLM serving | Ollama, using a selected server GPU; local model `qwen3.5:35b` |
| Server services | Website on loopback 8765; Ollama on loopback 11434 |
| Laptop access | SSH forwards the server site to localhost:8876 |

The browser is the interface. The server performs meshing, native simulation, model inference and evidence storage.

Visual notes: Combine the existing hardware and remote-deployment slides. Preserve the hardware as recorded inspection data; do not imply both GPUs or every CPU core are allocated to each run.

---

# Slide 17 — Four sources of research context

**Section:** KNOWLEDGE & MEMORY

Reference guides

Mechanics · geometry · impact  
Investigation · failure recovery

Project memory

Persistent preferences  
User instructions across chats

Study notebook

Findings and hypotheses  
Proposed next steps

Experiment ledger

Exact inputs and run IDs  
Measured results and timing

Guidance connects the goal to measured force, travel and energy.


**Also connected:** uploaded configuration/text files, saved histories and solver logs, mesh preparation, simulation execution, chart generation and on-request printing exports.

Visual notes: Reuse the four source cards. Place the LLM in the centre with guides, memory, notebook and measured records around it; attach uploaded files as a fifth input.

---

# Slide 18 — The knowledge and resources available to the LLM

**Section:** LLM / CONNECTED INFORMATION

| Resource type | Information the agent can access |
| --- | --- |
| Mechanical knowledge | Force, stiffness, deformation, energy, rebound and their interpretation |
| Geometry and design guidance | Lattice families, cell size, wall definition, boundary effects and manufacturing relevance |
| Material and test information | Material assumptions, units, loading conditions and supplied reference data |
| Simulation-quality guidance | Mesh quality, numerical checks, solver diagnostics and ways to investigate failed attempts |
| Research guidance | Following an objective, forming hypotheses, making fair comparisons and recording findings |

The LLM can consult this information alongside uploaded files, saved experiments, project memory and the current study notebook when planning a test or explaining a result.

**Measured experiment data remains the primary evidence for numerical conclusions.**

Visual notes: Use resource cards around the LLM, with a short description of what each contains. Show access to the information in plain language. Do not show file paths, file names, function names or code on this slide.

---

# Slide 19 — What the agent sees before its next decision

**Section:** LLM / DECISION CONTEXT

| Context component | Information included |
| --- | --- |
| Task and objective | The original request and study instructions |
| Limits and counters | Approved boundaries and submitted-run count |
| Configurations | The baseline and current complete experiment inputs |
| Measured evidence | Current result, history preview and numerical checks |
| Study history | Experiment table and mesh-validation record |
| Research state | Notebook, attached resources and recent errors |

**The next decision is grounded in the task, the available budget and the measured history.**

Visual notes: Reuse the existing six context cards. Keep this slide focused on what is supplied to the model; show how it is assembled on the next slide.

---

# Slide 20 — How the system builds a useful decision context

**Section:** LLM / CONTEXT ASSEMBLY

**Original task and fixed inputs → current measurements → experiment history → research notes → next model request**

1. Recover the objective, approved limits and baseline.
2. Add the current request, run ID, measured result and any failure diagnostic.
3. Include the experiment table, validation record and notebook.
4. Identify attached resources and make relevant information available.
5. Supply the resulting context to the model and append requested tool results.

Full experiment records remain on disk. Compact summaries and bounded recent exchanges keep the working context manageable while preserving the main research state.

Visual notes: One five-stage assembly diagram, with the saved evidence shown below as a persistent source. Leave out implementation identifiers, function signatures and raw message payloads.

---

# Slide 21 — Tools to design the next experiment

**Section:** EXPERIMENT TOOLS

| Tool | What it returns or saves |
| --- | --- |
| compare_configurations | Exact changes, duplicates and prior failures |
| preview_configuration | Node/triangle counts and resource estimates |
| validate_mesh | Full preparation audit and diagnostic feedback |
| propose_experiment | Complete request, reason and expected outcome |
| write_notebook | Save compact findings and next steps |
| study_report / finish_study | Factual study table and recorded completion |

**Current study interface: 25 actions.** The recorded impact study used 23; two printing-export actions were added later.

**On-request manufacturing tools:** `generate_print_package` starts a separate solid-geometry export; `read_print_export` reads its status and download links. The package contains STL/3MF, previews, source parameters and a manufacturing report.

Visual notes: Keep the current tool table. Add the printing pair as a small capability strip; exporting a saved design is separate from submitting a new FEM experiment.

---

# Slide 22 — The feedback loop: observe, explain, change and test again

**Section:** ITERATION / RESULT-DRIVEN DESIGN

**Measured result → inspect evidence → form a hypothesis → choose changes → validate → run the next experiment**

After each attempt, the agent can:

- Read force, compression, mass, energy and numerical checks.
- Plot histories, compare earlier runs and examine unexpected behaviour.
- Decide which permitted geometry variables to change, including several together.
- State the expected trade-off and update the notebook.
- Submit the next complete configuration, or finish with an evidence-based conclusion.

**Example hypothesis:** thinner walls may reduce stiffness and peak force, while increasing travel. The following simulation tests whether that trade-off is useful under the chosen compression limit.

An informative experiment may improve, worsen or invalidate a hypothesis. The history retains each outcome so the agent can revisit earlier designs and explain its next choice.

Visual notes: Reuse the current circular workflow diagram, with the returned result as the starting focus. This slide explains iteration; the later Run 4 → Run 5 slide provides its recorded example.

---

# Slide 23 — What the user controls: design scope, mesh policy and resource budgets

**Section:** ITERATION / USER CONTROL AND SUPERVISION

| User choice | How it is used |
| --- | --- |
| Objective and design constraints | Define what the agent pursues and how tested designs are compared |
| Allowed design variables | Bound topology, dimensions, cells, thickness/density and phase as required |
| Material selection | Choose the baseline material law; its fingerprint is protected within the approved study |
| Mesh policy | Specify samples per cell or target grid spacing for the investigation |
| Maximum nodes and triangles | Actual sampled counts are checked against the approved caps |
| Maximum simulation attempts | Stop additional submitted jobs after the approved count |
| Optional time/output/disk limits | Applied where configured as positive budgets |

**Preview counts → fully validate the mesh → check admission → submit.** A counts preview and a full preparation audit have distinct roles.

Changing physical architecture can change node counts while the sampling policy stays fixed. The selected brief identifies the loading and numerical settings to hold constant; departures are recorded as warnings in the current agent-led mode.

The user can pause after a case, resume an approved paused study or cancel it. Submitted failures/retries count towards the simulation budget; standalone mesh-validation calls are recorded separately.

Visual notes: Reuse the existing resource/material gate and mesh-count preview elements. Keep the agent's design choices visually separate from the supervisor's boundary checks.

---

# Slide 24 — Protect a delicate instrument during transport

**Section:** USER STORY / THE ENGINEERING NEED

“I need a lightweight insert  
that cushions a drop without  
compressing too far.”

Why lower the force peak?

A stiff insert can stop motion abruptly.  
A compliant lattice can spread the impact  
over more time and deformation.

Design target: lower peak contact force  
in the prescribed PLA impact test.

![protective insert story — schematic animation](presentation/assets/protective_insert_story.gif)

Concept illustration · deformation exaggerated

Chosen design limits: 50 × 50 × 50 mm envelope   ·   compression ≤ 2.5 mm   ·   mass ≤ 50 g

Visual notes: Introduce this practical user story here, after the audience understands the system. Reuse the instrument/case illustration and schematic animation. The next slide turns this need into the actual study definition.

---

# Slide 25 — Experiment 1 · Reduce impact force

**Section:** AGENT-LED CASE STUDY

Minimise peak contact force

≤ 2.5 mm

Maximum compression

≤ 50 g

Specimen mass

50 mm

Each outer dimension

Vary topology, cell counts, wall thickness and phase offsets.

Fixed: PLA · 1 kg impactor · 100 mm equivalent drop · 6 ms · 11 samples/cell · 16 threads

Recorded study: 10 completed simulations out of 13 allowed; subsequent preparation failures and a decision-budget pause.

---

# Slide 26 — All ten completed simulations

**Section:** MEASURED RESULTS

| Run | Topology | Cells | Wall mm | Force N | Travel mm | Mass g |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Gyroid | 3 × 3 × 3 | 1.554 | 5,310.00 | 0.3771 | 45.221 |
| 2 | Diamond | 2 × 2 × 2 | 1.000 | 4,228.13 | 0.4683 | 24.301 |
| 3 | Primitive | 2 × 2 × 2 | 1.000 | 1,534.63 | 1.2113 | 14.683 |
| 4 | Primitive | 2 × 2 × 2 | 1.200 | 1,802.78 | 1.0501 | 17.619 |
| 5 | Primitive | 2 × 2 × 2 | 0.600 | 862.34 | 1.8296 | 8.810 |
| 6 | Primitive | 3 × 3 × 3 | 0.600 | 1,591.49 | 1.1709 | 13.214 |
| 7 | Diamond | 3 × 3 × 3 | 0.600 | 4,115.49 | 0.4866 | 21.868 |
| 8 | Primitive | 2 × 2 × 2 | 0.600 | 1,107.11 | 1.6276 | 8.807 |
| 9 | Primitive | 2 × 2 × 2 | 0.600 | 850.02 | 1.8610 | 8.810 |
| 10 | Primitive | 2 × 2 × 2 | 0.600 | 1,078.91 | 1.6740 | 8.812 |

All ten meet the design limits. Run 9 has the lowest measured force.

Runs 8 / 9 / 10 use phase [0,0,0] / [1,1,1] / [0.5,0.5,0.5] rad; Runs 1–7 use [0.2,0.4,1.0].

---

# Slide 27 — One hypothesis, one changed wall thickness

**Section:** RECORDED DECISION: RUN 4 → RUN 5

RUN 4 · measured

1.2 mm walls  
1,802.78 N peak force  
1.0501 mm compression

RUN 5 · measured

0.6 mm walls  
862.34 N peak force  
1.8296 mm compression

Thinner wall  
More compliance

WRITE NOTEBOOK

PREVIEW COUNTS

VALIDATE MESH

PROPOSE EXPERIMENT

Force fell by 52.2%; compression increased within the 2.5 mm limit.

The model estimated about 14 g; the measured model mass was 8.81 g. That measurement becomes next-step evidence.

---

# Slide 28 — Run 9 · The best tested feasible candidate

**Section:** MAIN RESULT

![specimen 9](presentation/assets/specimen_9.png)

Primitive · 2 × 2 × 2 cells

0.6 mm walls · phase [1, 1, 1] rad

83.99%

Lower peak contact force

80.52%

Lower estimated mass

850.02 N   ·   1.8610 mm   ·   8.810 g  
3,936 nodes   /   7,264 shell triangles

Comparison with the starting design includes changes in topology, wall thickness, cell count and mass.

---

# Slide 29 — The search improves, explores and revisits

**Section:** SEARCH TRAJECTORY & RESPONSE

![search force](presentation/assets/search_force.png)

![tradeoff](presentation/assets/tradeoff.png)

Thin two-cell Primitive designs lower force by using more compression travel.

The topology colours are Gyroid / teal, Diamond / gold and Primitive / purple. Run numbers identify every tested design.

---

# Slide 30 — Measured histories and computational cost

**Section:** CHECKS & RUNTIME

![force history](presentation/assets/force_history.png)

84.64 min

Full recorded study

Baseline peak: 0.726 ms  
Run 9 peak: 1.985 ms  
Engine total: 76.55 min

All ten completed runs pass the available internal consistency checks.

Largest errors: energy balance 0.0525% · artificial/internal energy 0.00350% · force–acceleration 0.1699%

16 configured threads per run. Baseline engine: 18.30 min; Run 9: 1.94 min. Final study state: paused after ten cases.

---

# Slide 31 — Limits: physical failure and AI judgement

**Section:** LIMITATIONS

**Physical failure is not yet assessed**

- The current simulations do not include calibrated damage initiation, crack growth or fracture analysis.
- Matched physical failure tests have not yet been completed. A real printed specimen can crack, delaminate or break while the current model continues computing its response.
- A completed run or a favourable force/deformation result does not establish fracture resistance or specimen survival.
- Printed material properties, mesh convergence and matched laboratory measurements still need validation.

**General-purpose LLM**

- It can hallucinate values, misread mechanics or choose weak experiments.
- Specialist mechanical fine-tuning has not been performed.
- Recorded errors include mass prediction, run counting and exhausted decision actions.

Visual notes: Two clearly separated columns: physical failure modelling and agent judgement. Give the cracking/damage limitation the main visual emphasis. A simple cracked-wall sketch is illustrative; it is not a measured failure image from this study.

---

# Slide 32 — Future work: stronger reasoning and damage-aware simulations

**Section:** FUTURE WORK / MODELS AND KNOWLEDGE

**Better LLM decisions**

Evaluate a larger model on matched tasks and budgets, focusing on experiment choice, recovery from errors and interpretation of results.

**Mechanical knowledge retrieval**

Connect checked material data, equations, printing guidance, failure criteria and earlier experiments through a searchable knowledge system.

**Damage and fracture in the pipeline**

Add material models for damage initiation, damage evolution and failure, calibrated using laboratory measurements. Return the corresponding damage/failure evidence to the agent alongside forces and deformation.

Visual notes: Three spacious future-work cards: reasoning, knowledge and damage-aware physics. Keep the physical printing/test plan on the next slide so it has room for a clear experiment sequence.

---

# Slide 33 — Future work: print the agent’s designs and test them in the lab

**Section:** FUTURE WORK / PHYSICAL EXPERIMENTS

**Select baseline + agent-designed candidates → 3D print → compression and impact tests → compare with simulation**

- Print the selected PLA geometries using the laboratory's Bambu Lab H2S, after confirming nozzle, filament, orientation, supports and sliced wall continuity.
- Record manufactured dimensions, wall thickness and specimen mass; use repeated specimens to measure variation.
- Reproduce the simulated supports, impactor mass, velocity and loading conditions as closely as possible.
- Compare force–time and force–displacement curves, peak force, maximum compression and rebound.
- Record permanent deformation, cracking and broken walls to evaluate physical survival and calibrate damage/failure behaviour.

**The goal is to test whether the agent-selected design improvements also appear in real printed specimens.**

Visual notes: A clean print → test → compare sequence, with a small feedback arrow to model calibration. Use the existing specimen renders and printer/fixture placeholders. Actual laboratory photos and experimental curves can replace them when tests are completed.

---

# Slide 34 — An agent, a toolset, a record of evidence

**Section:** CONCLUSIONS & DISCUSSION

AI decisions connected to  
real computational experiments.

10

Completed simulations

83.99%

Lower peak force

25

Current study actions

Next: stronger knowledge support and matched laboratory validation.

Thank you · Questions and discussion
