"""Automated Abaqus/Explicit drop-impact model for a shell TPMS surface.

The model solves M*a + f_int(u, contact) = f_ext using Abaqus/Explicit central
difference integration. A rigid top platen has a point mass and initial velocity
sqrt(2*g*h), which reproduces the kinetic energy of a nominal free drop without
modelling the fall itself. General contact includes platen-shell and shell-shell
contact during crushing.

The input case and generated mesh are explicitly marked provisional until the PLA
material card is calibrated against printed specimens. Units are N-mm-tonne, so
ODB energy is N-mm and is divided by 1000 when written as joules.

Run:
  abaqus cae noGUI=run_tpms_drop_impact.py -- params/gyroid_30_smoke_case.json
"""

from __future__ import print_function

import csv
import json
import math
import os
import sys

from abaqus import Mdb, mdb
from abaqusConstants import *
from part import *
from material import *
from section import *
from assembly import *
from step import *
from interaction import *
from load import *
from mesh import *
from job import *
from sketch import *
import regionToolset
from odbAccess import openOdb


PROJECT_DIR = os.getcwd()


def argument_path():
    if len(sys.argv) < 2:
        raise RuntimeError('Pass a case JSON file after --')
    return os.path.abspath(sys.argv[-1])


def make_rigid_plate(model, name, width, depth):
    """A four-node discrete rigid contact plate; avoids consuming the LE node limit."""
    return model.PartFromNodesAndElements(
        name=name, dimensionality=THREE_D, type=DISCRETE_RIGID_SURFACE,
        nodes=((1, 2, 3, 4), ((0.0, 0.0, 0.0), (width, 0.0, 0.0),
                              (width, depth, 0.0), (0.0, depth, 0.0))),
        elements=(('R3D4', (1,), ((1, 2, 3, 4),)),))


def rp_region(assembly, point):
    rp = assembly.ReferencePoint(point=point)
    return regionToolset.Region(referencePoints=(assembly.referencePoints[rp.id],))


def make_tpms_part(model, geometry):
    """Create an orphan S3 shell mesh directly from the generated JSON surface.

    This avoids CAD meshing variability and makes every numerical case reproducible
    from its stored vertices/triangles. It is not a replacement for mesh refinement.
    """
    node_labels = tuple(range(1, len(geometry['vertices_mm']) + 1))
    node_coordinates = tuple(tuple(point) for point in geometry['vertices_mm'])
    element_labels = tuple(range(1, len(geometry['triangles']) + 1))
    element_connectivity = tuple(tuple(face) for face in geometry['triangles'])
    return model.PartFromNodesAndElements(
        name='TPMS', dimensionality=THREE_D, type=DEFORMABLE_BODY,
        nodes=(node_labels, node_coordinates),
        elements=(('S3', element_labels, element_connectivity),))


def find_history(step, required):
    for key in step.historyRegions.keys():
        region = step.historyRegions[key]
        if all(item in region.historyOutputs for item in required):
            return region
    raise RuntimeError('No history region contains: ' + ', '.join(required))


