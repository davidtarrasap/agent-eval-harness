#!/usr/bin/env sh
# Local models with an 8k context window so each fits 100% on an 8 GB GPU.
# The derived models reuse the base weights: no extra disk space.
set -e
ollama pull qwen3:8b
ollama pull qwen3.5:9b
printf 'FROM qwen3:8b\nPARAMETER num_ctx 8192\n' | ollama create qwen3-8b-8k -f -
printf 'FROM qwen3.5:9b\nPARAMETER num_ctx 8192\n' | ollama create qwen3.5-9b-8k -f -
