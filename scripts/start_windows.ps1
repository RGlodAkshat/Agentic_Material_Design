param(
    [ValidateRange(1, 65535)][int]$Port = 8765,
    [ValidateRange(1, 24)][int]$Threads = 4,
    [string]$SolverRoot = ''
)

$ErrorActionPreference = 'Stop'
if ($env:OS -ne 'Windows_NT') { throw 'This startup helper targets Windows. Use python -m local_sim.web on Mac.' }
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot
$PythonExe = Join-Path $RepoRoot '.venv\Scripts\python.exe'
if (-not (Test-Path $PythonExe)) { throw 'Run scripts/setup_windows.ps1 first to create the Python environment.' }
$CommandArguments = @('-m', 'local_sim.web', '--port', "$Port", '--threads', "$Threads")
if ($SolverRoot) { $CommandArguments += @('--solver-root', $SolverRoot) }
Write-Host "Open http://localhost:$Port after the server starts. Keep this terminal open; Ctrl+C stops the website."
& $PythonExe @CommandArguments
if ($LASTEXITCODE -ne 0) { throw "Website exited with code $LASTEXITCODE. Inspect the error above." }
