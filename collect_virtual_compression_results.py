"""Collect the automated quasi-static compression metrics into one CSV."""

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
fields = ['case_name', 'topology', 'target_relative_density', 'shell_wall_thickness_mm',
          'compressive_stiffness_n_per_mm', 'effective_modulus_mpa', 'peak_stress_mpa',
          'absorbed_energy_j', 'energy_density_j_per_mm3',
          'specific_energy_absorption_j_per_kg',
          'specific_stiffness_mpa_per_relative_density', 'terminal_engineering_strain', 'status']
rows = []
for summary_path in sorted((ROOT / 'runs').glob('*_quasistatic_compression/summary.json')):
    run_dir = summary_path.parent
    summary = json.loads(summary_path.read_text())
    manifest = json.loads((run_dir / 'geometry_manifest.json').read_text())
    row = {key: summary.get(key) for key in fields}
    row.update({
        'case_name': run_dir.name,
        'topology': manifest['topology'],
        'target_relative_density': manifest['target_relative_density'],
        'shell_wall_thickness_mm': manifest['shell_wall_thickness_mm']
    })
    if row['compressive_stiffness_n_per_mm'] is not None and row['compressive_stiffness_n_per_mm'] < 1.0:
        row['status'] = 'INVALID_COARSE_MESH_OR_CONTACT__DO_NOT_COMPARE'
    rows.append(row)
output = ROOT / 'results' / 'virtual_compression_matrix.csv'
output.parent.mkdir(exist_ok=True)
with output.open('w', newline='') as handle:
    writer = csv.DictWriter(handle, fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)
print(output)
