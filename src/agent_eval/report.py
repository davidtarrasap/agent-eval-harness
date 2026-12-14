"""Render a run (and optionally its comparison with a baseline) as one self-contained HTML file."""

import json
from typing import Any

from jinja2 import Environment, PackageLoader, select_autoescape

from agent_eval.compare import Comparison
from agent_eval.runner import RunResult

_env = Environment(
    loader=PackageLoader("agent_eval", "templates"),
    autoescape=select_autoescape(["html", "j2"]),
    trim_blocks=True,
    lstrip_blocks=True,
)


def _pct(value: float | None) -> str:
    return "n/a" if value is None else f"{value * 100:.0f}%"


def _args(arguments: dict[str, Any]) -> str:
    return json.dumps(arguments, ensure_ascii=False)


_env.filters["pct"] = _pct
_env.filters["args"] = _args


def render_report(run: RunResult, comparison: Comparison | None = None) -> str:
    cases = sorted(run.cases, key=lambda c: (c.pass_rate, c.case_id))
    return _env.get_template("report.html.j2").render(
        run=run,
        cases=cases,
        comparison=comparison,
        tags=run.tag_pass_rates() if run.cases else {},
        failing=sum(1 for c in run.cases if not c.pass_hat_k),
    )
