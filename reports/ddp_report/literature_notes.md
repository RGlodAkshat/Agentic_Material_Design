# Source-verified literature notes for the DDP report

Research checked 21 October 2026. These are synthesis notes, not copied paper text. Bibliographic metadata for the journal papers was checked against publisher/institutional pages and Crossref. Only primary papers, author repositories, solver documentation and official company pages are included. `literature_candidates.bib` supplies the corresponding citation keys.

## Positioning and defensible contribution

The project combines an LLM-selected sequence of geometric experiments with native explicit finite-element execution, mesh validation, bounded execution, persistent evidence, and a browser-based research interface. The demonstrated contribution is an implemented, inspectable agentic engineering workflow and a recorded exploratory design study. It is not the invention of TPMS lattices, automated simulation, generative design, agent tool use, or autonomous materials science. The system changes the architecture of an assumed PLA constituent; this is structural/metamaterial design, not discovery of a new polymer chemistry.

Do not claim that the agent outperforms Bayesian optimization, random search, expert selection, commercial optimization, or a stronger language model: the recorded study has no equal-budget comparative optimizer experiment or repeated independent campaigns. The measured best candidate is the best of those evaluated, not a globally optimal design. Its lower force and smaller mass reflect several simultaneous geometric changes; the study does not isolate a pure topology effect.

For motivation, propose a **replaceable, lightweight protective insert for a compact instrument/package** under a specified guided impact. Reducing moving-impactor contact force while limiting available crush travel is a plausible screening problem. Do not claim certified packaging, a helmet/biomedical device, or actual protection of a payload: bottom transmitted force, payload acceleration, drop orientations, durability and physical qualification have not been measured. A stiff, minimally compressing cushion can increase force; the objective and travel constraint must be explained as a trade-off rather than universally maximizing hardness.

## Primary mechanical-design papers

### 1. `maskery2018tpms`