def postprocess(odb_path, run_dir, mass_tonne, initial_gap_mm, size_mm):
    """Extract rigid-platen histories and convert ODB quantities to reported metrics.

    F=-m*a is an impactor reference-point estimate, not a direct integration of
    contact traction. It is retained as a screening proxy and must be compared to
    a direct platen/contact resultant in the refined production model.
    """
    odb = openOdb(path=odb_path, readOnly=True)
    step = odb.steps['Impact']
    plate = find_history(step, ('U3', 'V3', 'A3'))
    energy = find_history(step, ('ALLIE', 'ALLKE', 'ETOTAL'))
    u = plate.historyOutputs['U3'].data
    v = plate.historyOutputs['V3'].data
    a = plate.historyOutputs['A3'].data
    limit = min(len(u), len(v), len(a))

    history_path = os.path.join(run_dir, 'impact_history.csv')
    with open(history_path, 'w', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(['time_s', 'plate_displacement_mm', 'plate_velocity_mm_s',
                         'plate_acceleration_mm_s2', 'estimated_contact_force_n',
                         'specimen_compression_mm', 'engineering_strain'])
        for index in range(limit):
            compression = max(0.0, -u[index][1] - initial_gap_mm)
            writer.writerow((u[index][0], u[index][1], v[index][1], a[index][1],
                             -mass_tonne * a[index][1], compression, compression / size_mm))

    # Global energy histories are required for the impact energy-balance audit.
    allie = energy.historyOutputs['ALLIE'].data
    allke = energy.historyOutputs['ALLKE'].data
    etotal = energy.historyOutputs['ETOTAL'].data
    energy_count = min(len(allie), len(allke), len(etotal))
    energy_path = os.path.join(run_dir, 'energy_history.csv')
    with open(energy_path, 'w', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(['time_s', 'internal_energy_j', 'kinetic_energy_j', 'total_energy_j'])
        for index in range(energy_count):
            writer.writerow((allie[index][0], allie[index][1] / 1000.0,
                             allke[index][1] / 1000.0, etotal[index][1] / 1000.0))

    initial_energy_j = 0.5 * mass_tonne * v[0][1] ** 2 / 1000.0
    peak_force = max(abs(-mass_tonne * a[index][1]) for index in range(limit))
    peak_compression = max(max(0.0, -u[index][1] - initial_gap_mm) for index in range(limit))
    max_internal_energy_j = max(entry[1] / 1000.0 for entry in allie[:energy_count])
    summary = {
        'status': 'SIMULATION_ONLY_ASSUMED_MATERIAL__NOT_EXPERIMENTALLY_VALIDATED',
        'initial_impact_energy_j': initial_energy_j,
        'peak_estimated_contact_force_n': peak_force,
        'maximum_specimen_compression_mm': peak_compression,
        'maximum_engineering_strain': peak_compression / size_mm,
        'maximum_internal_energy_j': max_internal_energy_j,
        'impact_history_csv': os.path.abspath(history_path),
        'energy_history_csv': os.path.abspath(energy_path),
        'odb_file': os.path.abspath(odb_path)
    }
    with open(os.path.join(run_dir, 'summary.json'), 'w') as handle:
        json.dump(summary, handle, indent=2)
    odb.close()
    return summary


def main():
    case_path = argument_path()
    with open(case_path) as handle:
        case = json.load(handle)
    geometry_path = os.path.join(PROJECT_DIR, case['geometry_file'])
    with open(geometry_path) as handle:
        geometry = json.load(handle)

    run_dir = os.path.join(PROJECT_DIR, 'runs', case['case_name'])
    if not os.path.isdir(run_dir):
        os.makedirs(run_dir)
    with open(os.path.join(run_dir, 'case_used.json'), 'w') as handle:
        json.dump(case, handle, indent=2)
    with open(os.path.join(run_dir, 'geometry_manifest.json'), 'w') as handle:
        json.dump({key: geometry[key] for key in geometry if key not in ('vertices_mm', 'triangles')},
                  handle, indent=2)
    os.chdir(run_dir)

    material_data = case['material']
    impact = case['impact']
    size = geometry['size_mm']
    overhang = impact['plate_overhang_mm']
    plate_width = size + 2.0 * overhang
    gap = impact['initial_gap_mm']
    mass_tonne = impact['impactor_mass_kg'] / 1000.0
    velocity = math.sqrt(2.0 * 9810.0 * impact['drop_height_mm'])

    Mdb()
    model = mdb.models['Model-1']
    model.setValues(description='Unvalidated preliminary TPMS drop-impact screening model.')

    tpms = make_tpms_part(model, geometry)
    pla = model.Material(name=material_data['name'])
    pla.Density(table=((material_data['density_kg_m3'] * 1.0e-12,),))
    pla.Elastic(table=((material_data['youngs_modulus_mpa'], material_data['poissons_ratio']),))
    pla.Plastic(table=((material_data['yield_stress_mpa'], 0.0),
                       (material_data['post_yield_stress_mpa'],
                        material_data['post_yield_plastic_strain'])))
    model.HomogeneousShellSection(name='TPMSShell', material=material_data['name'],
                                  thickness=geometry['shell_wall_thickness_mm'],
                                  integrationRule=SIMPSON)
    tpms.SectionAssignment(region=regionToolset.Region(elements=tpms.elements),
                           sectionName='TPMSShell')

    top_part = make_rigid_plate(model, 'TopPlate', plate_width, plate_width)
    bottom_part = make_rigid_plate(model, 'BottomPlate', plate_width, plate_width)

    assembly = model.rootAssembly
    tpms_instance = assembly.Instance(name='TPMS-1', part=tpms, dependent=ON)
    top_instance = assembly.Instance(name='TopPlate-1', part=top_part, dependent=ON)
    bottom_instance = assembly.Instance(name='BottomPlate-1', part=bottom_part, dependent=ON)
    assembly.translate(instanceList=('TopPlate-1',),
                       vector=(-overhang, -overhang, size + gap))
    assembly.translate(instanceList=('BottomPlate-1',), vector=(-overhang, -overhang, 0.0))
    top_rp = rp_region(assembly, (size / 2.0, size / 2.0, size + gap))
    bottom_rp = rp_region(assembly, (size / 2.0, size / 2.0, 0.0))
    assembly.engineeringFeatures.PointMassInertia(name='ImpactorMass', region=top_rp,
                                                   mass=mass_tonne)
    model.RigidBody(name='TopPlateRigid', refPointRegion=top_rp,
                    bodyRegion=regionToolset.Region(elements=top_instance.elements))
    model.RigidBody(name='BottomPlateRigid', refPointRegion=bottom_rp,
                    bodyRegion=regionToolset.Region(elements=bottom_instance.elements))
    model.EncastreBC(name='FixedBottom', createStepName='Initial', region=bottom_rp)
    # Guide the impactor so it can translate only in the loading direction.
    model.DisplacementBC(name='GuidedTopPlate', createStepName='Initial', region=top_rp,
                         u1=0.0, u2=0.0, ur1=0.0, ur2=0.0, ur3=0.0)
    model.Velocity(name='DropVelocity', region=top_rp,
                   velocity1=0.0, velocity2=0.0, velocity3=-velocity, omega=0.0)

    model.ExplicitDynamicsStep(name='Impact', previous='Initial', timePeriod=impact['simulation_time_s'])
    property = model.ContactProperty('ContactProperty')
    property.NormalBehavior(pressureOverclosure=HARD, allowSeparation=ON,
                            constraintEnforcementMethod=DEFAULT)
    property.TangentialBehavior(formulation=PENALTY, directionality=ISOTROPIC,
                                slipRateDependency=OFF, pressureDependency=OFF,
                                temperatureDependency=OFF, dependencies=0,
                                table=((impact['friction_coefficient'],),),
                                shearStressLimit=None, maximumElasticSlip=FRACTION,
                                fraction=0.005, elasticSlipStiffness=None)
    model.ContactExp(name='GeneralContact', createStepName='Impact')
    model.interactions['GeneralContact'].includedPairs.setValuesInStep(stepName='Impact', useAllstar=ON)
    model.interactions['GeneralContact'].contactPropertyAssignments.appendInStep(
        stepName='Impact', assignments=((GLOBAL, SELF, 'ContactProperty'),))
    model.historyOutputRequests['H-Output-1'].setValues(variables=('ALLIE', 'ALLKE', 'ETOTAL'))
    model.HistoryOutputRequest(name='TopPlateHistory', createStepName='Impact', region=top_rp,
                               variables=('U3', 'V3', 'A3'), numIntervals=impact['history_intervals'])
    model.fieldOutputRequests['F-Output-1'].setValues(variables=('S', 'LE', 'U', 'V'))

    mdb.saveAs(pathName=os.path.join(run_dir, case['case_name']))
    job = mdb.Job(name=case['case_name'], model='Model-1', type=ANALYSIS,
                  explicitPrecision=DOUBLE, nodalOutputPrecision=FULL,
                  description='TPMS virtual impact screening', numCpus=1, numDomains=1)
    job.submit(consistencyChecking=OFF)
    job.waitForCompletion()
    odb_path = os.path.join(run_dir, case['case_name'] + '.odb')
    if not os.path.isfile(odb_path):
        raise RuntimeError('No ODB produced; inspect the job files in ' + run_dir)
    summary = postprocess(odb_path, run_dir, mass_tonne, gap, size)
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
