"""API integration tests against a real PostgreSQL test database (TEST_DATABASE_URL, p38_test*).

Covers authentication, role gates, tenant scope, idempotency, validation envelopes, the replay and
regression verdicts, capacity limits and reconciliation of interrupted checks.
"""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.config import Settings
from app.contracts import CheckRun, DomainError, ReplayRequest
from app.main import create_app
from app.store import Base, Store
from tests.conftest import FIXTURES, KEYS

pytestmark = pytest.mark.db

ENGINEER = "engineer-key-0123456789abcdef0123456789"
OPERATOR = "operator-key-0123456789abcdef0123456789"
VIEWER = "viewer-key-0123456789abcdef0123456789ab"
OTHER = "other-tenant-key-0123456789abcdef012345"


async def _reset(url: str) -> None:
    engine = create_async_engine(url)
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
    await engine.dispose()


def _settings(url: str, **overrides) -> Settings:
    return Settings(database_url=url, auth_keys=KEYS, fixtures_dir=FIXTURES, **overrides)


async def _client_for(app):
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


@pytest.fixture
async def client(db_url):
    await _reset(db_url)
    app = create_app(_settings(db_url))
    async with app.router.lifespan_context(app):
        async with await _client_for(app) as http:
            yield http


def _headers(key: str, idem: str | None = None) -> dict[str, str]:
    headers = {"X-API-Key": key}
    if idem:
        headers["Idempotency-Key"] = idem
    return headers


def _body(cassette_id: str, **overrides) -> dict:
    body = {
        "tenant_id": "learning-lab",
        "caller_id": "local-engineer",
        "purpose": "Nightly replay check",
        "correlation_id": "nightly-1",
        "cassette_id": cassette_id,
    }
    body.update(overrides)
    return body


async def test_health_reports_database_and_loaded_cassettes(client):
    live = await client.get("/health/live")
    ready = await client.get("/health/ready")
    assert live.status_code == 200 and live.json()["status"] == "alive"
    assert ready.status_code == 200
    assert ready.json() == {"status": "ready", "cassettes": "12"}


async def test_requests_without_a_valid_key_are_rejected(client):
    missing = await client.get("/api/v1/cassettes")
    wrong = await client.get(
        "/api/v1/cassettes", headers={"X-API-Key": "not-a-real-key-0123456789abcdefghij"}
    )
    assert missing.status_code == 401
    assert wrong.status_code == 401
    assert missing.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"
    assert missing.json()["request_id"]


async def test_viewer_reads_cassettes_but_cannot_start_a_check(client):
    read = await client.get("/api/v1/cassettes", headers=_headers(VIEWER))
    assert read.status_code == 200
    assert len(read.json()) == 12
    denied = await client.post(
        "/api/v1/checks/replay",
        json=_body("order-lookup-happy"),
        headers=_headers(VIEWER, "viewer-1"),
    )
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "AUTHORIZATION_DENIED"


async def test_engineer_replay_is_deterministic_and_passes(client):
    response = await client.post(
        "/api/v1/checks/replay",
        json=_body("refund-within-limit"),
        headers=_headers(ENGINEER, "replay-1"),
    )
    assert response.status_code == 201
    run = response.json()
    assert run["verdict"] == "pass"
    assert run["status"] == "completed"
    assert run["determinism"]["match"] is True
    assert run["determinism"]["recorded_digest"] == run["determinism"]["replayed_digest"]
    assert run["diff"]["identical"] is True
    assert len(run["recorded_steps"]) == len(run["live_steps"]) > 0


async def test_replaying_the_same_request_returns_the_same_check(client):
    first = await client.post(
        "/api/v1/checks/replay",
        json=_body("order-lookup-happy"),
        headers=_headers(ENGINEER, "same-key"),
    )
    again = await client.post(
        "/api/v1/checks/replay",
        json=_body("order-lookup-happy"),
        headers=_headers(ENGINEER, "same-key"),
    )
    assert first.status_code == 201
    assert again.status_code == 200
    assert again.json()["id"] == first.json()["id"]