Ian Maskery, L. Sturm, Adedeji Aremu, Ajit Panesar, C. B. Williams, Chris Tuck, Ricky Wildman, Ian Ashcroft and Richard Hague. **Insights into the mechanical properties of several triply periodic minimal surface lattice structures made by polymer additive manufacturing.** *Polymer* 152, 62–71 (2018; early online 2017). DOI: [10.1016/j.polymer.2017.11.049](https://doi.org/10.1016/j.polymer.2017.11.049).

Primary accessible metadata and abstract: [Coventry University](https://pureportal.coventry.ac.uk/en/publications/insights-into-the-mechanical-properties-of-several-triply-periodi/). [Author manuscript](https://eprints.nottingham.ac.uk/48638/8/1-s2.0-S0032386117311175-main.pdf).

Supports: experimentally and computationally investigated polymer TPMS lattices; topology changes deformation mechanisms and stiffness. Their Primitive lattice was substantially stiffer in their tested configuration; other topologies showed different mechanisms. This is useful motivation for geometry exploration, not a universal ranking. Their polymer, architecture, density/loading and FE representation must not be treated as identical to our assumed PLA impact model. Cite 2018 for the volume, not 2017 simply because it appears in the DOI.

### 2. `zhang2018energy`

Lei Zhang, Stefanie Feih, Stephen Daynes, Shuai Chang, Michael Yu Wang, Jun Wei and Wen Feng Lu. **Energy absorption characteristics of metallic triply periodic minimal surface sheet structures under compressive loading.** *Additive Manufacturing* 23, 505–515 (2018). DOI: [10.1016/j.addma.2018.08.007](https://doi.org/10.1016/j.addma.2018.08.007). [Publisher paper](https://www.sciencedirect.com/science/article/pii/S2214860418304688).

Supports: sheet-based Primitive, Diamond and Gyroid are established energy-absorbing architectures; their 316L compression experiments and nonlinear FE identified different collapse responses. Their Diamond/Gyroid responses and Primitive localization illustrate application dependence. This is metallic compressive-loading evidence, not validation of our PLA guided drop or of our reported 84% change. Avoid transferring a metal topology ranking to PLA.

### 3. `sychov2018pla`

M. M. Sychov, L. A. Lebedev, S. V. Dyachenko and L. A. Nefedova. **Mechanical properties of energy-absorbing structures with triply periodic minimal surface topology.** *Acta Astronautica* 150, 81–84 (2018). DOI: [10.1016/j.actaastro.2017.12.034](https://doi.org/10.1016/j.actaastro.2017.12.034). [Publisher paper](https://www.sciencedirect.com/science/article/pii/S0094576517315746).

Supports: TPMS structures have been physically made by FDM using PLA and studied as energy-absorbing structures. The paper reports 30 mm specimens and discusses print-direction-dependent mechanical behavior. Relevant to the feasibility and motivation for polymer lattices, but its printing and mechanical conditions differ from our 50 mm computational specimens. It is not direct evidence of fracture resistance or printability of our best candidate.

### 4. `zimmerman2026porosity`

Brandon K. Zimmerman, Holly D. Carlton, Jonathan Lind, Justin Kerr, James S. Bellino and Mukul Kumar. **Investigating property-porosity relationships for micro-architected lattice structures.** *Scientific Reports* 16, 5521 (2026). DOI: [10.1038/s41598-026-35262-6](https://doi.org/10.1038/s41598-026-35262-6). [Publisher manuscript](https://www.nature.com/articles/s41598-026-35262-6_reference.pdf).

Supports: experimentally studied Ti-6Al-4V sheet Gyroids spanning relative densities, unit-cell sizes and sheet thicknesses; property–porosity scaling has a domain of validity. This is the actual source used for the repository's four elastic-modulus comparisons. Those comparisons are **metallic elastic-response transfer tests**, not PLA impact validation. Clearly distinguish measured/digitized source values, assumed inputs, approximate platen/phase reproduction, and current solver results. The repository reports discrepancies from about −12% to −69%; preserve the worst case. The ±0.10 GPa readout allowance in the repository is a digitization allowance, not the paper's confidence interval.

## Agentic and autonomous-science papers

### 5. `yao2023react`

Shunyu Yao, Jeffrey Zhao, Dian Yu, Nan Du, Izhak Shafran, Karthik Narasimhan and Yuan Cao. **ReAct: Synergizing Reasoning and Acting in Language Models.** ICLR (2023). [arXiv:2210.03629](https://arxiv.org/abs/2210.03629), DOI [10.48550/arXiv.2210.03629](https://doi.org/10.48550/arXiv.2210.03629).

Supports: a language agent can alternate task-directed actions with observations from external tools; observations ground subsequent decisions. Use as conceptual precedent for our inspect–propose–validate–simulate–inspect loop. Public decision explanations and tool traces in our interface are recorded explanations, not guaranteed faithful access to hidden internal reasoning. ReAct's benchmark results do not establish the reliability of our engineering agent.

### 6. `jia2024llmatdesign`

Shuyi Jia, Chao Zhang and Victor Fung. **LLMatDesign: Autonomous Materials Discovery with Large Language Models.** arXiv preprint (2024). [arXiv:2406.13163](https://arxiv.org/abs/2406.13163), DOI [10.48550/arXiv.2406.13163](https://doi.org/10.48550/arXiv.2406.13163).

Supports: prior LLM agents translate desired properties into material modifications, evaluate using tools and reflect on previous decisions in in-silico materials tasks. This is especially close conceptual prior work. The present project focuses on finite-element evaluation of printable lattice geometry, an operational web interface, reproducible records and resource constraints. Do not imply that LLM-directed materials design begins with our work. Cite the verified preprint version, avoiding an invented final journal venue.

### 7. `ghafarollahi2025atomagents`

Alireza Ghafarollahi and Markus J. Buehler. **Automating alloy design and discovery with physics-aware multimodal multiagent AI.** *Proceedings of the National Academy of Sciences* 122(4), e2414074122 (2025). DOI: [10.1073/pnas.2414074122](https://doi.org/10.1073/pnas.2414074122). [Author-hosted published paper](https://cee.mit.edu/wp-content/uploads/2021/05/ghafarollahi-buehler-2025-automating-alloy-design-and-discovery-with-physics-aware-multimodal-multiagent-ai.pdf).

Supports: AtomAgents combines language agents with knowledge retrieval, atomistic physics calculations and results analysis for alloy design. This is evidence that LLM/physics tool integration is established; our scale, geometry representation and explicit contact dynamics differ. Use published 2025 title/DOI rather than its earlier 2024 arXiv title when citing the final article.

### 8. `boiko2023coscientist`

Daniil A. Boiko, Robert MacKnight, Ben Kline and Gabe Gomes. **Autonomous chemical research with large language models.** *Nature* 624, 570–578 (2023). DOI [10.1038/s41586-023-06792-0](https://doi.org/10.1038/s41586-023-06792-0). [Publisher article](https://www.nature.com/articles/s41586-023-06792-0).

Supports: Coscientist connects an LLM planner to search, documentation, execution and laboratory automation. It demonstrates science-oriented tool use and emphasizes the distinction between language planning and externally executed operations. Our study performs numerical experiments only; it does not operate a printer, physical tester or robotic laboratory.

### 9. `szymanski2023alab`

Nathan J. Szymanski and coauthors (full author list in BibTeX). **An autonomous laboratory for the accelerated synthesis of inorganic materials.** *Nature* 624, 86–91 (2023; corrected 2026). DOI [10.1038/s41586-023-06734-w](https://doi.org/10.1038/s41586-023-06734-w). [Current corrected publisher version](https://www.nature.com/articles/s41586-023-06734-w).

Supports: autonomous experimental loops can integrate computation, accumulated literature knowledge, robotic operations and active learning. **Important correction:** current official title says *inorganic materials* and current abstract reports 36/57 targets. Older PDFs say *novel materials* and 41/58. Use the current corrected title; preferably omit numerical synthesis-success claims because they are unnecessary to our argument. Our computational workflow does not demonstrate autonomous synthesis.

## Existing industrial work

### 10. `ntop2020ranking`

nTop. **Select the right lattice structure using automated simulations and ranking.** Official technical demonstration, 14 August 2020. [Primary company source](https://www.ntop.com/resources/videos/ntop-live-select-the-right-lattice-structure-using-automated-simulations-ranking/).

Supports: automated FE evaluation of lattice variants and ranking by weight/mechanical performance existed commercially well before this project. Our contribution is therefore not automation of lattice simulations alone. Avoid claiming a tested head-to-head feature or speed advantage over nTop: we did not perform one. Optional additional official context: [field optimization](https://support.ntop.com/hc/en-us/articles/15022831283475-How-to-run-field-optimization), which explicitly describes lattice/shell thickness optimization and objectives/constraints.

### 11. `simulia2026isight`

Dassault Systèmes. **Isight & the SIMULIA Execution Engine.** Official product documentation, accessed 21 October 2026. [Primary company source](https://www.3ds.com/products/simulia/isight).

Supports: established commercial software connects engineering applications into simulation workflows, distributes executions and offers design-of-experiments and optimization methods. Treat this as product capability documentation, not peer-reviewed performance evidence. Our language-led selection of successive experiments differs from a fixed parameter sweep, but that does not establish superiority over these products or imply that commercial workflows cannot support adaptive strategies.

### 12. `carbon2021adidas`

Carbon. **Introducing adidas 4DFWD.** Official case study, 5 May 2021. [Primary company source](https://www.carbon3d.com/resources/case-study/introducing-adidas-4dfwd-the-worlds-first-3d-printed-anisotropic-lattice-midsole-designed-to-move-you-forward).

Supports: lattice-based cushioning has an industrial application in additively manufactured footwear. The product uses a different elastomer, process and lattice; it is not PLA, not necessarily TPMS, and not validation of this project's cushion. Attribute commercial performance claims to the company or avoid them. It is a motivating example of architectural control of cushioning response, not a direct benchmark.

## Solver-formulation references

### 13. `altair2025shell`

Altair Engineering. **/PROP/TYPE1 (SHELL).** Radioss 2025 Reference Guide. [Official solver documentation](https://2025.help.altair.com/2025/hwsolvers/rad/topics/solvers/rad/prop_type1_shell_starter_r.htm).

Supports: the three-node shell flag `I_sh3n=30` selects DKT18; the shell property defines assigned thickness and through-thickness integration point count. The project's actual deck is needed to establish that it selects this formulation and five points. Documentation describes the keyword and not independent validation of OpenCourant's build. Do not describe these midsurface shell triangles as volumetric tetrahedral elements or claim five layers of solid elements through the wall.

### 14. `altair2026law36`

Altair Engineering. **/MAT/LAW36 (PLAS_TAB).** Radioss Reference Guide (current 2026 documentation). [Official solver documentation](https://help.altair.com/hwsolvers/rad/topics/solvers/rad/mat_law36_plas_tab_starter_r.htm).

Supports: LAW36 is an isotropic elastoplastic constitutive law with tabulated hardening and capability for strain-rate-indexed curves. The project's actual PLA data contain assumed hardening values; the mere capability for rate dependence does not mean those rates were calibrated or enabled in our model. An elastoplastic curve alone supplies neither calibrated fracture nor printed-layer anisotropy. Retain these as limitations rather than presenting unsupported material-survival predictions.

## Suggested literature-review structure and citation placement

1. **Architected cellular structures and energy management:** start with established TPMS polymer studies (`maskery2018tpms`, `sychov2018pla`), then sheet energy absorption (`zhang2018energy`). Explain topology, relative density and material dependence; avoid one universal topology ranking.
2. **Computational mechanics and credibility:** cite solver documentation for formulation and Zimmerman for the published elastic comparison. Separate code/analytical verification, mesh/rate sensitivity, literature agreement and experimental validation of the final PLA impact application.
3. **Automation, agentic tools and scientific autonomy:** traditional commercial workflow automation (`ntop2020ranking`, `simulia2026isight`), language/tool reasoning (`yao2023react`), domain agent systems (`jia2024llmatdesign`, `ghafarollahi2025atomagents`), then physical autonomy (`boiko2023coscientist`, optionally `szymanski2023alab`).
4. **Gap addressed here:** an accessible local/server-executed research system in which an LLM proposes full lattice configurations, receives solver-grounded observations, records failed and successful attempts, obeys resource/material boundaries and presents reproducible run evidence. Present this as the scope of this implementation and demonstration, not a proven field-wide absence.

## Claims to keep explicitly separate

- **Verification:** independent analytical mechanics benchmark agreement tests implementation for those configurations.
- **Published-data comparison:** four Ti-6Al-4V elastic-modulus comparisons have known input differences and substantial discrepancies, especially at the thinnest wall.
- **Exploratory PLA optimization:** ten measured simulated candidates yield an 84.0% lower peak moving-impactor contact force from baseline to Run 9 under the stated constraints. Several design/mass changes coexist; convergence is unavailable, and the study paused after 10 of 13 allowed submissions.
- **Not yet demonstrated:** physical accuracy for printed PLA drop impact, fracture resistance, repeated impact survival, printer-feasible wall deposition for the selected settings, globally optimal design, or optimizer/model superiority.

No new simulations or cloud LLM calls were made for these notes.
