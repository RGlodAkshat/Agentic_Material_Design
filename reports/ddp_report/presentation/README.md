# DDP Project Presentation

30 slides, widescreen 16:9, with editable PowerPoint text, tables and diagrams, numerical charts, specimen renders and detailed presenter notes.

- Account-specific Canva editor/view links are stored locally in `canva_design.json`, excluded from Git.
- `DDP_Project_Presentation_Akshat_Kumar.pptx`: original editable presentation.
- `DDP_Project_Presentation_Akshat_Kumar.pdf`: rendered by Microsoft PowerPoint.
- `assets/`: reproducible chart SVGs/PNGs and undeformed specimen renders.
- `slide_manifest.json`: titles, palette and evidence provenance.
- `canva_design.json`: final Canva design ID, links and verification receipt.
- `qa/`: rendered slides, contact sheets and layout checks.

The final Canva design is **DAHZJmXoUPw**, titled **FINAL · DDP Project Presentation · Akshat Kumar · 30 Slides**. An earlier import without the FINAL prefix was used during checks.

## Rebuild

From the repository root, using the project environment with `python-pptx`, Matplotlib, NumPy, Pillow and the geometry dependencies installed:

```powershell
.venv\Scripts\python.exe -X utf8 reports/ddp_report/build_presentation.py
powershell -NoProfile -ExecutionPolicy Bypass -File reports/ddp_report/presentation/render_presentation.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File reports/ddp_report/presentation/check_text_layout.ps1
```

The rendering/checking scripts require Microsoft PowerPoint on Windows. The builder reads frozen results and reconstructs undeformed geometry; it does not launch FEM simulations or model inference. Rebuilding the local presentation does not update Canva automatically.

## Evidence and design checks

- Source: `web/guides/experiment-1/snapshot.json` and preserved baseline/Run 9 histories.
- The completed study contains **10 successful simulations out of 13 allowed**, followed by a pause. Preparation-validation failures remain distinct.
- Body copy was shortened for presentation; the original 30-slide outline remains in the speaker notes.
- Curves use recorded histories. The generated chart assets are raster/vector figures; text, tables and diagrams remain editable PowerPoint objects.
- PowerPoint rendered 30 landscape pages. Its text bounds reported zero overflow warnings after revision.
- Canva import retained 30 pages, the slide text and the original notes in the initial import; the final import uses the same complete note content.

## Visualisation inventory and local specialist passes

| Visual family | Job and encoding | Evidence / QA |
|---|---|---|
| Software architecture and deployment | Editable component diagrams and directed workflows | Code/deployment notes; inspect direction, labels and boundaries |
| Context and retrieval pipeline | Labelled source groups and directed information flow | `AgentResearcher.context()` and the study tool definitions |
| TPMS specimens | Geometry reconstruction, stable camera and topology colours | Saved requests; node counts asserted against the snapshot |
| Search chart | Zero-based force bars by run, topology colour, best-so-far step | All ten recorded metrics; no smoothed or predicted values |
| Force/travel scatter | Run-number labels and the chosen 2.5 mm constraint | Recorded maxima; staggered labels for nearby observations |
| Force history | Baseline and Run 9 curves in physical milliseconds | All 6,000 rows per run; peak equality asserted |
| Result tables and metrics | Editable text and tables, explicit units | Exact saved values with stated display rounding |
| Limits and future work | Separate physical-model and LLM reliability groups | Consistent with the report and recorded pause |

Local specialist passes followed the data-visualization router, reports/slides automation, architecture-diagram, statistical-honesty and export-testing guidance. Navy/ivory structure, teal focus, gold Diamond and purple Primitive are used consistently. Run numbers provide labels independent of colour. The PowerPoint/PDF and the full Markdown notes provide static/offline access.
