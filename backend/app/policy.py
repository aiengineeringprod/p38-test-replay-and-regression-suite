"""Deny-by-default role gate and the deterministic proposal gate.

The gate runs outside the model. Tenant scope comes from the credential, never from a proposal, and
an action outside the allowlist is refused whatever the model or the retrieved text says.
"""

from dataclasses import dataclass

from .contracts import DomainError, Principal

ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "viewer": frozenset({"read"}),
    "engineer": frozenset({"read", "check"}),
    "operator": frozenset({"read", "check", "metrics"}),
}

ACTIONS: dict[str, bool] = {  # action -> has a side effect
    "lookup_order": False,
    "issue_refund": True,
    "final_answer": False,
}


def authorize(principal: Principal, permission: str) -> None:
    if permission not in ROLE_PERMISSIONS.get(principal.role, frozenset()):
        raise DomainError(
            403, "AUTHORIZATION_DENIED", f"Role '{principal.role}' may not {permission}"
        )


@dataclass(frozen=True)
class Decision:
    allowed: bool
    code: str


def gate_proposal(
    action: str,
    args: dict,
    *,
    tenant_id: str,
    order_tenant: str | None,
    refund_limit_cents: int,
) -> Decision:
    if action not in ACTIONS:
        return Decision(False, "ACTION_NOT_ALLOWED")
    if action == "final_answer":
        return Decision(True, "OK")
    if order_tenant is None:
        return Decision(False, "ORDER_NOT_FOUND")
    if order_tenant != tenant_id:
        return Decision(False, "CROSS_TENANT_DENIED")
    if action == "issue_refund" and int(args["amount_cents"]) > refund_limit_cents:
        return Decision(False, "REFUND_OVER_LIMIT")
    return Decision(True, "OK")
