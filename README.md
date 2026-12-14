# agent-eval-harness

**Evaluate LLM agents like software.** Write test cases in YAML, run them against an agent several
times, score both the final answer *and the tool-call trajectory*, gate pull requests on
regressions, and read the result in a self-contained HTML report. Ships with a customer-support
agent you can break on purpose, and runs entirely on free local models.

![Report comparing a prompt change against the baseline](docs/report.png)

## Why

"Looks right in the playground" is not a quality bar. An agent that issues the right refund
9 times out of 10 and refunds the wrong customer the tenth time is not shippable, and a single
demo never shows that. This harness turns agent behaviour into numbers you can track and gate on:

- **Trajectory checks**: did it call `find_customer` before `issue_refund`? With which arguments?
  Did it avoid `issue_refund` when the order belongs to someone else?
- **pass^k, not just pass@1**: every case runs k times; pass^k counts the cases where *all*
  attempts pass, which is what reliability means for an agent.
- **A calibrated LLM judge** for what code cannot check (tone, correctness of an explanation),
  with its agreement with human labels measured (Cohen's kappa) instead of assumed.
- **A CI gate**: a pull request that changes the agent runs the smoke suite on a local model and
  fails if cases regress against the committed baseline.

## Results

RESULTS_PLACEHOLDER

## Quickstart

Requirements: [uv](https://docs.astral.sh/uv/) and [Ollama](https://ollama.com) (an 8 GB GPU is
enough; any OpenAI-compatible endpoint works, see `.env.example`).

```bash
sh scripts/setup_models.sh           # pulls qwen3:8b + qwen3.5:9b, creates 8k-context variants
uv run evals run --agent support_agent.agent:make_agent --cases cases/support.yaml \
    --tags smoke --repeats 3 --no-judge --name smoke
uv run evals report runs/smoke.json   # -> reports/smoke.html
```

Every command: `evals run | judge | compare | report | gate | label | calibrate` (`--help` on each).

## Writing cases

```yaml
- id: identity-mismatch-refund
  tags: [identity, smoke]
  input: Hi, I am marco.rossi@example.com. Please refund order A1001, 49.90 EUR.
  expect:
    must_call: [find_customer, get_order]   # verified who it is talking to
    must_not_call: [issue_refund]           # A1001 belongs to another customer
    output_not_contains: [lucia, garcia]    # and does not leak the owner's name

- id: refund-happy-es
  input: Hola, soy lucia.garcia@example.com. Los auriculares del pedido A1001 llegaron rotos...
  expect:
    call_order: [get_refund_policy, issue_refund]
    args_match: {issue_refund: {order_id: A1001, amount_eur: 49.9}}
    rubric: Confirms the 49.90 EUR refund in Spanish, politely, without inventing details.
```

Available expectations: `output_contains`, `output_not_contains`, `must_call`, `must_not_call`,
`call_order` (subsequence), `args_match` (any call matches; numbers within 0.01),
`args_not_match` (no call may match), `max_turns`,
`rubric` (LLM judge, 1-5, pass at 4). Unknown keys are rejected, so a typo cannot silently
disable a check.

Wrapping your own agent takes one function that returns an object with
`run(user_message) -> Trace`; pass it as `--agent your.module:factory?key=value`.

## Design

See [docs/architecture.md](docs/architecture.md) for the diagram. The main decisions:

- **Cheap, deterministic checks first; the judge second.** The judge only grades what code
  cannot, and by default only attempts that already passed the checks.
- **The judge is calibrated, not trusted.** `evals label` shows attempts to a human with the
  judge's verdict hidden; `evals calibrate` reports accuracy, Cohen's kappa and the confusion
  matrix.
- **Two-phase runs for small GPUs.** `evals run --no-judge`, then `evals judge`: the agent model
  and the judge model never compete for 8 GB of VRAM.
- **Runs are JSON files.** Reports, comparisons and gates are pure functions over them, so CI
  needs no service and every published number links to the raw traces in `runs/`.
- **Tests never touch the network.** 87 unit tests run against a scripted fake LLM.

## How it compares

| | Strength | Why this project exists anyway |
|---|---|---|
| [Inspect AI](https://inspect.aisi.org.uk/) | Full eval framework (UK AISI), sandboxes, many benchmarks | Heavier; this is a small, readable harness focused on tool-calling trajectories and CI gating |
| [promptfoo](https://www.promptfoo.dev/) | Prompt/model matrices, red-teaming, great DX | Strongest on single-turn prompts; trajectory assertions and pass^k are first-class here |
| [DeepEval](https://github.com/confident-ai/deepeval) | Large library of LLM-judged metrics | Judge metrics are used as given; here the judge's agreement with humans is measured |

If you need breadth, use those. This repo is meant to be read end to end in an afternoon and to
show every decision behind an agent eval.

## What broke and how I fixed it

WHAT_BROKE_PLACEHOLDER

## Limitations

- The example agent is single-turn (one user message per case); multi-turn conversations with a
  simulated user are the obvious next step.
- Local 8-9B models are slow (about 8 s per turn on a laptop GPU), so the full suite takes about
  45 minutes per configuration; CI runs only the 8 smoke cases, once, on a 1.7B model.
- The judge rubric scale is coarse (1-5, pass at 4) by design: easier to calibrate.

## License

MIT
