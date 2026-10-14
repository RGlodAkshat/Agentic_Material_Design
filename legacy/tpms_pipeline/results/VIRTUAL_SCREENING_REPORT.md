# TPMS virtual screening report — provisional

> **Status: simulation-only proof of workflow. Not experimentally validated. Do not
> describe these values as measured material properties or publishable rankings.**

## Fixed virtual study conditions

- Envelope: 50 × 50 × 50 mm
- Topology: Gyroid, Diamond, Schwarz Primitive
- Target relative density: 15%, 30%, 45%
- Material: assumed isotropic PLA; E = 3000 MPa, ν = 0.36, density = 1240 kg/m³
- Impact: 1 kg rigid impactor, 100 mm drop, 0.98 J initial energy
- Impact solver: Abaqus/Explicit
- Compression solver: Abaqus/Explicit in quasi-static displacement control

## Important limitations

1. Abaqus Learning Edition is restricted to 1,000 nodes.
2. TPMS surfaces use a deliberately coarse shell mesh to fit that limit.
3. The assumed PLA material card has not been calibrated against printed controls.
4. Diamond compression outputs flagged `INVALID_COARSE_MESH_OR_CONTACT` must not be
   compared or interpreted.
5. A university/full Abaqus licence, mesh-convergence study, and physical validation are
   mandatory before research conclusions.

## Automated impact matrix

| case_name | topology | target_relative_density | peak_estimated_contact_force_n | maximum_specimen_compression_mm | maximum_internal_energy_j | status |
| --- | --- | --- | --- | --- | --- | --- |
| diamond_15_drop_1kg_100mm | diamond | 0.15 | 2355.945 | 37.48878479003906 | 0.2420211181640625 | SIMULATION_ONLY_ASSUMED_MATERIAL__NOT_EXPERIMENTALLY_VALIDATED |
| diamond_30_drop_1kg_100mm | diamond | 0.3 | 2354.09425 | 27.671506881713867 | 0.5921854858398438 | SIMULATION_ONLY_ASSUMED_MATERIAL__NOT_EXPERIMENTALLY_VALIDATED |
| diamond_45_drop_1kg_100mm | diamond | 0.45 | 2265.19225 | 27.22726821899414 | 0.28696221923828125 | SIMULATION_ONLY_ASSUMED_MATERIAL__NOT_EXPERIMENTALLY_VALIDATED |
| gyroid_15_drop_1kg_100mm | gyroid | 0.15 | 2124.51125 | 0.7031593322753906 | 0.898595703125 | SIMULATION_ONLY_ASSUMED_MATERIAL__NOT_EXPERIMENTALLY_VALIDATED |
| gyroid_30_drop_1kg_100mm | gyroid | 0.3 | 2637.406 | 0.1956348419189453 | 0.9003862915039063 | SIMULATION_ONLY_ASSUMED_MATERIAL__NOT_EXPERIMENTALLY_VALIDATED |
| gyroid_45_drop_1kg_100mm | gyroid | 0.45 | 2364.2295 | 0.0 | 0.9135255126953125 | SIMULATION_ONLY_ASSUMED_MATERIAL__NOT_EXPERIMENTALLY_VALIDATED |
| primitive_15_drop_1kg_100mm | primitive | 0.15 | 3559.9477500000003 | 0.39245128631591797 | 0.8638216552734375 | SIMULATION_ONLY_ASSUMED_MATERIAL__NOT_EXPERIMENTALLY_VALIDATED |
| primitive_30_drop_1kg_100mm | primitive | 0.3 | 5311.606 | 0.09621715545654297 | 0.8490436401367187 | SIMULATION_ONLY_ASSUMED_MATERIAL__NOT_EXPERIMENTALLY_VALIDATED |
| primitive_45_drop_1kg_100mm | primitive | 0.45 | 7158.9905 | 0.024874210357666016 | 0.8468425903320312 | SIMULATION_ONLY_ASSUMED_MATERIAL__NOT_EXPERIMENTALLY_VALIDATED |

## Automated compression matrix

| case_name | topology | target_relative_density | compressive_stiffness_n_per_mm | effective_modulus_mpa | peak_stress_mpa | absorbed_energy_j | specific_energy_absorption_j_per_kg | status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| diamond_15_quasistatic_compression | diamond | 0.15 | 0.0 | 0.0 | 0.003875339508056641 | 0.005727479914128722 | 0.2463432221130633 | INVALID_COARSE_MESH_OR_CONTACT__DO_NOT_COMPARE |
| diamond_30_quasistatic_compression | diamond | 0.3 | 0.0 | 0.0 | 0.007444520568847656 | 0.020883718165930466 | 0.44911221862216055 | INVALID_COARSE_MESH_OR_CONTACT__DO_NOT_COMPARE |
| diamond_45_quasistatic_compression | diamond | 0.45 | 0.0 | 0.0 | 0.015935394287109376 | 0.03710853570411038 | 0.5320220172632312 | INVALID_COARSE_MESH_OR_CONTACT__DO_NOT_COMPARE |
| gyroid_15_quasistatic_compression | gyroid | 0.15 | 801.3911224814995 | 16.027822449629987 | 5.911434765625 | 195.02472758509947 | 8388.160326240837 | SIMULATION_ONLY_ASSUMED_MATERIAL__NOT_EXPERIMENTALLY_VALIDATED |
| gyroid_30_quasistatic_compression | gyroid | 0.3 | 1850.7735798386796 | 37.01547159677359 | 15.7838296875 | 495.08226098560726 | 10646.930343776501 | SIMULATION_ONLY_ASSUMED_MATERIAL__NOT_EXPERIMENTALLY_VALIDATED |
| gyroid_45_quasistatic_compression | gyroid | 0.45 | 2976.2715932851784 | 59.52543186570353 | 28.389246875 | 896.3596628978864 | 12851.034593518083 | SIMULATION_ONLY_ASSUMED_MATERIAL__NOT_EXPERIMENTALLY_VALIDATED |
| primitive_15_quasistatic_compression | primitive | 0.15 | 3499.6833468227337 | 69.99366693645466 | 9.4555578125 | 424.9357415334665 | 18276.806087460925 | SIMULATION_ONLY_ASSUMED_MATERIAL__NOT_EXPERIMENTALLY_VALIDATED |
| primitive_30_quasistatic_compression | primitive | 0.3 | 8027.145582149902 | 160.54291164299804 | 23.1062234375 | 1013.991790093544 | 21806.27505577514 | SIMULATION_ONLY_ASSUMED_MATERIAL__NOT_EXPERIMENTALLY_VALIDATED |
| primitive_45_quasistatic_compression | primitive | 0.45 | 12793.208520915317 | 255.8641704183064 | 37.063128125 | 1622.9239072705893 | 23267.72626911239 | SIMULATION_ONLY_ASSUMED_MATERIAL__NOT_EXPERIMENTALLY_VALIDATED |

## Next validation gates

1. Generate refined, mesh-converged solid/shell TPMS models on a full Abaqus licence.
2. Print solid PLA controls with the Section 9 settings in the experiment plan.
3. Calibrate material response and failure model using the measured curves.
4. Print the nine TPMS specimens and compare experimental and simulation curves.
5. Only then use these data for ranking and AI optimisation.
