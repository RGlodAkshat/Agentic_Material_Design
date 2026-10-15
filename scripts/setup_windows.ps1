param(
    [switch]$SkipSolver,
    [switch]$IncludeReports,
    [switch]$IncludeDevTools
)

$ErrorActionPreference = 'Stop'
$env:PYTHONUTF8 = '1'
if ($env:OS -ne 'Windows_NT') { throw 'This setup helper targets Windows. See docs/local_website.md for Mac.' }
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot
$PythonExe = Join-Path $RepoRoot '.venv\Scripts\python.exe'

function Invoke-Checked {
    param([string]$Executable, [string[]]$CommandArguments)
    & $Executable @CommandArguments
    if ($LASTEXITCODE -ne 0) { throw "Command failed with exit code $LASTEXITCODE. Resolve the error above and rerun setup." }
}

if (-not (Test-Path $PythonExe)) {
    if (-not (Get-Command py -ErrorAction SilentlyContinue)) { throw 'Install 64-bit Python 3.13, then reopen PowerShell. The py command is required for initial setup.' }
    Invoke-Checked -Executable 'py' -CommandArguments @('-3.13', '-m', 'venv', '.venv')
}
Invoke-Checked -Executable $PythonExe -CommandArguments @('-c', "import sys,struct; assert sys.version_info[:2] == (3,13), 'Use Python 3.13'; assert struct.calcsize('P') == 8, 'Use 64-bit Python'")
Invoke-Checked -Executable $PythonExe -CommandArguments @('-m', 'pip', 'install', '--upgrade', 'pip')
Invoke-Checked -Executable $PythonExe -CommandArguments @('-m', 'pip', 'install', '-r', 'requirements-local.txt')
if ($IncludeDevTools) {
    Invoke-Checked -Executable $PythonExe -CommandArguments @('-m', 'pip', 'install', '-r', 'requirements-dev.txt')
    Invoke-Checked -Executable $PythonExe -CommandArguments @('-m', 'playwright', 'install', 'chromium')
} elseif ($IncludeReports) {
    Invoke-Checked -Executable $PythonExe -CommandArguments @('-m', 'pip', 'install', '-r', 'requirements.txt')
}
if (-not $SkipSolver) {
    Invoke-Checked -Executable $PythonExe -CommandArguments @('-m', 'local_sim', 'setup')
}
Write-Host ''
Write-Host 'Setup complete. Start the website with:'
Write-Host 'powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start_windows.ps1'
if ($SkipSolver) { Write-Host 'Solver installation was skipped. Saved results and mesh preparation work; install the solver before new physics solves.' }
