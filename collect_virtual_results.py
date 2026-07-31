"""Collect per-case Abaqus summaries into one presentation-ready CSV."""

import csv
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent
fields = ['case_name', 'topology', 'target_relative_density', 'shell_wall_thickness_mm',
          'initial_impact_energy_j', 'peak_estimated_contact_force_n',
          'maximum_specimen_compression_mm', 'maximum_engineering_strain',
          'maximum_internal_energy_j', 'status']
rows = []
for summary_path in sorted((ROOT / 'runs').glob('*/summary.json')):
    run_dir = summary_path.parent
    if 'smoke' in run_dir.name or '_drop_' not in run_dir.name:
        continue
    summary = json.loads(summary_path.read_text())
    manifest = json.loads((run_dir / 'geometry_manifest.json').read_text())
    rows.append({
        'case_name': run_dir.name,
        'topology': manifest['topology'],
        'target_relative_density': manifest['target_relative_density'],
        'shell_wall_thickness_mm': manifest['shell_wall_thickness_mm'],
        'initial_impact_energy_j': summary['initial_impact_energy_j'],
        'peak_estimated_contact_force_n': summary['peak_estimated_contact_force_n'],
        'maximum_specimen_compression_mm': summary['maximum_specimen_compression_mm'],
        'maximum_engineering_strain': summary['maximum_engineering_strain'],
        'maximum_internal_energy_j': summary['maximum_internal_energy_j'],
        'status': summary['status']
    })

output = ROOT / 'results' / 'virtual_impact_matrix.csv'
output.parent.mkdir(exist_ok=True)
with output.open('w', newline='') as handle:
    writer = csv.DictWriter(handle, fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)
print(output)
