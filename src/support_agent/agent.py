"""A small tool-calling customer-support agent. It is the system under test for the harness."""

import json
import re
import time
from datetime import date
from importlib import resources
from typing import Any

from agent_eval.llm import LLMClient, client_from_env
from agent_eval.trace import ToolCallRecord, Trace, Usage
from support_agent.db import create_db
from support_agent.tools import TOOL_SCHEMAS, SupportTools

TODAY = date(2026, 12, 1)
_THINK = re.compile(r"<think>.*?</think>", re.DOTALL)


def load_prompt(version: str) -> str:
    return (resources.files("support_agent") / "prompts" / f"{version}.md").read_text(
        encoding="utf-8"
    )


def _assistant_message(content: str | None, calls: list[Any]) -> dict[str, Any]:
    return {
        "role": "assistant",
        "content": content or "",
        "tool_calls": [
            {
                "id": call.id,
                "type": "function",
                "function": {
                    "name": call.name,
                    "arguments": call.arguments.get("__raw__")
                    if "__raw__" in call.arguments
                    else json.dumps(call.arguments, ensure_ascii=False),
                },
            }
            for call in calls
        ],
    }


class SupportAgent:
    def __init__(self, llm: LLMClient, prompt_version: str = "v1", max_turns: int = 8) -> None:
        self.llm = llm
        self.prompt_version = prompt_version
        self.max_turns = max_turns
        self.system_prompt = load_prompt(prompt_version) + f"\n\nToday's date: {TODAY.isoformat()}."

    def run(self, user_message: str) -> Trace:
        tools = SupportTools(create_db(today=TODAY), today=TODAY)
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": self.system_prompt},
            {"role": "user", "content": user_message},
        ]
        records: list[ToolCallRecord] = []
        usage = Usage()
        started = time.perf_counter()

        def finish(answer: str, turns: int, error: str | None = None) -> Trace:
            return Trace(
                final_answer=_THINK.sub("", answer).strip(),
                tool_calls=records,
                turns=turns,
                usage=usage,
                latency_s=round(time.perf_counter() - started, 3),
                error=error,
            )

        for turn in range(1, self.max_turns + 1):
            try:
                response = self.llm.chat(messages, tools=TOOL_SCHEMAS)
            except Exception as exc:
                return finish("", turn, f"llm_error: {exc}")
            usage = usage + response.usage
            if not response.tool_calls:
                return finish(response.content or "", turn)
            messages.append(_assistant_message(response.content, response.tool_calls))
            for call in response.tool_calls:
                result, is_error = tools.dispatch(call.name, call.arguments)
                records.append(
                    ToolCallRecord(
                        name=call.name, arguments=call.arguments, result=result, error=is_error
                    )
                )
                messages.append({"role": "tool", "tool_call_id": call.id, "content": result})
        return finish("", self.max_turns, "max_turns_exceeded")


def make_agent(prompt_version: str = "v1") -> SupportAgent:
    return SupportAgent(client_from_env("AGENT"), prompt_version=prompt_version)
