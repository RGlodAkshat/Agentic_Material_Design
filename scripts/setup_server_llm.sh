#!/usr/bin/env bash
# Pinned, rootless Linux x86_64 installation. No sudo or credential transfer.
set -euo pipefail
cd "$(dirname "$0")/.."
test "$(uname -sm)" = 'Linux x86_64'
version=v0.40.6
digest=c164ab8b1b28e2a247c29719b8e404c423c5b83ae64c3ab4e59d50c7ff7fc5e0
prefix="${HOME}/.local/opt/ollama"
archive="${HOME}/.cache/tpms/ollama-${version}-linux-amd64.tar.zst"
mkdir -p "${prefix}" "$(dirname "$archive")" "${HOME}/.local/share/ollama/models"
if ! printf '%s  %s\n' "$digest" "$archive" | sha256sum --check --status 2>/dev/null; then
    curl --fail --location --retry 5 --continue-at - \
        "https://github.com/ollama/ollama/releases/download/${version}/ollama-linux-amd64.tar.zst" \
        --output "$archive"
fi
printf '%s  %s\n' "$digest" "$archive" | sha256sum --check
tar --zstd -xf "$archive" -C "$prefix"
export OLLAMA_HOST=127.0.0.1:11434
if ! curl --fail --silent "http://${OLLAMA_HOST}/api/version" >/dev/null; then
    tmux new-session -d -s tpms-ollama -c "$PWD" \
        "exec bash scripts/start_server_llm.sh >> '${HOME}/tpms-ollama.log' 2>&1"
fi
for attempt in $(seq 1 30); do
    if curl --fail --silent "http://${OLLAMA_HOST}/api/version"; then break; fi
    sleep 1
done
curl --fail --silent "http://${OLLAMA_HOST}/api/version"
"${prefix}/bin/ollama" pull qwen3.5:35b
"${prefix}/bin/ollama" list
printf '\nLLM_SETUP_COMPLETE\n'
