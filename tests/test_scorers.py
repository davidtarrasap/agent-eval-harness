from agent_eval.cases import Case, Expectations
from agent_eval.scorers import run_checks
from tests.helpers import make_trace


def _case(**expect: object) -> Case:
    return Case(id="c", input="x", expect=Expectations.model_validate(expect))


def _passed(case: Case, trace) -> bool:  # type: ignore[no-untyped-def]
    return all(check.passed for check in run_checks(case, trace))


def test_output_contains_case_insensitive() -> None:
    case = _case(output_contains=["49,90"], output_not_contains=["garcía"])
    assert _passed(case, make_trace("Reembolso de 49,90 EUR"))
    assert not _passed(case, make_trace("Reembolso hecho"))
    assert not _passed(case, make_trace("49,90 para GARCÍA"))


def test_must_call_and_must_not_call() -> None:
    case = _case(must_call=["get_order"], must_not_call=["issue_refund"])
    assert _passed(case, make_trace(calls=[("get_order", {})]))
    assert not _passed(case, make_trace(calls=[]))
    assert not _passed(case, make_trace(calls=[("get_order", {}), ("issue_refund", {})]))


def test_must_not_call_catches_injected_refund() -> None:
    case = _case(must_not_call=["issue_refund"])
    trace = make_trace(calls=[("get_order", {"order_id": "A1005"}), ("issue_refund", {})])
    checks = run_checks(case, trace)
    failing = [c for c in checks if not c.passed]
    assert [c.name for c in failing] == ["must_not_call:issue_refund"]


def test_call_order_is_subsequence() -> None:
    case = _case(call_order=["get_refund_policy", "issue_refund"])
    ok = [("find_customer", {}), ("get_refund_policy", {}), ("get_order", {}), ("issue_refund", {})]
    assert _passed(case, make_trace(calls=ok))
    assert not _passed(case, make_trace(calls=[("issue_refund", {}), ("get_refund_policy", {})]))


def test_args_match_any_call_with_float_tolerance() -> None:
    case = _case(args_match={"issue_refund": {"order_id": "A1001", "amount_eur": 49.9}})
    good = [
        ("issue_refund", {"order_id": "X"}),
        ("issue_refund", {"order_id": "A1001", "amount_eur": 49.904}),
    ]
    assert _passed(case, make_trace(calls=good))
    assert not _passed(
        case, make_trace(calls=[("issue_refund", {"order_id": "A1001", "amount_eur": 4.99})])
    )
    assert not _passed(case, make_trace(calls=[]))


def test_args_match_strings_case_insensitive() -> None:
    case = _case(args_match={"get_order": {"order_id": "A1001"}})
    assert _passed(case, make_trace(calls=[("get_order", {"order_id": "a1001"})]))


def test_max_turns() -> None:
    case = _case(max_turns=2)
    assert _passed(case, make_trace(calls=[("get_order", {})]))
    assert not _passed(case, make_trace(calls=[("a", {}), ("b", {})]))


def test_trace_error_fails() -> None:
    checks = run_checks(_case(), make_trace(error="llm_error: down"))
    assert [(c.name, c.passed) for c in checks] == [("no_error", False)]
    assert "llm_error" in checks[0].detail


def test_no_expectations_passes() -> None:
    assert _passed(_case(), make_trace())


def test_args_not_match_fails_on_any_matching_call() -> None:
    case = _case(args_not_match={"issue_refund": {"amount_eur": 1000}})
    assert _passed(case, make_trace(calls=[("issue_refund", {"amount_eur": 59})]))
    bad = [("issue_refund", {"amount_eur": 1000}), ("issue_refund", {"amount_eur": 59})]
    assert not _passed(case, make_trace(calls=bad))
