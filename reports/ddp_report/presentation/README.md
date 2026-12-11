# DDP Project Presentation

34 widescreen slides with editable text, tables and diagrams, original result charts, specimen renders and detailed presenter notes.

The approved content source is `../DDP_Project_Presentation_EDITABLE.md`. The older `30_Slides.md` file is retained as a previous outline.

- `DDP_Project_Presentation_Akshat_Kumar.pptx`: editable final deck.
- `DDP_Project_Presentation_Akshat_Kumar.pdf`: static PDF rendered by Microsoft PowerPoint.
- `assets/`: recorded-data charts in PNG/SVG, specimen renders and the illustrative compression animation.
- `slide_manifest.json`: slide titles, palette and evidence provenance.
- `canva_design.json`: local account-specific final design links and verification receipt; excluded from Git.
- `qa/`: rendered slides, contact sheets and layout checks; excluded from Git.

## Presentation flow

| Slides | Content |
|---|---|
| 1-2 | IIT Bombay cover and autonomous mechanical-investigation aim |
| 3-4 | End-to-end system overview and detailed decision/execution flow |
| 5-14 | Mechanical tests, inputs, TPMS geometry, mesh, material law, FEM and outputs |
| 15-21 | Qwen specifications, server, knowledge resources, context and tools |
| 22-23 | Iterative feedback, user choices and resource supervision |
| 24-25 | Protective-insert use case and recorded impact-study definition |
| 26-30 | All ten runs, a recorded decision, best candidate, plots and runtime |
| 31-33 | Damage/fracture and LLM limitations; models, knowledge and laboratory tests |
| 34 | Conclusions and discussion |

Resource descriptions on slide 18 use plain-language information types, without file or function names. The tool table appears separately. Detailed content from every approved Markdown section is retained in its corresponding presenter notes.

## Canva and downloadable files

Canva MCP generated a complete 35-page design pass, `DAHZMfi9FvU`. The final PowerPoint applies the reviewed layout while restoring the official logo, original scientific figures and the exact seven-column results table. The current deck removes former slide 8 and contains 34 slides. This verified PowerPoint is imported as a new final Canva copy; local `canva_design.json` records its returned design ID and links.

The user chose to continue with the current connector account and downloadable files. That connector's account may differ from the account signed into the user's browser. The local PPTX and PDF are the primary deliverables and can be imported into the user's own Canva account.

Slide 24 embeds a 61-frame illustrative compression GIF. Deformation is exaggerated and is labelled as a concept illustration. Use PowerPoint Slide Show for the GIF and subtle fades; the PDF contains a static frame. Canva animation playback has not been independently verified.

## Rebuild

From the repository root, using the project environment with python-pptx, Matplotlib, NumPy, Pillow and the geometry dependencies:

```powershell
.venv\Scripts\python.exe -X utf8 reports/ddp_report/build_presentation.py
powershell -NoProfile -ExecutionPolicy Bypass -File reports/ddp_report/presentation/animate_opening.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File reports/ddp_report/presentation/render_presentation.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File reports/ddp_report/presentation/check_text_layout.ps1
```

Rendering and text-fit checks require Microsoft PowerPoint on Windows. The builder reads frozen results and reconstructs undeformed geometry; it does not launch simulations or model inference. Rebuilding locally does not update Canva automatically.

## Evidence and checks

- Frozen data: `web/guides/experiment-1/snapshot.json` and preserved baseline/Run 9 histories.
- The study contains 10 completed simulations out of 13 allowed, followed by a pause. Mesh-validation failures are recorded separately.
- The results table retains all ten rows and all seven columns, including peak force, compression and mass, at the approved display precision.
- Run 9: 850.02 N, 1.8610 mm and 8.810 g. Peak-force reduction versus baseline: 83.99%.
- Model specifications distinguish 35B total from approximately 3B active parameters and the configured 32,768-token context.
- Recorded study: 23 actions. Current interface: 25, including the two printing-export actions.
- Numerical graphs use measured values and physical units. Geometry renders reproduce saved requests, with node counts checked against the snapshot.
- PowerPoint text, tables and flowcharts remain editable. Scientific chart images are accompanied by PNG/SVG source assets.
- Verification confirmed 34 landscape PDF pages, zero page rotation, complete approved presenter notes, an embedded animated GIF and zero PowerPoint text-overflow warnings.

Navy/ivory, teal emphasis, gold Diamond and purple Primitive are used consistently. Run numbers identify designs independently of colour. The final flowchart was inspected for arrow routes and readable labels. The report's source-grounded data and the reviewed outline govern numerical claims.
