# Validation study: recorded Windows results

Open [Research handbook → Validation & evidence](http://localhost:8765/guide/validation).
The page shows actual values, comparison plots, detailed settings, native logs,
raw histories and a downloadable evidence bundle. The curated record is
[`results/validation_20261016/validation.json`](../results/validation_20261016/validation.json).
The native jobs used the pinned Windows OpenCourant solver with one CPU thread.

## Four literature comparisons

Reference: [Zimmerman et al., *Investigating property-porosity relationships for
micro-architected lattice structures*, Scientific Reports 16, 5521 (2026)](https://www.nature.com/articles/s41598-026-35262-6),
DOI 10.1038/s41598-026-35262-6. Inputs are from Table 1 and
[Supplementary Table S1](https://media.springernature.com/original/springer-static/esm/art%3A10.1038%2Fs41598-026-35262-6/MediaObjects/41598_2026_35262_MOESM1_ESM.pdf).
Experimental targets are approximate digitised markers from
[Figure 5a](https://media.springernature.com/full/springer-static/image/art%3A10.1038%2Fs41598-026-35262-6/MediaObjects/41598_2026_35262_Fig5_HTML.png).

Each specimen has a 40 × 40 × 40 mm envelope and one gyroid cell per axis.
The constituent elastic modulus is 112 GPa. Wall thicknesses are preserved.
All four jobs completed; the table reports their values without fitting the
inputs to the target.

| Published sample | Wall (mm) | Published apparent E (GPa) | Simulated E (GPa) | Signed difference |
| --- | ---: | ---: | ---: | ---: |
| 1 | 0.3000 | ≈0.40 ±0.10 | 0.123956 | −69.01% |
| 7 | 0.7930 | ≈1.08 ±0.10 | 0.772520 | −28.47% |
| 10 | 1.6986 | ≈2.85 ±0.10 | 2.508721 | −11.97% |
| 13 | 3.6386 | ≈8.72 ±0.10 | 7.331943 | −15.92% |

Difference = 100 × (simulated / published − 1). The ±0.10 GPa allowance describes
figure-readout precision, not experimental confidence intervals. Raw measured
curves are not available in the article. The plotted dashed stress–strain lines
are constructed from published modulus × strain, explicitly labelled as such.

![Published and simulated moduli](../results/validation_20261016/plots/experimental_moduli.png)

Our apparent modulus is the least-squares slope of recorded force/1600 mm²
against compressive Green–Lagrange strain, ε = [1 − (1 − δ/40)²]/2, between
0.0005 and 0.002 strain during loading. The simulation ends at 0.003 engineering
strain. It uses an 8 ms smooth loading ramp and 2 ms hold, 12 samples per cell,
time-step scale 0.5, and the production phase [0.2, 0.4, 1.0] radians.

## Numerical sensitivity

Three additional native jobs keep sample 7's physical dimensions, thickness,
material and final displacement fixed:

| Change | Measured E (GPa) | Change from sample 7 baseline |
| --- | ---: | ---: |
| Mesh: 12 → 16 samples/cell | 0.755333 | −2.2248% |
| Time-step scale: 0.5 → 0.25 | 0.772518 | −0.000149% |
| Loading and hold durations doubled | 0.772578 | +0.007539% |

All three met the declared screens (10% mesh, 5% time-step/rate). These are
single perturbations on one anchor, not a proof of convergence at every density.
The original production reports retain `checks_incomplete` because their own
convergence gates require additional studies. They have not been rewritten as
validated results. Fitted R² for the four baseline cases is at least 0.99983;
specimen kinetic/internal energy in the fitted interval is at most 0.172%.
Prescribed platen kinetic energy is excluded from that ratio.

## Four independent mechanics checks

These are fresh native executions, separate from the literature cases:

| Reference case | Independent reference force (N) | Recorded force (N) | Absolute force difference |
| --- | ---: | ---: | ---: |
| 8 mm axial coupon, E = 1100 MPa | 352 | 352.000251 | 0.0000713% |
| 12 mm axial coupon, E = 2600 MPa | 1872 | 1872.000450 | 0.0000240% |
| Elastic impact, 6 mm cube, 0.75 kg, 80 mm/s | 227.683992 peak | 228.367900 peak | 0.3004% |
| 12 mm cantilever shell strip | 0.00002578125 | 0.00002622349 | 1.7153% |

All four passed their declared checks, including additional stiffness, work,
energy, timing or displacement checks stored in `reference_suite.json`.
Axial force uses F = EAδ/L; the elastic collision uses the mass–spring solution;
the slender strip uses δ = FL³/(3EI), I = bt³/12. See
[OpenStax: elastic modulus](https://openstax.org/books/university-physics-volume-1/pages/12-3-stress-strain-and-elastic-modulus),
[OpenStax: harmonic motion](https://openstax.org/books/university-physics-volume-1/pages/15-1-simple-harmonic-motion)
and [MIT: cantilever mechanics](https://ocw.mit.edu/courses/2-080j-structural-mechanics-fall-2013/de27f1d8f647ff995771d4b8d48d34bc_MIT2_080JF13_Recitation5.pdf).

## Inputs that remain approximate

The geometry phase and original STL are unavailable. The source's bonded face
plates are approximated using production guided contact planes. Poisson ratio
0.34, density 4430 kg/m³ and platen friction 0.2 are explicit assumptions.
The source's strain rate is not reproduced; slower-rate sensitivity checks the
accelerated explicit approximation. The source's 112 GPa modulus is a modelling
parameter, not a newly measured coupon calibration.

The published nominal relative densities are 3.1%, 7.5%, 15% and 30%; our
uniform-shell A·t/V values are 2.342%, 6.192%, 13.262% and 28.410%. Both are
shown in the handbook. Thickness has not been changed to force density agreement.
One initial zero-phase preparation probe failed the geometry projection gate;
its failed status and original request are retained in the evidence package.

These results support the tested elastic mechanics and quantify the present
model's agreement with four published configurations. They do not establish
fracture, crushing, repeated-impact survival or printed-PLA accuracy. Agreement
must be assessed against the intended application's tolerance and the remaining
input differences.

## Reproduce and inspect

From the repository root, use a fresh output folder:

```powershell
.\.venv\Scripts\python.exe -X utf8 -m local_sim reference-suite --output runs/my_validation/references --solver-root .tools/OpenCourant --threads 1
.\.venv\Scripts\python.exe -X utf8 scripts/run_validation_study.py --output runs/my_validation/literature --sensitivities --threads 1
```

The runner records failures/timeouts and never substitutes predicted values.
`--resume` reuses only completed work with exactly matching requests. See
[`examples/validation_literature/`](../examples/validation_literature/) for the
frozen protocol, source-image checksum, digitisation coordinates and inputs.

The published package includes 223 evidence files plus a SHA-256 manifest. Native
input decks, engine/starter logs, converted raw histories, requests, metadata,
checks and interactive offline reports are preserved. Binary restart databases
remain in the original ignored `runs/validation_20261016/` folders.
Download the ZIP from the handbook; verify it with:

```powershell
Get-FileHash -Algorithm SHA256 .\validation_evidence.zip
```

The expected hash is displayed on the page. The read-only artifact API checks
each file against the recorded hashes before serving it. Hashes establish file
integrity, not independent certification of the experiment.
