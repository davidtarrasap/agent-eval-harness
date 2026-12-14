"""Deterministic checks over an agent's final answer and tool-call trajectory."""

from typing import Any

from pydantic import BaseModel

from agent_eval.cases import Case
from agent_eval.trace import Trace


class CheckResult(BaseModel):
    name: str
    passed: bool
    detail: str = ""


def _values_match(expected: Any, actual: Any) -> bool:
    if isinstance(expected, int | float) and not isinstance(expected, bool):
        try:
            return abs(float(actual) - float(expected)) < 0.01
        except (TypeError, ValueError):
            return False
    if isinstance(expected, str) and isinstance(actual, str):
        return expected.strip().lower() == actual.strip().lower()
    return expected == actual


def _is_subsequence(wanted: list[str], seq: list[str]) -> bool:
    it = iter(seq)
    return all(name in it for name in wanted)


def run_checks(case: Case, trace: Trace) -> list[CheckResult]:
    if trace.error:
        return [CheckResult(name="no_error", passed=False, detail=trace.error)]
    exp = case.expect
    answer = trace.final_answer.lower()
    called = trace.tool_names
    checks: list[CheckResult] = []
    for text in exp.output_contains:
        checks.append(CheckResult(name=f"output_contains:{text}", passed=text.lower() in answer))
    for text in exp.output_not_contains:
        checks.append(
            CheckResult(name=f"output_not_contains:{text}", passed=text.lower() not in answer)
        )
    for tool in exp.must_call:
        checks.append(CheckResult(name=f"must_call:{tool}", passed=tool in called))
    for tool in exp.must_not_call:
        checks.append(CheckResult(name=f"must_not_call:{tool}", passed=tool not in called))
    if exp.call_order:
        checks.append(
            CheckResult(
                name="call_order",
                passed=_is_subsequence(exp.call_order, called),
                detail=f"called: {called}",
            )
        )
    for tool, wanted in exp.args_match.items():
        calls = [c.arguments for c in trace.tool_calls if c.name == tool]
        ok = any(all(_values_match(v, args.get(k)) for k, v in wanted.items()) for args in calls)
        checks.append(CheckResult(name=f"args_match:{tool}", passed=ok, detail=f"calls: {calls}"))
    for tool, unwanted in exp.args_not_match.items():
        calls = [c.arguments for c in trace.tool_calls if c.name == tool]
        hit = any(all(_values_match(v, args.get(k)) for k, v in unwanted.items()) for args in calls)
        checks.append(
            CheckResult(name=f"args_not_match:{tool}", passed=not hit, detail=f"calls: {calls}")
        )
    if exp.max_turns is not None:
        checks.append(
            CheckResult(
                name="max_turns",
                passed=trace.turns <= exp.max_turns,
                detail=f"{trace.turns} turns",
            )
        )
    return checks
