import os
from pathlib import Path

import pytest

from app.agent.engine import RunInputs
from app.contracts import CassetteConfig, Principal
from app.library import Library, load_library

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures"

KEYS = {
    "engineer-key-0123456789abcdef0123456789": Principal(
        tenant_id="learning-lab", caller_id="local-engineer", role="engineer"
    ),
    "operator-key-0123456789abcdef0123456789": Principal(
        tenant_id="learning-lab", caller_id="local-operator", role="operator"
    ),
    "viewer-key-0123456789abcdef0123456789ab": Principal(
        tenant_id="learning-lab", caller_id="local-viewer", role="viewer"
    ),
    "other-tenant-key-0123456789abcdef012345": Principal(
        tenant_id="other-tenant", caller_id="other-engineer", role="engineer"
    ),
}


@pytest.fixture(scope="session")
def library() -> Library:
    return load_library(FIXTURES)


@pytest.fixture(scope="session")
def orders(library: Library) -> dict:
    return library.dataset.orders


def make_config(
    *,
    max_steps: int = 4,
    deadline_ms: int = 5000,
    max_retries: int = 2,
    refund_limit_cents: int = 10_000,
    prompt_version: str = "v1",
) -> CassetteConfig:
    return CassetteConfig(
        max_steps=max_steps,
        deadline_ms=deadline_ms,
        max_retries=max_retries,
        tool_timeout_ms=500,
        refund_limit_cents=refund_limit_cents,
        prompt_version=prompt_version,
    )


def make_inputs(tenant: str = "learning-lab", **overrides) -> RunInputs:
    return RunInputs(
        tenant_id=tenant, request="Test request for the engine.", config=make_config(**overrides)
    )


@pytest.fixture
def db_url() -> str:
    url = os.getenv("TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set; database-backed tests were not run")
    if "p38_test" not in url:
        pytest.fail("TEST_DATABASE_URL must name a p38_test* database")
    return url
