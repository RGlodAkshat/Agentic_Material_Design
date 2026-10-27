"""Check preserved evidence and package a self-contained editable report source."""
from pathlib import Path
import csv
import hashlib
import json
import re
import shutil
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
source = ROOT/'web/guides/experiment-1'
study = json.loads((source/'snapshot.json').read_text())
assert study['completed_solver_runs'] == 10 and study['requested_attempts'] == 13
assert study['study_status'] == 'paused'
rows = study['rows']
baseline, best = rows[0], rows[8]
assert len(rows) == 10
assert abs(100*(1-best['metrics']['peak_contact_force_n']/baseline['metrics']['peak_contact_force_n'])-83.99199848888803)<1e-8
for name, expected in study['evidence_sha256'].items():
    assert hashlib.sha256((source/name).read_bytes()).hexdigest() == expected, name
for n in (1,9):
    with (source/f'run-{n:02d}-history.csv').open(newline='') as f:
        history = list(csv.DictReader(f))
    assert len(history) == 6000
    assert max(float(r['contact_force_n']) for r in history) == rows[n-1]['metrics']['peak_contact_force_n']
    assert max(float(r['platen_displacement_mm']) for r in history) == rows[n-1]['metrics']['maximum_compression_mm']

main = (HERE/'main.tex').read_text(encoding='utf-8')
bib = (HERE/'references.bib').read_text(encoding='utf-8')
defined = set(re.findall(r'@\w+\{([^,]+),',bib))
used = {key for group in re.findall(r'\\cite[pt]?\{([^}]+)\}',main) for key in group.split(',')}
assert used <= defined, used-defined
assert len(used) == 16
log = (HERE/'main.log').read_text(errors='replace')
assert not re.search(r'Overfull|Missing character:|Citation .* undefined|Reference .* undefined',log)
assert (HERE/'DDP_Project_Report_Akshat_Kumar.pdf').is_file()

dest=HERE/'data/evidence';dest.mkdir(parents=True,exist_ok=True)
for n in (1,9):
    for suffix in ('history.csv','engine.log','request.json','summary.json'):
        name=f'run-{n:02d}-{suffix}';shutil.copyfile(source/name,dest/name)
shutil.copyfile(source/'campaign-record.json',dest/'campaign-record.json')

files=[HERE/name for name in ('main.tex','references.bib','results_table.tex','README.md',
       'build_report.py','build_figures.py','build_agent_diagrams.py','package_report.py','evidence_audit.md','evidence_tables.json',
       'architecture_notes.md','literature_notes.md','DDP_Project_Report_Akshat_Kumar.pdf')]
figure_names = re.findall(r'\\includegraphics(?:\[[^\]]*\])?\{(figures/[^}]+)\}', main)
files += sorted({HERE/name for name in figure_names})
files += sorted((HERE/'data').rglob('*'))
files = [p for p in files if p.is_file()]
manifest={str(p.relative_to(HERE)).replace('\\','/'):hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
manifest_path=HERE/'report_manifest.json'
manifest_path.write_text(json.dumps(manifest,indent=2),encoding='utf-8')
files.append(manifest_path)
archive=HERE/'DDP_Project_Report_LaTeX_Source.zip'
with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
    for p in files:z.write(p,p.relative_to(HERE))
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
    assert 'main.tex' in z.namelist() and 'references.bib' in z.namelist()
    assert all('.env' not in name and not name.endswith(('.pem','.key')) for name in z.namelist())
print(json.dumps({'files':len(files),'source_archive':str(archive),'archive_bytes':archive.stat().st_size,
                  'verified_recorded_artifacts':len(study['evidence_sha256']),'references':len(used),
                  'pdf_bytes':(HERE/'DDP_Project_Report_Akshat_Kumar.pdf').stat().st_size},indent=2))
