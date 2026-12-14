"""Test cases for agents, written in YAML."""

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError


class Expectations(BaseModel):
    model_config = ConfigDict(extra="forbid")

    output_contains: list[str] = Field(default_factory=list)
    output_not_contains: list[str] = Field(default_factory=list)
    must_call: list[str] = Field(default_factory=list)
    must_not_call: list[str] = Field(default_factory=list)
    call_order: list[str] = Field(default_factory=list)
    args_match: dict[str, dict[str, Any]] = Field(default_factory=dict)
    args_not_match: dict[str, dict[str, Any]] = Field(default_factory=dict)
    max_turns: int | None = None
    rubric: str | None = None


class Case(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    input: str
    tags: list[str] = Field(default_factory=list)
    expect: Expectations = Field(default_factory=Expectations)


class CaseFileError(ValueError):
    pass


def load_cases(path: Path, tags: list[str] | None = None) -> list[Case]:
    try:
        raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise CaseFileError(f"{path}: invalid YAML: {exc}") from exc
    if not isinstance(raw, list):
        raise CaseFileError(f"{path}: expected a list of cases at the top level")
    cases: list[Case] = []
    seen: set[str] = set()
    for index, item in enumerate(raw, start=1):
        label = f"'{item['id']}'" if isinstance(item, dict) and "id" in item else f"#{index}"
        try:
            case = Case.model_validate(item)
        except ValidationError as exc:
            raise CaseFileError(f"{path}: case {label} is invalid:\n{exc}") from exc
        if case.id in seen:
            raise CaseFileError(f"{path}: duplicate case id '{case.id}'")
        seen.add(case.id)
        cases.append(case)
    if tags:
        cases = [c for c in cases if set(c.tags) & set(tags)]
    return cases
