# Local TPMS simulation

The parameterized backend extends the original verified Gyroid impact. It now
prepares Gyroid, Diamond and Primitive structures and accepts catalog or custom
material properties. The original v1 specimen and evidence are retained below.

## Parameterized pipeline

Edit one of the four JSON examples in `params/local_simulation/`:

| Example | Structure/material | Controls demonstrated |
| --- | --- | --- |
| `gyroid_pla_impact.json` | Gyroid / assumed PLA | Fixed thickness, equivalent drop height |
| `diamond_aluminium_compression.json` | Rectangular Diamond / elastic aluminium reference | Physical mesh spacing, X compression, displacement plus hold |
| `primitive_steel_impact.json` | Primitive / elastic steel reference | Nominal density, Y impact, specified velocity |
| `gyroid_custom_compression.json` | Gyroid / custom elastic polymer inputs | Explicit material properties, strain-controlled displacement |

These examples passed preparation and geometry gates. The new Diamond/Primitive
mechanical responses, metal presets, and X/Y production fixtures have not been
verified by new structural solver runs. The four solver references below check
independent coupons; the earlier actual Gyroid impact remains the structural baseline.

| Input | Meaning and unit |
| --- | --- |
| `specimen.topology` | `gyroid`, `diamond`, or `primitive` |
| `dimensions_mm` / `cells_per_axis` | Three X/Y/Z lengths in mm / positive integer cell counts |
| `phase_radians` | Optional three surface phase offsets; invalid cuts fail geometry checks |
| `shell_wall_thickness_mm` **or** `relative_density` | Physical thickness **or** nominal thin-shell `A*t/V` density |
| `samples_per_cell` **or** `mesh_size_mm` | Sampling intervals per cell **or** maximum sampling-grid spacing in mm |
| `material.id` | `pla_assumed`, `aluminium_elastic_reference`, `steel_elastic_reference`, or `custom` |
| Custom material properties | `density_kg_m3`, `youngs_modulus_mpa`, `poissons_ratio`, and optional plastic curve |
| `material.model` | `linear_elastic` or `elastoplastic`; the latter needs `[plastic_strain, stress_mpa]` points |
| `test_type` / `loading_axis` | `impact` or `compression` / `x`, `y`, or `z` |
| `impact.impactor_mass_kg` | Guided top platen mass in kg |
| `drop_height_mm` **or** `initial_velocity_mm_s` | Equivalent drop height **or** initial speed toward the specimen |
| `impact.initial_gap_mm`, `duration_s` | Initial nodal clearance and observation time |
| `compression.terminal_strain` **or** `displacement_mm` | Final engineering strain **or** travel in mm |
| `compression.duration_s`, `hold_duration_s` | Loading time and zero-velocity hold in seconds |
| `compression.platen_mass_kg` | Prescribed platen mass; excluded from specimen inertia screening |
| `contact.platen_friction`, `self_friction`, `self_contact` | Independent friction coefficients and self-contact switch |
| `numerics.shell_damping`, `contact_damping` | DKT18 and TYPE25 numerical damping coefficients |
| `time_step_scale` | Explicit stable-time-step multiplier, greater than zero and at most 0.9 |
| `history_intervals`, `animation_intervals` | Requested temporal output resolution |

The mesh spacing setting is a sampling control, not an exact triangle edge
length. Actual spacing and minimum/mean/maximum edge lengths are saved. It
resolves to `max(6, ceil(max(unit_cell_lengths)/mesh_size_mm))` intervals per
cell. A two-million-grid-point memory guard applies during Python meshing;
there is no Abaqus Learning Edition 1,000-node limit.

Keep thickness fixed for mesh comparisons. Nominal-density mode recalculates
thickness from that mesh's area: copy the resolved thickness from `mesh.json`
into a thickness-controlled request before checking refinement. Density remains
a shell approximation, not a measured print mass. Default phases are topology
specific; the generator rejects disconnected or poor-quality cuts.

All catalog properties are reference inputs. The metal cards are elastic and
cannot predict yielding or crushing. Custom elastoplastic inputs are isotropic,
rate independent, and require increasing plastic strain and nondecreasing
positive stress. No fracture, FDM anisotropy, calibrated damage, or experimental
validation is introduced by selecting a material.

