# Audited implementation notes for DDP report

Prepared from the checked-out implementation on 21 October 2026. These are authoring notes, not an additional experiment. No simulation or remote mutation was performed for this audit. File/function names below identify the primary evidence; empirical performance must be taken separately from recorded runs.

## 1. Scope and defensible contribution

The project implements an interactive, tool-using research agent around an existing nonlinear explicit finite-element solver. The LLM specifies experiments and interprets measured evidence; it does not solve the equations of motion, predict replacement force histories, or supply a learned constitutive model. The external solver is OpenCourant. The main contribution is the custom integration of geometry generation, full mesh preparation, solver execution, unit-aware analysis, persistent experiment records, resource/material supervision and a chat interface that exposes public actions and real results.

Suggested formulation: “An evidence-linked, agent-led workflow for exploratory TPMS impact design.” Avoid “a new FEM method,” “a trained mechanical foundation model,” “a globally optimal lattice,” or “experimentally proven impact protection.” The project has not fine-tuned Qwen on mechanical data. Curated Markdown references provide conditional domain guidance rather than learned weights or calibrated material allowables.

## 2. End-to-end architecture and authority

The browser sends a user brief, selected saved-run/file context, model/effort selection and execution permissions to the Python web application. AgentService (`local_sim/agent.py`) dispatches chat tools. A `run_agent_study` or `plan_agent_study` call creates a persistent campaign. Review mode requires explicit approval; run mode admits execution within the limits already attached to that user message. The model cannot grant itself broader authority. Approved studies execute sequentially through the same native job worker used by manual simulations (`agent_execution.py::ChatExecution.start`, `campaigns.py`).

For agent-mode studies, `AgentResearcher` (`agent_study.py`) selects the next COMPLETE request. There is no hardcoded sweep, acquisition function, automatic wall-thickness search or controller-chosen substitute candidate in this path. The agent can vary any supported geometric field permitted by the brief: topology, dimensions, integer cell counts, physical wall thickness or nominal relative density, and phase offsets. Unsupported printing/slicer/process variables are not simulated. Legacy deterministic optimisation code remains in the repository for backward compatibility, but should not be presented as the mechanism of the published agent-led experiment.

Authority separation:

- User: objective, scientific restrictions, permission to execute and finite approved resources.
- Agent: next geometry, hypothesis, requested evidence tools, interpretation and proposed termination.
- Supervisor/worker: schema/domain validation, material fingerprint, launch count, mesh-count limits, optional time/disk/output limits, sequential execution, cancellation and evidence persistence.
- FEM solver: mechanical trajectories and output histories.
- Analysis layer: deterministic metrics, numerical checks and factual tables/plots.

Important nuance: `agent_study.py::departures` reports changes to loading/numerical/sampling policies as ADVISORIES; they are not universally hard locked by the current supervisor. The system prompt instructs the model to hold these constant unless expressly requested otherwise. A fixed material fingerprint is a hard boundary for the study. Consequently, the report must distinguish instructed scientific restrictions from constraints enforced by code. Geometry changes may change the number of mesh nodes without changing the samples-per-cell policy.

## 3. Actual research loop and context policy

The post-run decision context includes the original task, objective, instructions, approved budgets, baseline request, current request/result/error, current run ID, recorded history preview, compact notebook, recent rejected proposals, full factual trial ledger and recent validation ledger. It is reconstructed from persisted records at each decision (`AgentResearcher.context`). It is not simply an indefinitely growing transcript.

Each decision allows at most 12 structured research actions. Local Qwen returns one schema-constrained action object containing `tool`, `arguments_json` and a short public `message`; the provider does not execute arbitrary model text. Cloud-compatible research uses a corresponding single research-action function call. One malformed response receives a recorded corrective retry; a second response failure pauses the study. Tool results in transient context are abbreviated to 8,000 characters and only the initial context plus the last six messages are kept after the window grows. Full exchanges remain on disk. A local provider also checks approximate context size and rejects oversize requests instead of silently truncating system rules or switching to a cloud model.

Available research actions (exact `ACTION_NAMES` list): capabilities; reference retrieval; read run/history/logs; diagnose run; compare runs; single/multi-run history plots; list runs/imports and read imported files; memory retrieval; examples; count preview; full mesh validation; experiment search/retrieval; exact configuration comparison; deterministic study report; write notebook; propose experiment; finish study.

The next-proposal tool requires an explicit mapping of EVERY actual changed resolved input path to its proposed value (`declared_values`). Exact differences are computed by code; mismatched or missing declarations are returned for correction. This prevents a displayed change table from silently disagreeing with the actual requested configuration, although it cannot prove that the model’s natural-language rationale is scientifically correct. An intentional duplicate needs a repeat reason.

