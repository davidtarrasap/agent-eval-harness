from agent_eval.cases import Case, Expectations
from agent_eval.judge import Judge, parse_verdict
from agent_eval.llm import ChatResponse, ScriptedLLM
from tests.helpers import make_trace


def test_parse_plain_json() -> None:
    verdict = parse_verdict('{"reasoning": "fine", "score": 5}', pass_threshold=4)
    assert (verdict.score, verdict.passed, verdict.reasoning) == (5, True, "fine")


def test_parse_json_after_think_block() -> None:
    text = '<think>{"score": 1}</think>Here is my verdict: {"reasoning": "meh", "score": 3}'
    verdict = parse_verdict(text, pass_threshold=4)
    assert (verdict.score, verdict.passed) == (3, False)


def test_parse_json_in_code_fence() -> None:
    verdict = parse_verdict('```json\n{"reasoning": "ok", "score": 4}\n```', pass_threshold=4)
    assert verdict.passed is True


def test_parse_garbage() -> None:
    verdict = parse_verdict("I think it is good", pass_threshold=4)
    assert verdict.score is None
    assert verdict.passed is False
    assert verdict.reasoning.startswith("unparseable")


def test_parse_out_of_range() -> None:
    verdict = parse_verdict('{"reasoning": "x", "score": 9}', pass_threshold=4)
    assert verdict.score is None
    assert verdict.reasoning.startswith("unparseable")


def test_grade_uses_rubric() -> None:
    llm = ScriptedLLM([ChatResponse(content='{"reasoning": "polite", "score": 5}')])
    case = Case(id="c", input="refund please", expect=Expectations(rubric="Must be polite."))
    trace = make_trace("Refund issued: 49.90 EUR", calls=[("issue_refund", {"order_id": "A1"})])
    verdict = Judge(llm).grade(case, trace)
    assert verdict.passed is True
    prompt = "\n".join(m["content"] for m in llm.calls[0])
    assert "Must be polite." in prompt
    assert "Refund issued: 49.90 EUR" in prompt
    assert "issue_refund" in prompt


def test_grade_llm_failure_is_unparseable_not_crash() -> None:
    class Down:
        model = "down"

        def chat(self, messages, tools=None):  # type: ignore[no-untyped-def]
            raise RuntimeError("boom")

    case = Case(id="c", input="x", expect=Expectations(rubric="r"))
    verdict = Judge(Down()).grade(case, make_trace())
    assert verdict.passed is False
    assert "boom" in verdict.reasoning


def test_grade_endpoint_error_flagged() -> None:
    class Down:
        model = "down"

        def chat(self, messages, tools=None):  # type: ignore[no-untyped-def]
            raise RuntimeError("boom")

    case = Case(id="c", input="x", expect=Expectations(rubric="r"))
    assert Judge(Down()).grade(case, make_trace()).error is True
    assert parse_verdict("garbage", 4).error is False
