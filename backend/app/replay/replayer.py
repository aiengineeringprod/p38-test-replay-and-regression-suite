"""Deterministic replay: re-runs the same engine with the cassette's recorded model outputs and tool
results instead of live adapters. Every call the engine makes is checked against what was recorded.
A call that differs is reported as input drift and the replay stops there.

Replay re-derives the policy decisions from the current catalogue, so an engine or catalogue change
shows up as a divergence, while the same cassette on the same code always yields the same digest.
"""

from dataclasses import dataclass
from typing import Any

from ..agent.engine import RunInputs, Trace, prompt_digest, run_agent
from ..agent.ports import ModelResult, ReplayDrift, ToolResult
from ..contracts import (
    Cassette,
    Determinism,
    DiffReport,
    Divergence,
    ModelStep,
    ToolStep,
    trace_digest,
)
from .differ import diff_steps


class ReplayModel:
    def __init__(self, steps: list[ModelStep]):
        self._steps = steps
        self._cursor = 0

    async def complete(self, call_index: int, prompt: str) -> ModelResult:
        if self._cursor >= len(self._steps):
            raise ReplayDrift(call_index, "decision_changed", "no further model call", "model call")
        recorded = self._steps[self._cursor]
        self._cursor += 1
        digest = prompt_digest(prompt)
        if digest != recorded.prompt_sha256:
            raise ReplayDrift(recorded.index, "input_drift", recorded.prompt_sha256, digest)
        return ModelResult(text=recorded.output_text, latency_ms=recorded.latency_ms)


class ReplayTools:
    def __init__(self, steps: list[ToolStep]):
        self._steps = steps
        self._cursor = -1
        self._current: ToolStep | None = None

    async def call(self, tool: str, args: dict[str, Any], attempt: int) -> ToolResult:
        if attempt == 1:
            self._cursor += 1
            if self._cursor >= len(self._steps):
                raise ReplayDrift(-1, "decision_changed", "no further tool call", {"tool": tool})
            recorded = self._steps[self._cursor]
            if recorded.tool != tool or recorded.args != args:
                raise ReplayDrift(
                    recorded.index,
                    "input_drift",
                    {"tool": recorded.tool, "args": recorded.args},
                    {"tool": tool, "args": args},
                )
            self._current = recorded
        assert self._current is not None
        if attempt > len(self._current.attempts):
            raise ReplayDrift(
                self._current.index, "outcome_changed", len(self._current.attempts), attempt
            )
        attempt_record = self._current.attempts[attempt - 1]
        return ToolResult(
            outcome=attempt_record.outcome,
            latency_ms=attempt_record.latency_ms,
            result=attempt_record.result,
        )


@dataclass(frozen=True)
class ReplayOutcome:
    trace: Trace
    diff: DiffReport
    determinism: Determinism

    @property
    def passed(self) -> bool:
        return self.diff.identical and self.determinism.match


async def replay(cassette: Cassette, orders: dict[str, dict[str, Any]]) -> ReplayOutcome:
    inputs = RunInputs(
        tenant_id=cassette.scenario.tenant_id,
        request=cassette.inputs.request,
        config=cassette.config,
    )
    trace = Trace()
    extra: list[Divergence] = []
    model_steps = [step for step in cassette.steps if step.kind == "model"]
    tool_steps = [step for step in cassette.steps if step.kind == "tool"]
    try:
        await run_agent(
            inputs,
            model=ReplayModel(model_steps),
            tools=ReplayTools(tool_steps),
            orders=orders,
            trace=trace,
        )
    except ReplayDrift as drift:
        extra.append(
            Divergence(
                index=drift.index,
                step_kind="replay",
                path="replay",
                category=drift.category,  # type: ignore[arg-type]
                severity="high",
                expected=drift.expected,
                actual=drift.actual,
            )
        )
    diff = diff_steps(cassette.steps, trace.steps, extra)
    replayed = trace_digest(trace.steps, trace.status, trace.answer)
    determinism = Determinism(
        recorded_digest=cassette.final.digest,
        replayed_digest=replayed,
        match=replayed == cassette.final.digest,
    )
    return ReplayOutcome(trace=trace, diff=diff, determinism=determinism)