`propose_experiment` always performs full preparation validation even if the agent skips the validation tool. A validation failure produces diagnostic feedback and consumes no submitted-simulation slot. Once admitted to the native job queue, an attempt counts even if preparation/execution subsequently fails. A blocked material/resource proposal pauses rather than receiving a controller-chosen repair. Exhausting the 12-action decision budget likewise pauses without fallback; it is not an automatic scientific conclusion or proof that the space is exhausted.

The latest `campaigns.py::BOUNDS` accepts any positive integer `max_cases` (no fixed upper ceiling); the chat default is still 20. This is configurable finite budgeting, not demonstrated reliability for arbitrarily long campaigns. Node and triangle upper input bounds remain 200,000 and 400,000, respectively. Chat exposes count/mesh limits; optional legacy time/disk/frame limits are zero (disabled) by default. Do not claim that a hard wall-clock or disk guard is active if its configured value is zero.

## 4. Persistent evidence and interface

`AgentStore` saves JSON sessions, turns, imports, campaigns and research reports, with validated 12-hex identifiers and atomic JSON replacement. Human-editable `memory.md` is revision checked, history archived and capped at 64 KiB; context retrieval is shorter. Per-study notebooks are Markdown, capped at 12,000 characters and replace the current compact notebook rather than constituting an append-only scientific ledger. Actual actions/results are retained independently in the campaign record.

Every native run preserves original `request.json`, resolved `case.json`, audited `mesh.json`, metadata, Starter/Engine decks, executable/input hashes, source solver histories, normalized CSV, animation frames, summary, logs and timing/execution evidence (`pipeline.py`, `solver.py`, `extract.py`). Canonical request and mesh hashes connect displayed evidence to executed inputs. A persistent full-preparation cache keys exact configurations and implementation hashes; cache reuse verifies the mesh SHA-256 before regenerating decks for the precise submitted request (`agent_experiments.py::MeshValidation`). This avoids doing the same audited meshing work twice without substituting another geometry.

The website displays streamed public answer text, action summaries, study cards, stage progress, toggleable terminal logs, per-run results/changes and inline scientific charts. These are public explanations and tool observations, not a disclosure of private model chain of thought. The model’s explanatory prose can still be wrong; factual run records and deterministic tables remain the authority.

A browser disconnect or laptop shutdown does not terminate server-side workers. Services run in tmux. A server process restart/reboot is different: active campaigns are marked interrupted for review, rather than silently labelled complete or resumed. There is no implemented general native-solver mid-step checkpoint/restart continuation. Persistent study records and an explicit resume are not equivalent to recovery from an arbitrary partial FEM time step.

## 5. Parametric surface and discretisation

For physical coordinates x,y,z, define X=2π n_x x/L_x+φ_x, Y=2π n_y y/L_y+φ_y, Z=2π n_z z/L_z+φ_z. Unit-cell pitches are a_i=L_i/n_i. `geometry.py::_tpms_field_gradient` evaluates these nodal approximations:

- Gyroid: f_G=sin X cos Y+sin Y cos Z+sin Z cos X.
- Primitive: f_P=cos X+cos Y+cos Z.
- Diamond: f_D=sin X sin Y sin Z+sin X cos Y cos Z+cos X sin Y cos Z+cos X cos Y sin Z.

The shell midsurface is f=0. These are common trigonometric approximations of TPMS families, not a proof that the discrete surfaces have exactly zero mean curvature. A phase offset changes the location of the repeat relative to the finite specimen boundary; a finite cut can form disconnected fragments even when the infinite periodic architecture is connected.

A Cartesian field grid has (n_x s+1)(n_y s+1)(n_z s+1) samples for scalar samples-per-cell s; spacing along axis i is L_i/(n_i s). scikit-image marching cubes extracts triangles. Extracted nodes differ from sampling-grid points. A count preview uses that production extraction but skips projection and quality auditing, so preview success is not full mesh validity.

Projection/smoothing uses the analytic gradient and Newton-like correction x←x−f(x)∇f/||∇f||². Boundary coordinates remain fixed to their original box faces. The implementation projects the original vertices and applies five conservative Laplacian smoothing stages, each with projection and triangle-turnover rejection. Audits check finite coordinates, duplicate/nonmanifold triangles, compatible orientation, one connected component, presence on envelope faces, no interior free edges, element quality and maximum field residual ≤10⁻⁵. Mean-ratio triangle quality must be ≥0.05; additional relative edge/area gates apply (`geometry.py::audit_mesh`). Rejecting disconnected fragments instead of silently deleting them preserves the requested physical interpretation.

The thin-sheet estimates are V_s≈A_s t, m≈ρ A_s t and relative density ρ_rel≈A_s t/(L_x L_y L_z). They neglect finite-thickness overlap/clipping details. In fixed-thickness mode, t remains the physical input; in target-relative-density mode, t=ρ_rel V/A_s is mesh-area-dependent. For a mesh convergence study, hold physical t fixed rather than accidentally changing thickness with sampled area. Samples-per-cell is a numerical resolution input, not 3D-printer layer height or nozzle width.

