import json

import pytest
from pydantic import ValidationError

from app.contracts import (
    CASSETTE_SCHEMA,
    Cassette,
    CassetteConfig,
    CassetteInputs,
    ReplayRequest,
    cassette_json_schema,
    trace_digest,
)
from app.main import create_app
from tests.conftest import FIXTURES, make_config

SCHEMA_FILE = FIXTURES / "schema" / "cassette.v1.schema.json"


def test_checked_in_cassette_schema_matches_the_model():
    assert json.loads(SCHEMA_FILE.read_text()) == cassette_json_schema()


def test_every_checked_in_cassette_validates_and_is_named_after_its_id(library):
    assert len(library.cassettes) == 12
    for cassette_id, name in library.cassette_files.items():
        assert name == f"{cassette_id}.json"
        assert library.cassettes[cassette_id].schema_version == CASSETTE_SCHEMA


def test_openapi_has_summaries_tags_and_error_models():
    schema = create_app().openapi()
    for path, methods in schema["paths"].items():
        for method, operation in methods.items():
            assert operation.get("summary"), f"{method} {path} lacks a summary"
            assert operation.get("tags"), f"{method} {path} lacks tags"
    assert "/api/v1/checks/replay" in schema["paths"]
    assert "/api/v1/checks/regression" in schema["paths"]


def test_config_boundaries_are_enforced():
    assert make_config(max_steps=1).max_steps == 1
    assert make_config(max_steps=20).max_steps == 20
    with pytest.raises(ValidationError):
        make_config(max_steps=0)
    with pytest.raises(ValidationError):
        make_config(max_steps=21)
    with pytest.raises(ValidationError):
        make_config(max_retries=4)


def test_unknown_fields_are_rejected_at_every_contract_boundary():
    with pytest.raises(ValidationError):
        CassetteConfig(**make_config().model_dump(), extra_field=True)
    with pytest.raises(ValidationError):
        ReplayRequest(
            tenant_id="learning-lab",
            caller_id="local-engineer",
            purpose="Regression check",
            correlation_id="rc-1",
            cassette_id="order-lookup-happy",
            tenant_scope="other-tenant",
        )


def test_empty_model_script_is_rejected():
    with pytest.raises(ValidationError):
        CassetteInputs(request="Where is order ORD-1001?", model_script=[])


def test_cassette_id_must_match_its_scenario(library):
    data = library.cassettes["order-lookup-happy"].model_dump(mode="json")
    data["cassette_id"] = "refund-within-limit"
    with pytest.raises(ValidationError):
        Cassette.model_validate(data)


def test_cassette_version_must_be_semver(library):
    data = library.cassettes["order-lookup-happy"].model_dump(mode="json")
    data["cassette_version"] = "1.0"
    with pytest.raises(ValidationError):
        Cassette.model_validate(data)


def test_digest_is_stable_and_sensitive_to_order_and_status(library):
    steps = library.cassettes["order-lookup-happy"].steps
    base = trace_digest(steps, "completed", "ok")
    assert base == trace_digest(steps, "completed", "ok")
    assert base != trace_digest(steps, "budget_exhausted", "ok")
    assert base != trace_digest(list(reversed(steps)), "completed", "ok")
