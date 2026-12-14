"""Data recorded while an agent runs: tool calls, token usage, timing and errors."""

from typing import Any

from pydantic import BaseModel, Field


class Usage(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0

    def __add__(self, other: "Usage") -> "Usage":
        return Usage(
            input_tokens=self.input_tokens + other.input_tokens,
            output_tokens=self.output_tokens + other.output_tokens,
        )

    @property
    def total(self) -> int:
        return self.input_tokens + self.output_tokens


class ToolCall(BaseModel):
    """A tool call requested by the model."""

    id: str
    name: str
    arguments: dict[str, Any]


class ToolCallRecord(BaseModel):
    """A tool call as executed by the agent, with its result."""

    name: str
    arguments: dict[str, Any]
    result: str
    error: bool = False


class Trace(BaseModel):
    final_answer: str
    tool_calls: list[ToolCallRecord] = Field(default_factory=list)
    turns: int = 0
    usage: Usage = Field(default_factory=Usage)
    latency_s: float = 0.0
    error: str | None = None

    @property
    def tool_names(self) -> list[str]:
        return [call.name for call in self.tool_calls]
