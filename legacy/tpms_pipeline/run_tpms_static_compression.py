"""Automated Abaqus/Explicit quasi-static TPMS compression and metric extractor.

The lower rigid platen is fixed and the upper platen is prescribed a slow 25 mm
downward displacement. Explicit dynamics is used because progressive shell contact
and self-contact are robustly handled; however, the result is accepted as
quasi-static only when max(ALLKE)/max(ALLIE) is small. The independent ODB audit
script applies the 5% gate after each job.

Reported metrics use engineering definitions: epsilon=delta/L0, sigma=F/A0,
k=dF/delta, E*=d(sigma)/d(epsilon), and W=integral(F d delta). The 2-5% strain
interval is used for the linear fit. Units are N-mm-tonne; N-mm is converted to J.
"""

from __future__ import print_function

import csv
import json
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
import regionToolset
from odbAccess import openOdb


PROJECT_DIR = os.getcwd()


def plate(model, name, width, depth):
    """Build a four-node discrete rigid platen to preserve the LE node budget."""
    return model.PartFromNodesAndElements(
        name=name, dimensionality=THREE_D, type=DISCRETE_RIGID_SURFACE,
        nodes=((1, 2, 3, 4), ((0.0, 0.0, 0.0), (width, 0.0, 0.0),
                              (width, depth, 0.0), (0.0, depth, 0.0))),
        elements=(('R3D4', (1,), ((1, 2, 3, 4),)),))


def tpms_part(model, geometry):
    """Build the reproducible S3 shell orphan mesh stored in geometry JSON."""
    return model.PartFromNodesAndElements(
        name='TPMS', dimensionality=THREE_D, type=DEFORMABLE_BODY,
        nodes=(tuple(range(1, len(geometry['vertices_mm']) + 1)),
               tuple(tuple(point) for point in geometry['vertices_mm'])),
        elements=(('S3', tuple(range(1, len(geometry['triangles']) + 1)),
                   tuple(tuple(face) for face in geometry['triangles'])),))


def rp(assembly, point):
    item = assembly.ReferencePoint(point=point)
    return regionToolset.Region(referencePoints=(assembly.referencePoints[item.id],))


def first_history(step, variables):
    for key in step.historyRegions.keys():
        region = step.historyRegions[key]
        if all(variable in region.historyOutputs for variable in variables):
            return region
    raise RuntimeError('History output not found: ' + ', '.join(variables))


def linear_slope(x, y):
    """Least-squares slope used for stiffness and effective-modulus extraction."""
    count = len(x)
    if count < 2:
        raise RuntimeError('Not enough points in the required fitting interval.')
    total_x = 0.0
    total_y = 0.0
    for index in range(count):
        total_x += x[index]
        total_y += y[index]
    mean_x = total_x / float(count)
    mean_y = total_y / float(count)
    denominator = 0.0
    numerator = 0.0
    for index in range(count):
        delta_x = x[index] - mean_x
        denominator += delta_x ** 2
        numerator += delta_x * (y[index] - mean_y)
    if denominator == 0.0:
        raise RuntimeError('Degenerate fitting interval.')
    return numerator / denominator


