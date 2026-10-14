# Agentic Material Design

Local finite-element impact and compression simulations for TPMS structures.

The current v1 uses Python and the open-source OpenCourant explicit solver for
one corrected Gyroid specimen with assumed PLA properties. It generates a mesh,
runs the physics solver, extracts real deformation frames and force/energy
histories, and presents an offline interactive report. Abaqus is not required
for this workflow. Agentic optimisation is outside v1.

> **Research status:** PLA is uncalibrated. Read each report's numerical quality
> gates before interpreting its curves. Independent elastic benchmarks check
> solver units, force, energy and shell bending; they do not establish experimental accuracy.
> The older Abaqus study used a coarse mesh and is retained as historical data.

## Local simulation v1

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

See [the v1 guide](docs/local_simulation_v1.md) for setup, compression, mesh and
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
├── tests/                        # Geometry and numerical-analysis checks
├── notebooks/                    # Short professor/demo walkthrough
├── results/                      # Curated CSV outputs and numerical audit
├── docs/
│   ├── plans/                    # Original TPMS experiment plan
│   ├── reports/                  # Curated professor-facing simulation report
│   └── research_brief.md         # Initial research scope and hardware context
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
