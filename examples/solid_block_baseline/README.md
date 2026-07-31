# Automated Abaqus impact benchmark

This is the first validation case for the future lattice/AI workflow. It runs a
30 x 30 x 40 mm solid block between a fixed rigid base and a 1 kg rigid impactor.
The impactor starts 5 mm above the block with the velocity equivalent to a 100 mm
free drop (about 1.40 m/s, 0.98 J).

The model uses mm, N, s, tonne, and MPa. The PETG values are only a placeholder
linear-elastic material model, so this run validates the software pipeline rather
than the real mechanical performance of a printed part.

## Run

Open PowerShell in this directory and run:

```powershell
.\run_baseline.ps1
```

Outputs will be under `runs/solid_block_baseline/`:

- `solid_block_baseline.odb`: Abaqus result database.
- `impactor_history.csv`: displacement, velocity, acceleration, and estimated contact force.
- `energy_history.csv`: internal, kinetic, and total energy for the explicit-solver energy check.
- `summary.json`: peak force and maximum downward displacement.
- `parameters_used.json`: immutable record of the case settings.

## Next changes

1. Replace the placeholder PETG model with material data from printed tensile coupons.
2. Replace the solid block generator with an octet-lattice generator.
3. Run batches that vary cell size, strut diameter, impactor mass, and drop height.
4. Train an optimizer only after simulation results have been experimentally validated.
