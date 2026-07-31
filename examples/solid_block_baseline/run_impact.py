"""Build, run, and post-process a baseline Abaqus/Explicit impact simulation.

Unit system: mm, N, s, tonne, MPa.
Run from the impact_pipeline directory:
    abaqus cae noGUI=run_impact.py -- params/solid_block_baseline.json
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


# Abaqus/CAE noGUI does not define __file__; the runner starts in this directory.
SCRIPT_DIR = os.getcwd()


def read_params():
    # Abaqus removes the literal "--" before forwarding user arguments.
    arguments = sys.argv[1:]
    if not arguments:
        raise RuntimeError('Pass a parameter file after --')
    path = os.path.abspath(arguments[-1])
    with open(path, 'r') as handle:
        return json.load(handle), path


def make_block(model, name, width, depth, height):
    sketch_name = '__' + name + '_sketch__'
    sketch = model.ConstrainedSketch(name=sketch_name,
                                     sheetSize=max(width, depth, height) * 10.0)
    sketch.rectangle(point1=(0.0, 0.0), point2=(width, depth))
    part = model.Part(name=name, dimensionality=THREE_D, type=DEFORMABLE_BODY)
    part.BaseSolidExtrude(sketch=sketch, depth=height)
    del model.sketches[sketch_name]
    return part


def mesh_part(part, size):
    part.seedPart(size=size, deviationFactor=0.1, minSizeFactor=0.1)
    part.setMeshControls(regions=part.cells, technique=STRUCTURED, elemShape=HEX)
    part.generateMesh()


def reference_region(assembly, point):
    reference = assembly.ReferencePoint(point=point)
    return regionToolset.Region(referencePoints=(assembly.referencePoints[reference.id],))


def write_results(odb_path, output_csv, energy_csv, output_json, impactor_mass_tonne):
    odb = openOdb(path=odb_path, readOnly=True)
    step = odb.steps['Impact']
    history = None
    for key in step.historyRegions.keys():
        value = step.historyRegions[key]
        if 'ImpactorRP' in key or 'Reference Point' in value.description:
            if 'U3' in value.historyOutputs and 'A3' in value.historyOutputs:
                history = value
                break
        elif 'U3' in value.historyOutputs and 'A3' in value.historyOutputs:
            history = value
            break
    if history is None:
        odb.close()
        raise RuntimeError('Could not find impactor reference-point history output.')

    displacement = history.historyOutputs['U3'].data
    velocity = history.historyOutputs['V3'].data
    acceleration = history.historyOutputs['A3'].data
    count = min(len(displacement), len(velocity), len(acceleration))

    rows = []
    for index in range(count):
        time = displacement[index][0]
        u3 = displacement[index][1]
        v3 = velocity[index][1]
        a3 = acceleration[index][1]
        # m [tonne] * a [mm/s^2] is force in N in the chosen unit system.
        contact_force = -impactor_mass_tonne * a3
        rows.append((time, u3, v3, a3, contact_force))

    with open(output_csv, 'w', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(['time_s', 'impactor_u3_mm', 'impactor_v3_mm_s',
                         'impactor_a3_mm_s2', 'estimated_contact_force_n'])
        writer.writerows(rows)

    peak_force = max([abs(row[4]) for row in rows]) if rows else 0.0
    max_compression = max([-row[1] for row in rows]) if rows else 0.0

    energy_region = None
    for key in step.historyRegions.keys():
        value = step.historyRegions[key]
        if all(name in value.historyOutputs for name in ('ALLIE', 'ALLKE', 'ETOTAL')):
            energy_region = value
            break
    if energy_region is None:
        odb.close()
        raise RuntimeError('Could not find whole-model energy history output.')

    internal_energy = energy_region.historyOutputs['ALLIE'].data
    kinetic_energy = energy_region.historyOutputs['ALLKE'].data
    total_energy = energy_region.historyOutputs['ETOTAL'].data
    energy_count = min(len(internal_energy), len(kinetic_energy), len(total_energy))
    with open(energy_csv, 'w', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(['time_s', 'internal_energy_j', 'kinetic_energy_j', 'total_energy_j'])
        for index in range(energy_count):
            # Energy is N mm in this unit system; 1000 N mm = 1 J.
            writer.writerow((internal_energy[index][0], internal_energy[index][1] / 1000.0,
                             kinetic_energy[index][1] / 1000.0,
                             total_energy[index][1] / 1000.0))

    initial_energy_j = 0.5 * impactor_mass_tonne * velocity[0][1] ** 2 / 1000.0
    energy_drift_j = max([abs(row[1] / 1000.0 - initial_energy_j)
                          for row in total_energy[:energy_count]]) if energy_count else 0.0
    summary = {
        'odb_file': os.path.abspath(odb_path),
        'history_csv': os.path.abspath(output_csv),
        'energy_csv': os.path.abspath(energy_csv),
        'initial_impactor_energy_j': initial_energy_j,
        'peak_estimated_contact_force_n': peak_force,
        'maximum_impactor_downward_displacement_mm': max_compression,
        'maximum_total_energy_drift_j': energy_drift_j,
        'note': 'Contact force is calculated as -m*a at the rigid impactor reference point.'
    }
    with open(output_json, 'w') as handle:
        json.dump(summary, handle, indent=2)
    odb.close()
    return summary


def main():
    params, params_path = read_params()
    case_name = params['case_name']
    specimen = params['specimen']
    impactor = params['impactor']
    material_data = params['material']
    simulation = params['simulation']

    run_dir = os.path.join(SCRIPT_DIR, 'runs', case_name)
    if not os.path.isdir(run_dir):
        os.makedirs(run_dir)
    with open(os.path.join(run_dir, 'parameters_used.json'), 'w') as handle:
        json.dump(params, handle, indent=2)
    os.chdir(run_dir)

    width = specimen['width_mm']
    depth = specimen['depth_mm']
    height = specimen['height_mm']
    plate_height = impactor['height_mm']
    gap = impactor['initial_gap_mm']
    mass_tonne = impactor['mass_kg'] / 1000.0
    velocity = math.sqrt(2.0 * 9810.0 * impactor['drop_height_mm'])
    density_tonne_mm3 = material_data['density_kg_m3'] * 1.0e-12

    Mdb()
    model = mdb.models['Model-1']
    model.setValues(description='Scripted baseline vertical impact of a solid block.')

    specimen_part = make_block(model, 'Specimen', width, depth, height)
    impactor_part = make_block(model, 'Impactor', impactor['width_mm'],
                               impactor['depth_mm'], plate_height)
    base_part = make_block(model, 'Base', width + 10.0, depth + 10.0, 5.0)

    material = model.Material(name=material_data['name'])
    material.Density(table=((density_tonne_mm3,),))
    material.Elastic(table=((material_data['youngs_modulus_mpa'],
                             material_data['poissons_ratio']),))
    section = model.HomogeneousSolidSection(name='SpecimenSection',
                                             material=material_data['name'])
    specimen_part.SectionAssignment(region=regionToolset.Region(cells=specimen_part.cells),
                                    sectionName='SpecimenSection')
    # The plates are constrained as rigid bodies, but their mesh still needs a
    # section definition for Abaqus input processing.
    impactor_part.SectionAssignment(region=regionToolset.Region(cells=impactor_part.cells),
                                    sectionName='SpecimenSection')
    base_part.SectionAssignment(region=regionToolset.Region(cells=base_part.cells),
                               sectionName='SpecimenSection')

    mesh_part(specimen_part, specimen['mesh_size_mm'])
    mesh_part(impactor_part, max(impactor['width_mm'] / 3.0, 5.0))
    mesh_part(base_part, 5.0)

    assembly = model.rootAssembly
    specimen_instance = assembly.Instance(name='Specimen-1', part=specimen_part, dependent=ON)
    impactor_instance = assembly.Instance(name='Impactor-1', part=impactor_part, dependent=ON)
    base_instance = assembly.Instance(name='Base-1', part=base_part, dependent=ON)
    assembly.translate(instanceList=('Impactor-1',), vector=(0.0, 0.0, height + gap))
    assembly.translate(instanceList=('Base-1',), vector=(-5.0, -5.0, -5.0))

    impactor_rp = reference_region(assembly, (width / 2.0, depth / 2.0,
                                                height + gap + plate_height / 2.0))
    base_rp = reference_region(assembly, (width / 2.0, depth / 2.0, -2.5))
    assembly.engineeringFeatures.PointMassInertia(name='ImpactorMass',
                                                   region=impactor_rp,
                                                   mass=mass_tonne)
    model.RigidBody(name='ImpactorRigid', refPointRegion=impactor_rp,
                    bodyRegion=regionToolset.Region(faces=impactor_instance.faces))
    model.RigidBody(name='BaseRigid', refPointRegion=base_rp,
                    bodyRegion=regionToolset.Region(faces=base_instance.faces))
    model.EncastreBC(name='FixedBase', createStepName='Initial', region=base_rp)
    model.Velocity(name='ImpactorInitialVelocity', region=impactor_rp,
                   velocity1=0.0, velocity2=0.0, velocity3=-velocity,
                   omega=0.0)

    model.ExplicitDynamicsStep(name='Impact', previous='Initial',
                               timePeriod=simulation['time_s'])
    contact_property = model.ContactProperty('ImpactContact')
    contact_property.NormalBehavior(pressureOverclosure=HARD,
                                    allowSeparation=ON,
                                    constraintEnforcementMethod=DEFAULT)
    contact_property.TangentialBehavior(formulation=PENALTY,
                                        directionality=ISOTROPIC,
                                        slipRateDependency=OFF,
                                        pressureDependency=OFF,
                                        temperatureDependency=OFF,
                                        dependencies=0,
                                        table=((params['contact']['friction_coefficient'],),),
                                        shearStressLimit=None,
                                        maximumElasticSlip=FRACTION,
                                        fraction=0.005,
                                        elasticSlipStiffness=None)
    model.ContactExp(name='GeneralContact', createStepName='Impact')
    model.interactions['GeneralContact'].includedPairs.setValuesInStep(stepName='Impact',
                                                                         useAllstar=ON)
    model.interactions['GeneralContact'].contactPropertyAssignments.appendInStep(
        stepName='Impact', assignments=((GLOBAL, SELF, 'ImpactContact'),))

    model.historyOutputRequests['H-Output-1'].setValues(variables=('ALLIE', 'ALLKE', 'ETOTAL'))
    model.HistoryOutputRequest(name='ImpactorRP', createStepName='Impact',
                               variables=('U3', 'V3', 'A3'), region=impactor_rp,
                               numIntervals=simulation['history_intervals'])
    model.fieldOutputRequests['F-Output-1'].setValues(variables=('S', 'LE', 'U', 'V'))

    cae_path = os.path.join(run_dir, case_name)
    mdb.saveAs(pathName=cae_path)
    job = mdb.Job(name=case_name, model='Model-1', type=ANALYSIS,
                  explicitPrecision=DOUBLE, nodalOutputPrecision=FULL,
                  description='Automated solid block impact benchmark',
                  multiprocessingMode=DEFAULT, numCpus=1, numDomains=1)
    job.submit(consistencyChecking=OFF)
    job.waitForCompletion()

    odb_path = os.path.join(run_dir, case_name + '.odb')
    if not os.path.isfile(odb_path):
        raise RuntimeError('Abaqus did not create an ODB. Check ' + case_name + '.msg and .sta')
    result = write_results(odb_path,
                           os.path.join(run_dir, 'impactor_history.csv'),
                           os.path.join(run_dir, 'energy_history.csv'),
                           os.path.join(run_dir, 'summary.json'),
                           mass_tonne)
    print('Impact simulation completed.')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