## 6. FEM formulation and constitutive model

`deck.py` writes native N–mm–tonne–s decks and `/PROP/SHELL` with Ish3n=30 (DKT18 triangular shell formulation) and five through-thickness integration positions. The model uses three-node shell triangles and an assigned physical sheet thickness; it does not discretise the wall into several layers of solid tetrahedra/hexahedra. It is a shell approximation and may become inappropriate for thick walls; the pipeline warns when thickness exceeds 15% of the shortest unit-cell pitch. Do not describe the project as a custom implementation of the DKT18 element or claim the shell gives calibrated local bending-fracture predictions.

The PLA catalogue uses isotropic, rate-independent elastoplastic `/MAT/LAW36` with ρ=1240 kg m⁻³, E=3000 MPa and ν=0.36; the tabulated equivalent plastic strain/yield stress pairs are (0,52 MPa), (0.02,55 MPa), (1,55 MPa). LAW1 supports linear-elastic reference materials. The table does not mean 100% recoverable elastic strain. There is no calibrated FDM anisotropy, temperature/rate dependence, fracture initiation/evolution, damage softening or element deletion. These PLA inputs are explicitly labelled assumed and uncalibrated (`materials.py`).

The conceptual semidiscrete dynamics is M ü=f_ext+f_contact−f_int−f_damp. Internal force follows element strain-displacement relations and constitutive stress integration, symbolically f_int=Σ_e∫_(Ωe) B_eᵀ σ_e dΩ. The explicit central-difference explanation can use a_n=M⁻¹r_n, v_(n+1/2)=v_(n−1/2)+Δt a_n and u_(n+1)=u_n+Δt v_(n+1/2); cite solver documentation for the exact integration implementation. It is conditionally stable. Characteristic element length and material wave speeds influence the stable step. `/DT` uses the configured scale (default 0.3), not a physical 0.3-second step. Smaller/sliver elements and contact can increase integration cost. No automatic mass scaling is authored.

Impact uses a guided rigid top nodal plane with assigned mass and prescribed initial velocity, above a fixed bottom nodal plane. If a drop-equivalent height h is supplied, v₀=√(2gh), with g=9810 mm s⁻² in this conversion. Gravity is NOT subsequently applied during the simulated contact event. For the published experiment m_i=1 kg and h=100 mm imply v₀≈1.4007 m s⁻¹ and K₀≈0.981 J. The initial gap is 0.5 mm and the physical window is 6 ms; these should be confirmed directly from the publication snapshot.

The rigid nodal-plane fixture ignores specimen shell thickness at platen contact; shell self-contact uses TYPE25 rounded full-thickness gaps, excludes nearby pairs on the same continuous sheet, and does not model edge–edge self-contact. Friction and numerical/contact damping are explicit inputs. The published default friction is 0.2, shell damping 0.0001, contact damping 0.05. Damping contributions must not be conflated with intrinsic PLA energy absorption.

Compression is also supported through a smooth prescribed velocity profile whose integral equals the requested displacement: v(t) is proportional to −30s²(1−s)² over the loading duration (normalised numerically). The explicit solver also handles compression; it is not automatically quasi-static, and the KE/IE screening plus rate/contact/mesh studies are needed.

## 7. Extraction, metrics and numerical checks

`solver.py` runs Starter then Engine with OMP_NUM_THREADS equal to the configured CPU thread count. Starter uses one domain (`-np 1`). Input hashes are checked before/after execution, initial penetrations/unsupported inputs and unreviewed warning IDs reject the case, and Engine must record normal termination. Native history and animation converters produce real CSV/VTK. Force histories require source title metadata; unlabeled native contact impulses are not silently interpreted as force. `extract.py` converts N mm to J by 0.001 and records column provenance.

The displayed contact_force_n is the moving top impactor plane’s axial contact resultant; it is not automatically equal to the bottom transmitted force during transient specimen acceleration. A separate bottom reaction can be extracted. Gap-corrected compression is δ=−u_top−g_initial, with compression positive; maximum compression=max(0,max δ). Peak force=max_t F(t). Impulse J=∫F dt. Signed contact work W=∫F dδ is trapezoidally integrated and converted from N mm to J. Positive-loading work sums increments only where compression increases. Neither is automatically irreversible dissipated energy.

Rebound coefficient e=−v_end/v_initial is reported only after an actual positive-initial/negative-final velocity reversal and low terminal contact force (≤1% peak). Peak internal energy can include stored recoverable energy. `elastic_energy_j` for elastoplastic analysis is a labelled IE−PW estimate, not an independent native elastic-energy output; plastic work is not fracture energy. Impactor kinetic-energy loss can become specimen motion, recoverable strain energy, friction or numerical/contact damping. Do not call it all absorbed/dissipated PLA energy.

