# Local Gyroid simulation v1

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

`params/local_v1.json` defines the case. Fixed thickness preserves the physical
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
| `geometry.py` | Gyroid generation and topology/element checks |
| `deck.py` | Material, shells, fixtures, contact and outputs |
| `solver.py` | Native/VM execution and failure checks |
| `extract.py` | Source-aware units and real animation fields |
| `conversion.py` | Restricted native converter repair and raw-data provenance |
| `results.py` | Mechanics and numerical quality gates |
| `verification.py` | Fixed-thickness mesh and time-step sensitivity comparisons |
| `report.py` | Interactive offline presentation |
| `benchmarks.py` | Independent analytical references |
| `cli.py` | Setup, preparation, execution and rebuilding |

Run the checks from the repository root:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```
