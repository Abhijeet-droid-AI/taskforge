"""Authorization request context.

The engine only sees plain facts: who acts (subject), what they want to do
(action), on what kind of resource (resource) and the facts loaded for that
request (project, membership, task, ...). No database or FastAPI objects.
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class Subject:
    """The authenticated user who requests an action."""

    id: uuid.UUID
    email: str = ""
    authenticated: bool = True

    def to_facts(self) -> dict[str, Any]:
        return {
            "id": str(self.id),
            "email": self.email,
            "authenticated": self.authenticated,
        }


@dataclass(frozen=True, slots=True)
class AuthorizationContext:
    """Everything a policy condition can read."""

    subject: Subject
    action: str
    resource: str
    facts: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)

    def fact_roots(self) -> dict[str, Mapping[str, Any]]:
        """Map top-level fact names to mappings. The subject is always present."""
        roots: dict[str, Mapping[str, Any]] = {name: values for name, values in self.facts.items()}
        roots["subject"] = self.subject.to_facts()
        return roots
