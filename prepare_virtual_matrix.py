"""Create the nine provisional TPMS geometries and Abaqus impact case files."""

import json
from pathlib import Path

from generate_tpms_surface import make_surface, triangle_area


ROOT = Path(__file__).resolve().parent


def write_geometry(topology, density, specimen):
    vertices, faces = make_surface(topology, specimen['size_mm'], specimen['cells_per_axis'],
                                   specimen['samples_per_cell'])
    area = triangle_area(vertices, faces)
    thickness = density * specimen['size_mm'] ** 3 / area
    density_label = '%02d' % round(density * 100)
    filename = '%s_%s_le_mesh.json' % (topology, density_label)
    path = ROOT / 'geometry' / filename
    payload = {
        'topology': topology,
        'target_relative_density': float(density),
        'estimated_relative_density': float(area * thickness / specimen['size_mm'] ** 3),
        'size_mm': float(specimen['size_mm']),
        'cells_per_axis': int(specimen['cells_per_axis']),
        'samples_per_cell': int(specimen['samples_per_cell']),
        'mesh_quality': 'LEARNING_EDITION_COARSE_SCREENING_ONLY__MESH_CONVERGENCE_REQUIRED',
        'surface_area_mm2': float(area),
        'shell_wall_thickness_mm': float(thickness),
        'vertices_mm': vertices.astype(float).tolist(),
        'triangles': (faces + 1).tolist()
    }
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(payload, separators=(',', ':')))
    return path


def main():
    study = json.loads((ROOT / 'params' / 'design_matrix.json').read_text())
    for topology in study['topologies']:
        for density in study['relative_densities']:
            geometry_path = write_geometry(topology, density, study['specimen'])
            density_label = '%02d' % round(density * 100)
            case = {
                'case_name': '%s_%s_drop_1kg_100mm' % (topology, density_label),
                'status': study['status'],
                'geometry_file': str(geometry_path.relative_to(ROOT)).replace('\\', '/'),
                'material': study['material'],
                'impact': {
                    'impactor_mass_kg': study['impact']['impactor_mass_kg'],
                    'drop_height_mm': study['impact']['drop_height_mm'],
                    'initial_gap_mm': study['impact']['initial_gap_mm'],
                    'plate_overhang_mm': 2.0,
                    'plate_height_mm': 0.0,
                    'friction_coefficient': 0.2,
                    'simulation_time_s': study['impact']['simulation_time_s'],
                    'history_intervals': 300
                }
            }
            case_path = ROOT / 'cases' / (case['case_name'] + '.json')
            case_path.parent.mkdir(exist_ok=True)
            case_path.write_text(json.dumps(case, indent=2))
            print(case_path.relative_to(ROOT))
            compression_case = {
                'case_name': '%s_%s_quasistatic_compression' % (topology, density_label),
                'status': study['status'],
                'geometry_file': str(geometry_path.relative_to(ROOT)).replace('\\', '/'),
                'material': study['material'],
                'compression': {
                    'simulation_time_s': 0.04,
                    'terminal_engineering_strain': study['compression']['terminal_engineering_strain'],
                    'fitting_strain_start': study['compression']['fitting_strain_start'],
                    'fitting_strain_end': study['compression']['fitting_strain_end'],
                    'plate_overhang_mm': 2.0,
                    'friction_coefficient': 0.2,
                    'history_intervals': 300
                }
            }
            compression_path = ROOT / 'cases_compression' / (compression_case['case_name'] + '.json')
            compression_path.parent.mkdir(exist_ok=True)
            compression_path.write_text(json.dumps(compression_case, indent=2))
            print(compression_path.relative_to(ROOT))


if __name__ == '__main__':
    main()
