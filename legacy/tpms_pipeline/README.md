# TPMS virtual screening pipeline

This repository builds a reproducible, **simulation-only** prototype for 50 mm
TPMS lattice screening. It deliberately distinguishes solver completion from
physical validity: current PLA values are assumed and the Abaqus Learning Edition
forces an ultra-coarse mesh.

## What is automated

- Gyroid, Diamond, and Schwarz Primitive shell mid-surfaces.
- Target relative densities of 15%, 30%, and 45% in a fixed 50 x 50 x 50 mm envelope.
- Abaqus/Explicit drop impact: 1 kg, 100 mm equivalent drop height, 0.981 J.
- Abaqus/Explicit displacement-controlled quasi-static compression to 50% strain.
- ODB extraction to CSV/JSON, numerical energy audits, result matrices, and a PDF report.

## Quick start

Install the normal Python dependencies, then run the pipeline from this folder.

```powershell
python -m pip install -r requirements.txt
powershell -ExecutionPolicy Bypass -File .\run_full_pipeline.ps1
```

To rebuild the CSVs, audit, and reports without re-running Abaqus jobs:

```powershell
powershell -ExecutionPolicy Bypass -File .\run_full_pipeline.ps1 -SkipSolvers
```

The main outputs are:

- `results/virtual_impact_matrix.csv`
- `results/virtual_compression_matrix.csv`
- `results/numerical_audit.csv`
- `results/VIRTUAL_SCREENING_REPORT.md`
- `results/TPMS_Virtual_Simulation_Report_Akshat_Kumar.pdf`

Use `notebooks/professor_demo.ipynb` for a compact walkthrough.

## Scientific status and quality gates

These cases are appropriate for demonstrating the automated workflow, not for
making material-property or topology-ranking claims. The automated audit flags:

- impact cases with relative ETOTAL drift above 5%; and
- compression cases with maximum ALLKE / maximum ALLIE above 5%.

On the current run, Diamond compression is rejected and Diamond 30%/45% impact
has an energy-drift warning. Even audit-passing cases require a refined,
mesh-converged model on a full Abaqus licence, a PLA card calibrated from printed
controls, and physical validation before AI optimisation is allowed to rank them.

## AI hand-off

`params/design_matrix.json` is the single source of truth for each candidate.
An optimiser can propose topology, relative density, wall thickness, cell count,
print parameters, mass, and drop height; this pipeline remains the evaluator and
should store a quality flag with every result.
