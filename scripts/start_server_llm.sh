#!/usr/bin/env bash
# User-owned Ollama service; keep inference on server loopback and one GPU.
set -euo pipefail
export OLLAMA_HOST=127.0.0.1:11434
export OLLAMA_MODELS="${HOME}/.local/share/ollama/models"
export OLLAMA_NO_CLOUD=1
export OLLAMA_NUM_PARALLEL=1
export OLLAMA_MAX_LOADED_MODELS=1
export OLLAMA_CONTEXT_LENGTH=32768
export OLLAMA_VULKAN=0
# CUDA ordinals can differ from nvidia-smi indices; select by stable GPU UUID.
export CUDA_VISIBLE_DEVICES
CUDA_VISIBLE_DEVICES="$(nvidia-smi --id="${TPMS_LLM_GPU:-0}" --query-gpu=uuid --format=csv,noheader)"
exec "${HOME}/.local/opt/ollama/bin/ollama" serve
