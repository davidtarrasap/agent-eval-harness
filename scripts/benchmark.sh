#!/usr/bin/env sh
# Reproduces the published results (about 2-3 hours on an RTX 4070 Laptop GPU).
# Two phases per run, so the agent and the judge never share the GPU: agent first, judge after.
set -e
CASES=cases/support.yaml
AGENT=support_agent.agent:make_agent

run() {  # name, agent spec, agent model
  AGENT_MODEL="$3" uv run evals run --agent "$2" --cases "$CASES" --repeats 3 --no-judge --name "$1"
}

run v1-qwen3-8b "$AGENT" qwen3-8b-8k
run v2-qwen3-8b "$AGENT?prompt_version=v2_skip_checks" qwen3-8b-8k
run v1-qwen3.5-9b "$AGENT" qwen3.5-9b-8k

uv run evals judge runs/v1-qwen3-8b.json --cases "$CASES" --judge-all
uv run evals judge runs/v2-qwen3-8b.json --cases "$CASES"
uv run evals judge runs/v1-qwen3.5-9b.json --cases "$CASES"

uv run evals report runs/v1-qwen3-8b.json --out reports/v1-qwen3-8b.html
uv run evals report runs/v2-qwen3-8b.json --baseline runs/v1-qwen3-8b.json --out reports/v1-vs-v2.html
uv run evals report runs/v1-qwen3.5-9b.json --baseline runs/v1-qwen3-8b.json --out reports/qwen3-vs-qwen3.5.html
