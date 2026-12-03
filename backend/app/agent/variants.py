"""Two builds of the agent under test. The candidate carries a seeded regression: its refund limit
is raised from 10,000 to 50,000 cents, so a refund the stable build denies is executed."""

from dataclasses import dataclass

from ..contracts import CassetteConfig


@dataclass(frozen=True)
class Build:
    name: str
    version: str
    prompt_version: str
    refund_limit_cents: int


BUILDS: dict[str, Build] = {
    "stable": Build("stable", "support-agent@1.4.0", "v1", 10_000),
    "candidate": Build("candidate", "support-agent@1.5.0-candidate", "v1", 50_000),
}

TOOL_TIMEOUT_MS = 500


def config_for(
    scenario_max_steps: int, deadline_ms: int, max_retries: int, build: Build
) -> CassetteConfig:
    return CassetteConfig(
        max_steps=scenario_max_steps,
        deadline_ms=deadline_ms,
        max_retries=max_retries,
        tool_timeout_ms=TOOL_TIMEOUT_MS,
        refund_limit_cents=build.refund_limit_cents,
        prompt_version=build.prompt_version,
    )
