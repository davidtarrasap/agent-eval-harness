"""Fake agents for runner and CLI tests, loaded by spec (tests.fakes:make_fake_agent)."""

from agent_eval.trace import ToolCallRecord, Trace


class FakeAgent:
    """Answers deterministically: 'refund' inputs call issue_refund; 'boom' raises."""

    def __init__(self, mood: str = "good") -> None:
        self.mood = mood

    def run(self, user_message: str) -> Trace:
        if "boom" in user_message:
            raise RuntimeError("kaboom")
        calls = []
        if "refund" in user_message and self.mood == "good":
            calls = [ToolCallRecord(name="issue_refund", arguments={}, result="{}")]
        return Trace(final_answer=f"answer to {user_message}", tool_calls=calls, turns=2)


def make_fake_agent(mood: str = "good") -> FakeAgent:
    return FakeAgent(mood=mood)
