from agent_eval.trace import ToolCallRecord, Trace


def make_trace(
    answer: str = "ok", calls: list[tuple[str, dict]] | None = None, error: str | None = None
) -> Trace:
    return Trace(
        final_answer=answer,
        tool_calls=[ToolCallRecord(name=n, arguments=a, result="{}") for n, a in (calls or [])],
        turns=len(calls or []) + 1,
        error=error,
    )


def make_run(name: str, rates: dict[str, list[bool]]):  # type: ignore[no-untyped-def]
    """A RunResult whose case `id` has one attempt per bool in rates[id]."""
    from datetime import UTC, datetime

    from agent_eval.runner import Attempt, CaseResult, RunResult

    cases = [
        CaseResult(
            case_id=cid,
            input=cid,
            tags=["t"],
            attempts=[Attempt(trace=make_trace(), checks=[], passed=p) for p in passes],
        )
        for cid, passes in rates.items()
    ]
    repeats = max((len(p) for p in rates.values()), default=1)
    return RunResult(
        name=name,
        agent_spec="s",
        model="m",
        created_at=datetime.now(UTC),
        repeats=repeats,
        cases=cases,
    )
