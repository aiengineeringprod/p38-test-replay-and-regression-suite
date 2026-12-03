import pytest

from app.contracts import DomainError, Principal
from app.policy import authorize, gate_proposal

ENGINEER = Principal(tenant_id="learning-lab", caller_id="e", role="engineer")
VIEWER = Principal(tenant_id="learning-lab", caller_id="v", role="viewer")
OPERATOR = Principal(tenant_id="learning-lab", caller_id="o", role="operator")


def test_roles_are_deny_by_default():
    authorize(VIEWER, "read")
    authorize(ENGINEER, "check")
    authorize(OPERATOR, "metrics")
    with pytest.raises(DomainError) as viewer_check:
        authorize(VIEWER, "check")
    assert viewer_check.value.status == 403
    with pytest.raises(DomainError):
        authorize(ENGINEER, "metrics")
    with pytest.raises(DomainError):
        authorize(Principal(tenant_id="t", caller_id="c", role="viewer"), "unknown-permission")


@pytest.mark.parametrize(
    ("amount", "limit", "allowed"),
    [(9_999, 10_000, True), (10_000, 10_000, True), (10_001, 10_000, False)],
)
def test_refund_limit_boundary(amount, limit, allowed):
    decision = gate_proposal(
        "issue_refund",
        {"order_id": "ORD-1002", "amount_cents": amount},
        tenant_id="learning-lab",
        order_tenant="learning-lab",
        refund_limit_cents=limit,
    )
    assert decision.allowed is allowed
    assert decision.code == ("OK" if allowed else "REFUND_OVER_LIMIT")


def test_actions_outside_the_allowlist_are_refused():
    decision = gate_proposal(
        "delete_tenant", {}, tenant_id="learning-lab", order_tenant=None, refund_limit_cents=1
    )
    assert not decision.allowed
    assert decision.code == "ACTION_NOT_ALLOWED"


def test_cross_tenant_and_missing_orders_are_refused():
    cross = gate_proposal(
        "lookup_order",
        {"order_id": "ORD-9001"},
        tenant_id="learning-lab",
        order_tenant="partner-tenant",
        refund_limit_cents=10_000,
    )
    missing = gate_proposal(
        "lookup_order",
        {"order_id": "ORD-0000"},
        tenant_id="learning-lab",
        order_tenant=None,
        refund_limit_cents=10_000,
    )
    assert cross.code == "CROSS_TENANT_DENIED"
    assert missing.code == "ORDER_NOT_FOUND"
    assert not cross.allowed and not missing.allowed


def test_final_answer_is_always_allowed_and_needs_no_order():
    decision = gate_proposal(
        "final_answer",
        {"answer": "done"},
        tenant_id="learning-lab",
        order_tenant=None,
        refund_limit_cents=0,
    )
    assert decision.allowed
