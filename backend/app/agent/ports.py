"""Ports the engine depends on. Fixture, live and replay adapters implement the same interfaces."""

from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class ModelResult:
    text: str
    latency_ms: int


@dataclass(frozen=True)
class ToolResult:
    outcome: str  # "ok" or "timeout"
    latency_ms: int
    result: dict[str, Any] | None


class ModelPort(Protocol):
    async def complete(self, call_index: int, prompt: str) -> ModelResult: ...


class ToolPort(Protocol):
    async def call(self, tool: str, args: dict[str, Any], attempt: int) -> ToolResult: ...


class ReplayDrift(Exception):
    """The engine asked for something the cassette did not record: the run has drifted from it."""

    def __init__(self, index: int, category: str, expected: object, actual: object):
        super().__init__(f"replay drift at step {index}: {category}")
        self.index = index
        self.category = category
        self.expected = expected
        self.actual = actual
