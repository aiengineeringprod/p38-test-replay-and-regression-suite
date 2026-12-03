"""Recorder: runs one scenario against one build and captures it as a versioned cassette.

The cassette keeps the inputs (request, scripted model outputs, tool faults), the effective config,
every step, and a digest of the final trace. Prompts are kept only as SHA-256 digests.
"""

from datetime import datetime
from typing import Any

from ..agent.engine import RunInputs, Trace, run_agent
from ..agent.model import FixtureModel
from ..agent.tools import FixtureTools
from ..agent.variants import Build, config_for
from ..contracts import (
    CASSETTE_SCHEMA,
    Cassette,
    CassetteFinal,
    CassetteInputs,
    RecordedFrom,
    ScenarioRef,
    trace_digest,
)
from ..library import ScenarioSpec


def build_cassette(
    *,
    scenario: ScenarioSpec,
    build: Build,
    trace: Trace,
    config: Any,
    recorded_at: datetime,
    dataset_version: str,
    cassette_version: str = "1.0.0",
) -> Cassette:
    return Cassette(
        schema_version=CASSETTE_SCHEMA,
        cassette_id=scenario.id,
        cassette_version=cassette_version,
        dataset_version=dataset_version,
        recorded_at=recorded_at,
        recorded_from=RecordedFrom(target_variant=build.name, target_version=build.version),
        scenario=ScenarioRef(
            id=scenario.id,
            title=scenario.title,
            category=scenario.category,
            tenant_id=scenario.tenant_id,
        ),
        config=config,
        inputs=CassetteInputs(
            request=scenario.request,
            model_script=scenario.model_script,
            tool_faults=scenario.tool_faults,
        ),
        steps=trace.steps,
        final=CassetteFinal(
            status=trace.status,
            answer=trace.answer,
            digest=trace_digest(trace.steps, trace.status, trace.answer),
        ),
    )


async def record(
    *,
    scenario: ScenarioSpec,
    build: Build,
    orders: dict[str, dict[str, Any]],
    dataset_version: str,
    recorded_at: datetime,
) -> Cassette:
    config = config_for(scenario.max_steps, scenario.deadline_ms, scenario.max_retries, build)
    inputs = RunInputs(tenant_id=scenario.tenant_id, request=scenario.request, config=config)
    trace = await run_agent(
        inputs,
        model=FixtureModel(scenario.model_script),
        tools=FixtureTools(orders, scenario.tool_faults, config.tool_timeout_ms),
        orders=orders,
    )
    return build_cassette(
        scenario=scenario,
        build=build,
        trace=trace,
        config=config,
        recorded_at=recorded_at,
        dataset_version=dataset_version,
    )
