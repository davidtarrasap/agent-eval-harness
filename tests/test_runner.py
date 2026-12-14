from pathlib import Path

from agent_eval.agents import load_agent_factory
from agent_eval.cases import Case, Expectations
from agent_eval.judge import JudgeVerdict
from agent_eval.runner import load_run, run_suite, save_run
from agent_eval.trace import Trace


class Flaky:
    """Passes case 'x' on all attempts except the 2nd; always passes 'y'."""

    def __init__(self) -> None:
        self.count = 0

    def run(self, user_message: str) -> Trace:
        self.count += 1
        answer = "ok"
        if user_message == "x" and self.count == 2:
            answer = "bad"
        return Trace(final_answer=answer, turns=1)


class CountingJudge:
    def __init__(self) -> None:
        self.calls = 0

    def grade(self, case: Case, trace: Trace) -> JudgeVerdict:
        self.calls += 1
        return JudgeVerdict(score=5, passed=True, reasoning="fine")


def _cases() -> list[Case]:
    expect = Expectations(output_contains=["ok"])
    return [Case(id="x", input="x", expect=expect), Case(id="y", input="y", expect=expect)]


def test_pass_at_1_and_pass_hat_k() -> None:
    shared = Flaky()
    run = run_suite(lambda: shared, _cases(), repeats=3, name="r", agent_spec="s", model="m")
    by_id = {c.case_id: c for c in run.cases}
    assert by_id["x"].pass_rate == 2 / 3
    assert by_id["y"].pass_rate == 1.0
    assert run.pass_at_1 == (2 / 3 + 1) / 2
    assert run.pass_hat_k == 0.5


def test_agent_exception_is_recorded_and_run_continues() -> None:
    factory = load_agent_factory("tests.fakes:make_fake_agent")
    cases = [Case(id="a", input="boom"), Case(id="b", input="hello")]
    run = run_suite(factory, cases, name="r", agent_spec="s", model="m")
    first = run.cases[0].attempts[0]
    assert first.passed is False
    assert first.trace.error == "agent_exception: kaboom"
    assert run.cases[1].attempts[0].passed is True


def test_judge_only_called_when_rubric() -> None:
    judge = CountingJudge()
    cases = [
        Case(id="a", input="hi", expect=Expectations(rubric="polite")),
        Case(id="b", input="hi"),
    ]
    factory = load_agent_factory("tests.fakes:make_fake_agent")
    run = run_suite(factory, cases, repeats=2, judge=judge, name="r", agent_spec="s", model="m")
    assert judge.calls == 2
    assert run.cases[0].attempts[0].verdict is not None
    assert run.cases[1].attempts[0].verdict is None


def test_failed_checks_skip_judge() -> None:
    judge = CountingJudge()
    expect = Expectations(output_contains=["never"], rubric="polite")
    factory = load_agent_factory("tests.fakes:make_fake_agent")
    run_suite(
        factory,
        [Case(id="a", input="hi", expect=expect)],
        judge=judge,
        name="r",
        agent_spec="s",
        model="m",
    )
    assert judge.calls == 0


def test_save_load_roundtrip(tmp_path: Path) -> None:
    factory = load_agent_factory("tests.fakes:make_fake_agent")
    run = run_suite(factory, _cases(), name="r", agent_spec="s", model="m")
    path = tmp_path / "runs" / "r.json"
    save_run(run, path)
    loaded = load_run(path)
    assert loaded == run
    assert loaded.pass_at_1 == run.pass_at_1


def test_load_agent_factory_with_kwargs() -> None:
    factory = load_agent_factory("tests.fakes:make_fake_agent?mood=bad")
    agent = factory()
    assert agent.run("refund please").tool_calls == []


def test_progress_callback() -> None:
    seen: list[str] = []
    factory = load_agent_factory("tests.fakes:make_fake_agent")
    run_suite(factory, _cases(), name="r", agent_spec="s", model="m", progress=seen.append)
    assert len(seen) == 2


