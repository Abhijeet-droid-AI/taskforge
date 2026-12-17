"""Dashboard statistics.

Counts cover only projects where the signed-in user is a member. An active
project is a member project with at least one non-completed task.
"""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.authorization import authorize, build_context
from app.models.project import Project, ProjectMember
from app.models.task import Task, TaskStatus
from app.models.user import User
from app.schemas.dashboard import DashboardStats


def _member_project_ids(current_user: User):
    return select(ProjectMember.project_id).where(ProjectMember.user_id == current_user.id)


def get_dashboard_stats(db: Session, current_user: User) -> DashboardStats:
    authorize(build_context(current_user, "dashboard:read", "dashboard"))

    member_project_ids = _member_project_ids(current_user)

    total_projects = (
        db.scalar(
            select(func.count())
            .select_from(ProjectMember)
            .where(ProjectMember.user_id == current_user.id)
        )
        or 0
    )

    active_projects = (
        db.scalar(
            select(func.count(func.distinct(Project.id)))
            .join(ProjectMember, ProjectMember.project_id == Project.id)
            .join(Task, Task.project_id == Project.id)
            .where(
                ProjectMember.user_id == current_user.id,
                Task.status != TaskStatus.COMPLETED,
            )
        )
        or 0
    )

    total_tasks = (
        db.scalar(
            select(func.count())
            .select_from(Task)
            .where(Task.project_id.in_(member_project_ids))
        )
        or 0
    )

    completed_tasks = (
        db.scalar(
            select(func.count())
            .select_from(Task)
            .where(
                Task.project_id.in_(member_project_ids),
                Task.status == TaskStatus.COMPLETED,
            )
        )
        or 0
    )

    return DashboardStats(
        total_projects=total_projects,
        active_projects=active_projects,
        total_tasks=total_tasks,
        completed_tasks=completed_tasks,
        pending_tasks=total_tasks - completed_tasks,
    )
