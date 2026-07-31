# Agentic Material Design

Code-first finite-element screening for bone-inspired TPMS lattice structures.

This repository is the simulation foundation for a longer-term autonomous
materials-discovery workflow. It generates TPMS lattice candidates, evaluates
them in Abaqus/Explicit under drop impact and compression, extracts mechanical
metrics, and records numerical-quality checks in machine-readable files.

> **Research status:** the included results are simulation-only preliminary
> outputs. The PLA material card is assumed and the Abaqus Learning Edition
> required a coarse mesh. Do not treat the current values as experimentally
> validated material properties or final topology rankings.

## Research objective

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

## Requirements

- Windows with Abaqus/CAE (Abaqus Learning Edition 2026 was used for the
  preliminary runs)
- Python 3.10+
- `numpy`, `scikit-image`, `matplotlib`, `pandas`, and `reportlab`

Install the normal-Python dependencies:

```powershell
python -m pip install -r requirements.txt
```

## Run the pipeline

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

## Simulation methods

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

1. Mesh convergence on a full Abaqus licence.
2. PLA control printing and material calibration.
3. Physical compression and instrumented drop-impact validation.
4. Comparison of simulated and measured force-displacement/energy curves.
5. Storage of validated print, simulation, and test data under one specimen ID.

## Hardware context

- **3D printer:** Bambu Lab H2S AMS Combo
- **Robotic arm:** Elephant Robotics MyCobot 280 with Jetson Nano

The hardware will be integrated only after the simulation and experimental
workflow is validated manually.
