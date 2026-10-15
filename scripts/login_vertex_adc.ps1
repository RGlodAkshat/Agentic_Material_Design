# Interactive user sign-in only. Keep credentials in Google's ADC store.
param()
$ErrorActionPreference = 'Stop'
$RepoRoot = Split-Path -Parent $PSScriptRoot
$PythonExe = Join-Path $RepoRoot '.venv\Scripts\python.exe'
$PortableCli = Join-Path $RepoRoot '.tools\google-cloud-sdk\bin\gcloud.cmd'
if (-not (Test-Path -LiteralPath $PythonExe)) { throw 'Create the repo .venv first.' }
$env:PYTHONUTF8 = '1'
$env:CLOUDSDK_PYTHON = $PythonExe
$projectId = & $PythonExe -c "from dotenv import dotenv_values; import sys; c=dotenv_values(sys.argv[1], interpolate=False); print((c.get('GENAI_GOOGLE_CLOUD_PROJECT') or c.get('GOOGLE_CLOUD_PROJECT') or '').strip())" (Join-Path $RepoRoot '.env')
if ($LASTEXITCODE -ne 0 -or $projectId -notmatch '^[a-z][a-z0-9-]{4,28}[a-z0-9]$') { throw 'Set a valid inference project in .env first.' }
$quotaProjectId = & $PythonExe -c "from dotenv import dotenv_values; import sys; c=dotenv_values(sys.argv[1], interpolate=False); print((c.get('GOOGLE_CLOUD_QUOTA_PROJECT') or c.get('GENAI_GOOGLE_CLOUD_PROJECT') or c.get('GOOGLE_CLOUD_PROJECT') or '').strip())" (Join-Path $RepoRoot '.env')
if ($LASTEXITCODE -ne 0 -or $quotaProjectId -notmatch '^[a-z][a-z0-9-]{4,28}[a-z0-9]$') { throw 'Set a valid quota project in .env first.' }
if (Test-Path -LiteralPath $PortableCli) { $GoogleCli = $PortableCli }
else {
    $InstalledCli = Get-Command gcloud -ErrorAction SilentlyContinue
    if (-not $InstalledCli) { throw 'Google Cloud CLI is unavailable. Install it, then run this helper again.' }
    $GoogleCli = $InstalledCli.Source
}
Write-Host "Sign in with the Google account that can call Vertex models in $projectId."
Write-Host 'Complete the Google sign-in in your browser. Do not send credential files or tokens.'
& $GoogleCli auth application-default login "--project=$projectId"
if ($LASTEXITCODE -ne 0) { throw 'ADC sign-in did not complete successfully.' }
& $GoogleCli auth application-default set-quota-project $quotaProjectId
if ($LASTEXITCODE -ne 0) { throw 'Signed in, but the ADC quota project could not be set. Check Service Usage permissions for this project.' }
Write-Host 'ADC is configured. Checking the exact Gemini model from .env...'
& $PythonExe (Join-Path $PSScriptRoot 'check_llm_access.py')
if ($LASTEXITCODE -ne 0) { throw 'Sign-in completed, but the LLM access check failed. Read the stage and provider error above.' }
