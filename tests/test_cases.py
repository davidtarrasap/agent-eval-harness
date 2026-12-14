from pathlib import Path

import pytest

from agent_eval.cases import CaseFileError, load_cases


def _write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "cases.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def test_load_and_filter_by_tag(tmp_path: Path) -> None:
    path = _write(
        tmp_path,
        """
- id: a
  input: hello
  tags: [happy, smoke]
  expect: {must_call: [get_order]}
- id: b
  input: bye
  tags: [policy]
  expect: {}
""",
    )
    assert [c.id for c in load_cases(path)] == ["a", "b"]
    assert [c.id for c in load_cases(path, tags=["smoke"])] == ["a"]
    assert load_cases(path)[0].expect.must_call == ["get_order"]


def test_duplicate_id_raises(tmp_path: Path) -> None:
    path = _write(tmp_path, "- {id: a, input: x}\n- {id: a, input: y}\n")
    with pytest.raises(CaseFileError, match="duplicate case id 'a'"):
        load_cases(path)


def test_unknown_expectation_key_raises(tmp_path: Path) -> None:
    path = _write(tmp_path, "- id: a\n  input: x\n  expect: {must_cal: [x]}\n")
    with pytest.raises(CaseFileError) as err:
        load_cases(path)
    assert "cases.yaml" in str(err.value)
    assert "'a'" in str(err.value)


def test_missing_id_raises(tmp_path: Path) -> None:
    path = _write(tmp_path, "- input: x\n")
    with pytest.raises(CaseFileError, match="#1"):
        load_cases(path)


def test_not_a_list_raises(tmp_path: Path) -> None:
    path = _write(tmp_path, "id: a\n")
    with pytest.raises(CaseFileError, match="list"):
        load_cases(path)