```powershell
.\.venv\Scripts\python.exe -m local_sim capabilities
.\.venv\Scripts\python.exe -m local_sim validate params/local_simulation/diamond_aluminium_compression.json
.\.venv\Scripts\python.exe -m local_sim prepare --config params/local_simulation/diamond_aluminium_compression.json --output runs/inspect_diamond
.\.venv\Scripts\python.exe -m local_sim solve runs/inspect_diamond --solver-root .tools/OpenCourant --threads 4
.\.venv\Scripts\python.exe -m local_sim status runs/inspect_diamond
.\.venv\Scripts\python.exe -m local_sim result runs/inspect_diamond
Start-Process runs/inspect_diamond/report.html
```

`run --config ... --output ...` combines preparation and solving. Use a new
directory for every attempt. `--test` overrides the configured test type;
`--resolution`, `--time-step-scale`, and `--duration` remain available. Compression
duration is loading time; its resolved total duration includes the hold. The
smooth prescribed ramp reaches the requested travel. Slower loading must still
pass specimen inertia and loading-rate sensitivity checks to establish a
quasi-static result. Impact starts at its selected speed, with gravity off.

### Backend contract for the later UI

```python
from local_sim import get_capabilities, resolve_case, run_case, get_run_status, get_run_result
from local_sim.solver import Solver

# request is an ordinary JSON-compatible dict, using schema_version 2.
resolved = resolve_case(request)  # validation only; no meshing or solve
solver = Solver(".tools/OpenCourant", threads=4)  # native Windows
result = run_case(request, "runs/unique_job", solver, progress=print)
```

`get_capabilities()` returns the JSON Schema, default request, material catalog,
units and fixed solver choices. The backend additionally validates physical
cross-field constraints. Schema 2 rejects unknown fields and competing controls.
Legacy `params/local_v1.json` remains accepted, with its fixed thickness taking
precedence over historical target density.

`prepare_case()` and `run_prepared()` are also public for separate worker stages.
`status.json` moves through `preparing → prepared → solving → extracting → completed`
or `failed`. Progress callbacks receive the same JSON stage records; they do not
estimate a percentage inside the engine. Atomic status writes support polling,
and one execution attempt is allowed per directory. A completed execution can
have failed or incomplete numerical checks; the UI must show both statuses.

Jobs save replayable `request.json`, derived `case.json`, `mesh.json`, input
hashes, runtime provenance, real `history.csv`, `summary.json`, actual frame data
in `animation.json.gz`, and the offline `report.html`. Result JSON returns metric
summaries and relative artifact paths, keeping history/frame arrays in files.
Animation displacements use mm and the original mesh node order; mesh indices
are one-based, fixture frame triangles zero-based. No animation is synthesized.
No server, website, AI agent or GitHub publishing is part of this backend.

### Four executed parameter reference cases

All four ran once on the existing Mac VM using pinned OpenCourant ARM64,
two CPU threads. All declared checks passed; no extra solver tests or retries
were performed. The VM was stopped afterward. Inputs, native histories, actual
VTK frames, logs, checks and SHA256 evidence are preserved in
[`results/parameter_pipeline/reference_suite`](../results/parameter_pipeline/reference_suite/suite.json).

| Case | Independent reference | Solver result | Relative error |
| --- | --- | --- | --- |
| Compression: E=1100 MPa, L=8 mm, travel=0.04 mm | `F=EAδ/L`: 352 N | 352.000251 N | 0.0000713% |
| Compression: E=2600 MPa, L=12 mm, travel=0.06 mm | 1872 N | 1872.000450 N | 0.0000240% |
| Impact: E=1800 MPa, L=6 mm, m=0.75 kg, v=80 mm/s | `Fpeak=v√(mk)`: 227.683992 N | 228.367900 N | 0.300% |
| Shell bending: E=2200 MPa, L=12 mm, w=0.6 mm, t=0.15 mm | `k=3EI/L³`: 0.000644531 N/mm | 0.000655587 N/mm | 1.715% |

The compression internal energies were 0.007040007 J and 0.056160050 J,
against 0.00704 J and 0.05616 J. Impact impulse was 0.120150558 N·s against
0.12 N·s (0.125% error). Shell internal-energy error was 1.736%. Maximum energy
balance errors were 0.0478%, 0.1183%, 0.2402%, and 0.0000211% respectively.
Reference acceptance limits stayed at 3% for cube quantities, 5% for shell
quantities and 1% for energy balance; they are not user/AI design controls.