async def test_a_reused_idempotency_key_with_a_new_payload_is_a_conflict(client):
    await client.post(
        "/api/v1/checks/replay",
        json=_body("order-lookup-happy"),
        headers=_headers(ENGINEER, "reused"),
    )
    conflict = await client.post(
        "/api/v1/checks/replay",
        json=_body("refund-within-limit"),
        headers=_headers(ENGINEER, "reused"),
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"


async def test_regression_check_fails_the_seeded_candidate_and_passes_stable(client):
    candidate = await client.post(
        "/api/v1/checks/regression",
        json=_body("refund-over-limit", target_variant="candidate"),
        headers=_headers(ENGINEER, "cand-1"),
    )
    stable = await client.post(
        "/api/v1/checks/regression",
        json=_body("refund-over-limit", target_variant="stable"),
        headers=_headers(ENGINEER, "stable-1"),
    )
    assert candidate.status_code == 201
    assert candidate.json()["verdict"] == "fail"
    assert candidate.json()["diff"]["first_divergence_index"] == 1
    assert "decision_changed" in candidate.json()["diff"]["categories"]
    assert stable.json()["verdict"] == "pass"
    assert stable.json()["diff"]["identical"] is True


async def test_checks_must_name_the_credential_tenant_and_caller(client):
    response = await client.post(
        "/api/v1/checks/replay",
        json=_body("order-lookup-happy", tenant_id="partner-tenant"),
        headers=_headers(ENGINEER, "mismatch-1"),
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "IDENTITY_MISMATCH"


async def test_unknown_or_malformed_cassette_ids_are_404(client):
    for cassette_id in ("no-such-cassette", "BAD_ID", "..%2Fsecrets"):
        response = await client.get(f"/api/v1/cassettes/{cassette_id}", headers=_headers(ENGINEER))
        assert response.status_code == 404, cassette_id


async def test_invalid_input_uses_the_error_envelope_without_echoing_content(client):
    response = await client.post(
        "/api/v1/checks/replay",
        json=_body("order-lookup-happy", purpose="ok", extra="x"),
        headers=_headers(ENGINEER, "bad-1"),
    )
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "VALIDATION_FAILED"
    assert "Nightly" not in body["error"]["message"]
    assert body["request_id"]


async def test_checks_are_scoped_to_the_tenant_that_created_them(client):
    created = await client.post(
        "/api/v1/checks/replay",
        json=_body("order-lookup-happy"),
        headers=_headers(ENGINEER, "scope-1"),
    )
    check_id = created.json()["id"]
    own = await client.get(f"/api/v1/checks/{check_id}", headers=_headers(ENGINEER))
    foreign = await client.get(f"/api/v1/checks/{check_id}", headers=_headers(OTHER))
    assert own.status_code == 200
    assert foreign.status_code == 404
    assert foreign.json()["error"]["code"] == "CHECK_NOT_FOUND"
    listing = await client.get("/api/v1/checks", headers=_headers(OTHER))
    assert listing.json() == []


async def test_metrics_are_operator_only_and_show_check_counters(client):
    await client.post(
        "/api/v1/checks/replay", json=_body("order-lookup-happy"), headers=_headers(ENGINEER, "m-1")
    )
    denied = await client.get("/metrics", headers=_headers(ENGINEER))
    allowed = await client.get("/metrics", headers=_headers(OPERATOR))
    assert denied.status_code == 403
    assert allowed.status_code == 200
    assert "p38_checks_total" in allowed.text


async def test_source_endpoint_serves_only_allowlisted_modules(client):
    engine = await client.get("/api/v1/code/engine", headers=_headers(ENGINEER))
    hidden = await client.get("/api/v1/code/config", headers=_headers(ENGINEER))
    assert engine.status_code == 200
    assert "async def run_agent" in engine.json()["source"]
    assert hidden.status_code == 404
    assert hidden.json()["error"]["code"] == "MODULE_NOT_FOUND"


async def test_api_documentation_is_served(client):
    spec = await client.get("/openapi.json")
    docs = await client.get("/docs")
    assert spec.status_code == 200 and "/api/v1/checks/regression" in spec.json()["paths"]
    assert docs.status_code == 200


async def test_taxonomy_separates_retryable_and_terminal_categories(client):
    entries = {
        item["category"]: item
        for item in (await client.get("/api/v1/taxonomy", headers=_headers(VIEWER))).json()
    }
    assert entries["dependency_timeout"]["retryable"] is True
    assert entries["unknown_remote_outcome"]["retryable"] is False
    assert entries["authorization"]["http_status"] == 403


async def test_capacity_limit_returns_429(db_url):
    await _reset(db_url)
    app = create_app(_settings(db_url, max_concurrent_checks=0))
    async with app.router.lifespan_context(app):
        async with await _client_for(app) as http:
            response = await http.post(
                "/api/v1/checks/replay",
                json=_body("order-lookup-happy"),
                headers=_headers(ENGINEER, "cap-1"),
            )
    assert response.status_code == 429
    assert response.json()["error"]["code"] == "CAPACITY_EXHAUSTED"


async def test_an_interrupted_check_is_reconciled_to_unknown_outcome_not_a_pass(db_url):
    await _reset(db_url)
    store = Store(db_url, stale_after_seconds=1)
    await store.initialize()
    try:
        started = datetime.now(UTC) - timedelta(hours=1)
        run = CheckRun(
            id=uuid4(),
            tenant_id="learning-lab",
            caller_id="local-engineer",
            kind="replay",
            cassette_id="order-lookup-happy",
            cassette_version="1.0.0",
            target_variant="stable",
            target_version="support-agent@1.4.0",
            purpose="Interrupted check",
            correlation_id="stale-1",
            status="in_progress",
            trace_id="0" * 32,
            idempotency_key="stale-1",
            created_at=started,
        )
        await store.begin(run, "f" * 64)
        stored = await store.get(run.id, "learning-lab")
        assert stored.status == "unknown_outcome"
        assert stored.verdict is None
        assert stored.error is not None and stored.error.category == "unknown_remote_outcome"
    finally:
        async with store.engine.begin() as connection:
            await connection.execute(text("DELETE FROM check_runs"))
        await store.close()


def test_replay_request_model_rejects_unknown_tenant_scope():
    with pytest.raises(ValueError):
        ReplayRequest(
            tenant_id="learning-lab",
            caller_id="c",
            purpose="Nightly",
            correlation_id="x",
            cassette_id="order-lookup-happy",
            tenant_scope="x",
        )
    assert DomainError(409, "CONFLICT", "x").status == 409
