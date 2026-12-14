"""How far can the LLM judge be trusted? Agreement with human labels (accuracy, Cohen's kappa)."""

from pathlib import Path

from pydantic import BaseModel

from agent_eval.runner import RunResult


class HumanLabel(BaseModel):
    case_id: str
    attempt: int
    passed: bool
    note: str = ""


class CalibrationStats(BaseModel):
    n: int
    accuracy: float
    cohen_kappa: float
    confusion: dict[str, int]


def load_labels(path: Path) -> list[HumanLabel]:
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    return [HumanLabel.model_validate_json(line) for line in lines if line.strip()]


def cohen_kappa(judge: list[bool], human: list[bool]) -> float:
    n = len(judge)
    if n == 0:
        return 0.0
    observed = sum(j == h for j, h in zip(judge, human, strict=True)) / n
    p_judge, p_human = sum(judge) / n, sum(human) / n
    expected = p_judge * p_human + (1 - p_judge) * (1 - p_human)
    if expected == 1.0:  # both raters constant: kappa is undefined; agreement is total or none
        return 1.0 if observed == 1.0 else 0.0
    return (observed - expected) / (1 - expected)


def calibrate(run: RunResult, labels: list[HumanLabel]) -> CalibrationStats:
    by_key = {(label.case_id, label.attempt): label.passed for label in labels}
    judge: list[bool] = []
    human: list[bool] = []
    for case in run.cases:
        for index, attempt in enumerate(case.attempts):
            key = (case.case_id, index)
            if attempt.verdict is not None and key in by_key:
                judge.append(attempt.verdict.passed)
                human.append(by_key[key])
    pairs = list(zip(judge, human, strict=True))
    return CalibrationStats(
        n=len(pairs),
        accuracy=sum(j == h for j, h in pairs) / len(pairs) if pairs else 0.0,
        cohen_kappa=cohen_kappa(judge, human),
        confusion={
            "tp": sum(j and h for j, h in pairs),
            "fp": sum(j and not h for j, h in pairs),
            "fn": sum(not j and h for j, h in pairs),
            "tn": sum(not j and not h for j, h in pairs),
        },
    )
