"""Compare two runs case by case, and gate a run for CI."""

from pydantic import BaseModel

from agent_eval.runner import RunResult


class CaseDelta(BaseModel):
    case_id: str
    before: float | None
    after: float | None


class Comparison(BaseModel):
    baseline: str
    candidate: str
    regressions: list[CaseDelta]
    improvements: list[CaseDelta]
    pass_at_1_delta: float
    missing: list[str]
    added: list[str]


class GateResult(BaseModel):
    ok: bool
    reasons: list[str]


def compare(baseline: RunResult, candidate: RunResult, tolerance: float = 0.0) -> Comparison:
    before = {c.case_id: c.pass_rate for c in baseline.cases}
    after = {c.case_id: c.pass_rate for c in candidate.cases}
    shared = [cid for cid in after if cid in before]
    return Comparison(
        baseline=baseline.name,
        candidate=candidate.name,
        regressions=[
            CaseDelta(case_id=c, before=before[c], after=after[c])
            for c in shared
            if after[c] < before[c] - tolerance - 1e-9
        ],
        improvements=[
            CaseDelta(case_id=c, before=before[c], after=after[c])
            for c in shared
            if after[c] > before[c] + tolerance + 1e-9
        ],
        pass_at_1_delta=candidate.pass_at_1 - baseline.pass_at_1,
        missing=[c for c in before if c not in after],
        added=[c for c in after if c not in before],
    )


def gate(
    candidate: RunResult,
    min_pass_at_1: float,
    baseline: RunResult | None = None,
    max_regressions: int = 0,
    tolerance: float = 0.34,
) -> GateResult:
    reasons: list[str] = []
    if candidate.pass_at_1 < min_pass_at_1:
        reasons.append(f"pass@1 {candidate.pass_at_1:.2f} is below the minimum {min_pass_at_1:.2f}")
    if baseline is not None and baseline.judge_model != candidate.judge_model:
        reasons.append(
            f"baseline judge ({baseline.judge_model}) differs from candidate judge "
            f"({candidate.judge_model}): rubric cases are not comparable"
        )
    elif baseline is not None:
        comparison = compare(baseline, candidate, tolerance=tolerance)
        if len(comparison.regressions) > max_regressions:
            listed = ", ".join(
                f"{d.case_id} ({d.before:.2f} -> {d.after:.2f})" for d in comparison.regressions
            )
            reasons.append(
                f"{len(comparison.regressions)} regressions vs {baseline.name} "
                f"(max {max_regressions}): {listed}"
            )
    return GateResult(ok=not reasons, reasons=reasons)
