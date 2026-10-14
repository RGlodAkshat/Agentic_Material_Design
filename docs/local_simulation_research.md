# Local TPMS Simulation Research and Implementation Roadmap

Prepared for Akshat Kumar on 14 October 2026.

> **Status update, 14 October 2026:** this is the preimplementation audit of the
> historical Abaqus workflow. A local OpenCourant implementation now exists;
> use [Local Gyroid simulation v1](local_simulation_v1.md) for its current setup,
> capabilities, verification status, and limitations. The findings below remain
> a record of the original geometry and results.

The project should retain Python for TPMS geometry, experiment definitions, automation, analysis, and uncertainty modelling, and use a compiled finite-element solver for nonlinear compression and impact. The first milestone is to repair and validate the geometry. The present Gyroid and Diamond meshes have a sampling defect that a solver replacement alone cannot fix.

OpenCourant, the community continuation of OpenRadioss, is the first explicit solver to benchmark. CalculiX is a useful independent structural comparator; FEBio is an alternative for nonlinear implicit mechanics. This is a proposed implementation direction, subject to coupon, contact, shell-bending, and collapse benchmarks on the intended computer.

## Project objective and current scope

The research brief identifies the long-term objective as autonomous discovery of lightweight, bone-inspired structures with high strength in the intended Y direction and strong impact performance, including repeated impacts. The immediate experiment plan establishes a controlled comparison of Gyroid, Schwarz Diamond, and Schwarz Primitive sheet lattices at 15%, 30%, and 45% relative density in a 50 mm cube. The professor's proposed order is simulation, fabrication, experimental validation, then AI-guided iteration.

The experiment plan also covers printability, measured mass and dimensions, compression, energy absorption, optional permeability and vibration response, and process-image monitoring. It requires at least three mechanical replicates per design: 27 lattice specimens for one mechanical test programme, plus material controls. Destructive compression and impact campaigns need separate specimens. Repeated-impact research needs its own protocol and stateful material model; the current single-drop cases do not address it.

The implemented pipeline is:

1. Evaluate an implicit TPMS field and extract its triangular zero-level mid-surface using `scikit-image` marching cubes.
2. Set shell thickness using `t = target_relative_density * envelope_volume / surface_area`.
3. Generate nine impact and nine compression case definitions.
4. Build S3 shell specimens and rigid platens through Abaqus Python.
5. Run Abaqus/Explicit with elastoplastic PLA and general contact, including self-contact.
6. Extract platen histories and global energies; calculate engineering metrics and numerical audit flags; build reports.

The material is assumed isotropic PLA: E = 3000 MPa, Poisson ratio 0.36, density 1240 kg/m³, yield stress 52 MPa, rising to 55 MPa at plastic strain 0.02. Impact starts a guided 1 kg platen at the velocity corresponding to a 100 mm drop, approximately 1.401 m/s and 0.981 J. Gravity is not applied during its subsequent travel. Compression moves the upper platen 25 mm to 50% nominal strain.

No open-source FE solver, scikit-learn model, Bayesian inference, design optimiser, material calibration, damage model, or printer/robot control is implemented yet. The spreadsheet contains planned designs and dimensional-error formulas, with no measured specimen results.

Source: [research brief](research_brief.md), [design matrix](../params/design_matrix.json), [geometry generator](../generate_tpms_surface.py), [impact implementation](../run_tpms_drop_impact.py), [compression implementation](../run_tpms_static_compression.py), and the experiment plan and simulation report listed below.

## Findings that must precede solver migration

### TPMS sampling destroys the intended geometry

The design matrix sets `cells_per_axis = 3` and `samples_per_cell = 2`. The generator therefore uses seven grid points per axis and samples the trigonometric fields at phases 0, π, 2π, and so on. Both Gyroid and Diamond formulas contain sine factors and evaluate to zero everywhere on this grid in exact arithmetic. Their floating-point residuals are approximately 10⁻¹⁵. Marching cubes consequently constructs surfaces from numerical residue rather than a resolved TPMS field.

Two independent audits checked the sampling mathematics and the saved JSON/INP connectivity. The stored meshes used by all three density levels have:

| Topology | Specimen nodes | S3 triangles | Connected components | Components spanning both Z loading faces |
| --- | ---: | ---: | ---: | ---: |
| Gyroid | 548 | 946 | 6 | 1 |
| Diamond | 882 | 864 | 172 | 0 |
| Primitive | 432 | 864 | 1 | 1 |

