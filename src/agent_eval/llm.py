"""LLM access behind a tiny protocol, so agents and the judge never depend on a vendor SDK."""

import json
import os
from typing import Any, Literal, Protocol

from openai import OpenAI
from pydantic import BaseModel, Field

from agent_eval.trace import ToolCall, Usage

DEFAULTS: dict[str, dict[str, str]] = {
    "AGENT": {
        "BASE_URL": "http://localhost:11434/v1",
        "MODEL": "qwen3-8b-8k",
        "API_KEY": "ollama",
        "REASONING_EFFORT": "none",
    },
    "JUDGE": {
        "BASE_URL": "http://localhost:11434/v1",
        "MODEL": "qwen3.5-9b-8k",
        "API_KEY": "ollama",
        "REASONING_EFFORT": "none",
    },
}


class ChatResponse(BaseModel):
    content: str | None
    tool_calls: list[ToolCall] = Field(default_factory=list)
    usage: Usage = Field(default_factory=Usage)


class LLMClient(Protocol):
    model: str

    def chat(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None = None
    ) -> ChatResponse: ...


class ScriptedLLM:
    """Deterministic fake: returns pre-recorded responses in order. Used by all unit tests."""

    model = "scripted"

    def __init__(self, responses: list[ChatResponse]) -> None:
        self._responses = list(responses)
        self.calls: list[list[dict[str, Any]]] = []

    def chat(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None = None
    ) -> ChatResponse:
        self.calls.append([dict(m) for m in messages])
        if not self._responses:
            raise IndexError("ScriptedLLM exhausted")
        return self._responses.pop(0)


def _parse_arguments(raw: str | None) -> dict[str, Any]:
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return {"__raw__": raw}
    return parsed if isinstance(parsed, dict) else {"__raw__": raw}


class OpenAICompatClient:
    """Any OpenAI-compatible chat endpoint: Ollama, OpenRouter, NVIDIA NIM, vLLM..."""

    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str = "ollama",
        temperature: float = 0.0,
        reasoning_effort: str | None = None,
    ) -> None:
        self.model = model
        self.temperature = temperature
        # "none" turns off thinking on reasoning models served by Ollama (Qwen3): ~8x faster.
        self.reasoning_effort = reasoning_effort
        self._client = OpenAI(base_url=base_url, api_key=api_key, timeout=300.0, max_retries=2)

    def chat(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None = None
    ) -> ChatResponse:
        kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
        }
        if tools:
            kwargs["tools"] = tools
        if self.reasoning_effort:
            kwargs["reasoning_effort"] = self.reasoning_effort
        completion = self._client.chat.completions.create(**kwargs)
        message = completion.choices[0].message
        tool_calls = [
            ToolCall(
                id=call.id or f"call_{i}",
                name=call.function.name,
                arguments=_parse_arguments(call.function.arguments),
            )
            for i, call in enumerate(message.tool_calls or [])
        ]
        usage = completion.usage
        return ChatResponse(
            content=message.content,
            tool_calls=tool_calls,
            usage=Usage(
                input_tokens=getattr(usage, "prompt_tokens", 0) or 0,
                output_tokens=getattr(usage, "completion_tokens", 0) or 0,
            ),
        )


def client_from_env(prefix: Literal["AGENT", "JUDGE"]) -> OpenAICompatClient:
    defaults = DEFAULTS[prefix]

    def get(key: str) -> str:
        return os.environ.get(f"{prefix}_{key}") or defaults[key]

    # An explicitly empty *_REASONING_EFFORT disables the parameter (for providers that reject it).
    effort = os.environ.get(f"{prefix}_REASONING_EFFORT", defaults["REASONING_EFFORT"])
    return OpenAICompatClient(
        base_url=get("BASE_URL"),
        model=get("MODEL"),
        api_key=get("API_KEY"),
        reasoning_effort=effort or None,
    )
