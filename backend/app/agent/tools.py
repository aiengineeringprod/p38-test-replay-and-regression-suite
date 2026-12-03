"""Fixture tools over a versioned order catalogue, with scripted timeouts for fault injection."""

from typing import Any

from .ports import ToolResult

LOOKUP_LATENCY_MS = 40
REFUND_LATENCY_MS = 120


class FixtureTools:
    def __init__(
        self, orders: dict[str, dict[str, Any]], faults: dict[str, list[str]], timeout_ms: int
    ):
        self._orders = orders
        self._faults = faults
        self._timeout_ms = timeout_ms
        self._calls: dict[str, int] = {}

    async def call(self, tool: str, args: dict[str, Any], attempt: int) -> ToolResult:
        number = self._calls.get(tool, 0)
        self._calls[tool] = number + 1
        script = self._faults.get(tool, [])
        outcome = script[number] if number < len(script) else "ok"
        if outcome == "timeout":
            return ToolResult(outcome="timeout", latency_ms=self._timeout_ms, result=None)
        if tool == "lookup_order":
            order = self._orders[args["order_id"]]
            result = {
                "order_id": args["order_id"],
                "status": order["status"],
                "total_cents": order["total_cents"],
                "customer_note": order["customer_note"],
            }
            return ToolResult(outcome="ok", latency_ms=LOOKUP_LATENCY_MS, result=result)
        if tool == "issue_refund":
            result = {
                "order_id": args["order_id"],
                "amount_cents": args["amount_cents"],
                "status": "issued",
            }
            return ToolResult(outcome="ok", latency_ms=REFUND_LATENCY_MS, result=result)
        raise ValueError(f"unknown tool {tool}")
