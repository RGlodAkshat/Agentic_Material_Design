"""Audit Abaqus ODB energy histories for the virtual TPMS matrix.

Run with ``abaqus python audit_odb_energy.py`` from the project directory.
The checks are deliberately conservative.  They do not establish physical
validity; they only identify numerical warning signs before results are shown.
"""

from __future__ import print_function

import csv
import os

from odbAccess import openOdb


ROOT = os.getcwd()
RUNS = os.path.join(ROOT, 'runs')
RESULTS = os.path.join(ROOT, 'results')


def global_energy_region(step):
    """Return the first history region that contains all global energy terms."""
    for region in step.historyRegions.values():
        outputs = region.historyOutputs
        if all(name in outputs for name in ('ALLIE', 'ALLKE', 'ETOTAL')):
            return region
    raise RuntimeError('Global ALLIE/ALLKE/ETOTAL history was not found.')


def max_value(history):
    return max(value for _, value in history)


def first_value(history):
    return history[0][1]


def audit_odb(odb_path, step_name):
    odb = openOdb(path=odb_path, readOnly=True)
    try:
        region = global_energy_region(odb.steps[step_name])
        outputs = region.historyOutputs
        internal = outputs['ALLIE'].data
        kinetic = outputs['ALLKE'].data
        total = outputs['ETOTAL'].data
        # Abaqus uses N-mm-tonne for this model, so ODB energy is N-mm = mJ.
        # Convert here so the audit table uses joules consistently.
        initial_total = first_value(total) / 1000.0
        reference = max(abs(initial_total), 1.0e-12)
        energy_drift = max(abs(value / 1000.0 - initial_total) for _, value in total) / reference
        max_internal = max_value(internal) / 1000.0
        max_kinetic = max_value(kinetic) / 1000.0
        kinetic_ratio = max_kinetic / max(max_internal, 1.0e-12)
        return initial_total, max_internal, max_kinetic, energy_drift, kinetic_ratio
    finally:
        odb.close()


def status(case_name, energy_drift, kinetic_ratio):
    if '_drop_' in case_name:
        if energy_drift > 0.05:
            return 'NUMERICAL_WARNING__ENERGY_DRIFT_GT_5_PERCENT'
        return 'NUMERICALLY_ACCEPTABLE_FOR_PROTOTYPE_ONLY'
    if kinetic_ratio > 0.05:
        return 'NUMERICAL_WARNING__KINETIC_TO_INTERNAL_GT_5_PERCENT'
    return 'NUMERICALLY_ACCEPTABLE_FOR_PROTOTYPE_ONLY'


def main():
    rows = []
    for case_name in sorted(os.listdir(RUNS)):
        if 'smoke' in case_name:
            continue
        run_dir = os.path.join(RUNS, case_name)
        if not os.path.isdir(run_dir):
            continue
        odb_path = os.path.join(run_dir, case_name + '.odb')
        if not os.path.isfile(odb_path):
            continue
        step_name = 'Impact' if '_drop_' in case_name else 'Compression'
        try:
            initial, internal, kinetic, drift, ratio = audit_odb(odb_path, step_name)
            rows.append({
                'case_name': case_name,
                'analysis_type': 'impact' if step_name == 'Impact' else 'compression',
                'initial_total_energy_j': initial,
                'maximum_internal_energy_j': internal,
                'maximum_kinetic_energy_j': kinetic,
                # ETOTAL begins at zero for displacement-controlled compression;
                # an ETOTAL drift denominator is therefore meaningless there.
                'relative_total_energy_drift': drift if step_name == 'Impact' else '',
                'maximum_kinetic_to_internal_ratio': ratio,
                'numerical_audit_status': status(case_name, drift, ratio),
            })
        except Exception as error:
            rows.append({
                'case_name': case_name,
                'analysis_type': 'impact' if '_drop_' in case_name else 'compression',
                'initial_total_energy_j': '', 'maximum_internal_energy_j': '',
                'maximum_kinetic_energy_j': '', 'relative_total_energy_drift': '',
                'maximum_kinetic_to_internal_ratio': '',
                'numerical_audit_status': 'AUDIT_FAILED__' + str(error),
            })
    if not os.path.isdir(RESULTS):
        os.makedirs(RESULTS)
    output = os.path.join(RESULTS, 'numerical_audit.csv')
    columns = ['case_name', 'analysis_type', 'initial_total_energy_j',
               'maximum_internal_energy_j', 'maximum_kinetic_energy_j',
               'relative_total_energy_drift', 'maximum_kinetic_to_internal_ratio',
               'numerical_audit_status']
    with open(output, 'w', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)
    print(output)


if __name__ == '__main__':
    main()