For compression, nominal strain is δ/H and nominal engineering stress F/A_envelope. The 2–5% compressive modulus is fit only when the recorded curve spans that interval. Work-to-50%-strain is reported only if the path reaches that strain. These global quantities are not shell-local stress/failure criteria.

Numerical checks in `results.py`:

- Solver successful termination and audited geometry.
- Independent convergence evidence: passed/failed only when explicitly supplied; otherwise unavailable.
- Energy balance max|E_accounted−E_initial−W_external|/max(|E_initial|,max|W_external|,10⁻¹²) ≤5%. Nonoverlapping source energy aggregates avoid double counting.
- Artificial/hourglass energy screen: max of the absolute global OR specimen artificial-energy maxima divided by peak absolute internal energy ≤5%. The two histories remain distinct.
- Impact force–acceleration NRMSE: compare F against m(g−dv/dt), normalized by peak F; active samples exceed 5% peak, endpoints excluded; ≤15%. Differentiation is sampling-sensitive.
- Compression only: monotonic loading and time-matched specimen KE/IE ≤5% after IE exceeds 1% of its peak; a conservative global fallback is clearly identified when specimen energy split is unavailable.

These are application screening thresholds, not a universal validation standard. A passed suite does not establish mesh convergence, agreement with experiments, fracture safety or fabrication performance.

## 8. External software versus custom implementation

External: OpenCourant Starter/Engine and output converters (mechanics), NumPy/SciPy (numerics and connectivity), scikit-image marching cubes (surface extraction), Ollama (local model serving), Qwen3.5 model weights (language/tool decisions), optional Vertex Gemini provider and Google Search grounding, browser WebGL/rendering libraries. Consult actual requirements and web imports before naming additional packages. Matplotlib is used to publish static report/handbook figures, not to compute FEM results.

Custom: parametric schema/catalogue; analytic TPMS field/gradient wrappers, projection/smoothing and audits; exact preflight and cached full validation; native deck/fixture generation; solver setup/integrity adapter and lifecycle; extraction/provenance/metric definitions; chat/tool dispatch; agent-led campaign loop; resource/material boundaries; persistent Markdown/JSON memory and audit ledger; public action/result interface, inline history plots and handbook publication.

Deployment: native Windows and Linux solver packages are selected by platform; no Windows venv is copied to Linux. The Linux web app runs in its own Python venv, loopback port 8765, accessed over an SSH-forwarded laptop port. `scripts/start_server.sh` starts/reuses the native 16-CPU-thread solver web application and private server Ollama service in separate tmux sessions. Qwen3.5-35B-A3B Q4_K_M is the server model; current launch configuration specifies up to 32,768 context tokens. The local provider offers direct versus extended reasoning effort and streams answer text. Local-model web research is disabled; it does not silently call Gemini. The available GPUs accelerate LLM inference; the production OpenCourant solves are CPU threaded. Sixteen configured threads do not imply 16-fold speedup; small models can have threading overhead.

## 9. Limitations to include explicitly

No demonstrated global optimisation/convergence of the agent. No seed-controlled multi-agent/model ablation establishing superiority over random search, Bayesian optimisation, fixed grids or human design. No guarantee every configured iteration finishes: the actual published study paused after 10/13 native completions because the decision tool budget was exhausted. Model-generated reports may confuse feasible/best runs, and publication arithmetic must use deterministic evidence. Full trial context grows with study length even with bounded recent tool messages. Domain guides help but do not make an untrained local model a calibrated mechanical expert.

No experimental validation of this particular printed PLA TPMS impact configuration; any reference/analytical verification in another report section must be labelled separately and not generalized to the whole model. No independent mesh refinement of the compared optimum; changing topology or unit-cell count is not a mesh-convergence study. Geometry-dependent counts, different mass and phase cuts confound any claim of a universal topology ranking. No calibrated printability/overhang/manufacturing constraint, print-path anisotropy, exact finite-thickness CAD mass, damage/fracture, fatigue, environmental ageing or certified product-level acceptance criteria. External comparison errors must be reported as measured, including unfavourable errors.

## 10. Suggested architecture figure content

User task + execution limits → Chat Agent (Qwen/Ollama; evidence tools + guides/memory) → full candidate request → Supervisor (material/count/mesh admission) → full mesh validation → native OpenCourant worker → normalized histories + checks + timings → persistent experiment ledger → Agent next decision / finish / pause. Browser shows public action summaries and real run cards throughout. Draw the persistence/evidence store as a shared side component, not a second design optimizer. Show external validation/reference data as a separate assessment branch, not something automatically used by each FEM step.

