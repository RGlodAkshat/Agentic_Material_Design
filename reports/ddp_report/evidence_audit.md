# DDP report evidence audit

Audit scope: preserved local records only; no new simulations, no website chat prompts, no cloud queries. The main scientific contribution supported here is an agent-led, auditable computational design investigation. This audit is not an experimental certification.

## Experiment 1: exact outcome

- Campaign `4cf3d7f4a412`, chat `d3529c6f9a26`; recorded19October2026.
- Planned13 submitted attempts;10 submitted and10 native solver runs completed. Three mesh validation failures were rejected before submission and do not consume simulation count. Three attempts remain.
- Status **paused**, not completed: Agent used its 12-action decision budget without choosing an experiment or finishing; paused without fallback; no replacement experiment was selected.
- The requested final report was not formally completed by the agent. The lowest-force feasible tested candidate is selected from measured records for this publication, not claimed as a global optimum.
- Model in campaign record: `qwen3.5:35b`; effort `auto`. All native runs record16 solver threads.
- Total elapsed84.6429min; sum of engine wall times76.5489min; sum of per-case worker times81.2859min. These timing scopes differ and should not be mixed.
- Objective: minimise peak moving-impactor contact force, subject to maximum compression<=2.5mm and specimen mass<=50g. All10 completed candidates satisfy these chosen constraints. They are not physical safety standards.

### Full measured design table

| Run | Topology | Cells | Wall mm | Phase rad | Nodes | Triangles | Peak N | Compression mm | Mass g | Engine s |
|---:|---|---|---:|---|---:|---:|---:|---:|---:|---:|
|1|gyroid|3x3x3|1.553552|[0.2, 0.4, 1.0]|16554|31644|5309.9970|0.3770728|45.220660|1097.920|
|2|diamond|2x2x2|1|[0.2, 0.4, 1.0]|6348|11872|4228.1330|0.4682546|24.300790|207.150|
|3|primitive|2x2x2|1|[0.2, 0.4, 1.0]|3944|7360|1534.6310|1.2113230|14.682780|424.239|
|4|primitive|2x2x2|1.2|[0.2, 0.4, 1.0]|3944|7360|1802.7820|1.0500640|17.619340|475.779|
|5|primitive|2x2x2|0.6|[0.2, 0.4, 1.0]|3944|7360|862.3380|1.8296470|8.809670|290.654|
|6|primitive|3x3x3|0.6|[0.2, 0.4, 1.0]|12978|24840|1591.4890|1.1709360|13.214230|1124.325|
|7|diamond|3x3x3|0.6|[0.2, 0.4, 1.0]|20808|40068|4115.4930|0.4865630|21.867710|669.646|
|8|primitive|2x2x2|0.6|[0.0, 0.0, 0.0]|3936|7360|1107.1100|1.6276200|8.807347|79.154|
|9|primitive|2x2x2|0.6|[1.0, 1.0, 1.0]|3936|7264|850.0244|1.8610490|8.809886|116.510|
|10|primitive|2x2x2|0.6|[0.5, 0.5, 0.5]|3936|7360|1078.9130|1.6739780|8.811844|107.561|

### Baseline versus preferred tested design

Run1 -> Run9: force5309.997 ->850.0244N, **83.991998% reduction**; mass45.220660 ->8.809886g, **80.518007% reduction**; maximum compression0.3770728 ->1.861049mm. Run9 is Primitive2x2x2,0.6mm thickness,phase[1,1,1],3936nodes7264triangles.
- Peak-force time increases0.7260136 ->1.98505ms; restitution decreases0.968908714 ->0.786700211. These are measured response summaries, not evidence of fracture survival.
- A more controlled local comparison is Run5 ->Run9: both Primitive2x2x2,0.6mm thickness, same envelope/material/loading; phase changes[0.2,0.4,1] ->[1,1,1]. Force reduction is only1.427932%, with slightly different boundary meshes/mass. The overall84% result combines topology, cell count, thickness and mass changes.
- Do not call this an equal-mass topology study. Do not call cell-count changes a mesh-convergence study: they change the physical architecture.
- Run5 rationale predicted mass~14g but measured8.81g. Run6 rationale suggested increased cell count could reduce stiffness, but measured force increased862.338 ->1591.489N. This is useful evidence that the LLM hypotheses are fallible and the measured solver outputs must remain authoritative.

### Fixed physical and numerical conditions

- Every completed run:50x50x50mm envelope,11samples/cell, impactor1kg,100mm equivalent drop height, initial gap0.5mm, physical end time6ms, friction0.2, self-contact enabled, shell damping0.0001,contact damping0.05,timestep scale0.3,6000history intervals,60animation intervals.
- Equivalent drop gives initial speed sqrt(2gh)=1.400714m/s and0.981J; gravity is disabled during the subsequent solve. This is not a simulated100mm free fall.
- Material label PLA_ASSUMED_UNCALIBRATED:rho1240kg/m3,E3000MPa,nu0.36; isotropic elastoplastic points(plastic strain,stress MPa):(0,52),(0.02,55),(1,55). No calibrated fracture/damage, print anisotropy or strain-rate curve.
- Campaign UI budgets actually approved30000nodes/60000triangles. The natural-language brief requested22000/43000. All ten actual meshes happen to satisfy the tighter22000/43000 limits. The report should distinguish requested policy from actual enforced budgets.

