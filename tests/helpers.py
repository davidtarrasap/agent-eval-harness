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
