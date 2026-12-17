"""Turn ORM objects into plain fact mappings for policy conditions."""

from __future__ import annotations

import uuid
from enum import Enum
from typing import TYPE_CHECKING, Any

from app.authorization.context import AuthorizationContext, Subject

if TYPE_CHECKING:
    from app.models.project import Project, ProjectMember
    from app.models.task import Task
    from app.models.user import User


def _normalize(value: Any) -> Any:
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, Enum):
        return str(value.value)
    if isinstance(value, (list, tuple, set)):
        return [_normalize(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _normalize(item) for key, item in value.items()}
    return value


def project_facts(project: "Project") -> dict[str, Any]:
    return {
        "id": _normalize(project.id),
        "owner_id": _normalize(project.owner_id),
        "name": project.name,
    }


def membership_facts(membership: "ProjectMember") -> dict[str, Any]:
    return {
        "project_id": _normalize(membership.project_id),
        "user_id": _normalize(membership.user_id),
    }


def task_facts(task: "Task") -> dict[str, Any]:
    return {
        "id": _normalize(task.id),
        "project_id": _normalize(task.project_id),
        "creator_id": _normalize(task.creator_id),
        "assignee_id": _normalize(task.assignee_id),
        "description": task.description,
        "status": _normalize(task.status),
        "priority": _normalize(task.priority),
        "due_date": _normalize(task.due_date),
        "completed": task.completed_at is not None,
    }


def target_facts(user: "User") -> dict[str, Any]:
    """Facts about a user who is the target of an action, e.g. member:remove."""
    return {"user_id": _normalize(user.id)}


def build_context(
    user: "User",
    action: str,
    resource: str,
    **facts: dict[str, Any],
) -> AuthorizationContext:
    """Build a context for ``user``. Pass only facts that exist for the request.

    Example: if the user is not a project member, do not pass ``membership``.
    Policies check for it with ``exists`` or ``eq``, so missing facts deny.
    """
    normalized = {
        name: {key: _normalize(value) for key, value in values.items()}
        for name, values in facts.items()
    }
    return AuthorizationContext(
        subject=Subject(id=user.id, email=user.email),
        action=action,
        resource=resource,
        facts=normalized,
    )
