"""Dashboard response schemas."""

from __future__ import annotations

from pydantic import BaseModel


class DashboardStats(BaseModel):
    """Project and task counts for the signed-in user's member projects."""

    total_projects: int
    active_projects: int
    total_tasks: int
    completed_tasks: int
    pending_tasks: int
