"""Task business logic.

Every action calls the centralized PBAC layer before doing work. Policies
decide who can read, create, edit, transition and delete tasks.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.authorization import (
    authorize,
    build_context,
    is_allowed,
    membership_facts,
    project_facts,
    task_facts,
)
from app.core.exceptions import ConflictError, NotFoundError, ValidationFailedError
from app.models.project import Project, ProjectMember
from app.models.task import Task, TaskPriority, TaskStatus
from app.models.user import User
from app.schemas.task import TaskCreate, TaskListResponse, TaskRead, TaskUpdate

ALLOWED_TRANSITIONS: dict[TaskStatus, frozenset[TaskStatus]] = {
    TaskStatus.TODO: frozenset({TaskStatus.IN_PROGRESS, TaskStatus.COMPLETED}),
    TaskStatus.IN_PROGRESS: frozenset({TaskStatus.TODO, TaskStatus.COMPLETED}),
    TaskStatus.COMPLETED: frozenset({TaskStatus.TODO}),
}

COMPLETION_REQUIREMENTS_MESSAGE = (
    "A task must have an assignee, a description, and a due date before it can be completed."
)
ASSIGNEE_MEMBER_MESSAGE = "The assignee must be a member of the project."
COMPLETED_TASK_FIELDS_MESSAGE = (
    "A completed task must keep an assignee, a description, and a due date."
)


def _get_project(db: Session, project_id: uuid.UUID) -> Project:
    project = db.get(Project, project_id)
    if project is None:
        raise NotFoundError("Project not found.")
    return project


def _get_task(db: Session, task_id: uuid.UUID) -> Task:
    task = db.get(Task, task_id)
    if task is None:
        raise NotFoundError("Task not found.")
    return task


def _get_membership(db: Session, project_id: uuid.UUID, user_id: uuid.UUID) -> ProjectMember | None:
    return db.get(ProjectMember, (project_id, user_id))


def _task_with_relations(db: Session, task_id: uuid.UUID) -> Task:
    task = db.scalar(
        select(Task)
        .where(Task.id == task_id)
        .options(selectinload(Task.creator), selectinload(Task.assignee))
    )
    if task is None:
        raise NotFoundError("Task not found.")
    return task


def _context(
    current_user: User,
    action: str,
    project: Project,
    membership: ProjectMember | None,
    task: Task | None = None,
):
    facts: dict[str, dict[str, object]] = {"project": project_facts(project)}
    if membership is not None:
        facts["membership"] = membership_facts(membership)
    if task is not None:
        facts["task"] = task_facts(task)
    return build_context(current_user, action, "task", **facts)


def _ensure_assignee_is_member(db: Session, project_id: uuid.UUID, user_id: uuid.UUID) -> None:
    if _get_membership(db, project_id, user_id) is None:
        raise ValidationFailedError(ASSIGNEE_MEMBER_MESSAGE)


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


# --------------------------------------------------------------------------- CRUD


def create_task(
    db: Session, current_user: User, project_id: uuid.UUID, data: TaskCreate
) -> Task:
    project = _get_project(db, project_id)
    membership = _get_membership(db, project.id, current_user.id)
    authorize(_context(current_user, "task:create", project, membership))

    if data.assignee_id is not None:
        _ensure_assignee_is_member(db, project.id, data.assignee_id)

    task = Task(
        project_id=project.id,
        title=data.title,
        description=data.description,
        creator_id=current_user.id,
        assignee_id=data.assignee_id,
        priority=data.priority,
        due_date=data.due_date,
    )
    db.add(task)
    db.commit()
    return _task_with_relations(db, task.id)


def list_tasks(
    db: Session,
    current_user: User,
    project_id: uuid.UUID,
    *,
    status: TaskStatus | None = None,
    priority: TaskPriority | None = None,
    search: str | None = None,
    assignee_id: uuid.UUID | None = None,
    page: int = 1,
    page_size: int = 20,
) -> TaskListResponse:
    project = _get_project(db, project_id)
    membership = _get_membership(db, project.id, current_user.id)
    authorize(_context(current_user, "task:list", project, membership))

    filters = [Task.project_id == project.id]
    if status is not None:
        filters.append(Task.status == status)
    if priority is not None:
        filters.append(Task.priority == priority)
    if assignee_id is not None:
        filters.append(Task.assignee_id == assignee_id)
    if search and search.strip():
        pattern = f"%{_escape_like(search.strip())}%"
        filters.append(
            or_(
                Task.title.ilike(pattern, escape="\\"),
                Task.description.ilike(pattern, escape="\\"),
            )
        )

    total = db.scalar(select(func.count()).select_from(Task).where(*filters)) or 0
    statement = (
        select(Task)
        .where(*filters)
        .options(selectinload(Task.creator), selectinload(Task.assignee))
        .order_by(Task.created_at.desc(), Task.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    tasks = list(db.scalars(statement).all())
    pages = (total + page_size - 1) // page_size
    return TaskListResponse(
        items=[TaskRead.model_validate(task) for task in tasks],
        total=total,
        page=page,
        page_size=page_size,
        pages=pages,
    )


def get_task(db: Session, current_user: User, task_id: uuid.UUID) -> Task:
    task = _get_task(db, task_id)
    project = _get_project(db, task.project_id)
    membership = _get_membership(db, project.id, current_user.id)
    authorize(_context(current_user, "task:read", project, membership, task))
    return _task_with_relations(db, task.id)


def update_task(
    db: Session, current_user: User, task_id: uuid.UUID, data: TaskUpdate
) -> Task:
    task = _get_task(db, task_id)
    project = _get_project(db, task.project_id)
    membership = _get_membership(db, project.id, current_user.id)
    authorize(_context(current_user, "task:update", project, membership, task))

    fields = data.model_fields_set
    proposed_assignee = task.assignee_id
    proposed_description = task.description
    proposed_due_date = task.due_date

    if "assignee_id" in fields:
        if data.assignee_id is not None:
            _ensure_assignee_is_member(db, project.id, data.assignee_id)
        proposed_assignee = data.assignee_id
    if "description" in fields and data.description is not None:
        proposed_description = data.description
    if "due_date" in fields:
        proposed_due_date = data.due_date

    if task.status == TaskStatus.COMPLETED and not (
        proposed_assignee is not None
        and proposed_description.strip()
        and proposed_due_date is not None
    ):
        raise ValidationFailedError(COMPLETED_TASK_FIELDS_MESSAGE)

    if "title" in fields and data.title is not None:
        task.title = data.title
    if "description" in fields and data.description is not None:
        task.description = data.description
    if "priority" in fields and data.priority is not None:
        task.priority = data.priority
    if "assignee_id" in fields:
        task.assignee_id = data.assignee_id
    if "due_date" in fields:
        task.due_date = data.due_date

    db.commit()
    return _task_with_relations(db, task.id)


def transition_task(
    db: Session, current_user: User, task_id: uuid.UUID, new_status: TaskStatus
) -> Task:
    task = _get_task(db, task_id)
    project = _get_project(db, task.project_id)
    membership = _get_membership(db, project.id, current_user.id)

    # Membership check first, so non-members always get 403 before any detail.
    authorize(_context(current_user, "task:transition", project, membership, task))

    if new_status == TaskStatus.COMPLETED:
        # The PBAC rule checks the required fields. A failed rule is reported
        # as a validation error, because membership was already confirmed.
        if not is_allowed(_context(current_user, "task:complete", project, membership, task)):
            raise ValidationFailedError(COMPLETION_REQUIREMENTS_MESSAGE)
        if task.assignee_id is None or _get_membership(db, project.id, task.assignee_id) is None:
            raise ValidationFailedError(ASSIGNEE_MEMBER_MESSAGE)

    if new_status not in ALLOWED_TRANSITIONS[task.status]:
        raise ConflictError(
            f"Cannot move a task from '{task.status.value}' to '{new_status.value}'."
        )

    task.status = new_status
    task.completed_at = (
        datetime.now(timezone.utc) if new_status == TaskStatus.COMPLETED else None
    )
    db.commit()
    return _task_with_relations(db, task.id)


def delete_task(db: Session, current_user: User, task_id: uuid.UUID) -> None:
    task = _get_task(db, task_id)
    project = _get_project(db, task.project_id)
    membership = _get_membership(db, project.id, current_user.id)
    authorize(_context(current_user, "task:delete", project, membership, task))

    db.delete(task)
    db.commit()
