#!/usr/bin/env bash
# Run from any directory. No sudo, credentials, public ports or automatic jobs.
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
cd "$ROOT"
PYTHON="$ROOT/.venv/bin/python"
WEB_LOG="$HOME/tpms-website.log"
LLM_LOG="$HOME/tpms-ollama.log"
OLLAMA_BIN="$HOME/.local/opt/ollama/bin/ollama"
PORT=8765
THREADS=16
MODEL="${TPMS_LLM_MODEL:-qwen3.5:35b}"
SETUP=0
fail() { printf '\nERROR: %s\n' "$*" >&2; exit 1; }
help() {
    cat <<'HELP'
Usage: bash scripts/start_server.sh [--setup] [--port PORT]

Starts/reuses the website (16 CPU solver threads) and server Ollama/Qwen 35B.
Both remain running in tmux after SSH logout. Never restarts active services.
--setup      Install Python dependencies, native solver and missing LLM first.
             Requires internet; only allowed while the website is stopped.
--port PORT  Website loopback port, default 8765.
TPMS_LLM_GPU selects the physical NVIDIA GPU, default 0, for a new LLM service.
HELP
}
while (($#)); do
    case "$1" in
        --setup) SETUP=1; shift ;;
        --port) (($# >= 2)) || fail '--port needs a value'; PORT="$2"; shift 2 ;;
        --help|-h) help; exit 0 ;;
        *) fail "Unknown argument: $1. Use --help." ;;
    esac