### Numerical screens and integrity

- Every completed impact run: solver_completed and geometry_quality passed; energy-balance, artificial-energy and force/acceleration screens passed; convergence unavailable, numerical_status checks_incomplete. Never replace this with fully validated.
- Across runs: energy-balance relative-error maxima0.052464%; artificial/peakinternal maximum0.003502%; force-acceleration NRMSE maximum0.169880%. Percentage conversion is100times the stored fraction.
- All11 recorded evidence-file SHA256 hashes match local bytes; baseline andRun9 raw histories each contain6000 rows and reproduce peak forces and compression maxima exactly. Hashes establish file integrity, not independent truth.
- IMPORTANT plotting: history.csv platen_displacement_mm is ALREADY gap-corrected by extract.py:282-284. Use directly for compression; do not subtract0.5mm again. Negative values after rebound do not measure residual specimen damage.
- Peak moving-impactor contact force is not automatically bottom transmitted force,payload acceleration,or local shell stress. Positive loading work includes recoverable elastic energy; it is not irreversible absorption.

## Four independent mechanics verification checks

| Case | Independent reference force N | Recorded N | Absolute force error % |
|---|---:|---:|---:|
|compression_soft_8mm|352|352.000251|0.0000713|
|compression_stiff_12mm|1872|1872.00045|0.0000240|
|impact_6mm_075kg|227.6839915|228.3679|0.3003762|
|shell_bending_12mm|2.578125e-05|2.622348652e-05|1.7153417|

- All four passed predeclared mechanics screens. These fresh native Windows executions used1thread and OpenCourant latest-20261011.
- Axial cubes useF=EA delta/L andU=0.5F delta. Elastic impact usesk=EA/L,Fpeak=v0sqrt(km),deltamax=v0sqrt(m/k),contact durationpi sqrt(m/k). Cantilever shell usesdelta=FL^3/(3EI),I=bt^3/12.
- This verifies tested units, output conversion, simple axial mechanics, elastic collision and shell bending. It does NOT independently validate nonlinear TPMS collapse,self-contact,plasticity,fracture or printed PLA.

## Conditional comparisons with published experimental stiffness

Source: Zimmerman etal., Investigating property-porosity relationships for micro-architected lattice structures, Scientific Reports16,5521(2026), DOI10.1038/s41598-026-35262-6. Exact bibliographic metadata should be independently checked by literature-review agent. Table1 geometry, Supplementary TableS1 E=112GPa, Figure5a digitised orange experimental markers.

| Published sample | t mm | Published E GPa | Sim E GPa | Signed diff % | Nominal relative density % | Sim shell density % | Within20%? |
|---:|---:|---:|---:|---:|---:|---:|---|
|1|0.3000|0.40|0.123956|-69.0111|3.100|2.3424|No|
|7|0.7930|1.08|0.772520|-28.4704|7.500|6.1916|No|
|10|1.6986|2.85|2.508721|-11.9747|15.000|13.2624|Yes|
|13|3.6386|8.72|7.331943|-15.9181|30.000|28.4096|Yes|

- Report all four values. Only2/4 lie within the predeclared20% engineering comparison screen; the28.47% and69.01% discrepancies do not pass. Avoid selecting only the closer two cases or describing28% error as validated accuracy.
- Readout allowance +/-0.10GPa is digitisation precision, not confidence interval or experimental standard deviation. The source text describes lowest-density modulus~0.35GPa, within the0.40+/-0.10 marker readout.
- Four baseline runs:40mm single-cell Gyroid cubes,12samples/cell,816nodes1408triangles,phase[0.2,0.4,1];preserved wall thicknesses,linear-elastic constituent E112GPa,nu0.34,rho4430kg/m3.
- Displacement0.12mm(0.3% engineering strain),8ms loading+2ms hold; apparent modulus fitted to actualF/1600mm2 versus compressive Green-Lagrange strain[1-(1-delta/40)^2]/2 in0.0005-0.002. R2>=0.999834 and fitted specimenKE/IE<=0.171365%.
- Dashed comparison stress-strain lines constructed from published modulus times strain are not raw experimental curves; caption explicitly if reproduced.

### Sensitivity at sample7 only

| Perturbation | E GPa | Change from0.772519647GPa % |
|---|---:|---:|
|mesh|0.755332667|-2.22479524|
|time_step|0.772518499|-0.00014865|
|rate|0.772577886|0.00753881|

