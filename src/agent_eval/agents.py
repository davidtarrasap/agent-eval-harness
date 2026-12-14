"""The agent protocol and loading agents from "module.path:factory?key=value" specs."""

import importlib
from collections.abc import Callable
from typing import Protocol
from urllib.parse import parse_qsl

from agent_eval.trace import Trace


class Agent(Protocol):
    def run(self, user_message: str) -> Trace: ...


def load_agent_factory(spec: str) -> Callable[[], Agent]:
    target, _, query = spec.partition("?")
    module_name, sep, attr = target.partition(":")
    if not sep or not attr:
        raise ValueError(f"agent spec must look like 'module.path:factory', got {spec!r}")
    factory = getattr(importlib.import_module(module_name), attr)
    kwargs = dict(parse_qsl(query))
    return lambda: factory(**kwargs)
