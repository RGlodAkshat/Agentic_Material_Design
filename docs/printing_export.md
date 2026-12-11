# Printing geometry exports

The results page has an on-demand **3D printing package** card. Open a prepared or completed saved run, select the installed H2S nozzle (0.4 mm is initially assumed), and click **Generate printing ZIP**. The export runs in its own worker. Download links appear when the geometry checks and package generation finish. Returning to the run restores its latest export.

The card shows the current stage, elapsed time, last activity and timestamped progress log. During the intersection audit it reports checked faces and nearby face pairs, with an approximate remaining audit time once enough progress has been measured. This estimate covers the audit only; geometry-file, preview, report and ZIP generation follow. The stage percentage is a workflow indicator, not a measured fraction of total wall-clock time. Network failures trigger automatic progress reconnection, and a delayed activity update is visibly labelled.

Status snapshots are served from locked memory so browser polling does not lock the Windows progress file. Atomic disk writes retry temporary Windows/OneDrive sharing violations. A failed worker or persistent save error is shown as a failure with a retry action, rather than leaving a nonterminal progress bar indefinitely. Completed simulation inputs and results are retained.

Agent prompt:

> Generate the 3D printing geometry package for the attached saved run, using the Bambu Lab H2S AMS Combo with a 0.4 mm nozzle. The installed nozzle is not yet confirmed. Do not run a new simulation.

The tools are `generate_print_package(run_id, nozzle_diameter_mm?, nozzle_confirmed?)` and `read_print_export(export_id)`. The chat displays a live export card and the ZIP download. A manufacturing export does not consume a simulation attempt or alter its study permissions. It is generated only on request.

## ZIP contents

| File | Purpose |
|---|---|
| `specimen.stl` | Binary solid mesh; import with millimetre units |
| `specimen.3mf` | The same solid mesh with explicit millimetre units |
| `design_parameters.json` | Original request, resolved case, mesh hash, material assumptions, construction method, bounds, thickness estimates and checks |
| `manufacturing_report.pdf` | Printable one-page lab review sheet |
| `manufacturing_report.html` | Accessible report with linked specimen/section previews |
| `preview.svg` | Undeformed solid preview |
| `section.svg` | Solid intersection with the mid-height source-Z plane |
| `README_PRINTING.md` | Bambu Studio preparation and trial-print instructions |
| `manifest.json` | SHA-256 hashes of the package files |

The ZIP filename includes the source run ID. The original simulation directory, including curated read-only results, is never modified. Exports are stored separately under `runs/web/_printing/`, or the corresponding custom jobs directory. Repeating an identical request reuses a checksum-verified package. No credentials or machine-access information are included.

## Geometry definition and limits

The exporter uses the saved, undeformed triangulated midsurface and its **resolved** shell thickness. In density mode, this is the thickness saved in `mesh.json`. It does not resolve a new thickness from a different sampling grid.

Each saved vertex is displaced by plus/minus half the assigned thickness along its area-weighted surface normal. The two sheets are joined along the original boundary edges. No faces are silently deleted, repaired or smoothed, and no end plates are added. Source X/Y/Z directions are preserved; both STL and 3MF apply the same recorded translation into non-negative printing coordinates.

This is a **faceted normal-offset approximation**, not an exact analytic constant-thickness CAD offset. The lab report includes the nominal offset distance and the minimum/median/maximum separation projected onto the original face normals. It flags minimum separations below 90% of nominal. The outer dimensions can extend beyond the original midsurface envelope; these dimensions and bounds are explicitly reported. Solid volume/mass are calculated from the exported closed mesh and compared with the source thin-shell area-times-thickness estimate.

Checks cover finite values, indices, duplicates, degenerate and inverted triangles, closed two-manifold edges, consistent orientation, a connected solid and positive volume. A spatial broad phase and separating-axis tests check overlapping triangle pairs, including coplanar cases. Shared-vertex/edge pairs are trimmed by a relative factor of 1e-6 to exclude legitimate topology contacts. Intersections below the trimming/numerical tolerance remain unresolved; the result is not a CAD-kernel certification. Failed checks do not release download files.

Budgets: 50 MiB source mesh; 60,000 source vertices; 100,000 source triangles; bounded intersection candidates; 120-second intersection-check deadline; at least 256 MiB free disk. One export worker runs at a time, separately from the native simulation worker. An interrupted export is marked failed at service startup and can be generated again.

## Slicing and printing

The profile records H2S build volume (340 × 320 × 340 mm) and a selected 0.2 / 0.4 / 0.6 / 0.8 mm nozzle. Thin walls trigger a slicing-review warning rather than an automatic failure based on nozzle diameter alone.

This first feature produces geometry and provenance. The generic 3MF is **not** a configured Bambu Studio project or a `.gcode.3mf` sliced plate. Open the geometry in Bambu Studio, select the exact printer/nozzle/filament/build-plate profiles, retain scale, record orientation, inspect all layer paths and removable supports, then save and review the sliced project. Trial-print and measure before printing repeat test specimens. Physical printability and mechanical accuracy remain separate from these numerical geometry checks.

Official references: [H2S specifications](https://bambulab.com/it/support/buying-guide), [Bambu Studio command-line documentation](https://github.com/bambulab/BambuStudio/wiki/Command-Line-Usage).

## API

- `POST /api/runs/{run_id}/printing-export` with `{ "nozzle_diameter_mm": 0.4, "nozzle_confirmed": false }` returns an export ID and status URL.
- `GET /api/runs/{run_id}/printing-exports` lists the latest exports for that saved run.
- `GET /api/printing/exports/{export_id}` returns progress or a failure/completion report.
- `GET /api/printing/exports/{export_id}/printing-package.zip` downloads the complete package after checks pass.
- Other package filenames are individually available under the same URL prefix after completion.

The existing loopback Host/Origin rules apply. Downloads use a fixed artifact allowlist and checksum verification. GET requests do not start work. The normal simulation endpoints, worker, budgets and output files are unchanged.

## Verification

Run `python -m unittest tests.test_printing` for geometry, provenance, file formats, cache integrity, HTTP, same-origin checks and mocked agent-tool integration. The full test suite is `python -m unittest discover -s tests`.

Browser validation exercised the results card, ZIP download, restored state after refresh, mobile layout and the real agent artifact renderer with a deterministic test provider. No new FEM simulation or external LLM request is required for that test. Bambu Studio import/slicing and physical printing require the lab's separate checks.
