param()
$ErrorActionPreference = 'Stop'
$env:PYTHONUTF8 = '1'
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot
$PythonExe = Join-Path $RepoRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $PythonExe)) { throw 'Run scripts/setup_windows.ps1 first.' }
$OllamaExe = Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama.exe'
if (-not (Test-Path -LiteralPath $OllamaExe)) {
    & $PythonExe -X utf8 scripts/download_ollama_windows.py
    if ($LASTEXITCODE -ne 0) { throw 'The official installer download/checksum failed.' }
    $Installer = Join-Path $RepoRoot '.tools\ollama-installer\OllamaSetup-0.40.4.exe'
    $Signature = Get-AuthenticodeSignature -LiteralPath $Installer
    if ($Signature.Status -ne 'Valid') { throw 'The downloaded installer does not have a valid Windows signature.' }
    $InstallProcess = Start-Process -FilePath $Installer -ArgumentList @('/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART','/SP-') -WindowStyle Hidden -PassThru
    # Wait for the installer itself, not its persistent post-install tray app.
    $InstallProcess.WaitForExit()
    if ($InstallProcess.ExitCode -ne 0) { throw "Ollama installation failed with exit code $($InstallProcess.ExitCode)." }
}
if (-not (Test-Path -LiteralPath $OllamaExe)) { throw 'Ollama executable was not found after installation.' }
# Update only these local provider settings; preserve existing cloud settings.
@'
from pathlib import Path
import re
p=Path('.env')
text=p.read_text(encoding='utf-8') if p.exists() else ''
for key,value in {'LLM_PROVIDER':'ollama','OLLAMA_MODEL':'qwen3.5:4b-q4_K_M','OLLAMA_BASE_URL':'http://127.0.0.1:11434','OLLAMA_CONTEXT_LENGTH':'16384','OLLAMA_TIMEOUT_SECONDS':'180'}.items():
    if re.search(r'(?m)^'+key+r'=.*$',text): text=re.sub(r'(?m)^'+key+r'=.*$',key+'='+value,text)
    else: text=text.rstrip()+'\n'+key+'='+value+'\n'
p.write_text(text,encoding='utf-8')
'@ | & $PythonExe -X utf8 -
if ($LASTEXITCODE -ne 0) { throw 'Could not save the local model settings.' }
& $PythonExe -X utf8 scripts/ensure_local_llm.py
if ($LASTEXITCODE -ne 0) { throw 'Ollama did not start.' }
& $OllamaExe pull qwen3.5:4b-q4_K_M
if ($LASTEXITCODE -ne 0) { throw 'The model download failed. Rerun this helper to resume.' }
& $PythonExe -X utf8 scripts/test_local_llm.py
if ($LASTEXITCODE -ne 0) { throw 'Local model inference failed. Inspect the error above.' }
Write-Host 'Local model ready. Start/restart the website with scripts/start_windows.ps1 -Restart.'
