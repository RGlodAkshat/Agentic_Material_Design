param(
    [ValidateRange(1, 65535)][int]$Port = 8765,
    [ValidateRange(1, 24)][int]$Threads = 4,
    [string]$SolverRoot = '',
    [string]$JobsRoot = '',
    [switch]$Restart
)

$ErrorActionPreference = 'Stop'
$env:PYTHONUTF8 = '1'
if ($env:OS -ne 'Windows_NT') { throw 'This startup helper targets Windows. Use python -m local_sim.web on Mac.' }
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot
$PythonExe = Join-Path $RepoRoot '.venv\Scripts\python.exe'
if (-not (Test-Path $PythonExe)) { throw 'Run scripts/setup_windows.ps1 first to create the Python environment.' }
& $PythonExe -X utf8 (Join-Path $PSScriptRoot 'ensure_local_llm.py')
# An unavailable optional model must not prevent access to saved runs or manual simulations.

# Reuse an existing current website, or replace an idle pre-Agent server. Never
# stop another application or interrupt a solver, campaign or model response.
$Listeners = @(Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue)
if ($Listeners.Count) {
    $Owners = @($Listeners.OwningProcess | Sort-Object -Unique)
    if ($Owners.Count -ne 1 -or @($Listeners | Where-Object { $_.LocalAddress -ne '127.0.0.1' }).Count) {
        throw "Port $Port is occupied by another application. Choose a different -Port and -JobsRoot."
    }
    $ServerProcessId = $Owners[0]
    $ServerProcess = Get-CimInstance Win32_Process -Filter "ProcessId = $ServerProcessId"
    $ExpectedCommand = '^"?' + [regex]::Escape($PythonExe) + '"?\s+-m\s+local_sim\.web(?:\s|$)'
    if (-not $ServerProcess -or $ServerProcess.CommandLine -notmatch $ExpectedCommand) {
        throw "Port $Port is occupied by another application. Choose a different -Port and -JobsRoot."
    }
    $BaseUrl = "http://127.0.0.1:$Port"
    try {
        $Bootstrap = Invoke-RestMethod -Uri "$BaseUrl/api/bootstrap" -TimeoutSec 10
    } catch { throw "The existing website is not responding. Stop its terminal before starting a replacement. $($_.Exception.Message)" }
    $AgentBootstrap = $null
    try {
        $AgentBootstrap = Invoke-RestMethod -Uri "$BaseUrl/api/agent/bootstrap" -TimeoutSec 10
    } catch {
        if (-not $_.Exception.Response -or [int]$_.Exception.Response.StatusCode -ne 404) {
            throw "Cannot check the existing Agent service; its terminal must be inspected before restarting. $($_.Exception.Message)"
        }
    }
    if ($AgentBootstrap -and -not $Restart) {
        Write-Host "Website is already running: http://localhost:$Port"
        Write-Host "Agent: http://localhost:$Port/agent"
        Write-Host 'Use -Restart after backend updates or to apply changed startup options. The original terminal still owns the website.'
        return
    }
    if ($Bootstrap.solver.active_job_id) {
        throw 'A simulation is still active. Finish or cancel it in the website before restarting.'
    }
    if ($AgentBootstrap) {
        $BusyCampaigns = @($AgentBootstrap.campaigns | Where-Object { $_.status -in @('running', 'waiting', 'pausing', 'cancelling') })
        if ($BusyCampaigns.Count -or $AgentBootstrap.active_research_turn) {
            throw 'An Agent campaign or research request is active. Finish or cancel it before restarting.'
        }
        foreach ($Session in $AgentBootstrap.sessions) {
            $SessionState = Invoke-RestMethod -Uri "$BaseUrl/api/agent/sessions/$($Session.id)" -TimeoutSec 10
            if ($SessionState.active_turn_id) { throw 'An Agent response is still active. Stop the response before restarting.' }
        }
    }
    # Recheck the worker and process identity immediately before replacement.
    $Bootstrap = Invoke-RestMethod -Uri "$BaseUrl/api/bootstrap" -TimeoutSec 10
    if ($Bootstrap.solver.active_job_id) { throw 'A simulation just started. Finish or cancel it before restarting.' }
    $CurrentProcess = Get-CimInstance Win32_Process -Filter "ProcessId = $ServerProcessId"
    if (-not $CurrentProcess -or $CurrentProcess.CreationDate -ne $ServerProcess.CreationDate -or $CurrentProcess.CommandLine -ne $ServerProcess.CommandLine) {
        throw 'The process using this port changed during startup. Run the command again.'
    }
    Write-Host "Restarting the idle website on port $Port to load the current backend. Saved runs and Agent memory are preserved."
    Stop-Process -Id $ServerProcessId -ErrorAction Stop
    Wait-Process -Id $ServerProcessId -Timeout 10 -ErrorAction SilentlyContinue
}

$CommandArguments = @('-m', 'local_sim.web', '--port', "$Port", '--threads', "$Threads")
if ($SolverRoot) { $CommandArguments += @('--solver-root', $SolverRoot) }
if ($JobsRoot) { $CommandArguments += @('--jobs-root', $JobsRoot) }
Write-Host "Open http://localhost:$Port after the server starts. Keep this terminal open; Ctrl+C stops the website."
& $PythonExe @CommandArguments
if ($LASTEXITCODE -ne 0) { throw "Website exited with code $LASTEXITCODE. Inspect the error above." }