The largest Diamond component spans only approximately 8.48 mm of the 50 mm height. Broken load paths explain its near-zero initial compression stiffness. Gyroid also needs regeneration despite passing the present energy screen. Primitive avoids the sine-field collapse but remains far too coarse for a converged topology comparison.

Regenerate from the implicit field at increasing resolution; subdividing existing triangles would preserve the wrong shape. Start a geometry study around 8, 12, and 16 samples per cell, then increase until geometry and mechanical responses converge. These are starting resolutions, not acceptance criteria. Check field amplitude, finite/positive triangle areas, coincident nodes, manifold edges, coherent normals, connected load paths, surface intersections, area, and physical thickness. Boundary fragments need investigation rather than an indiscriminate rule that every clipped surface must have exactly one component.

Executing the actual generator reproduced the stored meshes exactly at two samples per cell. At 16 samples per cell it produced 33,404 Gyroid nodes, 22,828 Diamond nodes, and 18,192 Primitive nodes. Diamond then has a large connected component spanning both loading faces. However, Gyroid and Diamond retain a tiny numerical corner triangle, and all three topologies contain near-zero-area triangles despite `allow_degenerate=False`. Diamond at 16 samples has 1,408 triangles below 10⁻¹⁰ mm², including exactly zero-area triangles. Cleaning and quality remeshing must therefore accompany increased sampling.

The surface correction also changes thickness calibration: Diamond 30% requires approximately 2.884 mm thickness on the aliased mesh versus 1.277 mm at 16 samples. Preserve target physical density while repairing geometry; carrying over the old thickness would change the specimen mass materially.

Source: `generate_tpms_surface.py:26–62`, `params/design_matrix.json:5–8`, and mesh JSON/INP files in `../../tpms_pipeline/geometry/` and `../../tpms_pipeline/runs/`. Additional resolution results are in [geometry resolution audit](geometry_resolution_audit.csv).

### Loading direction and contact geometry are inconsistent

The report states Y-direction impact, but both solvers apply motion along global Z and extract `U3`, `V3`, `A3`, or `RF3`. Define design coordinates, printer build direction, and loading direction explicitly. Either rotate the specimen to test the intended Y direction or revise the definition and report consistently; print anisotropy makes the distinction consequential.

The platens are located relative to the mid-surface envelope rather than a verified shell exterior. Stored solver messages show initial overclosures, geometry adjustments, unresolved Gyroid intersections, and automatic contact-thickness reductions. The Gyroid 45% contact-thickness scale reaches 0.54031. These warnings are absent from the current acceptance flag.

The impact extractor calculates compression as `max(0, -U3 - 3 mm)`. Gyroid 45% consequently reports zero compression despite approximately 2.711 mm platen travel and 0.914 J peak internal energy. Define compression from the physical specimen exterior and contact onset, including initialization changes and shell offsets.

Source: `run_tpms_drop_impact.py:111–113,200–216`, `run_tpms_static_compression.py:195–212`, `build_professor_report.py:288`, and `../../tpms_pipeline/runs/gyroid_45_drop_1kg_100mm/`.

### Current energy checks do not establish physical validity

The stored audit identifies 38.13% total-energy drift for Diamond 30% impact and 7.97% for Diamond 45%. Diamond compression fails its kinetic-energy screen at 16.92%, 29.63%, and 23.59%. Independent recomputation from impact CSVs confirmed the drift values. Passing an energy balance cannot validate aliased geometry or an uncalibrated material model.

Compression imposes 25 mm travel over 0.04 s: 625 mm/s and nominal engineering strain rate 12.5 s⁻¹. The experiment plan proposes 5 mm/min, a factor of 7500 slower. Accelerated explicit compression can approximate a quasi-static response for a suitable model, but acceptance requires loading-duration convergence, smooth ramps, and inspection of kinetic/internal energies during the stiffness-fit and collapse intervals. `max(KE)/max(IE)` uses separate maxima and can conceal earlier inertia. Exclude a documented low-energy startup interval when inspecting time-matched ratios.

Peak internal energy includes recoverable elastic storage. Primitive impact histories reach 0.847–0.864 J internal energy, but finish with only approximately 0.00011–0.00088 J internal energy and 0.943–0.949 J kinetic energy. Much of the energy returns through rebound. Record elastic storage, plastic work, frictional dissipation, viscous/artificial energy, and rebound kinetic energy separately. The compression integral is loading work; unloading or energy decomposition is needed to measure irreversible absorption.

