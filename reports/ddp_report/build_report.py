"""Compile the included LaTeX document. Never start simulations or model calls."""
from pathlib import Path
import argparse
import os
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--tectonic', help='Path to an installed Tectonic executable')
parser.add_argument('--rebuild-figures', action='store_true', help='Requires the repository Python environment')
args = parser.parse_args()
engine = args.tectonic or shutil.which('tectonic')
if not engine and os.name == 'nt':
    candidate = Path(os.environ.get('TEMP', ''))/'tpms-report-tools/tectonic.exe'
    if candidate.is_file():
        engine = str(candidate)
if not engine:
    parser.error('Install Tectonic or supply --tectonic PATH. Alternatively compile main.tex with LaTeX/BibTeX or Overleaf.')
if args.rebuild_figures:
    subprocess.run([sys.executable, str(HERE/'build_figures.py')], check=True, cwd=HERE)
subprocess.run([engine, '--keep-logs', '--keep-intermediates', 'main.tex'], cwd=HERE, check=True)
destination = HERE/'DDP_Project_Report_Akshat_Kumar.pdf'
shutil.copyfile(HERE/'main.pdf', destination)
# Keep the alternate filename used to reset the PDF viewer's saved rotation current.
shutil.copyfile(destination, HERE/'DDP_Project_Report_Akshat_Kumar_Portrait.pdf')
print('Report ready:', destination)