- Mesh12->16samples/cell; timestep scale0.5->0.25; loading and hold durations doubled. These three checks pass declared10%mesh/5%time-step/rate screens. A single refinement on one anchor is sensitivity evidence, not asymptotic convergence or accuracy proof for all densities or the PLA impact study.

### Fidelity gaps retained verbatim in source manifest

- The source STL files and exact gyroid phase are unavailable. The production generator uses its documented fixed phase; geometry identity is not established.
- Published sheet thickness is preserved. Thin-shell A*t/V density is reported alongside nominal experimental density; the two are not silently forced to agree.
- Experiments include manufactured face plates; this production model uses guided rigid nodal contact planes and does not reproduce bonded face plates.
- Poisson ratio 0.34, density 4430 kg/m^3 and platen friction 0.2 are explicit assumptions, not values supplied in the cited experimental table.
- The source quasi-static strain rate is 6e-4 /s. The explicit job uses smooth accelerated loading; kinetic-energy and slower-rate sensitivity screens test that approximation.
- The initial-elastic isotropic material uses the source modelling modulus of 112 GPa, itself a literature calibrated parameter. This is not an independently calibrated constitutive validation.
- The source estimates moduli from accepted linear windows up to peak stress; this comparison uses a predeclared 0.05%-0.2% Green-Lagrange strain window.
- Self-contact is disabled for this small-strain elastic comparison. No crushing, fracture or self-contact performance is inferred.

## Detailed Linux server stiffness comparison

- Separate run ca01348dc50d: same sample7 nominal40mm/singlecell/0.793mm elastic Ti64 setup,48samples/cell,11620nodes22336triangles,8threads. ApparentE0.7257425105GPa versus1.08GPa; signed difference-32.8016194%, outside20%screen. This does not supersede the four12sample comparisons or prove PLA impact behaviour.
- Wrapper-measured engine time3182.313001s(53.03855min),totaljob3200.731154s(53.34552min). Observed CPU799.97% over295samples indicates approximately8busy CPUthreads during sampled interval; maximum observed processRSS112.14MiB is a sampled process measurement,not system peak.
- Timing metadata pitfall: benchmark.json native_engine_wall_s=1.45 is the first progress update, not final wall time. Actual final engine.log reports3182.26s. Use wrapper engine_s=3182.313001 instead.
- No controlled multi-thread scaling sweep exists here. Different mesh counts/architectures/materials cannot establish16-thread speedup.

## Recommended publication claims

Supported: An LLM selected successive geometric experiments, used deterministic mesh validation and finite-element tool outputs, and produced10completed impact simulations with persistent inputs/results/decisions. Among tested configurations, Run9 reduced peak contact force by84.0% relative to its heavier/stiffer initial baseline while remaining within the chosen compression/mass limits.

Unsupported: globally optimal material; new chemical material; fracture-safe printed PLA; experimentally validated impact protection;84% superiority of Primitive topology at equal mass;13completedruns; flawless autonomous task completion; all literature validation within20%; exact reproduction of published specimens.

Candidate application framing: reusable inserts or protective packaging for a chosen impact event. The computational objective is reducing impactor contact-force peak while limiting compression and mass. Actual product protection needs transmitted-force/payload modelling, calibrated print properties, repeat impact and physical testing.

## Source files and plot inputs

- `web/guides/experiment-1/snapshot.json`: frozen ten-run summary and allchecks/requests.
- `web/guides/experiment-1/campaign-record.json`: original study state, public agent decisions, tools,meshvalidations,model,notebook.
- `web/guides/experiment-1/run-01-history.csv` and `run-09-history.csv`: actual six-millisecond force/displacement/energy histories; `force-time.svg`,`force-compression.svg` are existing plots.
- `results/validation_20261016/validation.json`: all4reference mechanics cases,4literature cases,3sensitivity cases,provenance.
- `examples/validation_literature/manifest.json` and sample JSON: frozen protocol,digitisation,publishedreferences,assumptions.
- `docs/validation_study.md`, `local_sim/literature_validation.py`: definitions,interpretation,limitations.
- `results/server_comparison_20261018/{comparison.json,benchmark.json,native/history.csv,native/engine.log}`: separate detailed8threadcase.
- `local_sim/extract.py`, `local_sim/results.py`: gap correction,metrics/checkdefinitions.
- `scripts/publish_experiment_1.py`: frozen-publication extraction and SHAchecks.

The companion `evidence_tables.json` contains exact machine-readable values for tables and new plots.

Additional audit checks: requests outside the specimen object and case names are identical across all ten runs; specimen dimensions and sampling are identical. Both baseline and Run 9 raw-history peak force and maximum gap-corrected compression exactly match the snapshot. Thickest published specimen uses a3.6386mm sheet in40mm cell, so thin-shell applicability is another concern for the conditional literature comparison. No zero-error/asymptotic accuracy claim is made.