The assumed shell volume `A*t` is also the expression used to choose thickness, so the stored estimated relative density is not an independent geometric check. For thick sheets, finite-thickness volume, clipping, curvature, and overlaps matter. Verify a printable solid's volume and compare with printed mass.

Source: [numerical audit](../results/numerical_audit.csv), `audit_odb_energy.py:38–65`, `prepare_virtual_matrix.py:69–76`, `run_tpms_static_compression.py:109–141`, and exported histories under `../../tpms_pipeline/runs/`.

### Workflow reliability needs targeted changes

The actual Git repository is `DDP/Agentic_Material_Design`; `DDP/tpms_pipeline` holds generated meshes and solver products. Shared implementation files are byte-identical. Treat the former as the source tree and preserve the latter as historical evidence.

Replace the hardcoded Windows PowerShell/Abaqus launch path with a cross-platform Python CLI. Separate mesh generation, solver execution, extraction, and reporting so reporting from saved CSVs does not regenerate geometry or require Abaqus. Verify solver terminal status and final simulation time, rather than accepting ODB existence. Merge numerical and geometry quality flags into every result row and make optimisation reject failed cases. Remove fixed case counts, dated outcomes, and topology subsets from report generation when implementing the new workflow.

The separate solid-block baseline also needs total impactor mass corrected: its meshed rigid platen adds approximately 11.43 g to the 1 kg point mass. Initial model kinetic energy is 0.992207 J rather than the 0.980994 J used by its summary. Preserve it as a software benchmark after correcting the accounting.

## Finite element package comparison

Scikit-learn and scikit-fem serve different purposes. The repository currently uses **scikit-image** for meshing. Scikit-learn supplies statistical models; scikit-fem supplies FE assembly. Neither name implies an existing TPMS impact solver.

| Package | Suitable project role | Main qualification |
| --- | --- | --- |
| OpenCourant | First candidate for explicit nonlinear impact and contact-rich crushing | Recently established continuation of OpenRadioss; benchmark the pinned release and required features |
| CalculiX | Structural baseline, stiffness and early compression; secondary dynamic comparison | Supports nonlinear implicit and explicit dynamics, but shell/contact semantics differ from Abaqus |
| FEBio | Nonlinear implicit compression and specialised material modelling | Mac binary/linear-solver tradeoffs; its explicit solver is documented as experimental |
| scikit-fem | Small elastic solid benchmarks, homogenisation, FE learning | An assembly library; the required finite-strain plastic shell/self-contact impact application would need substantial development |
| FEniCSx | Custom solid mechanics, inverse problems, homogenisation, later permeability work | Python interface with compiled C++ core; custom constitutive history/contact and shell mechanics still require implementation |
| SfePy | Python mechanics prototypes and homogenisation | Existing examples help, but do not demonstrate an equivalent robust TPMS crush/impact evaluator |
| GetFEM | Custom C++/Python contact mechanics research | Includes large sliding, friction and self-contact bricks; still requires an application and validation |
| deal.II or MFEM | A custom C++ mechanics solver when solver methods are the research contribution | Strong building blocks and examples, with substantial shell/plasticity/contact integration work |
| MOOSE | Larger constitutive, fracture, contact or coupled-physics research | Broader framework and setup than the immediate migration needs |

### Recommended compiled solver path

OpenCourant describes an explicit solver for crash and impact, with material laws, element formulations, and contact interfaces inherited from OpenRadioss. The former OpenRadioss GitHub endpoint returned 404 during this review. The successor states that the upstream project ended on 1 October 2026. Treat this as the successor's account of the transition. Its solver source is available under AGPL v3. [Project](https://opencourant.org/), [source repository](https://github.com/OpenCourant/OpenCourant).

