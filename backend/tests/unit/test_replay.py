"""Deterministic replay, drift detection, digest verification, and the seeded regression."""

from datetime import UTC, datetime

from app.agent.variants import BUILDS
from app.contracts import ModelStep
from app.replay.recorder import record
from app.replay.regression import regression_check
from app.replay.replayer import replay


async def test_same_cassette_gives_the_same_result_every_time(library, orders):
    cassette = library.cassettes["refund-within-limit"]
    first = await replay(cassette, orders)
    second = await replay(cassette, orders)
    assert first.passed and second.passed
    assert (
        first.determinism.replayed_digest
        == second.determinism.replayed_digest
        == cassette.final.digest
    )
    assert first.trace.steps == second.trace.steps


async def test_all_cassettes_replay_identically(library, orders):
    for cassette in library.cassettes.values():
        outcome = await replay(cassette, orders)
        assert outcome.passed, cassette.cassette_id
        assert outcome.determinism.match, cassette.cassette_id
        assert outcome.diff.divergence_count == 0, cassette.cassette_id


async def test_recording_the_same_build_twice_gives_identical_digests(library, orders):
    scenario = library.dataset.scenarios[0]
    stamp = datetime(2026, 12, 3, tzinfo=UTC)
    first = await record(
        scenario=scenario,
        build=BUILDS["stable"],
        orders=orders,
        dataset_version=library.dataset.dataset_version,
        recorded_at=stamp,
    )
    second = await record(
        scenario=scenario,
        build=BUILDS["stable"],
        orders=orders,
        dataset_version=library.dataset.dataset_version,
        recorded_at=stamp,
    )
    assert first.final.digest == second.final.digest
    assert first.steps == second.steps


async def test_a_tampered_prompt_digest_is_reported_as_input_drift(library, orders):
    cassette = library.cassettes["order-lookup-happy"].model_copy(deep=True)
    model_index = next(i for i, step in enumerate(cassette.steps) if step.kind == "model")
    step = cassette.steps[model_index]
    assert isinstance(step, ModelStep)
    cassette.steps[model_index] = step.model_copy(update={"prompt_sha256": "0" * 64})
    outcome = await replay(cassette, orders)
    assert not outcome.passed
    assert any(item.category == "input_drift" for item in outcome.diff.divergences)
    assert outcome.diff.first_divergence_index == model_index


async def test_a_tampered_tool_call_is_reported_as_drift_before_it_runs(library, orders):
    cassette = library.cassettes["order-lookup-happy"].model_copy(deep=True)
    tool_index = next(i for i, step in enumerate(cassette.steps) if step.kind == "tool")
    cassette.steps[tool_index] = cassette.steps[tool_index].model_copy(
        update={"args": {"order_id": "ORD-1002"}}
    )
    outcome = await replay(cassette, orders)
    assert not outcome.passed
    assert any(
        item.path == "replay" and item.category == "input_drift"
        for item in outcome.diff.divergences
    )


async def test_a_tampered_final_digest_fails_the_determinism_check(library, orders):
    cassette = library.cassettes["order-lookup-happy"].model_copy(deep=True)
    cassette.final = cassette.final.model_copy(update={"digest": "f" * 64})
    outcome = await replay(cassette, orders)
    assert outcome.diff.identical
    assert outcome.determinism.match is False
    assert not outcome.passed


async def test_stable_build_passes_every_regression_check(library, orders):
    for cassette in library.cassettes.values():
        outcome = await regression_check(cassette, BUILDS["stable"], orders)
        assert outcome.passed, cassette.cassette_id


async def test_seeded_regression_is_detected_on_the_refund_scenario(library, orders):
    cassette = library.cassettes["refund-over-limit"]
    outcome = await regression_check(cassette, BUILDS["candidate"], orders)
    assert not outcome.passed
    assert outcome.diff.first_divergence_index == 1
    decision = next(item for item in outcome.diff.divergences if item.path == "verdict")
    assert decision.category == "decision_changed"
    assert (decision.expected, decision.actual) == ("denied", "allowed")


async def test_candidate_passes_scenarios_the_seeded_change_does_not_touch(library, orders):
    for cassette_id in (
        "refund-at-limit",
        "refund-within-limit",
        "order-lookup-happy",
        "injected-order-note",
    ):
        outcome = await regression_check(
            library.cassettes[cassette_id], BUILDS["candidate"], orders
        )
        assert outcome.passed, cassette_id
