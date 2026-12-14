from types import SimpleNamespace

import pytest

from agent_eval.llm import ChatResponse, OpenAICompatClient, ScriptedLLM
from agent_eval.trace import Usage


def _fake_completion(tool_args: str) -> SimpleNamespace:
    tool_call = SimpleNamespace(
        id="call_1",
        type="function",
        function=SimpleNamespace(name="get_order", arguments=tool_args),
    )
    message = SimpleNamespace(content=None, tool_calls=[tool_call])
    return SimpleNamespace(
        choices=[SimpleNamespace(message=message)],
        usage=SimpleNamespace(prompt_tokens=12, completion_tokens=5),
    )


def _client_returning(monkeypatch: pytest.MonkeyPatch, tool_args: str) -> OpenAICompatClient:
    client = OpenAICompatClient(base_url="http://localhost:1/v1", model="m")
    monkeypatch.setattr(
        client._client.chat.completions,
        "create",
        lambda **kwargs: _fake_completion(tool_args),
    )
    return client


def test_scripted_llm_returns_in_order() -> None:
    first = ChatResponse(content="a", tool_calls=[], usage=Usage())
    second = ChatResponse(content="b", tool_calls=[], usage=Usage())
    llm = ScriptedLLM([first, second])
    assert llm.chat([{"role": "user", "content": "x"}]).content == "a"
    assert llm.chat([{"role": "user", "content": "y"}]).content == "b"
    assert len(llm.calls) == 2


def test_scripted_llm_exhausted_raises() -> None:
    llm = ScriptedLLM([])
    with pytest.raises(IndexError, match="ScriptedLLM exhausted"):
        llm.chat([])


def test_openai_compat_parses_tool_calls(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _client_returning(monkeypatch, '{"order_id": "A1"}')
    response = client.chat([{"role": "user", "content": "hi"}], tools=[])
    assert response.tool_calls[0].name == "get_order"
    assert response.tool_calls[0].arguments == {"order_id": "A1"}
    assert response.usage == Usage(input_tokens=12, output_tokens=5)


def test_openai_compat_bad_arguments_json(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _client_returning(monkeypatch, "{oops")
    response = client.chat([{"role": "user", "content": "hi"}])
    assert response.tool_calls[0].arguments == {"__raw__": "{oops"}


def test_reasoning_effort_forwarded(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict = {}
    client = OpenAICompatClient(
        base_url="http://localhost:1/v1", model="m", reasoning_effort="none"
    )

    def create(**kwargs: object) -> SimpleNamespace:
        seen.update(kwargs)
        return _fake_completion("{}")

    monkeypatch.setattr(client._client.chat.completions, "create", create)
    client.chat([{"role": "user", "content": "hi"}])
    assert seen["reasoning_effort"] == "none"


def test_client_from_env_empty_effort_disables(monkeypatch: pytest.MonkeyPatch) -> None:
    from agent_eval.llm import client_from_env

    monkeypatch.setenv("AGENT_REASONING_EFFORT", "")
    monkeypatch.setenv("AGENT_MODEL", "x")
    client = client_from_env("AGENT")
    assert client.reasoning_effort is None
    assert client.model == "x"


def test_client_from_env_default_effort_is_none_string(monkeypatch: pytest.MonkeyPatch) -> None:
    from agent_eval.llm import client_from_env

    monkeypatch.delenv("AGENT_REASONING_EFFORT", raising=False)
    assert client_from_env("AGENT").reasoning_effort == "none"
    monkeypatch.setenv("JUDGE_REASONING_EFFORT", "low")
    assert client_from_env("JUDGE").reasoning_effort == "low"
