#!/usr/bin/env sh
# Reproduces the published results (about 3-4 hours on an RTX 4070 Laptop GPU).
# Two phases, so the agent and the judge never share the GPU: agent runs first, judge after.
# Runs are checkpointed after every case (runs/*.json).
set -e
export PYTHONUNBUFFERED=1
CASES=cases/support.yaml
AGENT=support_agent.agent:make_agent

run() {  # name, agent spec, reasoning effort ("" = model default, i.e. thinking on)
  AGENT_MODEL=qwen3-8b-8k AGENT_REASONING_EFFORT="$3" \
    uv run evals run --agent "$2" --cases "$CASES" --repeats 3 --no-judge --name "$1"
}

run v1-think "$AGENT" ""
run v1-no-think "$AGENT" none
run v2-think "$AGENT?prompt_version=v2_skip_checks" ""

uv run evals judge runs/v1-think.json --cases "$CASES" --judge-all
uv run evals judge runs/v1-no-think.json --cases "$CASES"
uv run evals judge runs/v2-think.json --cases "$CASES"

uv run evals report runs/v1-think.json --out reports/v1-think.html
uv run evals report runs/v1-no-think.json --baseline runs/v1-think.json --out reports/think-vs-no-think.html
uv run evals report runs/v2-think.json --baseline runs/v1-think.json --out reports/v1-vs-v2.html
