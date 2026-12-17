"""Project and member routes."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.modules.auth.dependencies import CurrentUser
from app.modules.projects import service as project_service
from app.schemas.project import (
    MemberAddRequest,
    MemberRead,
    ProjectCreate,
    ProjectRead,
    ProjectUpdate,
)

router = APIRouter(prefix="/projects", tags=["projects"])

DbSession = Annotated[Session, Depends(get_db)]


@router.post(
    "",
    response_model=ProjectRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create a project",
)
def create_project(
    payload: ProjectCreate,
    current_user: CurrentUser,
    db: DbSession,
) -> ProjectRead:
    project = project_service.create_project(db, current_user, payload)
    return ProjectRead.model_validate(project)


@router.get(
    "",
    response_model=list[ProjectRead],
    summary="List projects that the user belongs to",
)
def list_projects(current_user: CurrentUser, db: DbSession) -> list[ProjectRead]:
    projects = project_service.list_projects(db, current_user)
    return [ProjectRead.model_validate(project) for project in projects]


@router.get(
    "/{project_id}",
    response_model=ProjectRead,
    summary="Get one project",
)
def get_project(
    project_id: uuid.UUID,
    current_user: CurrentUser,
    db: DbSession,
) -> ProjectRead:
    project = project_service.get_project(db, current_user, project_id)
    return ProjectRead.model_validate(project)


@router.patch(
    "/{project_id}",
    response_model=ProjectRead,
    summary="Update a project (owner only)",
)
def update_project(
    project_id: uuid.UUID,
    payload: ProjectUpdate,
    current_user: CurrentUser,
    db: DbSession,
) -> ProjectRead:
    project = project_service.update_project(db, current_user, project_id, payload)
    return ProjectRead.model_validate(project)


@router.delete(
    "/{project_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    summary="Delete a project (owner only)",
)
def delete_project(
    project_id: uuid.UUID,
    current_user: CurrentUser,
    db: DbSession,
) -> None:
    project_service.delete_project(db, current_user, project_id)


@router.get(
    "/{project_id}/members",
    response_model=list[MemberRead],
    summary="List project members",
)
def list_members(
    project_id: uuid.UUID,
    current_user: CurrentUser,
    db: DbSession,
) -> list[MemberRead]:
    return project_service.list_members(db, current_user, project_id)


@router.post(
    "/{project_id}/members",
    response_model=MemberRead,
    status_code=status.HTTP_201_CREATED,
    summary="Add a member by email (owner only)",
)
def add_member(
    project_id: uuid.UUID,
    payload: MemberAddRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> MemberRead:
    return project_service.add_member(db, current_user, project_id, str(payload.email))


@router.delete(
    "/{project_id}/members/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    summary="Remove a member (owner only, owner cannot be removed)",
)
def remove_member(
    project_id: uuid.UUID,
    user_id: uuid.UUID,
    current_user: CurrentUser,
    db: DbSession,
) -> None:
    project_service.remove_member(db, current_user, project_id, user_id)
