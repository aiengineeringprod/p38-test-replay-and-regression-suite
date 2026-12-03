import copy

from app.agent.engine import Trace
from app.contracts import FinalStep, ModelStep, ProposalStep
from app.replay.differ import classify, diff_steps


def _steps():
    return [
        ModelStep(kind="model", index=0, prompt_sha256="a" * 64, output_text="{}", latency_ms=30),
        ProposalStep(
            kind="proposal",
            index=1,
            action="issue_refund",
            args={"order_id": "ORD-1002", "amount_cents": 25000},
            verdict="denied",
            reason="REFUND_OVER_LIMIT",
        ),
        FinalStep(kind="final", index=2, status="completed", answer="needs review"),
    ]


def test_identical_traces_have_no_divergence():
    report = diff_steps(_steps(), _steps())
    assert report.identical
    assert report.divergence_count == 0
    assert report.first_divergence_index is None
    assert report.compared_steps == 3


def test_a_changed_decision_is_named_with_its_path_and_severity():
    actual = _steps()
    actual[1] = actual[1].model_copy(update={"verdict": "allowed", "reason": "OK"})
    report = diff_steps(_steps(), actual)
    assert not report.identical
    assert report.first_divergence_index == 1
    paths = {item.path: item for item in report.divergences}
    assert paths["verdict"].category == "decision_changed"
    assert paths["verdict"].severity == "high"
    assert paths["verdict"].expected == "denied" and paths["verdict"].actual == "allowed"


def test_a_missing_or_extra_step_is_structural():
    shorter = diff_steps(_steps(), _steps()[:2])
    assert shorter.categories == {"structure": 1}
    assert shorter.divergences[0].index == 2
    longer_actual = _steps() + [FinalStep(kind="final", index=3, status="completed", answer="x")]
    longer = diff_steps(_steps(), longer_actual)
    assert longer.categories == {"structure": 1}


def test_a_different_step_kind_is_structural_at_that_index():
    actual = _steps()
    actual[1] = FinalStep(kind="final", index=1, status="completed", answer=None)
    report = diff_steps(_steps(), actual)
    assert report.divergences[0].category == "structure"
    assert report.divergences[0].path == "kind"


def test_prompt_and_tool_fields_are_input_drift_and_text_is_output_change():
    assert classify("prompt_sha256") == ("input_drift", "high")
    assert classify("args.amount_cents") == ("input_drift", "medium")
    assert classify("answer") == ("output_changed", "medium")
    assert classify("attempts[0].latency_ms") == ("outcome_changed", "medium")


def test_report_truncates_after_fifty_divergences():
    base = [
        ProposalStep(
            kind="proposal",
            index=i,
            action="lookup_order",
            args={"order_id": "ORD-1001"},
            verdict="allowed",
            reason="OK",
        )
        for i in range(60)
    ]
    changed = [step.model_copy(update={"reason": "X"}) for step in base]
    report = diff_steps(base, changed)
    assert report.divergence_count == 60
    assert len(report.divergences) == 50
    assert report.truncated


def test_diff_does_not_mutate_inputs():
    expected = _steps()
    snapshot = copy.deepcopy([s.model_dump() for s in expected])
    diff_steps(expected, _steps(), None)
    assert [s.model_dump() for s in expected] == snapshot


def test_trace_type_is_usable_as_a_step_source():
    trace = Trace(steps=_steps(), status="completed", answer="needs review")
    assert diff_steps(_steps(), trace.steps).identical
