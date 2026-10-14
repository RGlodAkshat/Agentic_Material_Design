"""Create a professor-facing Markdown record of the provisional virtual study."""

import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / 'results'


def read_rows(name):
    with (RESULTS / name).open(newline='') as handle:
        return list(csv.DictReader(handle))


def markdown_table(rows, columns):
    lines = ['| ' + ' | '.join(columns) + ' |',
             '| ' + ' | '.join(['---'] * len(columns)) + ' |']
    for row in rows:
        lines.append('| ' + ' | '.join(str(row.get(column, '')) for column in columns) + ' |')
    return '\n'.join(lines)


impact = read_rows('virtual_impact_matrix.csv')
compression = read_rows('virtual_compression_matrix.csv')
report = """# TPMS virtual screening report — provisional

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

""" + markdown_table(impact, ['case_name', 'topology', 'target_relative_density',
                                'peak_estimated_contact_force_n',
                                'maximum_specimen_compression_mm', 'maximum_internal_energy_j',
                                'status']) + """

## Automated compression matrix

""" + markdown_table(compression, ['case_name', 'topology', 'target_relative_density',
                                     'compressive_stiffness_n_per_mm', 'effective_modulus_mpa',
                                     'peak_stress_mpa', 'absorbed_energy_j',
                                     'specific_energy_absorption_j_per_kg', 'status']) + """

## Next validation gates

1. Generate refined, mesh-converged solid/shell TPMS models on a full Abaqus licence.
2. Print solid PLA controls with the Section 9 settings in the experiment plan.
3. Calibrate material response and failure model using the measured curves.
4. Print the nine TPMS specimens and compare experimental and simulation curves.
5. Only then use these data for ranking and AI optimisation.
"""
(RESULTS / 'VIRTUAL_SCREENING_REPORT.md').write_text(report, encoding='utf-8')
print(RESULTS / 'VIRTUAL_SCREENING_REPORT.md')
