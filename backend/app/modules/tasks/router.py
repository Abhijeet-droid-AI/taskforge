"""Task routes."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi import status as http_status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.task import TaskPriority, TaskStatus
from app.modules.auth.dependencies import CurrentUser
from app.modules.tasks import service as task_service
from app.schemas.task import (
    TaskCreate,
    TaskListResponse,
    TaskRead,
    TaskStatusUpdate,
    TaskUpdate,
)

router = APIRouter(tags=["tasks"])

DbSession = Annotated[Session, Depends(get_db)]


@router.post(
    "/projects/{project_id}/tasks",
    response_model=TaskRead,
    status_code=http_status.HTTP_201_CREATED,
    summary="Create a task in a project",
)
def create_task(
    project_id: uuid.UUID,
    payload: TaskCreate,
    current_user: CurrentUser,
    db: DbSession,
) -> TaskRead:
    task = task_service.create_task(db, current_user, project_id, payload)
    return TaskRead.model_validate(task)


@router.get(
    "/projects/{project_id}/tasks",
    response_model=TaskListResponse,
    summary="List, search, filter and paginate tasks in a project",
)
def list_tasks(
    project_id: uuid.UUID,
    current_user: CurrentUser,
    db: DbSession,
    status: Annotated[TaskStatus | None, Query(description="Filter by status")] = None,
    priority: Annotated[TaskPriority | None, Query(description="Filter by priority")] = None,
    search: Annotated[
        str | None, Query(max_length=200, description="Match title or description")
    ] = None,
    assignee_id: Annotated[
        uuid.UUID | None, Query(description="Filter by assignee user ID")
    ] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> TaskListResponse:
    return task_service.list_tasks(
        db,
        current_user,
        project_id,
        status=status,
        priority=priority,
        search=search,
        assignee_id=assignee_id,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/tasks/{task_id}",
    response_model=TaskRead,
    summary="Get one task",
)
def get_task(
    task_id: uuid.UUID,
    current_user: CurrentUser,
    db: DbSession,
) -> TaskRead:
    task = task_service.get_task(db, current_user, task_id)
    return TaskRead.model_validate(task)


@router.patch(
    "/tasks/{task_id}",
    response_model=TaskRead,
    summary="Update a task (creator or assignee only)",
)
def update_task(
    task_id: uuid.UUID,
    payload: TaskUpdate,
    current_user: CurrentUser,
    db: DbSession,
) -> TaskRead:
    task = task_service.update_task(db, current_user, task_id, payload)
    return TaskRead.model_validate(task)


@router.patch(
    "/tasks/{task_id}/status",
    response_model=TaskRead,
    summary="Change task status (completion needs assignee, description and due date)",
)
def update_task_status(
    task_id: uuid.UUID,
    payload: TaskStatusUpdate,
    current_user: CurrentUser,
    db: DbSession,
) -> TaskRead:
    task = task_service.transition_task(db, current_user, task_id, payload.status)
    return TaskRead.model_validate(task)


@router.delete(
    "/tasks/{task_id}",
    status_code=http_status.HTTP_204_NO_CONTENT,
    response_model=None,
    summary="Delete a task (owner only, Todo tasks only)",
)
def delete_task(
    task_id: uuid.UUID,
    current_user: CurrentUser,
    db: DbSession,
) -> None:
    task_service.delete_task(db, current_user, task_id)
