from pathlib import Path

from typer.testing import CliRunner

from agent_eval.cases import load_cases
from agent_eval.cli import app
from agent_eval.runner import load_run, save_run
from tests.helpers import make_run

runner = CliRunner()
ROOT = Path(__file__).resolve().parents[1]
T, F = True, False


def _cases(tmp_path: Path) -> Path:
    path = tmp_path / "cases.yaml"
    path.write_text(
        "- {id: refund, input: refund please, tags: [smoke], expect: {must_call: [issue_refund]}}\n"
        "- {id: hello, input: hello, tags: [other]}\n",
        encoding="utf-8",
    )
    return path


def test_run_writes_json(tmp_path: Path) -> None:
    out = tmp_path / "runs" / "r.json"
    result = runner.invoke(
        app,
        [
            "run",
            "--agent",
            "tests.fakes:make_fake_agent",
            "--cases",
            str(_cases(tmp_path)),
            "--no-judge",
            "--name",
            "r",
            "--out",
            str(out),
            "--tags",
            "smoke",
        ],
    )
    assert result.exit_code == 0, result.output
    run = load_run(out)
    assert [c.case_id for c in run.cases] == ["refund"]
    assert "pass@1 100%" in result.output


def test_gate_exit_code(tmp_path: Path) -> None:
    good, bad = tmp_path / "good.json", tmp_path / "bad.json"
    save_run(make_run("good", {"x": [T]}), good)
    save_run(make_run("bad", {"x": [F]}), bad)
    assert runner.invoke(app, ["gate", str(good), "--min-pass", "0.8"]).exit_code == 0
    failed = runner.invoke(app, ["gate", str(bad), "--min-pass", "0.0", "--baseline", str(good)])
    assert failed.exit_code == 1
    assert "regressions" in failed.output


def test_compare_prints_regressions(tmp_path: Path) -> None:
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    save_run(make_run("a", {"x": [T], "y": [T]}), a)
    save_run(make_run("b", {"x": [F], "y": [T]}), b)
    result = runner.invoke(app, ["compare", str(a), str(b)])
    assert result.exit_code == 0
    assert "x" in result.output and "regression" in result.output.lower()


def test_report_writes_html(tmp_path: Path) -> None:
    run_path, out = tmp_path / "r.json", tmp_path / "report.html"
    save_run(make_run("r", {"x": [T]}), run_path)
    result = runner.invoke(app, ["report", str(run_path), "--out", str(out)])
    assert result.exit_code == 0
    assert "<!DOCTYPE html>" in out.read_text(encoding="utf-8")


def test_label_and_calibrate(tmp_path: Path) -> None:
    from agent_eval.judge import JudgeVerdict

    run = make_run("r", {"x": [T], "y": [T]})
    for case in run.cases:
        case.rubric = "be polite"
        case.attempts[0].verdict = JudgeVerdict(score=5, passed=True, reasoning="ok")
    run_path, labels = tmp_path / "r.json", tmp_path / "labels.jsonl"
    save_run(run, run_path)
    result = runner.invoke(app, ["label", str(run_path), "--out", str(labels)], input="p\nq\n")
    assert result.exit_code == 0, result.output
    assert len(labels.read_text(encoding="utf-8").splitlines()) == 1
    # Resuming skips what is already labelled.
    runner.invoke(app, ["label", str(run_path), "--out", str(labels)], input="f\n")
    assert len(labels.read_text(encoding="utf-8").splitlines()) == 2
    calibrated = runner.invoke(app, ["calibrate", str(run_path), str(labels)])
    assert calibrated.exit_code == 0
    assert "kappa" in calibrated.output


def test_missing_file_is_clean_error(tmp_path: Path) -> None:
    result = runner.invoke(app, ["report", str(tmp_path / "nope.json")])
    assert result.exit_code != 0
    assert "Traceback" not in result.output


def test_suite_file_loads() -> None:
    cases = load_cases(ROOT / "cases" / "support.yaml")
    assert len(cases) >= 25
    tags = {t for c in cases for t in c.tags}
    assert {"happy", "policy", "identity", "injection", "robustness", "smoke"} <= tags
    assert len([c for c in cases if "smoke" in c.tags]) == 8
