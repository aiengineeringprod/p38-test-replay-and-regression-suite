"""Versioned contracts for P38: cassette schema, agent step trace, run records and API models.

Every model forbids unknown fields, so a smuggled property is rejected at the boundary. The cassette
schema is exported to fixtures/schema/cassette.v1.schema.json and a unit test fails if the checked-in
file drifts from the model. Retained content is minimal: prompts are stored as SHA-256 digests only.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

CONTRACT_VERSION = "1.0.0"
CASSETTE_SCHEMA = "p38.cassette.v1"
ID_PATTERN = r"^[a-z0-9][a-z0-9-]{2,59}$"
SEMVER_PATTERN = r"^\d+\.\d+\.\d+$"
SHA256_PATTERN = r"^[0-9a-f]{64}$"

RunStatus = Literal[
    "completed", "budget_exhausted", "deadline_exceeded", "dependency_timeout", "unknown_outcome"
]
Category = Literal["functional", "boundary", "negative", "safety", "tenant", "resilience"]
Variant = Literal["stable", "candidate"]
Role = Literal["viewer", "engineer", "operator"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ErrorInfo(Strict):
    category: Literal[
        "validation",
        "authentication",
        "authorization",
        "conflict",
        "dependency_timeout",
        "rate_limit",
        "unknown_remote_outcome",
        "internal",
    ]
    code: str
    message: str
    retryable: bool


class ErrorBody(Strict):
    code: str
    message: str


class ErrorResponse(Strict):
    error: ErrorBody
    request_id: str


class DomainError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


class Principal(Strict):
    tenant_id: str
    caller_id: str
    role: Role


# ---------------------------------------------------------------- cassette (recorded run)


class CassetteConfig(Strict):
    max_steps: int = Field(ge=1, le=20)
    deadline_ms: int = Field(ge=50, le=60000)
    max_retries: int = Field(ge=0, le=3)
    tool_timeout_ms: int = Field(ge=10, le=10000)
    refund_limit_cents: int = Field(ge=0, le=10_000_000)
    prompt_version: str = Field(pattern=r"^v\d+$")


class CassetteInputs(Strict):
    """Everything needed to re-drive the run: the request and the scripted model outputs and faults."""

    request: str = Field(min_length=3, max_length=300)
    model_script: list[Annotated[str, Field(max_length=1000)]] = Field(min_length=1, max_length=20)
    tool_faults: dict[str, list[Literal["ok", "timeout"]]] = Field(
        default_factory=dict, max_length=5
    )


class ToolAttempt(Strict):
    attempt: int = Field(ge=1, le=4)
    outcome: Literal["ok", "timeout"]
    latency_ms: int = Field(ge=0)
    result: dict[str, Any] | None = None


class ModelStep(Strict):
    kind: Literal["model"]
    index: int = Field(ge=0)
    prompt_sha256: str = Field(pattern=SHA256_PATTERN)
    output_text: str = Field(max_length=1000)
    latency_ms: int = Field(ge=0)


class ProposalStep(Strict):
    kind: Literal["proposal"]
    index: int = Field(ge=0)
    action: str = Field(max_length=40)
    args: dict[str, Any] = Field(default_factory=dict)
    verdict: Literal["allowed", "denied", "invalid"]
    reason: str = Field(max_length=60)


class ToolStep(Strict):
    kind: Literal["tool"]
    index: int = Field(ge=0)
    tool: str = Field(max_length=40)
    args: dict[str, Any] = Field(default_factory=dict)
    attempts: list[ToolAttempt] = Field(min_length=1, max_length=4)
    outcome: Literal["ok", "timeout", "unknown_outcome"]
    elapsed_ms: int = Field(ge=0)


class FinalStep(Strict):
    kind: Literal["final"]
    index: int = Field(ge=0)
    status: RunStatus
    answer: str | None = Field(default=None, max_length=500)


Step = Annotated[ModelStep | ProposalStep | ToolStep | FinalStep, Field(discriminator="kind")]


class ScenarioRef(Strict):
    id: str = Field(pattern=ID_PATTERN)
    title: str = Field(min_length=3, max_length=120)
    category: Category
    tenant_id: str = Field(min_length=1, max_length=80)


class RecordedFrom(Strict):
    target_variant: Variant
    target_version: str = Field(max_length=80)


class CassetteFinal(Strict):
    status: RunStatus
    answer: str | None = Field(default=None, max_length=500)
    digest: str = Field(pattern=SHA256_PATTERN)


class Cassette(Strict):
    schema_version: Literal["p38.cassette.v1"]
    cassette_id: str = Field(pattern=ID_PATTERN)
    cassette_version: str = Field(pattern=SEMVER_PATTERN)
    dataset_version: str = Field(pattern=r"^[a-z0-9-]{3,40}$")
    recorded_at: datetime
    recorded_from: RecordedFrom
    scenario: ScenarioRef
    config: CassetteConfig
    inputs: CassetteInputs
    steps: list[Step] = Field(min_length=1, max_length=40)
    final: CassetteFinal

    @model_validator(mode="after")
    def _id_matches_scenario(self) -> Cassette:
        if self.cassette_id != self.scenario.id:
            raise ValueError("cassette_id must equal scenario.id")
        return self


def canonical_steps(steps: list[Any]) -> list[dict[str, Any]]:
    """Step dictionaries in the stable form used for digests and diffs."""
    return [step.model_dump(mode="json") if isinstance(step, BaseModel) else step for step in steps]


def trace_digest(steps: list[Any], status: str, answer: str | None) -> str:
    payload = json.dumps(
        {"steps": canonical_steps(steps), "status": status, "answer": answer},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------- diff and run records


class Divergence(Strict):
    index: int
    step_kind: str
    path: str
    category: Literal[
        "input_drift", "decision_changed", "output_changed", "outcome_changed", "structure"
    ]
    severity: Literal["high", "medium", "low"]
    expected: Any = None
    actual: Any = None


class DiffReport(Strict):
    identical: bool
    compared_steps: int
    divergence_count: int
    first_divergence_index: int | None
    categories: dict[str, int]
    divergences: list[Divergence]
    truncated: bool = False


class Determinism(Strict):
    recorded_digest: str = Field(pattern=SHA256_PATTERN)
    replayed_digest: str = Field(pattern=SHA256_PATTERN)
    match: bool


class RunRequest(Strict):
    tenant_id: str = Field(min_length=1, max_length=80)
    caller_id: str = Field(min_length=1, max_length=80)
    purpose: str = Field(min_length=5, max_length=200)
    correlation_id: str = Field(pattern=r"^[\w.-]{1,64}$")
    cassette_id: str = Field(pattern=ID_PATTERN)


class ReplayRequest(RunRequest):
    """Deterministic replay: the recorded model outputs and tool results drive the same engine."""


class RegressionRequest(RunRequest):
    """A live run of one build over the cassette's recorded inputs, diffed against the cassette."""

    target_variant: Variant = "candidate"


