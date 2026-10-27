# Detailed server comparison and eight-thread timing baseline

Open [the two-page PDF](Gyroid_Server_Comparison_8_Threads.pdf) or
[the saved website result](http://localhost:8876/results?run=ca01348dc50d).

One native server simulation was submitted through the website, using the
predeclared request in `plan.json`. The reference is sample 7 from Zimmerman
et al., Scientific Reports 16, 5521 (2026),
[DOI 10.1038/s41598-026-35262-6](https://doi.org/10.1038/s41598-026-35262-6).
The published apparent-modulus marker was previously digitised as approximately
1.08 GPa with a +/-0.10 GPa figure-readout allowance, not a confidence interval.
The downloaded Figure 5 matches the existing source checksum exactly.

| Item | Actual recorded value |
| --- | ---: |
| Run ID | `ca01348dc50d` |
| Specimen | 40 mm Gyroid cube; one cell per axis; 0.793 mm shell |
| Sampling | 48 samples/cell; 11,620 nodes; 22,336 triangles |
| Material | Initial-elastic Ti-6Al-4V approximation; E = 112 GPa |
| Loading | 0.3% compression; 8 ms loading + 2 ms hold |
| Threads | 8, observed in native process and Starter output |
| Measured apparent modulus | 0.7257425105 GPa |
| Signed difference from 1.08 GPa | -32.8016194% |
| Fit | 462 loading samples; R-squared = 0.99998632 |
| Maximum specimen KE/IE in fitted interval | 0.0418370% |
| Preparation / Starter | 0.281353 s / 0.311629 s |
| Engine wall time (wrapper measurement) | 3,182.313001 s = 53.03855 min |
| History / animation conversion | 0.015979 s / 1.977275 s |
| Other processing and overhead | 15.831917 s (derived residual) |
| Total job wall time | 3,200.731154 s = 53.34552 min |
| Native Engine wall time printed by solver | 3,182.26 s |
| Native cycles | 2,443,364 |
| Last stable time step | 4.0927 ns |
| Average observed CPU use | 799.97% across 295 process samples |
| Maximum sampled native-process RSS | 112.14 MiB |
| Native CPU user time, printed precision | 25,370 CPU seconds, about 7.05 CPU hours |

The run began at 23:42:42 on 18 October and completed at 00:36:03 on
19 October 2026 (Asia/Kolkata). Exact UTC timestamps are in `benchmark.json`.
Timing excludes browser preflight, pre-preparation queueing, SSH transfer and PDF
generation. Resource sampling started after submission and describes its
observed window, not exact full-run OS accounting. No CPU affinity was forced.

All six available pipeline checks passed; convergence is unavailable. The
reference difference fails the predeclared +/-20% comparison screen. Geometry
identity, boundary conditions/face plates, constituent constitutive provenance
and rate/mesh convergence remain unresolved. This is a conditional initial
stiffness comparison, not experimental validation or a fracture/impact claim.

## Evidence

- `native/`: actual requests, resolved case, audited mesh, histories, solver
  decks, native stdout/stderr, execution metadata, status and lifecycle events.
- `comparison.json`: unmodified comparison extraction and checks, including
  the fixed 0.0005-0.002 compressive Green-Lagrange strain fitting interval.
- `benchmark.csv` and `benchmark.json`: machine-readable timing baseline,
  resource observations, solver/input hashes and comparison rules.
- `resource_samples.jsonl`: ten-second `/proc` resource observations;
  `hardware.json` and `software.json`: machine/runtime context.
- `sources/`: published Figure 5, supplement, digitisation/source record and
  checksums. The dashed graph is modulus times strain, not raw experimental data.
- `submission.json`, `browser-verification.json`, screenshots and progress
  snapshots: browser submission and reopened recorded results.
- `evidence_manifest.json`: SHA-256 hashes of the saved evidence files.

Server raw job:
`/home/akshat/Agentic_Material_Design/runs/web/ca01348dc50d/run/`.

## Later thread-scaling runs

Keep this exact resolved case, phase, mesh, material, loading, integration scale,
output intervals, solver build and code fixed. Change only the server solver
thread count after its worker is idle. Preserve a separate run ID and benchmark
row for each submission; do not overwrite this baseline. Repeat measurements
if estimating performance variability. Compare both Engine wall time and total
job wall time; record concurrent machine load and the same affinity policy.

Relative to this baseline, speedup at T threads is `3182.313001 / EngineTime(T)`.
Relative parallel efficiency is `speedup / (T / 8)`. There is only one measured
thread configuration here; no scaling claim can be made yet. The earlier
236-node PLA smoke test is a different experiment and is not a valid baseline
for this case's speedup.

To rebuild this report without running any simulation:

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/build_server_comparison_report.py results/server_comparison_20261018
```

The builder uses NumPy, Matplotlib, ReportLab and pypdf from the existing local
reporting environment. It requires completed saved evidence and makes no LLM
calls or solver submissions.
