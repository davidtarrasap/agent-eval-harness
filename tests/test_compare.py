from agent_eval.compare import compare, gate
from tests.helpers import make_run

T, F = True, False


def test_regression_detected() -> None:
    result = compare(make_run("a", {"x": [T], "y": [T]}), make_run("b", {"x": [F], "y": [T]}))
    assert [d.case_id for d in result.regressions] == ["x"]
    assert result.regressions[0].before == 1.0 and result.regressions[0].after == 0.0
    assert result.improvements == []
    assert result.pass_at_1_delta == -0.5


def test_improvement_detected() -> None:
    result = compare(make_run("a", {"x": [F]}), make_run("b", {"x": [T]}))
    assert [d.case_id for d in result.improvements] == ["x"]


def test_missing_and_added_cases() -> None:
    result = compare(make_run("a", {"x": [T], "old": [T]}), make_run("b", {"x": [T], "new": [T]}))
    assert result.missing == ["old"]
    assert result.added == ["new"]


def test_gate_fails_below_threshold() -> None:
    result = gate(make_run("b", {"x": [T], "y": [F]}), min_pass_at_1=0.8)
    assert result.ok is False
    assert "pass@1" in result.reasons[0]


def test_gate_passes() -> None:
    assert gate(make_run("b", {"x": [T]}), min_pass_at_1=0.8).ok is True


def test_gate_fails_on_regressions() -> None:
    baseline = make_run("a", {"x": [T, T, T], "y": [T, T, T]})
    candidate = make_run("b", {"x": [F, F, F], "y": [T, T, T]})
    result = gate(candidate, min_pass_at_1=0.0, baseline=baseline)
    assert result.ok is False
    assert any("x" in reason for reason in result.reasons)


def test_gate_tolerance_absorbs_single_flaky_attempt() -> None:
    baseline = make_run("a", {"x": [T, T, T]})
    candidate = make_run("b", {"x": [T, T, F]})
    assert gate(candidate, min_pass_at_1=0.5, baseline=baseline, tolerance=0.34).ok is True


def test_gate_refuses_baseline_with_different_judge() -> None:
    baseline = make_run("a", {"x": [T]})
    baseline.judge_model = "qwen3.5"
    result = gate(make_run("b", {"x": [T]}), min_pass_at_1=0.0, baseline=baseline)
    assert result.ok is False
    assert "judge" in result.reasons[0]