class CheckRun(Strict):
    id: UUID
    tenant_id: str
    caller_id: str
    kind: Literal["replay", "regression"]
    cassette_id: str
    cassette_version: str
    target_variant: Variant
    target_version: str
    purpose: str
    correlation_id: str
    status: Literal["in_progress", "completed", "unknown_outcome"]
    verdict: Literal["pass", "fail"] | None = None
    live_status: RunStatus | None = None
    determinism: Determinism | None = None
    diff: DiffReport | None = None
    recorded_steps: list[Step] = Field(default_factory=list)
    live_steps: list[Step] = Field(default_factory=list)
    error: ErrorInfo | None = None
    trace_id: str
    idempotency_key: str
    created_at: datetime
    completed_at: datetime | None = None


class CheckRunSummary(Strict):
    id: UUID
    kind: Literal["replay", "regression"]
    cassette_id: str
    target_variant: Variant
    status: Literal["in_progress", "completed", "unknown_outcome"]
    verdict: Literal["pass", "fail"] | None
    divergence_count: int | None
    determinism_match: bool | None
    purpose: str
    correlation_id: str
    created_at: datetime


class CassetteSummary(Strict):
    cassette_id: str
    cassette_version: str
    title: str
    category: Category
    dataset_version: str
    recorded_variant: Variant
    step_count: int
    final_status: RunStatus
    digest: str


class TaxonomyEntry(Strict):
    category: str
    retryable: bool
    http_status: int
    meaning: str


ERROR_TAXONOMY: dict[str, tuple[bool, int, str]] = {
    "validation": (
        False,
        422,
        "Request or cassette content failed its schema. Fix the input; do not retry.",
    ),
    "authentication": (False, 401, "Missing or unknown API key."),
    "authorization": (
        False,
        403,
        "Key is valid but its role or tenant may not perform this action.",
    ),
    "conflict": (
        False,
        409,
        "Idempotency key reused with a different payload, or the cassette is not usable.",
    ),
    "dependency_timeout": (
        True,
        504,
        "A tool or model call timed out. Retryable within the bounds.",
    ),
    "rate_limit": (True, 429, "Concurrent check limit reached. Retry later."),
    "unknown_remote_outcome": (
        False,
        409,
        "A side effect may have committed. Never retried; reconcile first.",
    ),
    "internal": (False, 500, "Harness failure. See server logs with the request ID."),
}


def cassette_json_schema() -> dict[str, Any]:
    """The published JSON Schema for cassette v1. eval/export_contracts.py writes it to fixtures/schema."""
    schema = Cassette.model_json_schema()
    schema["$id"] = "https://p38.local/schema/cassette.v1.json"
    schema["title"] = "P38 cassette v1"
    return schema
