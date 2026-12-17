"""Policy evaluation engine.

Decision rules:
1. Only rules for the requested resource and action are considered.
2. A matching explicit deny always wins, even if an allow also matches.
3. One matching allow grants access.
4. No matching rule, unknown action, or any evaluation error denies (default deny).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from app.authorization.conditions import evaluate_node
from app.authorization.context import AuthorizationContext
from app.authorization.policies import PolicyDocument, PolicyRule
from app.core.exceptions import PermissionDeniedError

logger = logging.getLogger("taskforge.authorization")


@dataclass(frozen=True, slots=True)
class Decision:
    allowed: bool
    policy_id: str | None
    reason: str


class PolicyEngine:
    def __init__(self, document: PolicyDocument, source: str, version: str) -> None:
        self._document = document
        self.source = source
        self.version = version

        index: dict[tuple[str, str], list[PolicyRule]] = {}
        for rule in document.policies:
            for action in rule.actions:
                index.setdefault((rule.resource, action), []).append(rule)
        self._rules_by_scope: dict[tuple[str, str], tuple[PolicyRule, ...]] = {
            scope: tuple(rules) for scope, rules in index.items()
        }

    @property
    def document(self) -> PolicyDocument:
        return self._document

    @property
    def policy_count(self) -> int:
        return len(self._document.policies)

    def evaluate(self, context: AuthorizationContext) -> Decision:
        """Return a decision without raising."""
        rules = self._rules_by_scope.get((context.resource, context.action))
        if not rules:
            return Decision(
                allowed=False,
                policy_id=None,
                reason=(
                    f"No policy covers action '{context.action}' on resource '{context.resource}'."
                ),
            )

        roots = context.fact_roots()
        allow_rule: PolicyRule | None = None

        for rule in rules:
            if not self._matches(rule, roots):
                continue
            if rule.effect == "deny":
                return Decision(
                    allowed=False,
                    policy_id=rule.id,
                    reason=f"Explicitly denied by policy '{rule.id}'.",
                )
            if allow_rule is None:
                allow_rule = rule

        if allow_rule is not None:
            return Decision(
                allowed=True,
                policy_id=allow_rule.id,
                reason=f"Allowed by policy '{allow_rule.id}'.",
            )
        return Decision(
            allowed=False,
            policy_id=None,
            reason="No policy conditions matched (default deny).",
        )

    def is_allowed(self, context: AuthorizationContext) -> bool:
        return self.evaluate(context).allowed

    def authorize(self, context: AuthorizationContext) -> Decision:
        """Raise PermissionDeniedError (403) when the decision is deny.

        The client gets a generic message. The policy id and reason are logged.
        """
        decision = self.evaluate(context)
        if not decision.allowed:
            logger.warning(
                "Authorization denied",
                extra={
                    "user_id": str(context.subject.id),
                    "action": context.action,
                    "resource": context.resource,
                    "policy_id": decision.policy_id,
                    "reason": decision.reason,
                    "policy_version": self.version,
                },
            )
            raise PermissionDeniedError()
        return decision

    def _matches(self, rule: PolicyRule, roots: dict[str, object]) -> bool:
        try:
            return evaluate_node(rule.conditions, roots)  # type: ignore[arg-type]
        except Exception:
            # A broken condition must never grant access.
            logger.exception(
                "Authorization condition evaluation failed",
                extra={"policy_id": rule.id, "policy_version": self.version},
            )
            return False
