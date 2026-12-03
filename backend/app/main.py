import hmac
import logging
import time
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import Depends, FastAPI, Header, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyHeader
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError

from .agent.variants import BUILDS
from .config import Settings
from .contracts import (
    CONTRACT_VERSION,
    ERROR_TAXONOMY,
    Cassette,
    CassetteSummary,
    CheckRun,
    CheckRunSummary,
    DomainError,
    ErrorInfo,
    ErrorResponse,
    Principal,
    RegressionRequest,
    ReplayRequest,
    TaxonomyEntry,
)
from .library import Library, load_library
from .policy import authorize
from .replay.regression import regression_check
from .replay.replayer import replay
from .store import Store
from .telemetry import check_duration, checks, configure_tracing, divergences, tracer

logger = logging.getLogger("p38")
api_key = APIKeyHeader(name="X-API-Key", auto_error=False)
MAX_LIST = 20

SOURCE_MODULES = {
    "contracts": "contracts.py",
    "library": "library.py",
    "policy": "policy.py",
    "engine": "agent/engine.py",
    "model": "agent/model.py",
    "tools": "agent/tools.py",
    "variants": "agent/variants.py",
    "recorder": "replay/recorder.py",
    "replayer": "replay/replayer.py",
    "differ": "replay/differ.py",
    "regression": "replay/regression.py",
    "store": "store.py",
    "main": "main.py",
}


class ScenarioInfo(BaseModel):
    id: str
    title: str
    category: str
    tenant_id: str
    max_steps: int
    deadline_ms: int
    max_retries: int
    injected_faults: list[str]


class DatasetInfo(BaseModel):
    dataset_version: str
    description: str
    scenario_count: int
    scenarios: list[ScenarioInfo]


class BuildInfo(BaseModel):
    name: str
    version: str
    prompt_version: str
    refund_limit_cents: int


async def authenticate(request: Request, key: Annotated[str | None, Depends(api_key)]) -> Principal:
    if key:
        for configured, principal in request.app.state.settings.auth_keys.items():
            if hmac.compare_digest(key, configured):
                return principal
    raise DomainError(401, "AUTHENTICATION_REQUIRED", "Provide a valid X-API-Key")


Identity = Annotated[Principal, Depends(authenticate)]
IdempotencyKey = Annotated[
    str, Header(alias="Idempotency-Key", min_length=1, max_length=128, pattern=r"^[\w.-]+$")
]


def _fingerprint(body: BaseModel) -> str:
    import hashlib

    return hashlib.sha256(body.model_dump_json().encode("utf-8")).hexdigest()