def extract(odb_path, run_dir, geometry, material, compression):
    """Extract the force-displacement curve and all requested compression metrics.

    The reaction force is read at the rigid top-platen reference point. Energy is
    the trapezoidal integral under that curve, rather than a single field value,
    so the same definition can later be applied to physical load-cell data.
    """
    odb = openOdb(path=odb_path, readOnly=True)
    step = odb.steps['Compression']
    history = first_history(step, ('U3', 'RF3'))
    displacement = history.historyOutputs['U3'].data
    reaction = history.historyOutputs['RF3'].data
    count = min(len(displacement), len(reaction))
    size = geometry['size_mm']
    area = size * size
    force = [abs(reaction[index][1]) for index in range(count)]
    travel = [-displacement[index][1] for index in range(count)]
    strain = [value / size for value in travel]
    stress = [value / area for value in force]
    output = os.path.join(run_dir, 'compression_history.csv')
    with open(output, 'w', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(['time', 'platen_displacement_mm', 'force_n', 'engineering_strain',
                         'engineering_stress_mpa'])
        for index in range(count):
            writer.writerow((displacement[index][0], travel[index], force[index], strain[index], stress[index]))

    start = compression['fitting_strain_start']
    end = compression['fitting_strain_end']
    fit = [index for index, value in enumerate(strain) if start <= value <= end]
    stiffness = linear_slope([travel[index] for index in fit], [force[index] for index in fit])
    modulus = linear_slope([strain[index] for index in fit], [stress[index] for index in fit])
    # Trapezoidal integration gives W in N-mm; divide by 1000 for joules.
    energy_nmm = 0.0
    for index in range(1, count):
        energy_nmm += 0.5 * (force[index] + force[index - 1]) * (travel[index] - travel[index - 1])
    energy_j = energy_nmm / 1000.0
    volume_mm3 = size ** 3
    density = geometry['target_relative_density']
    mass_kg = material['density_kg_m3'] * 1.0e-9 * volume_mm3 * density
    summary = {
        'status': 'SIMULATION_ONLY_ASSUMED_MATERIAL__NOT_EXPERIMENTALLY_VALIDATED',
        'compressive_stiffness_n_per_mm': stiffness,
        'effective_modulus_mpa': modulus,
        'peak_stress_mpa': max(stress),
        'absorbed_energy_j': energy_j,
        'energy_density_j_per_mm3': energy_j / volume_mm3,
        'specific_energy_absorption_j_per_kg': energy_j / mass_kg,
        'specific_stiffness_mpa_per_relative_density': modulus / density,
        'terminal_engineering_strain': max(strain),
        'assumed_specimen_mass_kg': mass_kg,
        'compression_history_csv': os.path.abspath(output),
        'odb_file': os.path.abspath(odb_path)
    }
    with open(os.path.join(run_dir, 'summary.json'), 'w') as handle:
        json.dump(summary, handle, indent=2)
    odb.close()


def main():
    # A TPMS shell has many potential self-contact pairs during crushing. Explicit
    # general contact handles this more robustly than the initial Standard attempt.
    os.environ['ABA_GCONT_POOL_SIZE'] = 'HIGH'
    with open(os.path.abspath(sys.argv[-1])) as handle:
        case = json.load(handle)
    with open(os.path.join(PROJECT_DIR, case['geometry_file'])) as handle:
        geometry = json.load(handle)
    run_dir = os.path.join(PROJECT_DIR, 'runs', case['case_name'])
    if not os.path.isdir(run_dir):
        os.makedirs(run_dir)
    with open(os.path.join(run_dir, 'case_used.json'), 'w') as handle:
        json.dump(case, handle, indent=2)
    with open(os.path.join(run_dir, 'geometry_manifest.json'), 'w') as handle:
        json.dump({key: geometry[key] for key in geometry if key not in ('vertices_mm', 'triangles')}, handle, indent=2)
    os.chdir(run_dir)

    size = geometry['size_mm']
    compression = case['compression']
    material = case['material']
    overhang = compression['plate_overhang_mm']
    Mdb()
    model = mdb.models['Model-1']
    model.setValues(description='Unvalidated preliminary TPMS quasi-static Explicit compression screening model.')
    specimen = tpms_part(model, geometry)
    pla = model.Material(name=material['name'])
    pla.Density(table=((material['density_kg_m3'] * 1.0e-12,),))
    pla.Elastic(table=((material['youngs_modulus_mpa'], material['poissons_ratio']),))
    pla.Plastic(table=((material['yield_stress_mpa'], 0.0),
                       (material['post_yield_stress_mpa'], material['post_yield_plastic_strain'])))
    model.HomogeneousShellSection(name='TPMSShell', material=material['name'],
                                  thickness=geometry['shell_wall_thickness_mm'],
                                  integrationRule=SIMPSON)
    specimen.SectionAssignment(region=regionToolset.Region(elements=specimen.elements),
                              sectionName='TPMSShell')
    width = size + 2.0 * overhang
    top_part = plate(model, 'TopPlate', width, width)
    bottom_part = plate(model, 'BottomPlate', width, width)
    assembly = model.rootAssembly
    specimen_instance = assembly.Instance(name='TPMS-1', part=specimen, dependent=ON)
    top_instance = assembly.Instance(name='TopPlate-1', part=top_part, dependent=ON)
    bottom_instance = assembly.Instance(name='BottomPlate-1', part=bottom_part, dependent=ON)
    assembly.translate(instanceList=('TopPlate-1',), vector=(-overhang, -overhang, size))
    assembly.translate(instanceList=('BottomPlate-1',), vector=(-overhang, -overhang, 0.0))
    top_rp = rp(assembly, (size / 2.0, size / 2.0, size))
    bottom_rp = rp(assembly, (size / 2.0, size / 2.0, 0.0))
    model.RigidBody(name='TopRigid', refPointRegion=top_rp,
                    bodyRegion=regionToolset.Region(elements=top_instance.elements))
    model.RigidBody(name='BottomRigid', refPointRegion=bottom_rp,
                    bodyRegion=regionToolset.Region(elements=bottom_instance.elements))
    model.EncastreBC(name='FixedBottom', createStepName='Initial', region=bottom_rp)
    model.DisplacementBC(name='GuideTop', createStepName='Initial', region=top_rp,
                         u1=0.0, u2=0.0, ur1=0.0, ur2=0.0, ur3=0.0)
    model.ExplicitDynamicsStep(name='Compression', previous='Initial',
                               timePeriod=compression['simulation_time_s'])
    model.TabularAmplitude(name='CompressionRamp', timeSpan=STEP,
                           data=((0.0, 0.0), (compression['simulation_time_s'], 1.0)))
    model.DisplacementBC(name='CompressTop', createStepName='Compression', region=top_rp,
                         u3=-size * compression['terminal_engineering_strain'],
                         amplitude='CompressionRamp')
    property = model.ContactProperty('ContactProperty')
    property.NormalBehavior(pressureOverclosure=HARD, allowSeparation=ON,
                            constraintEnforcementMethod=DEFAULT)
    property.TangentialBehavior(formulation=PENALTY, directionality=ISOTROPIC,
                                slipRateDependency=OFF, pressureDependency=OFF,
                                temperatureDependency=OFF, dependencies=0,
                                table=((compression['friction_coefficient'],),),
                                shearStressLimit=None, maximumElasticSlip=FRACTION,
                                fraction=0.005, elasticSlipStiffness=None)
    model.ContactExp(name='GeneralContact', createStepName='Compression')
    model.interactions['GeneralContact'].includedPairs.setValuesInStep(stepName='Compression', useAllstar=ON)
    model.interactions['GeneralContact'].contactPropertyAssignments.appendInStep(
        stepName='Compression', assignments=((GLOBAL, SELF, 'ContactProperty'),))
    model.historyOutputRequests['H-Output-1'].setValues(variables=('ALLIE', 'ALLKE', 'ETOTAL'))
    model.HistoryOutputRequest(name='TopHistory', createStepName='Compression', region=top_rp,
                               variables=('U3', 'RF3'), numIntervals=compression['history_intervals'])
    model.fieldOutputRequests['F-Output-1'].setValues(variables=('S', 'LE', 'U'))
    mdb.saveAs(pathName=os.path.join(run_dir, case['case_name']))
    job = mdb.Job(name=case['case_name'], model='Model-1', type=ANALYSIS,
                  explicitPrecision=DOUBLE, nodalOutputPrecision=FULL, numCpus=1, numDomains=1)
    job.submit(consistencyChecking=OFF)
    job.waitForCompletion()
    odb_path = os.path.join(run_dir, case['case_name'] + '.odb')
    if not os.path.isfile(odb_path):
        raise RuntimeError('No ODB produced; inspect ' + run_dir)
    extract(odb_path, run_dir, geometry, material, compression)


if __name__ == '__main__':
    main()