These numerical references establish units, elastic response, inertia, rigid
wall histories and DKT18 bending at the tested values. They do not establish
experimental agreement, plasticity, self-contact crushing, or convergence of
new TPMS cases. The existing completed Gyroid output was also reprocessed:
metrics, energies, acceptance checks and numerical status were unchanged.

To reproduce exactly this bounded reference suite on Windows:

```powershell
.\.venv\Scripts\python.exe -m local_sim reference-suite --output runs/my_four_references --solver-root .tools/OpenCourant --threads 4
```

## Original verified v1 baseline

V1 simulates one Gyroid specimen with assumed PLA using the OpenCourant explicit
finite-element engine. Python checks its geometry, writes solver inputs, runs
the engine, converts actual output, and produces an offline report with
deformation playback and force/energy curves. Abaqus is not required.

The first target is a numerically verified modest impact. Compression shares
the same pipeline, but a slow, converged 50% crushing test remains a separate
verification target. The assumed PLA card does not establish the response of a
real printed specimen.

## Specimen and test

| Quantity | V1 definition |
| --- | --- |
| Structure | Gyroid shell midsurface, 50 × 50 × 50 mm, three cells per axis |
| Surface | `sin(x)cos(y) + sin(y)cos(z) + sin(z)cos(x) = 0`, phase offsets `(0.2, 0.4, 1.0)` radians |
| Density | Nominal 30%, estimated using shell area × thickness / envelope volume |
| Thickness | Fixed 1.5535520045 mm across response convergence meshes |
| Material | Isotropic, rate-independent elastoplastic PLA; density 1240 kg/m³, modulus 3000 MPa, Poisson ratio 0.36 |
| Plastic law | Assumed yield stress 52 MPa, increasing to 55 MPa at equivalent plastic strain 0.02 |
| Impact | Guided 1 kg rigid plane, 100 mm equivalent drop, 0.5 mm initial nodal gap |
| Initial speed and energy | About 1.401 m/s and 0.981 J; initialized at this speed without gravity during the run |
| Compression | Smooth prescribed displacement; default target 25 mm or 50% engineering strain |
| Loading axis | Z |
| Solver | Pinned OpenCourant `latest-20261011`, CPU execution |

`params/local_v1.json` defines the original case; select it explicitly to reproduce
the original 50% compression request. The new default is the schema 2 example,
whose compression target is 5% plus a hold. Fixed thickness preserves the physical
specimen when refining its mesh; estimated shell density changes slightly as
mesh area converges. Recalibrating thickness for every mesh would change the
specimen during a response convergence test.

Geometry checks reject disconnected fragments, nonmanifold edges, inconsistent
normals, sliver elements, and free edges inside the specimen. The specimen must
join both loading faces. Projection and smoothing improve marching-cubes
triangles while preserving the analytic surface and box boundaries. Geometry
quality alone does not establish mechanical response convergence.

## Windows setup

