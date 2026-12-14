from pathlib import Path

import pytest

from agent_eval.calibration import HumanLabel, calibrate, load_labels
from agent_eval.judge import JudgeVerdict
from tests.helpers import make_run

T, F = True, False


def _run_with_verdicts(judge: list[bool]):  # type: ignore[no-untyped-def]
    run = make_run("r", {f"c{i}": [T] for i in range(len(judge))})
    for case, passed in zip(run.cases, judge, strict=True):
        case.attempts[0].verdict = JudgeVerdict(
            score=5 if passed else 2, passed=passed, reasoning=""
        )
    return run


def _labels(human: list[bool]) -> list[HumanLabel]:
    return [HumanLabel(case_id=f"c{i}", attempt=0, passed=p) for i, p in enumerate(human)]


def test_kappa_known_value() -> None:
    stats = calibrate(_run_with_verdicts([T, F, F, F]), _labels([T, T, F, F]))
    assert stats.n == 4
    assert stats.accuracy == 0.75
    assert stats.cohen_kappa == pytest.approx(0.5)
    assert stats.confusion == {"tp": 1, "fp": 0, "fn": 1, "tn": 2}


def test_kappa_perfect() -> None:
    stats = calibrate(_run_with_verdicts([T, F, T]), _labels([T, F, T]))
    assert stats.cohen_kappa == pytest.approx(1.0)


def test_kappa_degenerate_all_same() -> None:
    stats = calibrate(_run_with_verdicts([T, T]), _labels([T, T]))
    assert stats.cohen_kappa == 1.0


def test_unmatched_labels_ignored() -> None:
    labels = [*_labels([T]), HumanLabel(case_id="nope", attempt=0, passed=F)]
    labels.append(HumanLabel(case_id="c0", attempt=5, passed=F))
    stats = calibrate(_run_with_verdicts([T]), labels)
    assert stats.n == 1


def test_attempts_without_verdict_ignored() -> None:
    run = make_run("r", {"c0": [T]})
    assert calibrate(run, _labels([T])).n == 0


def test_load_labels(tmp_path: Path) -> None:
    path = tmp_path / "labels.jsonl"
    path.write_text('{"case_id": "c0", "attempt": 0, "passed": true}\n\n', encoding="utf-8")
    assert load_labels(path) == [HumanLabel(case_id="c0", attempt=0, passed=True)]