The download page publishes Linux ARM64 and x86-64 builds, Windows builds, and multi-architecture containers. On the available M1 Mac, a Linux ARM64 container/VM is the proposed execution route; ARM Linux binaries are not native macOS binaries. Pin the release and retain the package or image digest, because the project prunes older release tags. [Downloads and deployment](https://opencourant.org/downloads/).

Translate the mechanics deliberately: triangular-shell formulation and thickness integration, tabulated elastoplastic material, rigid-body mass, platen motion, friction, thickness-aware self-contact, and outputs. SH3N, LAW36 and TYPE7 are starting points to investigate, not guaranteed Abaqus-equivalent settings. An `.inp` converter is a useful import aid but cannot establish physical equivalence. Validate all required features against the selected open release; commercial Radioss documentation can describe additional options.

Reference keyword definitions: [tabulated plasticity LAW36](https://help.altair.com/hwsolvers/rad/topics/solvers/rad/mat_law36_plas_tab_starter_r.htm), [TYPE7 contact](https://help.altair.com/hwsolvers/rad/topics/solvers/rad/inter_type7_starter_r.htm).

CalculiX officially supports nonlinear structural analyses and both implicit and explicit dynamics. Its familiar input syntax reduces authoring effort but does not make this Abaqus deck portable unchanged. Standard S3 shells expand into wedge solids; bending and contact behaviour therefore need explicit comparison. [Capabilities](https://www.dhondt.de/ov_calcu.htm), [official documentation downloads](https://www.dhondt.de/).

FEBio remains a credible nonlinear implicit alternative. Its explicit solver is marked experimental, and its documented default HRZ mass lumping should not be used for shells. [Explicit solver manual](https://febiosoftware.github.io/febio-feature-manual/features/solid_solver_explicit-solid/). Its Apple Silicon guidance describes x86 Mac downloads using Rosetta, and native builds with different sparse solvers whose performance and licensing differ. [Mac guidance](https://febio.org/knowledgebase/tutorials/febio-on-apple-silicon/). Source is MIT licensed; distributed binaries have separate terms. [Licensing](https://febio.org/about/licensing/).

### Python and C++ framework research

Scikit-fem's stated focus is assembling sparse matrices and vectors from weak forms. It is a good optional elastic benchmark tool, not the preferred foundation for the entire impact application. [Documentation](https://scikit-fem.readthedocs.io/en/latest/index.html).

FEniCSx demonstrates nonlinear hyperelasticity and provides Python/C++ interfaces; the upstream repository recommends conda on macOS. It is attractive if custom inverse or continuum formulations become central. Hyperelasticity alone does not reproduce the present elastoplastic crushing problem. [Hyperelasticity demo](https://docs.fenicsproject.org/dolfinx/main/cpp/demos/demo_hyperelasticity.html), [installation guidance](https://github.com/FEniCS/dolfinx).

GetFEM documents large sliding contact, Coulomb friction, and self-contact. deal.II has an elastoplastic contact tutorial. MFEM includes nonlinear elasticity and contact examples using Tribol. These qualify as serious mechanics foundations, but adopting one still means developing a solver application. [GetFEM contact](https://getfem.org/userdoc/model_contact_friction_large_sliding.html), [deal.II step 42](https://dealii.org/9.2.0/doxygen/deal.II/step_42.html), [MFEM examples](https://mfem.org/examples/). SfePy offers mechanics/homogenisation examples; MOOSE offers solid mechanics and contact modules. [SfePy gallery](https://sfepy.org/doc/examples/gallery.html), [MOOSE mechanics](https://mooseframework.inl.gov/modules/solid_mechanics/index.html), [MOOSE contact](https://mooseframework.inl.gov/modules/contact/index.html).

Writing an entire nonlinear FE solver from scratch would shift the DDP towards element technology and contact algorithms. Prefer a mature solver unless that is the intended research contribution. XFEM is not needed to resolve the current geometry or remove the node cap; choose a fracture formulation later from observed failure mechanisms.

## Geometry and material modelling strategy

Use resolved shell mid-surfaces for an economical first evaluator. Separate implicit-field resolution from FE element size so refining the analysis does not silently redefine the physical specimen. Keep the physical thickness fixed within a mechanical convergence study after geometric area has converged.

For higher densities or fracture-sensitive comparisons, compare shells with a finite-thickness solid model. Create a closed printable geometry with a defined wall-thickness construction and independently verify its volume. A constant implicit-field threshold is generally not constant physical wall thickness; use a distance-aware offset or calibrate and measure the resulting geometry. Generate a volume mesh with enough through-thickness resolution to verify bending and plasticity. Gmsh supports discrete-surface remeshing and volume meshing, but an open mid-surface cannot directly define a solid material volume. [Gmsh tutorial 13 and manual](https://www.gmsh.info/doc/texinfo/gmsh.html).

Begin with the existing isotropic elastoplastic card only as a migration benchmark. Calibrate printed control coupons before adding complexity. Introduce print-direction dependence, rate dependence, layer-interface failure, or damage only when data identify the relevant mechanism. A fit to one lattice force curve cannot uniquely identify material stiffness, thickness, friction, hardening, and damage simultaneously.

## Scikit learn and Bayesian inference

### Predicting responses with a surrogate

After geometry and solver checks pass, use a small Gaussian-process surrogate for scalar outputs such as stiffness, transmitted peak force, dissipated impact energy, residual deformation, and mass. Start with a bounded design space: topology, actual relative density, and cell size. Thickness and density are coupled under the current sheet model; do not treat them as freely independent inputs without redefining geometry.

Scikit-learn's `GaussianProcessRegressor` predicts a mean and uncertainty conditional on the selected kernel and fitted parameters. Its standard fit optimises kernel hyperparameters rather than integrating over their full posterior. [Gaussian processes](https://scikit-learn.org/stable/modules/gaussian_process.html). Prefer separate topology models initially, or a categorical-aware model; arbitrary topology numbers imply an unjustified ordering. Split validation by design/specimen, not individual time samples from the same run. Assess held-out error and uncertainty coverage before using predictions for selection.

The current 18 jobs cover only nine designs and two different responses, with invalid geometry and no experimental observations. They are regression fixtures and historical evidence, not trustworthy training labels for design optimisation. Deep graph/field surrogates can be revisited after a sufficiently rich validated trajectory dataset exists. [MeshGraphNets paper](https://arxiv.org/abs/2010.03409).

### Calibrating uncertain material parameters

Bayesian inference asks which parameter values are plausible given measurements:

`posterior(parameters | measurements) ∝ likelihood(measurements | parameters) × prior(parameters)`

Start with coupon data to estimate a small identifiable set, such as elastic modulus, yield response, and hardening. A practical observation model is `measured_force = simulated_force(parameters) + model_discrepancy + measurement_noise`. Account for correlation along a measured curve or use suitable curve summaries; thousands of adjacent samples are not thousands of independent specimens. Propagate posterior uncertainty to held-out lattice predictions and assess posterior predictive coverage.

PyMC supports black-box likelihood wrappers, but gradient-based NUTS needs usable gradients. An external FE executable is not automatically differentiable; thousands of full solves during sampling can be prohibitively expensive. Begin with cheap coupon models or a verified response surface; use gradient-free sampling or a differentiable emulator where appropriate and propagate emulator uncertainty. [PyMC external likelihood guidance](https://www.pymc.io/projects/examples/en/latest/howto/blackbox_external_likelihood_numpy.html).

### Selecting the next design

Bayesian optimisation is a separate task: select the next expensive simulation or experiment using predictions, uncertainty, and an acquisition rule. BoTorch provides models, acquisition functions, and optimisation primitives, including outcome constraints. [Introduction](https://botorch.org/docs/introduction.html), [constraints](https://botorch.org/docs/constraints).

For cushioning, maximise dissipated energy per mass while limiting transmitted force, residual deformation, and printability constraints. For repeated jumping, recovery and durability may be more valuable than maximum one-shot dissipation. Establish that tradeoff before optimisation. Use a small initial design of experiments, sequential selection, FE re-evaluation of selected candidates, and physical confirmation of the finalists. Maintain simulation, experiment, and discrepancy as separate data sources.

## Implementation milestones and verification

| Milestone | Deliverable | Evidence required to proceed |
| --- | --- | --- |
| 1 Geometry repair | Resolved Gyroid, Diamond, Primitive meshes and explicit coordinate convention | Field amplitude, connectivity, intersections, normals, area/volume and density checks; refinement results |
| 2 Solver deployment | Same pinned solver release callable through Python on both target computers | Benchmark completes on each platform; compare responses within declared tolerances and record version, architecture, runtime, peak memory, exit status and outputs |
| 3 Mechanics benchmarks | Elastic block, shell bending, plastic coupon, rigid-platen contact and rebound cases | Analytic/simple reference checks, material curve agreement, correct total mass, momentum and energy balance |
| 4 First lattice | One 30% Gyroid elastic compression case, then nonlinear compression and impact | Mesh/time/contact sensitivity, direct force resultants, completion, energy components, plausible deformation mode |
| 5 Full matrix | All nine designs under compression and impact with common result schema | Geometry/solver quality flags attached to every row; shell/solid check where needed; no failed cases ranked |
| 6 Material and physical validation | Printed controls and replicated lattice tests linked by specimen ID | Actual density, force curves, deformation/failure modes, common energy limits and documented uncertainty |
| 7 Calibration and optimisation | Bayesian material calibration and constrained sequential design selection | Identifiability, held-out prediction error/coverage, valid candidate re-evaluation, measured finalist performance |

Use a proposed 5% change in engineering responses between successive refinements as an initial convergence target, then tighten it where decisions require it. This is a project criterion, not a universal standard. Peak impact force also needs time-step and output-sampling convergence. Compare a corrected model with Abaqus where available; do not demand agreement with aliased historical runs.

Keep a minimal code layout: geometry generation/validation, one exporter/runner for the chosen solver, solver-independent metrics and quality checks, a Python CLI, and existing reporting. Reuse the JSON matrix and TPMS formulas, preserve old runs, and replace Abaqus API/ODB dependencies at their boundaries. Store input/mesh/material hashes, solver version, coordinate axes, units, completion, elapsed time, peak memory, quality flags, and specimen IDs with each new run.

## Local hardware and feasibility

The implementation targets both the Mac and a Windows HP Victus laptop. Akshat reports Windows 11, a 14th-generation Intel Core i7 with 16 cores/24 threads, 24 GB DDR5-5600 RAM, an NVIDIA RTX 5060 Laptop GPU with 8 GB dedicated memory, and a 1 TB NVMe SSD. Runtime and memory measurements on the Victus remain required. The workspace machine identifies as an Apple M1 MacBook Air with 8 GiB RAM and eight CPU cores. At the time of this original audit, no Abaqus, Docker, conda, Gmsh, CalculiX, FEBio, or OpenCourant executable was found on this Mac's PATH.

Keep the Python interface, case definitions, geometry, units, metrics, and solver release shared across platforms. Use the Windows Victus as the primary simulation machine, starting with the published native Windows x86-64 OpenCourant package. Use a Linux ARM64 container/VM on the Mac for development and smaller verification cases. Run the same mechanics benchmarks on both and compare engineering responses within declared tolerances rather than demanding identical output bytes. Measure runtime and peak memory before assigning large meshes or concurrent jobs. A distributed scheduler is unnecessary for this two-computer workflow.

A local open-source solver removes the Learning Edition licensing cap, not memory or time limits. Dassault confirms that Abaqus Learning Edition is Windows-only and capped at 1000 structural nodes. [Official Learning Edition page](https://www.3ds.com/edu/education/students/solutions/abaqus-le).

Begin with one job at a time, compact shell models, restricted field-output frequency, and measured memory/runtime. Increase resolution based on convergence, not a promised node budget. Explicit refinement increases both element work and the number of stable time increments; implicit solid models can require substantial factorisation memory. Do not infer FE acceleration from the RTX GPU alone; verify whether the selected solver and formulation can use it. The feasibility of a fully converged 50 mm, 27-cell fracture/contact model remains a benchmark question on both computers. Target larger confirmation runs at the Victus while keeping the same input and result contracts on the Mac.

## Review coverage and verification limits

All local documents and unique implementation/configuration/notebook sources were reviewed. Duplicate files were identified by hashes and compared; the two binary variants of the six-page simulation report have identical extracted text. The document corpus contains 53 distinct content pages:

- `TPMS_Virtual_Simulation_Report_Akshat_Kumar.pdf`: six pages, including inspection of rendered equations and tables.
- `TPMS_Experiment_Plan.pdf` and `TPMS_FDM_Property_Characterization_Experiment_Plan.pdf`: identical 15-page content, including the copies inside both project trees.
- `DDP_Topic_Research_Report_Alankar_AI_Manufacturing.pdf`: ten pages, including the source list recovered with a second PDF extractor.
- `DDP_Template_Styled_Slides.pdf`: 22 pages.
- All eight Markdown documents, both notebooks, the Excel template, requirements, case/design JSONs, PowerShell scripts, ignore rules and Git attributes.

The eleven unique Python implementations are the geometry generator, case preparer, impact and compression runners, two result collectors, energy auditor, two report generators, solid-block baseline, and orphan-mesh test. Stored JSON meshes/manifests, input decks, CSV histories/summaries and text solver logs were independently audited. Exported impact peaks and compression slopes/integrals reproduce, and input-deck connectivity matches mesh JSON.

Binary ODB/CAE/restart internals were not reopened because Abaqus is unavailable here; full time-matched compression energy histories were not independently reconstructed from ODB. No alternative FE solver was installed or benchmarked, and no original simulation source, report, or result was changed by this review. Package/deployment facts were checked against primary project documentation on 14 October 2026. References in the older project literature lists were read as project context, not treated as independently verified evidence for every historical claim.