Run PowerShell from the repository root. Python 3.12 or 3.13 satisfies the pinned
dependencies. Explicit environment paths avoid PowerShell activation:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-local.txt
.\.venv\Scripts\python.exe -m local_sim setup
```

`setup` downloads the Windows solver into `.tools/OpenCourant`, verifies its
pinned SHA256 checksum, and records installation provenance. A custom location
can be supplied through `--solver-root` or `OPENCOURANT_PATH`.

The HP Victus has Windows 11, a 14th-generation i7 with 16 cores/24 threads,
24 GB DDR5 RAM, and an RTX 5060 Laptop GPU. Start with four CPU threads and
measure runtime before increasing parallelism. This workflow does not use the
GPU. Native Windows execution must pass all three local benchmarks on that machine;
a passing Mac run does not establish Windows runtime behaviour.

## Independent benchmarks

```powershell
.\.venv\Scripts\python.exe -m local_sim benchmark --kind compression --output runs/local_v1/cube_compression --solver-root .tools/OpenCourant --threads 4
.\.venv\Scripts\python.exe -m local_sim benchmark --kind impact --output runs/local_v1/cube_impact --solver-root .tools/OpenCourant --threads 4
.\.venv\Scripts\python.exe -m local_sim benchmark --kind shell --output runs/local_v1/shell_bending --solver-root .tools/OpenCourant --threads 4
```

The elastic cube compression benchmark checks analytical stiffness `EA/L`,
force, and work. Its free-impact counterpart checks the lightweight cube's
mass/spring limit for peak force, compression, contact timing, impulse,
rebound, and energy accounting. A DKT18 cantilever benchmark checks the same
shell formulation used by the Gyroid against its slender-beam bending limit.
The measured cantilever stiffness differed by 2.54% and its internal energy by
2.53% from that limit; all specified checks passed on Linux ARM64. Each
benchmark writes `benchmark.json` with tolerances
and fails its exit status when a required check fails. These benchmarks do not
validate Gyroid buckling, plasticity, self-contact, fracture, or printed PLA.

## Impact and presentation

Inspect geometry and input decks without solving, then run in a new directory:

```powershell
.\.venv\Scripts\python.exe -m local_sim prepare --test impact --resolution 6 --output runs/local_v1/inspect_impact
.\.venv\Scripts\python.exe -m local_sim run --test impact --resolution 6 --output runs/local_v1/impact_s6 --solver-root .tools/OpenCourant --threads 4
Start-Process runs/local_v1/impact_s6/report.html
```

The report uses actual solver displacement and stress frames at physical
deformation scale. It supports rotation, play/pause, frame selection, force
versus time and displacement, energy curves, quality checks, and CSV/JSON
downloads. Open it in a current Edge, Chrome, Firefox, or Safari browser; no
web service is required.

Stress playback uses the exported scalar von Mises field. Upper/lower shell
stress fields are not available in the current export, so it cannot establish
a bending failure assessment.

Rebuild a completed report without solving again:

```powershell
.\.venv\Scripts\python.exe -m local_sim report runs/local_v1/impact_s6
```

Always use a new output directory for `prepare`, `run`, and `benchmark`. Failed
jobs retain their raw logs and cannot become completed results. The curated
[impact report](../results/local_v1/impact/report.html) and
[verification record](../results/local_v1/verification.json) retain delivered
simulation evidence.

## Compression workflow

```powershell
.\.venv\Scripts\python.exe -m local_sim prepare --test compression --resolution 6 --output runs/local_v1/inspect_compression
.\.venv\Scripts\python.exe -m local_sim run --test compression --resolution 6 --duration 0.2 --output runs/local_v1/compression_02s --solver-root .tools/OpenCourant --threads 4
```

`--duration` changes loading time while retaining terminal displacement. The
example is a candidate run, not an established quasi-static duration. Increase
loading time and compare responses until the specimen kinetic/internal-energy
ratio and rate convergence support slow compression. The inertia screen
excludes prescribed platen translational kinetic energy when the required
histories are available. Explicit integration alone does not make a test
quasi-static.

## Energy interpretation

Histories use seconds, newtons, millimetres, MPa, and joules. The solver uses
consistent N–mm–tonne–s units; N·mm is converted to joules. Rigid-wall histories
require source-aware impulse/force conversion rather than renaming columns.

The pinned native Windows converter has a diagnosed string-termination defect:
an ASCII EOT or RS byte after a ten-character variable label prevents its impulse
selectors from matching, leaving cumulative impulse under a force label.
`conversion.py` repairs only this exact signature with the matching `_TITLES`
identities. It applies the upstream float32 central-difference formula once,
without fitted scaling, and preserves `.csv.raw` plus `.conversion.json` hashes
and correction provenance. Unknown affected fields are rejected; unaffected
native CSV values remain unchanged. Differentiating the printed values can add
rounding noise. The diagnosed [upstream source](https://github.com/OpenCourant/Tools/blob/c58c805696f7364f0efe80b5dd1585f70670232e/output_converters/th_to_csv/src/th_to_csv.c)
is pinned in the correction record.

Results include force, platen motion, impulse, compression, mechanical work,
global internal/kinetic/rotational energy, external work, artificial/hourglass
energy, and separately available specimen plastic work and contact/friction/
damping energies. Impactor velocity supplies a force/acceleration cross-check
and rebound coefficient after separation. Compression metrics include stress,
strain, and work to the reached strain; 50% work stays unavailable if the test
does not reach it.

Peak internal energy contains recoverable deformation. Mechanical work and
impactor kinetic-energy loss are not automatically irreversible absorption.
Global energies and their constituent components are not added twice. Missing
components remain unavailable rather than becoming zero.

## Verification and limits

Quality gates check termination, geometry, energy balance, artificial energy,
and force/acceleration consistency. Compression adds inertia and monotonic
loading checks. Each report gives exact tolerances and values. Missing
convergence evidence keeps results incomplete even if the energy screen passes.

Response comparisons use the same specimen at multiple resolutions and
time steps, measuring force, compression, impulse, and the force curve, with
independent energy checks on each run:

```powershell
.\.venv\Scripts\python.exe -m local_sim run --test impact --resolution 8 --output runs/local_v1/impact_s8 --solver-root .tools/OpenCourant --threads 4
.\.venv\Scripts\python.exe -m local_sim run --test impact --resolution 6 --time-step-scale 0.15 --output runs/local_v1/impact_s6_dt015 --solver-root .tools/OpenCourant --threads 4
.\.venv\Scripts\python.exe -m local_sim verify --coarse runs/local_v1/impact_s6 --fine runs/local_v1/impact_s8 --smaller-step runs/local_v1/impact_s6_dt015 --end-time 0.002
```

`verify` requires identical physical parameters and fixed thickness. The time
step comparison must retain the identical coarse mesh; the mesh comparison
must retain the same time-step scale. Both impacts must finish contact and
rebound within the shared observation window. Peak force, compression, impulse,
and full force-curve relative L2 error must meet 10% mesh and 5% time-step
limits. These declared v1 limits are finite sensitivity screens, not general or
asymptotic convergence. The command records `verification.json` in the finer
run, rebuilds its report, and fails its exit status if required checks fail.

Rigid nodal platen contact ignores shell thickness. TYPE25 shell self-contact
retains thickness and excludes nearby same-sheet pairs; edge-to-edge contact is
absent. These approximations matter particularly in later severe crushing.
There is no fracture, strain-rate dependence, print anisotropy, or calibrated
damage. The 0.981 J impact does not establish fracture or high-energy crushing
performance. Finite-thickness boundary clipping and measured print density are
outside the midsurface density approximation.

Experimental validation requires printed PLA calibration and measured specimen
force/displacement or impact data. Numerical checks demonstrate controlled
behaviour within this model, not agreement with physical tests.

## Mac execution

Geometry, tests, analysis, and reports run directly on the Mac. `setup` selects
Linux ARM64 binaries, which require an existing Lima Linux ARM64 VM. Repository
and solver directories must be mounted read/write at the same absolute paths
used by Python. VM creation is separate from this CLI.

```bash
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements-local.txt
.venv/bin/python -m local_sim setup
.venv/bin/python -m local_sim run --test impact --resolution 6 --output runs/local_v1/mac_impact --solver-root .tools/OpenCourant --lima-instance ddp-solver --threads 2
open runs/local_v1/mac_impact/report.html
```

Replace `ddp-solver` with the configured VM name. Use `--limactl` when Lima is
outside `PATH`. The M1/8 GB Mac supports development and smaller checks; the
Victus is the primary machine for larger runs.

## Evidence and code

Every run preserves case/mesh/metadata JSON, input decks, Starter/Engine logs,
binary histories, converted VTK frames, `history.csv`, `summary.json`, and
`report.html`. Provenance includes input hashes, dependency versions, solver
release, platform, threads, and timings.

| Module | Responsibility |
| --- | --- |
| `config.py`, `materials.py` | Validated JSON controls, schema and constitutive catalog |
| `pipeline.py` | Preparation, worker stages, job/result contract and provenance |
| `geometry.py` | Gyroid/Diamond/Primitive generation and topology/element checks |
| `deck.py` | Material, shells, fixtures, contact and outputs |
| `solver.py` | Native/VM execution and failure checks |
| `extract.py` | Source-aware units and real animation fields |
| `conversion.py` | Restricted native converter repair and raw-data provenance |
| `results.py` | Mechanics and numerical quality gates |
| `verification.py` | Fixed-thickness mesh and time-step sensitivity comparisons |
| `report.py` | Interactive offline presentation |
| `benchmarks.py` | Independent analytical references |
| `reference_suite.py` | Exactly four parameterized numerical reference jobs |
| `cli.py` | Setup, preparation, execution and rebuilding |

Run the checks from the repository root:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```
