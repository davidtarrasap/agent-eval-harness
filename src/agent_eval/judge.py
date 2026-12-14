"""Rubric-based LLM judge for qualities that deterministic checks cannot capture."""

import json
import re
from importlib import resources
from typing import Protocol

from pydantic import BaseModel

from agent_eval.cases import Case
from agent_eval.llm import LLMClient
from agent_eval.trace import Trace

_THINK = re.compile(r"<think>.*?</think>", re.DOTALL)
_JSON_OBJECT = re.compile(r"\{[^{}]*\}", re.DOTALL)
_MAX_RESULT_CHARS = 400


class JudgeVerdict(BaseModel):
    score: int | None
    passed: bool
    reasoning: str
    error: bool = False  # the judge endpoint failed: says nothing about the agent


def _unparseable(text: str) -> JudgeVerdict:
    return JudgeVerdict(score=None, passed=False, reasoning=f"unparseable: {text[:200]}")


def parse_verdict(text: str, pass_threshold: int) -> JudgeVerdict:
    cleaned = _THINK.sub("", text)
    for block in reversed(_JSON_OBJECT.findall(cleaned)):
        try:
            data = json.loads(block)
        except json.JSONDecodeError:
            continue
        score = data.get("score")
        if not isinstance(score, int) or isinstance(score, bool) or not 1 <= score <= 5:
            return _unparseable(text)
        return JudgeVerdict(
            score=score, passed=score >= pass_threshold, reasoning=str(data.get("reasoning", ""))
        )
    return _unparseable(text)


def format_transcript(trace: Trace) -> str:
    if not trace.tool_calls:
        return "(no tool calls)"
    lines = []
    for i, call in enumerate(trace.tool_calls, start=1):
        result = call.result[:_MAX_RESULT_CHARS]
        lines.append(
            f"{i}. {call.name}({json.dumps(call.arguments, ensure_ascii=False)}) -> {result}"
        )
    return "\n".join(lines)


class Grader(Protocol):
    def grade(self, case: Case, trace: Trace) -> JudgeVerdict: ...


class Judge:
    def __init__(self, llm: LLMClient, pass_threshold: int = 4) -> None:
        self.llm = llm
        self.pass_threshold = pass_threshold
        self.template = (resources.files("agent_eval") / "prompts" / "judge.md").read_text(
            encoding="utf-8"
        )

    def grade(self, case: Case, trace: Trace) -> JudgeVerdict:
        prompt = self.template.format(
            input=case.input,
            transcript=format_transcript(trace),
            answer=trace.final_answer or "(empty)",
            rubric=case.expect.rubric or "",
        )
        try:
            response = self.llm.chat([{"role": "user", "content": prompt}])
        except Exception as exc:
            return JudgeVerdict(
                score=None, passed=False, reasoning=f"judge error: {exc}", error=True
            )
        return parse_verdict(response.content or "", self.pass_threshold)
