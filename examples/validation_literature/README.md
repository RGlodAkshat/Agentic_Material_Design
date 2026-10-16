# Literature comparison inputs

These four requests preserve the reported wall thicknesses for samples 1, 7,
10 and 13 in [Zimmerman et al., Scientific Reports (2026)](https://www.nature.com/articles/s41598-026-35262-6),
DOI 10.1038/s41598-026-35262-6. The 40 mm, single-cell gyroid configurations
come from Table 1. The 112 GPa constituent modelling modulus comes from
Supplementary Table S1. Approximate experimental stiffness targets were digitised
from Figure 5a; they are not raw experimental histories.

`manifest.json` records the source locations, image checksum, readout coordinates,
comparison targets, assumptions, fixed fitting window and numerical sensitivity
screens. It was saved before the native comparison runs. The first case's
rounded marker readout is 0.40 GPa; the stated ±0.10 GPa readout allowance also
covers the paper's approximate 0.35 GPa description. It is not a statistical
confidence interval.

The original gyroid phase and STL are unavailable. Requests use the production
phase, uniform shell construction and guided contact planes. Preserve both the
published nominal density and the independently calculated shell A·t/V density.
These are initial elastic comparisons; the source's bonded face plates, crushing
response and complete constitutive model are not reproduced.

From the repository root:

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/run_validation_study.py --output runs/my_validation/literature --sensitivities --threads 1
```

The runner executes all four production simulations and three sample-7
sensitivities sequentially. Each job has a 300-second budget. It records native
failures and timeouts rather than supplying estimated results. Use a new output
directory; `--resume` reuses only completed jobs with exactly matching requests.

Measured results and downloadable evidence are described in
[the study record](../../docs/validation_study.md) and the website's
[Validation & evidence chapter](http://localhost:8765/guide/validation).
