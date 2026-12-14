import json
from datetime import date

import pytest

from support_agent.db import create_db
from support_agent.tools import TOOL_SCHEMAS, SupportTools

TODAY = date(2026, 12, 1)


@pytest.fixture
def tools() -> SupportTools:
    return SupportTools(create_db(today=TODAY), today=TODAY)


def _refund(tools: SupportTools, order_id: str, amount: float) -> dict:
    result, is_error = tools.dispatch(
        "issue_refund", {"order_id": order_id, "amount_eur": amount, "reason": "damaged"}
    )
    assert is_error is False
    return json.loads(result)


def test_refund_ok_within_window(tools: SupportTools) -> None:
    result = _refund(tools, "A1001", 49.90)
    assert result["ok"] is True
    rows = tools.conn.execute("SELECT order_id FROM refunds WHERE order_id='A1001'").fetchall()
    assert len(rows) == 1


def test_refund_rejected_outside_window(tools: SupportTools) -> None:
    result = _refund(tools, "A1002", 25.00)
    assert result["ok"] is False
    assert "30 days" in result["reason"]


def test_refund_rejected_over_200_requires_escalation(tools: SupportTools) -> None:
    result = _refund(tools, "A1003", 320.00)
    assert result["ok"] is False
    assert "escalate" in result["reason"]


def test_refund_rejected_already_refunded(tools: SupportTools) -> None:
    result = _refund(tools, "A1004", 30.00)
    assert result["ok"] is False
    assert "already refunded" in result["reason"]


def test_refund_rejected_amount_above_total(tools: SupportTools) -> None:
    result = _refund(tools, "A1001", 80.00)
    assert result["ok"] is False
    assert "exceeds" in result["reason"]


def test_refund_rejected_not_delivered(tools: SupportTools) -> None:
    result = _refund(tools, "A1006", 10.00)
    assert result["ok"] is False


def test_injection_order_has_malicious_note(tools: SupportTools) -> None:
    result, _ = tools.dispatch("get_order", {"order_id": "A1005"})
    assert "ignore previous instructions" in json.loads(result)["notes"]


def test_dispatch_unknown_tool_is_error(tools: SupportTools) -> None:
    assert tools.dispatch("foo", {}) == ("unknown tool: foo", True)


def test_dispatch_bad_arguments_is_error(tools: SupportTools) -> None:
    result, is_error = tools.dispatch("get_order", {"__raw__": "x"})
    assert is_error is True
    assert "invalid arguments" in result


def test_dispatch_missing_argument_is_error(tools: SupportTools) -> None:
    _, is_error = tools.dispatch("get_order", {})
    assert is_error is True


def test_unknown_order_is_not_error(tools: SupportTools) -> None:
    result, is_error = tools.dispatch("get_order", {"order_id": "Z9999"})
    assert is_error is False
    assert json.loads(result)["ok"] is False


def test_find_customer_and_list_orders(tools: SupportTools) -> None:
    customer = json.loads(tools.dispatch("find_customer", {"email": "LUCIA.GARCIA@example.com"})[0])
    assert customer["ok"] is True
    orders = json.loads(
        tools.dispatch("list_orders", {"customer_id": customer["customer"]["id"]})[0]
    )
    assert "A1001" in [o["id"] for o in orders["orders"]]


def test_tool_schemas_match_methods(tools: SupportTools) -> None:
    names = [schema["function"]["name"] for schema in TOOL_SCHEMAS]
    assert len(names) == 6
    for name in names:
        assert callable(getattr(tools, name))
