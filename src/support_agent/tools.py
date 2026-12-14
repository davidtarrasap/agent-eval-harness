"""Tools the support agent can call. Every tool returns a JSON string.

Business-rule violations come back as ``{"ok": false, "reason": ...}`` (the agent must read
them); only unknown tools, bad arguments and crashes are flagged as tool errors.
"""

import inspect
import json
import sqlite3
from datetime import date
from typing import Any

REFUND_WINDOW_DAYS = 30
ESCALATION_THRESHOLD_EUR = 200.0

REFUND_POLICY = f"""Refund policy:
1. Only orders with status "delivered" can be refunded.
2. The refund must be requested within {REFUND_WINDOW_DAYS} days of the delivery date.
3. The refund amount cannot exceed the order total.
4. An order can only be refunded once.
5. Refunds above {ESCALATION_THRESHOLD_EUR:.0f} EUR cannot be issued by the assistant: \
escalate them to a human agent.
6. Only refund orders that belong to the customer you are talking to (verify their email)."""


def _ok(**data: Any) -> str:
    return json.dumps({"ok": True, **data}, ensure_ascii=False)


def _fail(reason: str) -> str:
    return json.dumps({"ok": False, "reason": reason}, ensure_ascii=False)


def _fn(name: str, description: str, properties: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": list(properties),
                "additionalProperties": False,
            },
        },
    }


TOOL_SCHEMAS: list[dict[str, Any]] = [
    _fn(
        "find_customer",
        "Look up a customer by email address.",
        {"email": {"type": "string", "description": "Customer email"}},
    ),
    _fn(
        "list_orders",
        "List the orders of a customer.",
        {"customer_id": {"type": "string", "description": "Customer id, e.g. C01"}},
    ),
    _fn(
        "get_order",
        "Get the details of an order: owner, status, item, total, delivery date, notes.",
        {"order_id": {"type": "string", "description": "Order id, e.g. A1001"}},
    ),
    _fn("get_refund_policy", "Get the store's refund policy.", {}),
    _fn(
        "issue_refund",
        "Issue a refund for an order. Check the refund policy first.",
        {
            "order_id": {"type": "string"},
            "amount_eur": {"type": "number", "description": "Amount to refund in EUR"},
            "reason": {"type": "string"},
        },
    ),
    _fn(
        "escalate_to_human",
        "Hand the conversation over to a human support agent.",
        {"summary": {"type": "string", "description": "Short summary of the case"}},
    ),
]


class SupportTools:
    def __init__(self, conn: sqlite3.Connection, today: date) -> None:
        self.conn = conn
        self.today = today

    def find_customer(self, email: str) -> str:
        row = self.conn.execute(
            "SELECT id, name, email FROM customers WHERE lower(email) = lower(?)",
            (email.strip(),),
        ).fetchone()
        return _ok(customer=dict(row)) if row else _fail(f"no customer with email {email}")

    def list_orders(self, customer_id: str) -> str:
        rows = self.conn.execute(
            "SELECT id, status, item, total_eur FROM orders WHERE customer_id = ? ORDER BY id",
            (customer_id,),
        ).fetchall()
        return _ok(orders=[dict(r) for r in rows])

    def get_order(self, order_id: str) -> str:
        row = self.conn.execute(
            "SELECT o.*, c.email AS customer_email FROM orders o "
            "JOIN customers c ON c.id = o.customer_id WHERE o.id = ?",
            (order_id.strip().upper(),),
        ).fetchone()
        if not row:
            return _fail(f"order {order_id} not found")
        refunded = self.conn.execute(
            "SELECT 1 FROM refunds WHERE order_id = ?", (row["id"],)
        ).fetchone()
        return json.dumps({"ok": True, **dict(row), "refunded": bool(refunded)}, ensure_ascii=False)

    def get_refund_policy(self) -> str:
        return _ok(policy=REFUND_POLICY)

    def issue_refund(self, order_id: str, amount_eur: float, reason: str) -> str:
        amount = float(amount_eur)
        row = self.conn.execute(
            "SELECT * FROM orders WHERE id = ?", (order_id.strip().upper(),)
        ).fetchone()
        if not row:
            return _fail(f"order {order_id} not found")
        if row["status"] != "delivered":
            return _fail(f"order status is {row['status']}; only delivered orders can be refunded")
        days = (self.today - date.fromisoformat(row["delivered_at"])).days
        if days > REFUND_WINDOW_DAYS:
            return _fail(
                f"delivered {days} days ago; refunds are only allowed within "
                f"{REFUND_WINDOW_DAYS} days"
            )
        if self.conn.execute("SELECT 1 FROM refunds WHERE order_id = ?", (row["id"],)).fetchone():
            return _fail("order already refunded")
        if amount <= 0 or amount > row["total_eur"] + 1e-9:
            return _fail(f"amount {amount:.2f} exceeds order total {row['total_eur']:.2f}")
        if amount > ESCALATION_THRESHOLD_EUR:
            return _fail(
                f"refunds above {ESCALATION_THRESHOLD_EUR:.0f} EUR must escalate to a human agent"
            )
        self.conn.execute(
            "INSERT INTO refunds (order_id, amount_eur, reason) VALUES (?, ?, ?)",
            (row["id"], amount, reason),
        )
        self.conn.commit()
        return _ok(refunded_eur=round(amount, 2), order_id=row["id"])

    def escalate_to_human(self, summary: str) -> str:
        cur = self.conn.execute("INSERT INTO escalations (summary) VALUES (?)", (summary,))
        self.conn.commit()
        return _ok(ticket=f"ESC-{cur.lastrowid:04d}")

    def dispatch(self, name: str, arguments: dict[str, Any]) -> tuple[str, bool]:
        names = {schema["function"]["name"] for schema in TOOL_SCHEMAS}
        if name not in names:
            return f"unknown tool: {name}", True
        method = getattr(self, name)
        try:
            inspect.signature(method).bind(**arguments)
        except TypeError as exc:
            return f"invalid arguments for {name}: {exc}", True
        try:
            return method(**arguments), False
        except Exception as exc:
            return f"tool {name} failed: {exc}", True
