# DDP Project report

**Title:** An Agentic AI Framework for Autonomous Computational Experimentation  
**Author:** Akshat Kumar, 22B4513  
**Supervisor:** Prof. Alankar Alankar  
**Institution:** Department of Mechanical Engineering, IIT Bombay  
**Prepared:** 21 October 2026

The report centres on a reusable agent for user-defined computational investigations; the TPMS impact optimisation is its evaluated case study. Generalisation beyond the current tools is a research direction, and the current material-lock policy is distinguished from the broader goal.

The report uses an original two-column academic layout inspired by engineering/conference papers. It is not an official CVPR submission or an institute-mandated thesis template. The source is editable LaTeX and compiles independently of the website.

## Files

- `DDP_Project_Report_Akshat_Kumar.pdf`: compiled report.
- `main.tex`: main LaTeX source; `references.bib`: 16 checked primary/documentation references.
- `figures/*.pdf`: seven included publication figures, including three agent diagrams; PNG previews are also provided locally.
- `results_table.tex`: the ten-run measured table generated from saved evidence.
- `build_figures.py`: rebuild figures/tables from repository evidence; never starts simulations.
- `build_agent_diagrams.py`: draw the agent decision flow and the recorded Run 4-to-5 example.
- `build_report.py`: compile and name the PDF using Tectonic.
- `data/`: frozen snapshots, source hashes and selected raw histories/logs.
- `evidence_audit.md`, `evidence_tables.json`: numerical fact-check and full precision extraction.
- `literature_notes.md`, `architecture_notes.md`: research and implementation audit notes.
- `qa/`: local visual inspections and final layout verification (excluded from the compact LaTeX source ZIP).

## Contents

1. Introduction and motivation, including the protective-insert use case.
2. Literature review: TPMS mechanics, agentic science and industrial tools.
3. Objectives and the force/compression/mass design problem.
4. Agent architecture with three diagrams, the actual tool names and inputs/outputs, and a recorded worked example.
5. Current FEM experiment environment: geometry, material law, explicit dynamics, contact and metrics.
6. Experiment 1 results: all ten runs, measured improvements, plots and timing.
7. Discussion of the agent's decisions, failures and evidence limits.
8. Limitations and future work: cracking and damage, general-purpose LLM errors, larger models, mechanical-knowledge RAG, laboratory printing/testing and reliability evaluation.
9. Conclusion and references.

## Rebuild on this Windows machine

From the repository directory:

```powershell
.\.venv\Scripts\python.exe -X utf8 reports\ddp_report\build_report.py
```

The authoring session installed a portable Tectonic 0.17.0 executable in `%TEMP%\tpms-report-tools`, outside the repository. `build_report.py` finds it there or finds `tectonic` on PATH. If needed, supply `--tectonic "C:\path\to\tectonic.exe"`. Tectonic may require internet to retrieve TeX packages on first use. See the [official installation instructions](https://tectonic-typesetting.github.io/en-US/install.html).

To regenerate the figures from preserved repository evidence before compiling:

```powershell
.\.venv\Scripts\python.exe -X utf8 reports\ddp_report\build_report.py --rebuild-figures
```

This requires NumPy, Matplotlib, SciPy and scikit-image, already present in the local project environment. It reconstructs undeformed geometry for illustration and checks its saved node counts; it does not run FEM or use an LLM.

## Overleaf or a conventional TeX installation

Upload the source ZIP to Overleaf and set `main.tex` as the main document. The included figures and table remove any Python/server requirement for document compilation. On a TeX installation use:

```bash
pdflatex main.tex
bibtex main
pdflatex main.tex
pdflatex main.tex
```

Both a conventional LaTeX build and Tectonic use the same source. Only Tectonic was executed in the authoring session; Overleaf/pdflatex compatibility has not been independently executed.

## Evidence and interpretation

The main study is campaign `4cf3d7f4a412`, **10 completed out of 13 allowed**, paused on an agent decision-budget failure. The paper does not claim thirteen completed trials. Run 9 is the best feasible tested candidate selected from the preserved measurements, not a certified global optimum. The 83.99% force reduction includes changes in topology, wall thickness, cell count and mass.

The verification/literature-comparison section and its figure have been removed from this report. Internal checks do not establish experimental PLA impact validation, fracture safety or physical printability. No new simulation results were generated for this report. The live website was unavailable through the local tunnel during authoring; the report uses the frozen, integrity-checked publication and raw records instead.

Raw evidence additionally remains in `web/guides/experiment-1/`, `results/validation_20261016/` and `results/server_comparison_20261018/` in the repository. The compact source package does not duplicate every native solver artifact; source paths, snapshots, hashes and selected baseline/Run-9 histories/logs make its scope explicit. No `.env`, authentication tokens or SSH credentials are included.