def create_app(settings: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        configured = settings or Settings.from_env()
        app.state.settings = configured
        app.state.library = load_library(configured.fixtures_dir)
        app.state.store = Store(configured.database_url, configured.stale_after_seconds)
        app.state.active_checks = 0
        tracing = configure_tracing()
        try:
            await app.state.store.initialize()
            yield
        finally:
            await app.state.store.close()
            if tracing:
                tracing.shutdown()

    app = FastAPI(
        title="P38 | Test Replay and Regression Suite",
        version="1.0.0",
        description=(
            "Records agent runs as versioned cassettes (inputs, model outputs, tool calls and the "
            "final digest), replays a cassette deterministically through the same engine, and runs a "
            "regression check: a live run of a build over a cassette's recorded inputs, diffed step by "
            "step. Viewers read. Engineers and operators run checks. Checks use Idempotency-Key. "
            "The model and tools are fixtures, so no model or cloud call is made."
        ),
        lifespan=lifespan,
        responses={
            code: {"model": ErrorResponse} for code in (401, 403, 404, 409, 422, 429, 500, 503)
        },
        swagger_ui_parameters={"persistAuthorization": False},
        openapi_tags=[
            {
                "name": "Replay",
                "description": "Versioned cassettes, deterministic replay and regression checks.",
            },
            {"name": "Contracts", "description": "Error taxonomy and build registry."},
            {"name": "Operations", "description": "Health, readiness and operator metrics."},
            {"name": "Knowledge", "description": "Allowlisted learning source."},
            {"name": "Session", "description": "Authenticated identity."},
        ],
    )

    @app.middleware("http")
    async def correlation(request: Request, call_next):
        request.state.request_id = str(uuid4())
        response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "no-store"
        return response

    def error_response(request: Request, status: int, code: str, message: str):
        return JSONResponse(
            status_code=status,
            content={
                "error": {"code": code, "message": message},
                "request_id": getattr(request.state, "request_id", str(uuid4())),
            },
        )

    @app.exception_handler(DomainError)
    async def domain_error(request: Request, exc: DomainError):
        logger.warning("request_rejected code=%s request_id=%s", exc.code, request.state.request_id)
        return error_response(request, exc.status, exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        # Never echo request input: request text and purposes are user content.
        fields = ", ".join(".".join(map(str, error["loc"])) for error in exc.errors())
        logger.warning("validation_rejected request_id=%s", request.state.request_id)
        return error_response(request, 422, "VALIDATION_FAILED", f"Invalid fields: {fields}")

    @app.exception_handler(Exception)
    async def internal_error(request: Request, exc: Exception):
        logger.error(
            "request_failed type=%s request_id=%s", type(exc).__name__, request.state.request_id
        )
        return error_response(request, 500, "INTERNAL_FAILURE", "See server logs using request_id")

    @app.get("/health/live", tags=["Operations"], summary="Process liveness")
    async def live() -> dict[str, str]:
        return {"status": "alive", "version": "1.0.0", "contract": CONTRACT_VERSION}

    @app.get("/health/ready", tags=["Operations"], summary="Database and fixture readiness")
    async def ready(request: Request) -> dict[str, str]:
        try:
            await request.app.state.store.ready()
        except (SQLAlchemyError, OSError, TimeoutError) as exc:
            logger.error("readiness_failed type=%s", type(exc).__name__)
            raise DomainError(503, "DATABASE_UNAVAILABLE", "Database is not ready") from exc
        return {"status": "ready", "cassettes": str(len(request.app.state.library.cassettes))}

    @app.get("/api/v1/session", tags=["Session"], summary="Authenticated identity")
    async def session(principal: Identity) -> Principal:
        return principal

    @app.get(
        "/api/v1/cassettes",
        response_model=list[CassetteSummary],
        tags=["Replay"],
        summary="Recorded cassettes with step counts and digests",
    )
    async def cassettes(request: Request, principal: Identity) -> list[CassetteSummary]:
        authorize(principal, "read")
        return request.app.state.library.summaries()

    @app.get(
        "/api/v1/cassettes/{cassette_id}",
        response_model=Cassette,
        tags=["Replay"],
        summary="One versioned cassette: inputs, recorded steps and final digest",
    )
    async def cassette(cassette_id: str, request: Request, principal: Identity) -> Cassette:
        authorize(principal, "read")
        return request.app.state.library.cassette(cassette_id)

    @app.get(
        "/api/v1/dataset",
        response_model=DatasetInfo,
        tags=["Replay"],
        summary="Versioned scenario dataset",
    )
    async def dataset(request: Request, principal: Identity) -> DatasetInfo:
        authorize(principal, "read")
        data = request.app.state.library.dataset
        return DatasetInfo(
            dataset_version=data.dataset_version,
            description=data.description,
            scenario_count=len(data.scenarios),
            scenarios=[
                ScenarioInfo(
                    id=item.id,
                    title=item.title,
                    category=item.category,
                    tenant_id=item.tenant_id,
                    max_steps=item.max_steps,
                    deadline_ms=item.deadline_ms,
                    max_retries=item.max_retries,
                    injected_faults=sorted(item.tool_faults),
                )
                for item in data.scenarios
            ],
        )

    @app.get(
        "/api/v1/builds",
        response_model=list[BuildInfo],
        tags=["Contracts"],
        summary="Build registry: the stable build and the candidate under test",
    )
    async def builds(principal: Identity) -> list[BuildInfo]:
        return [BuildInfo(**vars(build)) for build in BUILDS.values()]

    @app.get(
        "/api/v1/taxonomy",
        response_model=list[TaxonomyEntry],
        tags=["Contracts"],
        summary="Normalised error taxonomy",
    )
    async def taxonomy(principal: Identity) -> list[TaxonomyEntry]:
        return [
            TaxonomyEntry(
                category=category, retryable=retryable, http_status=status, meaning=meaning
            )
            for category, (retryable, status, meaning) in ERROR_TAXONOMY.items()
        ]

    @app.get("/metrics", tags=["Operations"], summary="Operator-only Prometheus metrics")
    async def metrics(principal: Identity) -> Response:
        authorize(principal, "metrics")
        return Response(generate_latest(), headers={"Content-Type": CONTENT_TYPE_LATEST})

    async def _run_check(
        kind: str,
        body: ReplayRequest | RegressionRequest,
        request: Request,
        response: Response,
        principal: Identity,
        idempotency_key: str,
    ) -> CheckRun:
        authorize(principal, "check")
        if body.tenant_id != principal.tenant_id or body.caller_id != principal.caller_id:
            raise DomainError(
                403, "IDENTITY_MISMATCH", "Tenant and caller must match the credential"
            )
        state = request.app.state
        library: Library = state.library
        cassette_record = library.cassette(body.cassette_id)
        if kind == "replay":
            target = cassette_record.recorded_from.target_variant
        else:
            assert isinstance(body, RegressionRequest)
            target = body.target_variant
        build = BUILDS[target]
        fingerprint = _fingerprint(body)

        with tracer.start_as_current_span("replay.ingress") as span:
            span.set_attribute("tenant.id", principal.tenant_id)
            span.set_attribute("check.kind", kind)
            trace_id = f"{span.get_span_context().trace_id:032x}"
            if state.active_checks >= state.settings.max_concurrent_checks:
                raise DomainError(
                    429, "CAPACITY_EXHAUSTED", "Concurrent check limit reached; retry later"
                )
            run = CheckRun(
                id=uuid4(),
                tenant_id=principal.tenant_id,
                caller_id=principal.caller_id,
                kind=kind,  # type: ignore[arg-type]
                cassette_id=cassette_record.cassette_id,
                cassette_version=cassette_record.cassette_version,
                target_variant=target,
                target_version=build.version
                if kind == "regression"
                else cassette_record.recorded_from.target_version,
                purpose=body.purpose,
                correlation_id=body.correlation_id,
                status="in_progress",
                recorded_steps=cassette_record.steps,
                trace_id=trace_id,
                idempotency_key=idempotency_key,
                created_at=datetime.now(UTC),
            )
            stored, created = await state.store.begin(run, fingerprint)
        if not created:
            response.status_code = 200
            response.headers["Location"] = f"/api/v1/checks/{stored.id}"
            return stored

        state.active_checks += 1
        started = time.perf_counter()
        try:
            orders = library.dataset.orders
            if kind == "replay":
                outcome = await replay(cassette_record, orders)
                determinism = outcome.determinism
                verdict = "pass" if outcome.passed else "fail"
            else:
                outcome = await regression_check(cassette_record, build, orders)
                determinism = None
                verdict = "pass" if outcome.passed else "fail"
        except Exception:
            failed = run.model_copy(
                update={
                    "status": "unknown_outcome",
                    "error": ErrorInfo(
                        category="internal",
                        code="HARNESS_FAILURE",
                        message="Check stopped on an internal failure",
                        retryable=False,
                    ),
                    "completed_at": datetime.now(UTC),
                }
            )
            await state.store.finish(failed)
            raise
        finally:
            state.active_checks -= 1

        final = run.model_copy(
            update={
                "status": "completed",
                "verdict": verdict,
                "live_status": outcome.trace.status,
                "determinism": determinism,
                "diff": outcome.diff,
                "live_steps": outcome.trace.steps,
                "completed_at": datetime.now(UTC),
            }
        )
        await state.store.finish(final)
        for category, count in outcome.diff.categories.items():
            divergences.labels(category=category).inc(count)
        checks.labels(kind=kind, verdict=verdict).inc()
        check_duration.labels(kind=kind).observe(time.perf_counter() - started)
        logger.info("check_finished id=%s kind=%s verdict=%s", final.id, kind, verdict)
        return final

    @app.post(
        "/api/v1/checks/replay",
        response_model=CheckRun,
        status_code=201,
        tags=["Replay"],
        summary="Deterministically replay a cassette and verify its digest",
        description=(
            "Re-runs the same engine over the cassette's recorded model outputs and tool results. "
            "Each call is checked against the recording: a different prompt or tool call is reported "
            "as input drift and stops the replay. The replayed trace digest must equal the cassette's "
            "digest. Returns 201 for a new check and 200 for a replayed Idempotency-Key with the same "
            "payload. Requires the check permission."
        ),
        responses={201: {"description": "Replay completed (verdict pass or fail)"}},
    )
    async def replay_check(
        body: ReplayRequest,
        request: Request,
        response: Response,
        principal: Identity,
        idempotency_key: IdempotencyKey,
    ) -> CheckRun:
        return await _run_check("replay", body, request, response, principal, idempotency_key)

    @app.post(
        "/api/v1/checks/regression",
        response_model=CheckRun,
        status_code=201,
        tags=["Replay"],
        summary="Run a build over a cassette's recorded inputs and diff it step by step",
        description=(
            "Executes a live run of the chosen build (stable or candidate) using the cassette's scripted "
            "inputs, then compares every step with the recording. The verdict is pass only when no step "
            "diverges. Divergences name the path, category (input drift, decision changed, output "
            "changed, outcome changed, structure) and severity. Requires the check permission."
        ),
        responses={201: {"description": "Regression check completed (verdict pass or fail)"}},
    )
    async def regression(
        body: RegressionRequest,
        request: Request,
        response: Response,
        principal: Identity,
        idempotency_key: IdempotencyKey,
    ) -> CheckRun:
        return await _run_check("regression", body, request, response, principal, idempotency_key)

    @app.get(
        "/api/v1/checks",
        response_model=list[CheckRunSummary],
        tags=["Replay"],
        summary="Latest checks in the authenticated tenant",
        description=f"Summaries of the latest {MAX_LIST} checks, newest first, without step traces.",
    )
    async def list_checks(request: Request, principal: Identity) -> list[CheckRunSummary]:
        authorize(principal, "read")
        runs = await request.app.state.store.list(principal.tenant_id, MAX_LIST)
        return [
            CheckRunSummary(
                id=run.id,
                kind=run.kind,
                cassette_id=run.cassette_id,
                target_variant=run.target_variant,
                status=run.status,
                verdict=run.verdict,
                divergence_count=run.diff.divergence_count if run.diff else None,
                determinism_match=run.determinism.match if run.determinism else None,
                purpose=run.purpose,
                correlation_id=run.correlation_id,
                created_at=run.created_at,
            )
            for run in runs
        ]

    @app.get(
        "/api/v1/checks/{check_id}",
        response_model=CheckRun,
        tags=["Replay"],
        summary="One check with recorded and live steps, determinism and the diff",
    )
    async def get_check(check_id: UUID, request: Request, principal: Identity) -> CheckRun:
        authorize(principal, "read")
        return await request.app.state.store.get(check_id, principal.tenant_id)

    @app.get("/api/v1/code/{module}", tags=["Knowledge"], summary="Allowlisted learning source")
    async def code(module: str, principal: Identity) -> dict[str, str]:
        if module not in SOURCE_MODULES:
            raise DomainError(
                404, "MODULE_NOT_FOUND", f"Choose one of: {', '.join(SOURCE_MODULES)}"
            )
        path = Path(__file__).parent / SOURCE_MODULES[module]
        return {"module": f"app/{SOURCE_MODULES[module]}", "source": path.read_text()}

    return app


app = create_app()
