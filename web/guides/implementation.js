export default {
  title: 'How the software works',
  description: 'Follow a request from the input form through geometry generation, the native finite-element solver, extraction and the recorded results. This guide describes the code that is actually in this repository.',
  sections: [
    {
      id: 'architecture',
      title: '1. The application in one picture',
      html: `<p>This workspace has three main parts: a browser interface, a Python application and an external native finite-element solver. The browser lets you describe a specimen and inspect results. Python validates the request, creates the mesh and solver input files, starts the solver and converts its outputs. <strong>OpenCourant performs the finite-element time integration.</strong> JavaScript does not calculate a replacement deformation model for the animation.</p>
      <pre><code>Browser form
    ↓ JSON request over localhost HTTP
Python validation → TPMS mesh → Starter / Engine input decks
    ↓ native executable processes
OpenCourant Starter → OpenCourant Engine
    ↓ binary histories and recorded animation files
Native converters → Python extraction and analysis
    ↓ saved JSON, CSV, compressed frames and HTML
Browser WebGL viewer + SVG charts + artifact downloads</code></pre>
      <p>All of this can run on this Windows machine. The application uses a local HTTP server and ordinary files. It has no required cloud service, database, frontend build system, CDN or AI API. A working installation can prepare geometry and inspect saved results even when a solver is unavailable; a new solve requires the native solver installation.</p>
      <p>For control definitions, start with <a href="/guide/inputs">Inputs and workflow</a>. For equations, units and physical interpretation, read <a href="/guide/mathematics">Simulation mathematics</a>.</p>`
    },
    {
      id: 'ownership',
      title: '2. What is project code, and what is external software?',
      html: `<p>It helps to distinguish the numerical engine from the code that builds and operates an experiment. Both matter, but they have different responsibilities.</p>
      <table><thead><tr><th>Component</th><th>Origin</th><th>Responsibility</th></tr></thead><tbody>
      <tr><td>OpenCourant Starter and Engine</td><td>External native software</td><td>Read the finite-element model, initialize it and advance the explicit mechanics calculation. The project invokes these executables rather than implementing a general-purpose finite-element solver.</td></tr>
      <tr><td>th_to_csv and anim_to_vtk</td><td>External native converters</td><td>Convert binary history and animation output into readable CSV and legacy ASCII VTK.</td></tr>
      <tr><td>NumPy</td><td>External Python library</td><td>Array arithmetic, coordinates, vector operations, integration and numerical postprocessing.</td></tr>
      <tr><td>SciPy</td><td>External Python library</td><td>Sparse connectivity graphs and connected-component checks used in mesh auditing.</td></tr>
      <tr><td>scikit-image</td><td>External Python library</td><td>The marching-cubes algorithm that extracts a triangular zero-level surface from the sampled implicit field.</td></tr>
      <tr><td>Python standard library</td><td>Python runtime</td><td>Local HTTP serving, subprocesses, worker scheduling, JSON/CSV files, checksums, compression and filesystem operations.</td></tr>
      <tr><td>local_sim/</td><td>Project-authored Python</td><td>Input schema, material presets, topology equations, mesh improvement and checks, solver decks, orchestration, provenance, extraction, metrics and reports.</td></tr>
      <tr><td>web/</td><td>Project-authored browser code</td><td>Input form, workflow and monitoring interface, help pages, WebGL rendering and SVG charts using native browser APIs.</td></tr>
      <tr><td>Matplotlib, pandas and ReportLab</td><td>External Python libraries</td><td>Additional saved-study plotting, tabular analysis and PDF reporting; these are separate from the core browser rendering.</td></tr>
      </tbody></table>
      <p>The solver download is pinned by release and SHA-256 checksum in <code>local_sim/cli.py</code>. Setup records an installation manifest. The selected executable identities and hashes are also captured for solver execution. A preset material is a project reference input, not a material certificate.</p>`
    },
    {
      id: 'modules',
      title: '3. A practical map of the active source code',
      html: `<table><thead><tr><th>File</th><th>Read it to understand…</th></tr></thead><tbody>
      <tr><td><code>web/index.html</code>, <code>web/styles.css</code></td><td>The page structure and visual layout.</td></tr>
      <tr><td><code>web/app.js</code></td><td>Form state, preset selection, HTTP requests, run selection, job monitoring and presentation of results.</td></tr>
      <tr><td><code>web/wizard.js</code>, <code>web/input-summary.js</code></td><td>Five sequential input sections and a final review, with Back/Next navigation retaining the same controls. Saved-input inspection uses a separate readable summary and exact submitted JSON.</td></tr>
      <tr><td><code>web/monitor.js</code></td><td>Polls the progress endpoint, displays lifecycle stages and actual native timing, and presents bounded raw logs and saved stage outcomes. Pausing terminal reading preserves its text while status and progress keep updating.</td></tr>
      <tr><td><code>web/field-help.js</code></td><td>Maps each input to its explanation and a specific handbook section. The form places this help before its controls and connects it through accessible descriptions.</td></tr>
      <tr><td><code>web/guides.js</code>, <code>web/guides/</code></td><td>Loads the selected handbook chapter, renders its source-grounded sections, searches their full text and tracks the current contents link. Mathematical equations use native MathML or readable formula blocks.</td></tr>
      <tr><td><code>web/workspace.css</code>, <code>web/guide.css</code></td><td>Readable desktop and mobile layouts, keyboard focus, locally scrolling equations/tables and reduced-motion handling. These styles require no frontend build tool or hosted assets.</td></tr>
      <tr><td><code>web/viewer.js</code></td><td>Camera controls, shaders, mesh buffers, recorded-frame playback and stress/displacement color mapping.</td></tr>
      <tr><td><code>web/charts.js</code></td><td>SVG plots of the normalized recorded histories.</td></tr>
      <tr><td><code>local_sim/web.py</code></td><td>Local routes, static assets, saved-run discovery, the single simulation worker and artifact downloads.</td></tr>
      <tr><td><code>local_sim/config.py</code>, <code>materials.py</code></td><td>Allowed inputs, defaults, derived settings, constraints and constitutive properties.</td></tr>
      <tr><td><code>local_sim/geometry.py</code></td><td>TPMS equations, sampling, marching cubes, smoothing, projection, orientation and mesh audits.</td></tr>
      <tr><td><code>local_sim/deck.py</code></td><td>Exact Starter and Engine cards for shells, materials, platens, contact, loading and output.</td></tr>
      <tr><td><code>local_sim/pipeline.py</code></td><td>Preparation and execution stages, protected run directories, input hashes and result contracts.</td></tr>
      <tr><td><code>local_sim/monitoring.py</code></td><td>Stage-event records, bounded log tails and a progress snapshot derived from available execution evidence.</td></tr>
      <tr><td><code>local_sim/cancellation.py</code></td><td>A token belonging to one worker checks for cancellation between pipeline stages and while a native subprocess runs. Windows stops the launched process tree by its PID. The worker releases its slot after cleanup; inputs and partial logs remain archived.</td></tr>
      <tr><td><code>local_sim/solver.py</code></td><td>Native executable selection, Windows runtime paths, CPU threads, process logs and termination checks.</td></tr>
      <tr><td><code>local_sim/conversion.py</code></td><td>A narrowly identified history-converter defect and its recorded correction.</td></tr>
      <tr><td><code>local_sim/extract.py</code></td><td>History identities and units, VTK parsing, node/element mapping, actual frames and stress projection.</td></tr>
      <tr><td><code>local_sim/results.py</code></td><td>Metrics, event detection, energy accounting and numerical check status.</td></tr>
      <tr><td><code>local_sim/report.py</code></td><td>A standalone offline HTML report containing the recorded result data.</td></tr>
      <tr><td><code>local_sim/benchmarks.py</code>, <code>reference_suite.py</code></td><td>Independent analytical coupons and the four-case reference suite.</td></tr>
      <tr><td><code>local_sim/verification.py</code></td><td>Controlled impact mesh and time-step comparisons.</td></tr>
      <tr><td><code>local_sim/cli.py</code>, <code>__main__.py</code>, <code>__init__.py</code></td><td>Command-line entry points and the public Python API.</td></tr>
      </tbody></table>
      <p><code>params/local_simulation/</code> contains editable example requests. <code>tests/</code> covers parameters, geometry, mechanics, converter safeguards, extraction, storage and the HTTP workflow. <code>scripts/</code> contains Windows setup, launch and verification helpers. The repository guide in <code>docs/codebase_guide.md</code> provides a complementary file map.</p>`
    },
    {
      id: 'request-journey',
      title: '4. Follow one compression request from click to files',
      html: `<p>Consider a Gyroid compression experiment. Selecting an example fills a <em>draft request</em>. The selected archive result and the current form are distinct: editing a form does not alter the inputs of an existing run. Validation resolves the draft without running the native solver.</p>
      <ol><li><strong>Validate.</strong> The browser sends the request to the local backend. The backend checks its schema, expands the material preset and derives physical settings. A validation error names the input path that needs attention.</li>
      <li><strong>Create a job.</strong> Prepare or Run creates a unique twelve-character identifier under <code>runs/web/</code>. A job manifest retains the submitted inputs and creation time. One simulation worker is active at a time.</li>
      <li><strong>Prepare.</strong> The pipeline saves the original <code>request.json</code>, constructs the mesh, resolves its thickness and audits it. It writes the resolved <code>case.json</code>, <code>mesh.json</code>, <code>metadata.json</code> and two native input decks.</li>
      <li><strong>Solve.</strong> OpenCourant Starter checks and initializes the model. Engine performs the time integration. Standard output and error streams are saved. A job must pass the explicit termination and input checks before extraction proceeds.</li>
      <li><strong>Convert and extract.</strong> Native tools produce CSV and VTK files. Python normalizes supported converter output, identifies the actual specimen nodes and extracts histories and recorded deformation.</li>
      <li><strong>Analyze and present.</strong> The pipeline saves normalized histories, metrics, provenance, compressed animation and an offline report. The website loads these saved artifacts to draw charts and play frames.</li></ol>
      <p>A typical run directory contains the following evidence. The exact native filenames depend on whether the test is impact or compression.</p>
      <pre><code>runs/web/&lt;job-id&gt;/
  job.json                       Submitted request and job identity
  run/
    request.json                 Original replayable request
    case.json                    Validated and derived settings
    mesh.json                    Midsurface geometry and quality audit
    metadata.json                Units, fixture, inputs and provenance
    compression_0000.rad         Starter model
    compression_0001.rad         Engine controls
    execution.lock               One-attempt execution claim
    starter.log / engine.log     Native process output
    *.stderr.log                 Native process error streams
    *.out                        Native diagnostic and completion output
    *.thy / *_TITLES              Binary history and matching identities
    *.thy.csv                    Native converted history
    frame_000.vtk, …             Actual converted animation frames
    execution.json               Solver identity and execution evidence
    history.csv                  Normalized, labelled history
    animation.json.gz            Compressed actual frame data
    summary.json                 Metrics and numerical checks
    report.html                  Offline interactive report
    status.json                  Latest pipeline state</code></pre>
      <p>Prepare stops before the native solve. Solve continues a prepared job once. Run performs preparation and solving in sequence. A failed run retains its diagnostic evidence; a new attempt belongs in a new directory.</p>`
    },
    {
      id: 'validation-materials',
      title: '5. Input validation is part of the model',
      html: `<p><code>resolve_case()</code> in <code>config.py</code> returns a new resolved dictionary without changing the submitted object. The current request format is schema version 2. Legacy inputs without a version remain supported, with explicit compatibility rules. Unknown keys are rejected so a spelling error cannot quietly become an unused setting.</p>
      <p>The validator rejects nonfinite values and booleans supplied where numbers are required, checks dimensions and integer counts, and enforces mutually exclusive controls. For example, a request selects thickness or nominal relative density; samples per cell or target mesh spacing; drop height or direct initial velocity; terminal strain or absolute compression displacement. This prevents contradictory physical definitions.</p>
      <p>Derived settings include the resolved sampling count, loading-axis height, footprint area, impact velocity, compression travel and total loading-plus-hold duration. Sampling is limited to two million grid points as a preparation memory guard. This guard is not a bound on every later solver or browser allocation.</p>
      <p><code>resolve_material()</code> either expands an unchanged catalog ID or validates explicit custom properties. Catalog IDs cannot be mixed with overrides: use a custom material to change properties. Supported laws are linear elasticity and tabulated elastoplastic hardening. The plastic curve starts at zero plastic strain, uses increasing strain and positive stress, and cannot soften. Softening would need an objective damage model that is outside this implementation.</p>
      <p>The resolved case is the physical definition sent onward to geometry and deck generation. Keeping both the original request and its resolved form makes defaults and derived values inspectable instead of hiding them inside the solver.</p>`
    },
    {
      id: 'geometry-algorithm',
      title: '6. How a TPMS shell mesh is constructed',
      html: `<p>The geometry module generates a triangular <em>midsurface</em>, not a filled voxel solid. Gyroid, Diamond and Primitive each have an analytic periodic scalar field and gradient. Physical coordinates are scaled by the number of unit cells and specimen dimensions, then shifted by the phase offsets.</p>
      <pre><code>For each physical axis:
    intervals = cells × samples_per_cell
    grid_points = intervals + 1
    spacing = physical_dimension / intervals

Evaluate the chosen implicit field on the Cartesian grid.
Use marching cubes to extract field = 0.
Project interpolated vertices back toward the analytic zero surface.
Repeat five conservative smoothing steps, projecting each proposal.
Keep boundary coordinates on their original specimen-box faces.
Reject proposed movements that strongly flatten or reverse triangles.
Orient triangles consistently with the analytic field gradient.
Audit the mesh; reject it if a required check fails.
Attach one-based node identities and boundary-node groups.</code></pre>
      <p>The projection uses the field and its gradient, while smoothing moves a vertex partway toward its neighboring vertices. An initial projection is followed by five smoothing/projection passes. The algorithm preserves the mesh connectivity: it does not quietly delete a small disconnected fragment to make a failing geometry pass.</p>
      <p>The audit checks finite coordinates, valid node references, duplicate triangles, nonmanifold edges, consistent neighboring orientation, a single connected component, minimum edge/area/shape quality and confinement to the specimen box. It also requires the surface to meet the box faces and places free edges only on the box boundary. The final implicit-field residual is checked against a tolerance.</p>
      <p>After finding the mesh area, the pipeline either retains the requested physical wall thickness or estimates a thickness from nominal relative density using the thin-sheet area-times-thickness approximation. The material density, surface area and thickness then give specimen mass. This is an ideal shell estimate; it does not measure print porosity, surface roughness or finite-thickness clipping at the boundary.</p>`
    },
    {
      id: 'deck-generation',
      title: '7. How the project writes the finite-element model',
      html: `<p><code>deck.py</code> turns the validated case and mesh into OpenCourant text input decks. Its integer and floating-point helpers write fixed-width fields: integers use ten-character fields and floating-point values use twenty-character fields. Field placement is part of the native format; arbitrary whitespace edits can change how a card is interpreted.</p>
      <table><thead><tr><th>Model item</th><th>Implementation</th></tr></thead><tbody>
      <tr><td>Specimen</td><td>Three-node DKT18 shell triangles with five through-thickness integration points, using the generated midsurface and resolved wall thickness.</td></tr>
      <tr><td>Material</td><td>LAW1 for linear elasticity or LAW36 with a tabulated yield-stress/plastic-strain function.</td></tr>
      <tr><td>Fixture</td><td>A fixed bottom rigid nodal plane and a guided moving top rigid nodal plane normal to the selected axis. The top node is constrained against transverse motion and rotation.</td></tr>
      <tr><td>Impact</td><td>A platen mass and initial velocity directed toward the specimen. Equivalent drop height is converted to velocity before solving; gravity is off during this solve.</td></tr>
      <tr><td>Compression</td><td>A prescribed smooth velocity history generated from 201 loading-time points and normalized so its trapezoidal integral equals the requested displacement. Velocity becomes zero for the hold.</td></tr>
      <tr><td>Self-contact</td><td>Optional TYPE25 contact with rounded thickness gaps and explicit exclusion of nearby pairs on the same sheet. It retains the full shell thickness for self-contact.</td></tr>
      <tr><td>Engine controls</td><td>End time, explicit time-step scale, periodic history intervals and recorded animation intervals.</td></tr>
      <tr><td>Output requests</td><td>Global/part histories, platen motion, contact forces, displacement and other native animation fields. The website displays the fields its extractor explicitly supports.</td></tr>
      </tbody></table>
      <p>The internal model units are N–mm–s–tonne. Thus MPa is already N/mm², density in kg/m³ is multiplied by 10<sup>−12</sup> to obtain tonne/mm³, and platen mass in kg is divided by 1000. These conversions are written deliberately rather than inferred from numerical magnitudes.</p>
      <p>The fixture approximation matters: nodal plane contact does not include the shell's physical thickness, whereas the optional shell self-contact does. The implementation does not add a solid impactor, gravitational acceleration during the impact solve, material failure, mass scaling, thermal coupling or calibrated print anisotropy.</p>`
    },
    {
      id: 'execution-provenance',
      title: '8. Execution stages, monitoring and reproducibility',
      html: `<p>The pipeline exposes explicit states: preparing, prepared, solving, extracting and completed, with failed available from an unsuccessful stage. The website adds a queued job state before worker execution. The live activity view connects these states to stage results and the available native process logs.</p>
      <p>During a solve, progress can use the solver's reported physical simulation time relative to the requested end time. A percentage based on that clock measures the simulated time interval completed. It is not a proof that the same fraction of wall-clock work is finished: contact, distortion and the stable time step can change computational cost substantially. Any ETA is an estimate and becomes less reliable when the solve changes regime. Preparation and conversion are separate stages, and may have no meaningful numerical percentage.</p>
      <p>Each prepared job is protected against accidental replacement. A nonempty output directory cannot be reused. Before solving, the project checks the hashes of the saved case, mesh and request. The solver wrapper also checks the Starter and Engine deck hashes and confirms that these inputs remain unchanged during execution. An exclusive <code>execution.lock</code> allows only one execution attempt for a prepared directory, including when two callers race to start it.</p>
      <p>JSON state writes use a temporary file followed by atomic replacement. The Windows implementation retries short-lived sharing-lock failures so a polling reader sees a complete previous or new JSON file. Persistent filesystem errors still fail visibly.</p>
      <p>The local server binds to loopback, checks the request host and origin, and restricts downloaded artifacts to allowed names. It schedules one simulation worker to prevent conflicting jobs. This is a local research application, not a multi-user hosted service. New runs are discovered from their manifests after restart; interrupted work is retained and marked failed rather than presented as a finished result.</p>`
    },
    {
      id: 'native-processes',
      title: '9. Native Windows execution, CPU threads and the GPU',
      html: `<p><code>Solver</code> selects the Windows executable names in the solver's <code>exec/</code> directory and prepends the bundled reader, H3D and Intel runtime directories to the child process PATH. It sets <code>RAD_CFG_PATH</code>, <code>OMP_NUM_THREADS</code> and an OpenMP stack setting. This lets native executables find the libraries they need without asking you to copy DLLs into the repository.</p>
      <p>Starter runs first, with one process requested. The project inspects its diagnostic output before launching Engine. Initial penetrations, unsupported fields and unreviewed warning IDs stop the workflow. Warning 312 has a documented exception for this specific rigid-plane fixture and remains in the execution evidence; it is not a general instruction to ignore solver warnings.</p>
      <p>Engine must return successfully and record normal termination. A zero process exit code alone is insufficient. Extraction also checks that the recorded final history time is compatible with the requested end time and history-output interval. Histories and animation are required for the normal completed-result path.</p>
      <p><strong>The configured native simulation path uses CPU computation and OpenMP threads.</strong> The browser uses WebGL for mesh rendering and may use the machine's graphics processor when hardware acceleration is available. Those are different workloads. A rotating GPU-rendered model does not mean the finite-element solve ran on CUDA. The current wrapper does not configure a GPU solver mode.</p>
      <p>Thread count is selected when starting the server or invoking a CLI solve. More threads can slow a small mesh because synchronization overhead dominates. A sensible count depends on mesh size and measured performance; neither maximum thread count nor 100% use of every core is automatically the fastest setup. Increasing animation frequency mainly increases conversion, storage, network-transfer and browser work.</p>`
    },
    {
      id: 'converter-defect',
      title: '10. Native conversion and the narrowly supported history repair',
      html: `<p>The solver produces binary files. <code>th_to_csv</code> converts the history; <code>anim_to_vtk</code> converts each recorded animation file. The project keeps these original files and records the conversion provenance. It does not synthesize a missing force curve or deformation sequence.</p>
      <p><code>conversion.py</code> addresses a specific observed native history-converter defect. In the identified upstream C code, a ten-byte variable label is read into an eleven-byte buffer without explicitly terminating its last byte. The observed control suffixes 0x04 and 0x1e can prevent the converter's impulse selectors from matching, so some force-labelled columns remain cumulative impulses.</p>
      <p>The correction requires the exact matching <code>_TITLES</code> identity file and only accepts documented field/type combinations. Supported affected impulse fields are the requested FN/FT axis components and nodal reaction components. Affected displacement, velocity, acceleration and supported contact-energy fields only need label normalization; their numerical values are retained. Unknown suffixes or unsupported affected fields fail explicitly.</p>
      <p>For an affected impulse channel, the code applies the source-equivalent float32 central finite difference with one-sided endpoint differences exactly once. It preserves a raw CSV backup, records source and file hashes, and verifies those hashes on repeated access so an already corrected force cannot be differentiated again. If the defect is absent, native CSV values and bytes remain unchanged.</p>
      <p>This is a format-specific repair, not a physical calibration or fitted scaling. Differentiating rounded printed values can introduce derivative noise, and the provenance states that precision limit.</p>`
    },
    {
      id: 'extraction-viewer',
      title: '11. Mapping genuine output back to the viewer',
      html: `<p>Native VTK output can reorder nodes and include extra drawing geometry for rigid walls. Reading output rows as if they matched the original mesh order would therefore be incorrect. <code>extract.py</code> maps specimen nodes by their <code>NODE_ID</code> or <code>NUM_ID</code> field and shells by <code>ELEMENT_ID</code>. It rejects missing or duplicated required identities and checks each shell's connectivity against the prepared mesh.</p>
      <p>The custom VTK parser supports the actual legacy ASCII dialect emitted by the native converter, including triangular shells encoded with a duplicated fourth node. Unsupported records fail rather than being guessed. Rigid-wall drawing quads have zero specimen element/node identities and are handled separately. Their finite drawing extents visualize the solver's infinite nodal-contact planes; they are not a newly modeled finite solid impactor.</p>
      <p>Frame displacements come from the native deformed coordinates minus the original coordinates. Where an exported displacement vector exists, the extractor cross-checks it against that coordinate difference. Frames are sorted by actual solver time and must have increasing times. The viewer adds the recorded displacement to the original position and plays discrete exported frames; it does not interpolate a new physical solution between frames.</p>
      <p>History extraction uses specific field titles, object identities and the loading-axis component. It uses the moving top plane's signed normal force, rather than choosing whichever platen has a larger force magnitude. Downward motion is normalized to the documented compression-positive convention, with the initial impact gap removed from platen travel. Native N·mm energies are multiplied by 0.001 to obtain joules and tonne masses by 1000 to obtain kilograms. Each retained channel records its source and conversion.</p>
      <p>For stress coloring, the extractor retains available scalar shell von Mises fields. Where multiple supported scalar fields exist it uses their maximum, then projects element values to nodes using original triangle-area weights. This is an <em>area-averaged display projection</em>, not a direct nodal stress calculation. It only claims upper/lower shell locations when those labels are actually exported. The color field does not establish a calibrated failure criterion or bending-failure prediction.</p>
      <p>The browser receives mesh data, normalized histories and compressed frame data separately. WebGL handles geometry rendering; SVG handles charts. Downloaded history values and plotted values come from the same saved normalized result.</p>`
    },
    {
      id: 'results-status',
      title: '12. A completed computation and an accepted result are different',
      html: `<p><code>results.py</code> calculates metrics from the extracted histories: force, travel, force–displacement work, engineering compression quantities and impact contact/rebound quantities where supported. It also evaluates numerical checks and retains the evidence behind them. Missing energy channels are not silently replaced with zero.</p>
      <p>For the supported single elastoplastic material without damage, the difference between part internal energy and plastic work may be reported as an explicitly labelled elastic-energy estimate. It is not a solver-provided general elastic/plastic split. Global and part hourglass outputs remain distinct when they differ. Self-contact friction energy does not represent every possible friction source at the platens.</p>
      <table><thead><tr><th>Status concept</th><th>Meaning</th></tr></thead><tbody>
      <tr><td>Execution completed</td><td>The native solve and required extraction finished, and the run has a usable recorded output package.</td></tr>
      <tr><td><code>checks_passed</code></td><td>The implemented numerical checks required for that result have passed within their stated scope.</td></tr>
      <tr><td><code>checks_incomplete</code></td><td>Evidence is missing or an assessment such as convergence has not been established. A fresh quick demo may legitimately have this status.</td></tr>
      <tr><td><code>checks_failed</code></td><td>At least one implemented numerical check failed. Completion does not override that failure.</td></tr>
      <tr><td>Experimental validation</td><td>A separate scientific claim. The present workflow records it as false; running successfully does not validate assumed material properties against printed controls.</td></tr>
      </tbody></table>
      <p>The analytical reference suite and impact sensitivity comparisons support different claims. The former tests independent coupon problems; the latter compares selected completed TPMS runs while controlling physical thickness and numerical changes. Neither means every new parameter combination has already been checked. The mathematics guide explains the metrics and checks in detail.</p>`
    },
    {
      id: 'saved-new-legacy',
      title: '13. Saved baselines, new jobs and the older Abaqus workflow',
      html: `<p>The website can show read-only curated baseline results from <code>results/local_v1/</code> and saved analytical references from <code>results/parameter_pipeline/reference_suite/</code>. Opening a saved run reads recorded artifacts; it does not submit a fresh solver job. Loading a saved run's inputs into the form lets you create a separate experiment.</p>
      <p>New website jobs belong under <code>runs/web/</code> and retain their own requests, decks, outputs and logs. These local products and the downloaded <code>.tools/OpenCourant/</code> installation are excluded from ordinary source tracking. Preserve a run directory when reproducing or diagnosing a result; a screenshot alone cannot replace its inputs and raw histories.</p>
      <p>The root-level scripts such as <code>prepare_virtual_matrix.py</code>, <code>run_tpms_drop_impact.py</code> and <code>run_tpms_static_compression.py</code> belong to the historical Abaqus workflow. That path uses Abaqus/CAE and ODB interfaces such as <code>abaqus</code>, <code>abaqusConstants</code> and <code>odbAccess</code>. Pip cannot provide a licensed Abaqus installation. The legacy PowerShell batch scripts also contain installation-specific assumptions.</p>
      <p><code>legacy/tpms_pipeline/</code> preserves an older source snapshot. The solid-block example, historical CSV collectors, notebook and professor-report scripts document that earlier study. They are useful research artifacts, but <code>run_full_pipeline.ps1</code> is not the current website launcher. Rebuilding a PDF from saved CSVs does not reconstruct a missing Abaqus ODB or execute the current native TPMS solver.</p>`
    },
    {
      id: 'developer-entrypoints',
      title: '14. Running and extending the code safely',
      html: `<p>Use the repository virtual environment directly if a shell is not activated. From the repository root, these entry points expose the same backend used by the website:</p>
      <pre><code>./.venv/Scripts/python.exe -m local_sim --help
./.venv/Scripts/python.exe -m local_sim capabilities
./.venv/Scripts/python.exe -m local_sim validate params/local_simulation/gyroid_quick_compression.json
./.venv/Scripts/python.exe -m local_sim prepare --config params/local_simulation/gyroid_quick_compression.json --output runs/manual-demo-001
./.venv/Scripts/python.exe -m local_sim solve runs/manual-demo-001 --solver-root .tools/OpenCourant --threads 4
./.venv/Scripts/python.exe -m local_sim status runs/manual-demo-001
./.venv/Scripts/python.exe -m local_sim result runs/manual-demo-001</code></pre>
      <p>Choose a new output directory each time. The <code>run</code> command combines prepare and solve. The <code>report</code> command rebuilds presentation from recorded data; it does not rerun mechanics. Other commands include <code>setup</code>, <code>benchmark</code>, <code>reference-suite</code> and <code>verify</code>. Use each command's <code>--help</code> for its actual argument contract.</p>
      <p>Python integrations can import <code>get_capabilities</code>, <code>resolve_case</code>, <code>prepare_case</code>, <code>run_prepared</code>, <code>run_case</code>, <code>get_run_status</code> and <code>get_run_result</code> from <code>local_sim</code>. The solver object comes from <code>local_sim.solver</code>. These functions work with JSON-compatible dictionaries and filesystem run directories; they do not require the website.</p>
      <table><thead><tr><th>Extension</th><th>Code that must agree</th><th>Useful verification</th></tr></thead><tbody>
      <tr><td>Add a topology</td><td>Field and analytic gradient in <code>geometry.py</code>, valid phase/default choices, the capability/schema catalog and browser options/help.</td><td>Field/gradient consistency, face-spanning connectivity, orientation and element-quality checks across representative cell counts and cuts.</td></tr>
      <tr><td>Add a material preset</td><td><code>materials.py</code> catalog and descriptions. Existing supported laws can use the shared exporter.</td><td>Input validation, unit conversion, exact card export and an appropriate independent coupon.</td></tr>
      <tr><td>Add a constitutive law</td><td>Material schema, deck cards, compatible histories, energy interpretation and documented model scope.</td><td>Native solver coupon and postprocessing checks. Do not reuse the current IE−PW interpretation automatically.</td></tr>
      <tr><td>Add an output channel</td><td>Deck output request, native converter support, extraction identity/unit rules, stored contract, chart/viewer and download labels.</td><td>Raw-to-normalized identity and unit checks with actual native output. Extend the known-defect repair only with source-backed identities.</td></tr>
      <tr><td>Change fixtures or loading</td><td><code>config.py</code>, <code>deck.py</code>, provenance, result sign/event definitions and help pages.</td><td>Fixture geometry, contact startup, normal termination, independent reference response and complete browser workflow.</td></tr>
      </tbody></table>
      <p>Frontend edits need a page refresh. Python edits need a server restart. The Windows launch helper is <code>scripts/start_windows.ps1</code>; setup and verification helpers are <code>setup_windows.ps1</code> and <code>test_windows.ps1</code>. Follow <code>docs/windows_setup.md</code> for the installed environment and thread-selection notes.</p>`
    },
    {
      id: 'debugging-limits',
      title: '15. Diagnosing a problem and understanding the current boundary',
      html: `<p>Start with the last completed stage, then inspect its saved evidence. This keeps a browser presentation issue separate from a preparation, native process or scientific-check issue.</p>
      <table><thead><tr><th>What you see</th><th>Inspect next</th></tr></thead><tbody>
      <tr><td>Validation fails</td><td>The named JSON field, mutually exclusive inputs and units. Validation does not need a solver.</td></tr>
      <tr><td>Preparation fails</td><td><code>status.json</code>, phase/cell/resolution choices and mesh-quality message. Disconnected pieces are intentionally rejected.</td></tr>
      <tr><td>Starter fails or warns</td><td><code>starter.log</code>, <code>starter.stderr.log</code> and the Starter <code>.out</code> file. Check cards, contact geometry, runtime DLL paths and reviewed warning scope.</td></tr>
      <tr><td>Engine fails or stops early</td><td><code>engine.log</code>, <code>engine.stderr.log</code>, Engine <code>.out</code>, normal-termination evidence and final simulation time.</td></tr>
      <tr><td>Conversion or extraction fails</td><td>Raw binary output, exact matching titles, native CSV, conversion provenance and VTK identities. Keep the full run directory for diagnosis.</td></tr>
      <tr><td>Completed but checks are incomplete/failed</td><td><code>summary.json</code> check details and <code>metadata.json</code>. This is different from failure to launch the Windows software.</td></tr>
      <tr><td>Viewer is blank</td><td>Browser WebGL availability, graphics acceleration and console errors; confirm the selected run actually has mesh/frame artifacts.</td></tr>
      <tr><td>Website will not open</td><td>The terminal's localhost URL, selected port and server process. Start the Python server before opening its HTTP address.</td></tr>
      </tbody></table>
      <p>The implemented workflow supports shell-based Gyroid, Diamond and Primitive impact/compression experiments with the stated fixture and material assumptions. It does not currently implement printer/robot control, AI-driven optimization, calibrated FDM anisotropy, crack propagation, objective material softening, cumulative repeated-impact damage or a GPU-compute finite-element path. Mesh-quality checks, successful execution, numerical sensitivity and physical validation answer separate questions.</p>
      <p>To plan an experiment, return to <a href="/guide/inputs">Inputs and workflow</a>. To connect each setting and output with its governing equations, continue to <a href="/guide/mathematics">Simulation mathematics</a>.</p>`
    }
  ]
};
