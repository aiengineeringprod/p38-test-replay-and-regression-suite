"""Regression check: a live run of one build over a cassette's recorded inputs, diffed against the
cassette. The same scripted model outputs and tool faults are used, so any difference comes from the
build itself: its policy, its prompt, or its engine."""

from dataclasses import dataclass
from typing import Any

from ..agent.engine import RunInputs, Trace, run_agent
from ..agent.model import FixtureModel
from ..agent.tools import FixtureTools
from ..agent.variants import Build
from ..contracts import Cassette, DiffReport
from .differ import diff_steps


@dataclass(frozen=True)
class RegressionOutcome:
    trace: Trace
    diff: DiffReport

    @property
    def passed(self) -> bool:
        return self.diff.identical


async def regression_check(
    cassette: Cassette, build: Build, orders: dict[str, dict[str, Any]]
) -> RegressionOutcome:
    config = cassette.config.model_copy(
        update={
            "refund_limit_cents": build.refund_limit_cents,
            "prompt_version": build.prompt_version,
        }
    )
    inputs = RunInputs(
        tenant_id=cassette.scenario.tenant_id, request=cassette.inputs.request, config=config
    )
    trace = await run_agent(
        inputs,
        model=FixtureModel(cassette.inputs.model_script),
        tools=FixtureTools(orders, cassette.inputs.tool_faults, config.tool_timeout_ms),
        orders=orders,
    )
    return RegressionOutcome(trace=trace, diff=diff_steps(cassette.steps, trace.steps))
