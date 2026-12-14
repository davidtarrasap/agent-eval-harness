from agent_eval.compare import compare
from agent_eval.judge import JudgeVerdict
from agent_eval.report import render_report
from agent_eval.runner import Attempt
from agent_eval.scorers import CheckResult
from tests.helpers import make_run, make_trace

T, F = True, False


def test_report_contains_kpis_and_cases() -> None:
    run = make_run("v1-qwen", {"refund-ok": [T, T], "identity-mismatch": [T, F]})
    html = render_report(run)
    assert "v1-qwen" in html
    assert "75%" in html  # pass@1 = (1 + 0.5) / 2
    assert "50%" in html  # pass^k
    assert "refund-ok" in html and "identity-mismatch" in html
    assert "<script" not in html.lower()
    assert "http" not in html.split("<body", 1)[0].replace("http-equiv", "")  # no CDN in head


def test_report_escapes_html() -> None:
    run = make_run("r", {"x": [T]})
    run.cases[0].attempts[0] = Attempt(
        trace=make_trace("<script>alert(1)</script>", calls=[("get_order", {"q": "<b>x</b>"})]),
        checks=[CheckResult(name="output_contains:<i>", passed=False)],
        verdict=JudgeVerdict(score=2, passed=False, reasoning="<img src=x>"),
        passed=False,
    )
    html = render_report(run)
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "<img src=x>" not in html


def test_report_shows_regressions() -> None:
    baseline = make_run("v1", {"x": [T], "y": [T]})
    candidate = make_run("v2", {"x": [F], "y": [T]})
    html = render_report(candidate, compare(baseline, candidate))
    assert "Regressions" in html
    assert 'id="regressions"' in html
    assert "v1" in html


def test_report_empty_run() -> None:
    html = render_report(make_run("empty", {}))
    assert "No cases" in html
