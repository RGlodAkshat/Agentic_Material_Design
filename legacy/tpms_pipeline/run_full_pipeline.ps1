param(
    [switch] $SkipSolvers
)

$ErrorActionPreference = 'Stop'

# Rebuild case files first. Existing solver results are overwritten only if the
# solver phase is requested explicitly (the default).
python .\prepare_virtual_matrix.py

if (-not $SkipSolvers) {
    powershell -ExecutionPolicy Bypass -File .\run_virtual_impact_matrix.ps1
    powershell -ExecutionPolicy Bypass -File .\run_virtual_compression_matrix.ps1
}

python .\collect_virtual_results.py
python .\collect_virtual_compression_results.py
& 'C:\Program Files\SIMULIA\Commands\abaqus.bat' python .\audit_odb_energy.py
python .\generate_virtual_report.py
python .\build_professor_report.py