done
[[ "$PORT" =~ ^[0-9]{1,5}$ ]] && ((10#$PORT >= 1 && 10#$PORT <= 65535)) || fail 'Port must be 1-65535'
PORT=$((10#$PORT))
[[ "$(uname -sm)" == 'Linux x86_64' ]] || fail 'This launcher requires Linux x86_64'
for tool in tmux curl flock python3; do command -v "$tool" >/dev/null || fail "Missing $tool; ask the server administrator to install it"; done
[[ "$MODEL" == 'qwen3.5:35b' || "$MODEL" == 'qwen3.5:4b-q4_K_M' ]] || fail 'Choose an installed supported Qwen model'
SESSION=tpms
[[ "$PORT" == 8765 ]] || SESSION="tpms-$PORT"
mkdir -p "$HOME/.cache/tpms"
exec 9>"$HOME/.cache/tpms/start-server.lock"
flock -n 9 || fail 'Another server launcher is running; wait for it to finish'
http_ready() { curl --noproxy '*' --connect-timeout 1 --max-time 3 --fail --silent "http://127.0.0.1:$1$2" >/dev/null; }
session_exists() { tmux has-session -t "=$1" 2>/dev/null; }

if ((SETUP)); then
    if session_exists "$SESSION" || http_ready "$PORT" /api/bootstrap; then
        fail 'Website is running. Use this command without --setup; installation must not modify an active environment.'
    fi
    [[ -x "$PYTHON" ]] || python3 -m venv "$ROOT/.venv"
    "$PYTHON" -m pip install -r requirements-local.txt
    "$PYTHON" -m pip check
    "$PYTHON" -m local_sim setup
    if [[ ! -x "$OLLAMA_BIN" ]]; then
        bash scripts/setup_server_llm.sh 9>&-
    fi
fi
[[ -x "$PYTHON" ]] || fail 'Python environment missing. Run: bash scripts/start_server.sh --setup'
"$PYTHON" -c 'import numpy, scipy, skimage' || fail 'Python dependencies missing; use --setup while the website is stopped'
"$PYTHON" - <<'PY' || fail 'Native Linux solver missing; use --setup while the website is stopped'
from pathlib import Path
import os
from local_sim.solver import Solver
solver = Solver(os.environ.get('OPENCOURANT_PATH') or Path.cwd()/'.tools/OpenCourant', threads=16)
for tool in ('starter','engine','th_to_csv','anim_to_vtk'):
    executable = solver._executable(tool)
    if not os.access(executable, os.X_OK):
        raise RuntimeError(f'Not executable: {executable}')
PY

if http_ready 11434 /api/version; then
    printf 'Reusing server Ollama on 127.0.0.1:11434.\n'
else
    [[ -x "$OLLAMA_BIN" ]] || fail 'Ollama missing. Run --setup with internet access'
    if session_exists tpms-ollama; then
        fail "tpms-ollama exists but is not responding. Inspect $LLM_LOG; it was left untouched."
    fi
    command -v nvidia-smi >/dev/null || fail 'NVIDIA driver/nvidia-smi missing; cannot start the server GPU model'
    printf -v llm_command 'exec env TPMS_LLM_GPU=%q bash %q >> %q 2>&1' "${TPMS_LLM_GPU:-0}" "$ROOT/scripts/start_server_llm.sh" "$LLM_LOG"
    tmux new-session -d -s tpms-ollama -c "$ROOT" "$llm_command" 9>&-
    for ((attempt=0; attempt<45; attempt++)); do
        http_ready 11434 /api/version && break
        session_exists tpms-ollama || fail "Ollama exited. Inspect $LLM_LOG"
        sleep 1
    done
    http_ready 11434 /api/version || fail "Ollama startup timed out. Inspect $LLM_LOG"
fi
if ! "$PYTHON" - "$MODEL" <<'PY'
import json,sys
from urllib.request import build_opener, ProxyHandler
data=json.load(build_opener(ProxyHandler({})).open('http://127.0.0.1:11434/api/tags',timeout=5))
sys.exit(0 if any(item.get('name')==sys.argv[1] for item in data.get('models',[])) else 1)
PY
then
    if ((SETUP)); then
        OLLAMA_HOST=127.0.0.1:11434 "$OLLAMA_BIN" pull "$MODEL"
    else
        fail "Model $MODEL is not downloaded. Run --setup with internet access."
    fi
fi

if http_ready "$PORT" /api/bootstrap; then
    session_exists "$SESSION" || fail "Port $PORT has a website outside the expected tmux session. It was left untouched."
    existing_root="$(tmux display-message -p -t "$SESSION:0.0" '#{pane_current_path}')"
    [[ "$existing_root" == "$ROOT" ]] || fail "Session $SESSION belongs to $existing_root; it was left untouched"
    printf 'Reusing website; existing jobs remain running.\n'
else
    session_exists "$SESSION" && fail "Session $SESSION exists but is not responding. Inspect $WEB_LOG; it was left untouched."
    web_args=("$PYTHON" -u -m local_sim.web --threads "$THREADS" --port "$PORT" --solver-root "${OPENCOURANT_PATH:-$ROOT/.tools/OpenCourant}")
    [[ -z "${TPMS_JOBS_ROOT:-}" ]] || web_args+=(--jobs-root "$TPMS_JOBS_ROOT")
    printf -v web_command 'exec env LLM_PROVIDER=ollama OLLAMA_BASE_URL=http://127.0.0.1:11434 OLLAMA_MODEL=%q OLLAMA_CONTEXT_LENGTH=32768 OLLAMA_TIMEOUT_SECONDS=300 ' "$MODEL"
    printf -v quoted_args '%q ' "${web_args[@]}"
    printf -v quoted_log '%q' "$WEB_LOG"
    web_command+="$quoted_args>> $quoted_log 2>&1"
    tmux new-session -d -s "$SESSION" -c "$ROOT" "$web_command" 9>&-
    for ((attempt=0; attempt<60; attempt++)); do
        http_ready "$PORT" /api/bootstrap && break
        session_exists "$SESSION" || fail "Website exited. Inspect $WEB_LOG"
        sleep 1
    done
fi
"$PYTHON" - "$PORT" "$MODEL" <<'PY' || fail 'Website/LLM verification failed; existing services were left running'
import json,sys
from urllib.request import build_opener, ProxyHandler
opener=build_opener(ProxyHandler({}))
base='http://127.0.0.1:'+sys.argv[1]
def get(path):return json.load(opener.open(base+path,timeout=15))
solver=get('/api/bootstrap')['solver']
if not solver.get('available') or solver.get('threads')!=16:
    raise RuntimeError(f'Expected ready 16-thread solver; found {solver}. No service was restarted.')
provider=get('/api/agent/bootstrap')['provider']
if provider.get('model')!=sys.argv[2] or not provider.get('local',{}).get('configured'):
    raise RuntimeError('Existing website is not configured for the requested local model. Inspect configuration; no service was restarted.')
print('READY: native solver, 16 CPU threads; local model '+sys.argv[2])
print('No simulations or chat prompts were submitted.')
PY
printf '\nLogs: %s\n      %s\n' "$WEB_LOG" "$LLM_LOG"
printf 'Inspect: tmux attach -t %s  (detach: Ctrl+B, then D)\n' "$SESSION"
printf '\nOn your LAPTOP, keep this SSH tunnel open:\n'
printf 'ssh -N -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 -o ServerAliveCountMax=3 -L 127.0.0.1:8876:127.0.0.1:%s %s@%s\n' "$PORT" "$(id -un)" "${TPMS_SSH_HOST:-10.110.1.54}"
printf 'Then open http://localhost:8876/agent\n'
