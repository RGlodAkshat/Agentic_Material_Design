$abaqus = 'C:\Program Files\SIMULIA\Commands\abaqus.bat'
$cases = Get-ChildItem -LiteralPath '.\cases_compression' -Filter '*.json' | Sort-Object Name
foreach ($case in $cases) {
    Write-Host "Running $($case.Name)"
    & $abaqus cae noGUI=run_tpms_static_compression.py -- $case.FullName
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
