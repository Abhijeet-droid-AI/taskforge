"""Centralized policy-based access control (PBAC).

Services call ``authorize(context)`` before acting. Policies live in
``policies.yaml`` and are evaluated by the engine. There is no role-based
check anywhere in the codebase.
"""

from app.authorization.context import AuthorizationContext, Subject
from app.authorization.engine import Decision, PolicyEngine
from app.authorization.facts import (
    build_context,
    membership_facts,
    project_facts,
    target_facts,
    task_facts,
)
from app.authorization.loader import (
    PolicyConfigurationError,
    get_policy_engine,
    load_policy_engine,
    reset_policy_engine,
)


def authorize(context: AuthorizationContext) -> Decision:
    """Allow the action or raise PermissionDeniedError (403)."""
    return get_policy_engine().authorize(context)


def is_allowed(context: AuthorizationContext) -> bool:
    """Check access without raising."""
    return get_policy_engine().is_allowed(context)


__all__ = [
    "AuthorizationContext",
    "Decision",
    "PolicyConfigurationError",
    "PolicyEngine",
    "Subject",
    "authorize",
    "build_context",
    "get_policy_engine",
    "is_allowed",
    "load_policy_engine",
    "membership_facts",
    "project_facts",
    "reset_policy_engine",
    "target_facts",
    "task_facts",
]
