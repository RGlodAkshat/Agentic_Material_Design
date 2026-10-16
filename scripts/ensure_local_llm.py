"""Start the configured local Ollama service without a visible console window."""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import time
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from local_sim.agent_llm import config_value
from local_sim.local_llm import OllamaProvider


def main():
    if config_value(ROOT, "LLM_PROVIDER", "gemini").lower() != "ollama":
        return 0
    provider = OllamaProvider(ROOT)
    try:
        provider._request("/api/tags")
        print("Local Ollama is already running.", flush=True)
        return 0
    except RuntimeError:
        pass
    executable = shutil.which("ollama")
    if not executable:
        candidate = Path(os.environ.get("LOCALAPPDATA", ""))/"Programs/Ollama/ollama.exe"
        executable = str(candidate) if candidate.is_file() else None
    if not executable:
        print("Local model unavailable. Run scripts/setup_local_llm.ps1 once. Website will still open.", flush=True)
        return 1
    settings = provider.settings()
    host = urlsplit(settings["base_url"]).netloc
    logs = ROOT/"runs/local_llm"
    logs.mkdir(parents=True, exist_ok=True)
    environment = {**os.environ, "OLLAMA_HOST": host, "OLLAMA_NUM_PARALLEL": "1", "OLLAMA_MAX_LOADED_MODELS": "1"}
    with (logs/"server.log").open("ab") as log:
        process = subprocess.Popen([executable, "serve"], env=environment, cwd=ROOT,
            stdin=subprocess.DEVNULL, stdout=log, stderr=log,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    deadline = time.monotonic()+25
    while time.monotonic() < deadline:
        try:
            provider._request("/api/tags", timeout=1)
            print("Started local Ollama. Its log is runs/local_llm/server.log.", flush=True)
            return 0
        except RuntimeError:
            if process.poll() is not None:
                break
            time.sleep(.5)
    print("Ollama did not become ready. Inspect runs/local_llm/server.log; website will still open.", flush=True)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
