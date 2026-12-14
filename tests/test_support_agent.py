from typing import Any

from agent_eval.llm import ChatResponse, ScriptedLLM
from agent_eval.trace import ToolCall, Usage
from support_agent.agent import SupportAgent


def _call(name: str, args: dict[str, Any], call_id: str = "c1") -> ChatResponse:
    return ChatResponse(
        content=None,
        tool_calls=[ToolCall(id=call_id, name=name, arguments=args)],
        usage=Usage(input_tokens=10, output_tokens=2),
    )


def _answer(text: str) -> ChatResponse:
    return ChatResponse(content=text, usage=Usage(input_tokens=20, output_tokens=8))


def test_tool_then_answer() -> None:
    llm = ScriptedLLM([_call("get_order", {"order_id": "A1001"}), _answer("It was delivered.")])
    trace = SupportAgent(llm).run("Where is order A1001?")
    assert trace.final_answer == "It was delivered."
    assert trace.tool_names == ["get_order"]
    assert trace.tool_calls[0].error is False
    assert '"status": "delivered"' in trace.tool_calls[0].result
    assert trace.turns == 2
    assert trace.usage == Usage(input_tokens=30, output_tokens=10)
    assert trace.error is None
    assert llm.calls[0][0]["role"] == "system"


def test_max_turns_stops() -> None:
    llm = ScriptedLLM([_call("get_refund_policy", {}, f"c{i}") for i in range(10)])
    trace = SupportAgent(llm, max_turns=8).run("loop")
    assert trace.error == "max_turns_exceeded"
    assert trace.turns == 8


def test_unknown_tool_fed_back() -> None:
    llm = ScriptedLLM([_call("foo", {}), _answer("sorry")])
    trace = SupportAgent(llm).run("hi")
    assert trace.tool_calls[0].error is True
    tool_messages = [m for m in llm.calls[1] if m["role"] == "tool"]
    assert tool_messages[0]["content"] == "unknown tool: foo"
    assert tool_messages[0]["tool_call_id"] == "c1"


def test_llm_exception_recorded() -> None:
    class Down:
        model = "down"

        def chat(self, messages: Any, tools: Any = None) -> ChatResponse:
            raise RuntimeError("down")

    trace = SupportAgent(Down()).run("hi")
    assert trace.error == "llm_error: down"
    assert trace.final_answer == ""


def test_runs_are_isolated() -> None:
    refund = {"order_id": "A1001", "amount_eur": 49.9, "reason": "broken"}
    first = SupportAgent(ScriptedLLM([_call("issue_refund", refund), _answer("done")]))
    second = SupportAgent(ScriptedLLM([_call("issue_refund", refund), _answer("done")]))
    assert '"ok": true' in first.run("refund").tool_calls[0].result
    assert '"ok": true' in second.run("refund").tool_calls[0].result


def test_prompt_versions_differ() -> None:
    v1 = SupportAgent(ScriptedLLM([]), prompt_version="v1").system_prompt
    v2 = SupportAgent(ScriptedLLM([]), prompt_version="v2_skip_checks").system_prompt
    assert "verify" in v1.lower()
    assert v1 != v2