def test_judge_all_grades_failed_attempts_without_changing_outcome() -> None:
    judge = CountingJudge()
    expect = Expectations(output_contains=["never"], rubric="polite")
    factory = load_agent_factory("tests.fakes:make_fake_agent")
    run = run_suite(
        factory,
        [Case(id="a", input="hi", expect=expect)],
        judge=judge,
        judge_all=True,
        name="r",
        agent_spec="s",
        model="m",
    )
    assert judge.calls == 1
    assert run.cases[0].attempts[0].passed is False


def test_judge_run_grades_saved_run_offline() -> None:
    from agent_eval.runner import judge_run

    cases = [
        Case(id="a", input="hi", expect=Expectations(rubric="polite")),
        Case(id="b", input="hi", expect=Expectations(output_contains=["never"], rubric="polite")),
        Case(id="c", input="hi"),
    ]
    factory = load_agent_factory("tests.fakes:make_fake_agent")
    run = run_suite(factory, cases, name="r", agent_spec="s", model="m")
    assert all(a.verdict is None for a in run.attempts)
    judge = CountingJudge()
    judged = judge_run(run, cases, judge, judge_model="jm")
    assert judge.calls == 1  # only 'a': 'b' failed checks, 'c' has no rubric
    assert judged.cases[0].attempts[0].verdict is not None
    assert judged.judge_model == "jm"
    assert run.cases[0].attempts[0].verdict is None  # input run untouched
    assert judge_run(run, cases, CountingJudge(), judge_all=True).cases[1].attempts[0].verdict


def test_judge_run_failing_verdict_fails_attempt() -> None:
    from agent_eval.runner import judge_run

    class No:
        def grade(self, case, trace):  # type: ignore[no-untyped-def]
            return JudgeVerdict(score=1, passed=False, reasoning="rude")

    cases = [Case(id="a", input="hi", expect=Expectations(rubric="polite"))]
    run = run_suite(
        load_agent_factory("tests.fakes:make_fake_agent"),
        cases,
        name="r",
        agent_spec="s",
        model="m",
    )
    assert run.cases[0].attempts[0].passed is True  # no judge yet: rubric not enforced
    assert judge_run(run, cases, No()).cases[0].attempts[0].passed is False


def test_no_judge_marks_rubric_attempts_pending() -> None:
    cases = [
        Case(id="a", input="hi", expect=Expectations(rubric="polite")),
        Case(id="b", input="hi"),
    ]
    run = run_suite(
        load_agent_factory("tests.fakes:make_fake_agent"),
        cases,
        name="r",
        agent_spec="s",
        model="m",
    )
    assert run.cases[0].attempts[0].pending_judge is True
    assert run.cases[1].attempts[0].pending_judge is False
    from agent_eval.runner import judge_run

    judged = judge_run(run, cases, CountingJudge())
    assert judged.cases[0].attempts[0].pending_judge is False


def test_checkpoint_called_after_each_case_and_factory_errors_contained() -> None:
    snapshots: list[int] = []
    calls = {"n": 0}

    def factory():  # type: ignore[no-untyped-def]
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("no model")
        return load_agent_factory("tests.fakes:make_fake_agent")()

    run = run_suite(
        factory,
        _cases(),
        name="r",
        agent_spec="s",
        model="m",
        checkpoint=lambda partial: snapshots.append(len(partial.cases)),
    )
    assert snapshots == [1, 2]
    assert run.cases[0].attempts[0].trace.error == "agent_exception: no model"


def test_judge_run_infrastructure_error_raises() -> None:
    import pytest

    from agent_eval.runner import JudgeUnavailableError, judge_run

    class Down:
        def grade(self, case, trace):  # type: ignore[no-untyped-def]
            return JudgeVerdict(score=None, passed=False, reasoning="judge error: down", error=True)

    cases = [Case(id="a", input="hi", expect=Expectations(rubric="polite"))]
    run = run_suite(
        load_agent_factory("tests.fakes:make_fake_agent"),
        cases,
        name="r",
        agent_spec="s",
        model="m",
    )
    with pytest.raises(JudgeUnavailableError):
        judge_run(run, cases, Down())
