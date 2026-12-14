"""Run a case suite against an agent, with repeats, and persist the results as JSON."""

from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from statistics import mean

from pydantic import BaseModel

from agent_eval.agents import Agent
from agent_eval.cases import Case
from agent_eval.judge import Grader, JudgeVerdict
from agent_eval.scorers import CheckResult, run_checks
from agent_eval.trace import Trace


class Attempt(BaseModel):
    trace: Trace
    checks: list[CheckResult]
    verdict: JudgeVerdict | None = None
    passed: bool
    # Rubric case run without a judge: `passed` reflects the deterministic checks only.
    pending_judge: bool = False


class CaseResult(BaseModel):
    case_id: str
    input: str
    tags: list[str]
    rubric: str | None = None
    attempts: list[Attempt]

    @property
    def pass_rate(self) -> float:
        return sum(a.passed for a in self.attempts) / len(self.attempts)

    @property
    def pass_hat_k(self) -> bool:
        return all(a.passed for a in self.attempts)


class RunResult(BaseModel):
    name: str
    agent_spec: str
    model: str
    judge_model: str | None = None
    created_at: datetime
    repeats: int
    cases: list[CaseResult]

    @property
    def attempts(self) -> list[Attempt]:
        return [a for c in self.cases for a in c.attempts]

    @property
    def pass_at_1(self) -> float:
        return mean(c.pass_rate for c in self.cases) if self.cases else 0.0

    @property
    def pass_hat_k(self) -> float:
        return mean(c.pass_hat_k for c in self.cases) if self.cases else 0.0

    @property
    def mean_turns(self) -> float:
        return mean(a.trace.turns for a in self.attempts) if self.cases else 0.0

    @property
    def mean_latency_s(self) -> float:
        return mean(a.trace.latency_s for a in self.attempts) if self.cases else 0.0

    @property
    def pending_judge(self) -> int:
        return sum(a.pending_judge for a in self.attempts)

    @property
    def total_tokens(self) -> int:
        return sum(a.trace.usage.total for a in self.attempts)

    def tag_pass_rates(self) -> dict[str, float]:
        tags = sorted({t for c in self.cases for t in c.tags})
        return {t: mean(c.pass_rate for c in self.cases if t in c.tags) for t in tags}


class JudgeUnavailableError(RuntimeError):
    """The judge endpoint failed: grading results would say nothing about the agent."""


def _run_attempt(
    agent_factory: Callable[[], Agent], case: Case, judge: Grader | None, judge_all: bool = False
) -> Attempt:
    try:
        trace = agent_factory().run(case.input)
    except Exception as exc:
        trace = Trace(final_answer="", error=f"agent_exception: {exc}")
    checks = run_checks(case, trace)
    deterministic_ok = all(c.passed for c in checks)
    verdict = None
    # The judge only runs when the cheap checks pass: a failed attempt needs no second opinion.
    # judge_all also grades failed attempts, to build a balanced calibration sample.
    if case.expect.rubric and judge is not None and (deterministic_ok or judge_all):
        verdict = judge.grade(case, trace)
    pending = bool(case.expect.rubric) and judge is None and deterministic_ok
    passed = deterministic_ok and (
        case.expect.rubric is None or judge is None or bool(verdict and verdict.passed)
    )
    return Attempt(
        trace=trace, checks=checks, verdict=verdict, passed=passed, pending_judge=pending
    )


def run_suite(
    agent_factory: Callable[[], Agent],
    cases: list[Case],
    *,
    repeats: int = 1,
    judge: Grader | None = None,
    name: str,
    agent_spec: str,
    model: str,
    judge_model: str | None = None,
    judge_all: bool = False,
    progress: Callable[[str], None] | None = None,
    checkpoint: Callable[[RunResult], None] | None = None,
) -> RunResult:
    results: list[CaseResult] = []

    def snapshot() -> RunResult:
        return RunResult(
            name=name,
            agent_spec=agent_spec,
            model=model,
            judge_model=judge_model if judge else None,
            created_at=started,
            repeats=repeats,
            cases=list(results),
        )

    started = datetime.now(UTC)
    for case in cases:
        attempts = [_run_attempt(agent_factory, case, judge, judge_all) for _ in range(repeats)]
        result = CaseResult(
            case_id=case.id,
            input=case.input,
            tags=case.tags,
            rubric=case.expect.rubric,
            attempts=attempts,
        )
        results.append(result)
        if progress:
            progress(f"{case.id}: {sum(a.passed for a in attempts)}/{repeats} passed")
        if checkpoint:  # long runs survive a crash or Ctrl-C with everything done so far
            checkpoint(snapshot())
    return snapshot()


def judge_run(
    run: RunResult,
    cases: list[Case],
    judge: Grader,
    *,
    judge_all: bool = False,
    judge_model: str | None = None,
) -> RunResult:
    """Grade a saved run with the judge afterwards (one model loaded at a time on small GPUs)."""
    by_id = {case.id: case for case in cases}
    judged = run.model_copy(deep=True)
    for result in judged.cases:
        case = by_id.get(result.case_id)
        if case is None or not case.expect.rubric:
            continue
        for attempt in result.attempts:
            deterministic_ok = all(c.passed for c in attempt.checks)
            attempt.verdict = None
            if deterministic_ok or judge_all:
                attempt.verdict = judge.grade(case, attempt.trace)
                if attempt.verdict.error:
                    raise JudgeUnavailableError(attempt.verdict.reasoning)
            attempt.pending_judge = False
            attempt.passed = deterministic_ok and bool(attempt.verdict and attempt.verdict.passed)
    judged.judge_model = judge_model
    return judged


def save_run(run: RunResult, path: Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(run.model_dump_json(indent=2), encoding="utf-8")


def load_run(path: Path) -> RunResult:
    return RunResult.model_validate_json(Path(path).read_text(encoding="utf-8"))
