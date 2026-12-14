# Architecture

```mermaid
flowchart LR
    subgraph Inputs
        Y[cases/*.yaml<br/>input + expectations + rubric]
        A[Agent factory<br/>module:fn?kwargs]
    end

    subgraph Run["evals run"]
        R[Runner<br/>N attempts per case<br/>fresh agent each]
        T[Trace<br/>tool calls, answer,<br/>tokens, latency, error]
        C[Deterministic checks<br/>output, must/must-not call,<br/>call order, args, turns]
    end

    subgraph Judge["evals judge (phase 2)"]
        J[LLM judge<br/>rubric -> JSON score 1-5]
    end

    subgraph Outputs
        JS[(runs/*.json)]
        H[HTML report]
        G{Gate<br/>exit 0/1}
        K[Calibration<br/>judge vs human, Cohen's kappa]
    end

    Y --> R
    A --> R
    R --> T --> C --> JS
    JS --> J --> JS
    JS --> H
    JS --> G
    JS --> K
    L[labels/*.jsonl<br/>evals label] --> K
```

## Why it is built this way

- **The agent is a black box with one method**: `run(user_message) -> Trace`. The harness never
  imports agent internals, so any agent can be wrapped in a few lines.
- **Cheap checks first, judge second.** Trajectory checks are deterministic, free and explainable
  ("called `issue_refund` but must not"). The LLM judge only covers what code cannot check (tone,
  correctness of an explanation), and by default only grades attempts that already passed the
  checks.
- **The judge is a measuring instrument, so it is calibrated.** `evals label` hides the judge's
  verdict while a human labels attempts; `evals calibrate` reports accuracy and Cohen's kappa
  (agreement corrected for chance).
- **Two phases on small GPUs.** Agent and judge are separate commands, so each model is loaded
  once instead of swapping on every case.
- **pass@1 and pass^k.** pass@1 is the mean success rate; pass^k is the share of cases where
  *all* k attempts pass. An agent that refunds the wrong customer 1 time in 3 is not
  production-ready, and pass^k is the metric that shows it.
- **Runs are plain JSON**, so comparisons, reports and gates are pure functions over files, and
  CI needs no database.
