param(
    [switch]$WithSolver,
    [ValidateRange(1, 24)][int]$Threads = 1
)

$ErrorActionPreference = 'Stop'
$env:PYTHONUTF8 = '1'
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot
$PythonExe = Join-Path $RepoRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $PythonExe)) { throw 'Run scripts/setup_windows.ps1 first.' }

function Invoke-Checked {
    param([string[]]$CommandArguments)
    & $PythonExe @CommandArguments
    if ($LASTEXITCODE -ne 0) { throw "Check failed with exit code $LASTEXITCODE. Inspect the output above." }
}

Invoke-Checked -CommandArguments @('-m', 'pip', 'check')
Invoke-Checked -CommandArguments @('-m', 'unittest', 'discover', '-s', 'tests', '-v')
if ($WithSolver) {
    $SolverRoot = Join-Path $RepoRoot '.tools\OpenCourant'
    if (-not (Test-Path -LiteralPath $SolverRoot)) { throw 'Install the solver with python -m local_sim setup first.' }
    $RunName = (Get-Date -Format 'yyyyMMdd_HHmmss') + '_' + [guid]::NewGuid().ToString('N').Substring(0, 6)
    $OutputRoot = Join-Path $RepoRoot "runs\verification\$RunName"
    Invoke-Checked -CommandArguments @('-m', 'local_sim', 'reference-suite', '--output', "$OutputRoot\references", '--solver-root', $SolverRoot, '--threads', "$Threads")
    foreach ($Kind in @('impact', 'compression')) {
        Invoke-Checked -CommandArguments @('-m', 'local_sim', 'run', '--config', "params/local_simulation/gyroid_quick_$Kind.json", '--output', "$OutputRoot\$Kind", '--solver-root', $SolverRoot, '--threads', "$Threads")
    }
    Write-Host "Solver evidence: $OutputRoot"
    Write-Host 'Quick TPMS cases check execution. Review their numerical status; they have no mesh/time-step convergence evidence.'
}
Write-Host 'All requested checks passed.'
