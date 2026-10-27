# Eight-control PLA impact agent verification

Chat: http://localhost:8876/agent?chat=507c0e1cdaab
Campaign: f8a77e60e2e3

Four native simulations with four actual Qwen 35B schema-constrained reviews. No manual trial selection after submission.

Final campaign active time: 141.962 s. Browser-observed time: 155.860 s.
Peak force improvement versus baseline: 19.8339%.
Stop reason: Approved evaluation count reached

| Trial | Topology | Wall mm | Cells XYZ | Dimensions mm | Nodes / triangles | Peak force N | Compression mm |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | gyroid | 0.5 | [1, 1, 1] | [20.0, 20.0, 20.0] | 236 / 368 | 103.41190 | 0.1836808 |
| 2 | diamond | 0.4 | [2, 2, 2] | [18, 18, 18] | 2028 / 3712 | 261.25350 | 0.0749337 |
| 3 | gyroid | 0.5 | [2, 2, 2] | [18, 18, 18] | 1640 / 2944 | 216.68560 | 0.0898235 |
| 4 | gyroid | 0.4 | [1, 1, 1] | [20.0, 20.0, 20.0] | 236 / 368 | 82.90127 | 0.2256733 |

All eight approved physical controls changed in trial 2. Trial 3 changed two controls; trial 4 changed seven. Every next request matches the saved preceding Qwen decision and cites the preceding run. All requested loading, material properties, contact, sampling and integration remained pinned.

The 0.5 mm compression bound and allow_incomplete policy were explicitly exploratory. All four candidates were provisionally eligible; missing convergence was not promoted to passed. These coarse meshes verify workflow operation, not experimental accuracy or print manufacturability. Model explanations remain interpretations, not proof of isolated parameter effects.

The first integration probe exposed two native XML tool-parser failures and single-control-biased suggestions. It was retained under probe-before-review-fix. The corrected verified study uses schema-constrained local JSON and joint candidate suggestions.

The native/ folders retain requests, actual solver histories, summaries, execution metadata and logs. study-journal.json/.md contain the full chat-linked decisions.
