"""Project and membership business logic.

Every action calls the centralized PBAC layer before doing work. The service
only loads facts (project, membership, target) and turns ORM objects into
response schemas.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.authorization import authorize, build_context, membership_facts, project_facts
from app.core.exceptions import ConflictError, NotFoundError
from app.models.project import Project, ProjectMember
from app.models.task import Task, TaskStatus
from app.models.user import User
from app.modules.users.service import get_user_by_email, get_user_by_id
from app.schemas.project import MemberRead, ProjectCreate, ProjectUpdate
from app.schemas.user import UserRead


def _get_project(db: Session, project_id: uuid.UUID) -> Project:
    project = db.get(Project, project_id)
    if project is None:
        raise NotFoundError("Project not found.")
    return project


def _get_membership(db: Session, project_id: uuid.UUID, user_id: uuid.UUID) -> ProjectMember | None:
    return db.get(ProjectMember, (project_id, user_id))


def _project_with_owner(db: Session, project_id: uuid.UUID) -> Project:
    project = db.scalar(
        select(Project)
        .where(Project.id == project_id)
        .options(selectinload(Project.owner))
    )
    if project is None:
        raise NotFoundError("Project not found.")
    return project


def _authorize_project(
    current_user: User,
    action: str,
    project: Project,
    membership: ProjectMember | None,
) -> None:
    facts: dict[str, dict[str, object]] = {"project": project_facts(project)}
    if membership is not None:
        facts["membership"] = membership_facts(membership)
    authorize(build_context(current_user, action, "project", **facts))


def _authorize_member(
    current_user: User,
    action: str,
    project: Project,
    membership: ProjectMember | None,
    target_user_id: uuid.UUID | None = None,
) -> None:
    facts: dict[str, dict[str, object]] = {"project": project_facts(project)}
    if membership is not None:
        facts["membership"] = membership_facts(membership)
    if target_user_id is not None:
        facts["target"] = {"user_id": str(target_user_id)}
    authorize(build_context(current_user, action, "member", **facts))


def _to_member_read(member: ProjectMember, user: User) -> MemberRead:
    return MemberRead(
        project_id=member.project_id,
        user_id=member.user_id,
        joined_at=member.joined_at,
        user=UserRead.model_validate(user),
    )


# --------------------------------------------------------------------------- projects


def create_project(db: Session, current_user: User, data: ProjectCreate) -> Project:
    authorize(build_context(current_user, "project:create", "project"))

    project = Project(
        name=data.name,
        description=data.description,
        owner_id=current_user.id,
    )
    db.add(project)
    db.flush()

    # The owner is always a member. Member-based policies depend on this row.
    db.add(ProjectMember(project_id=project.id, user_id=current_user.id))
    db.commit()
    return _project_with_owner(db, project.id)


def list_projects(db: Session, current_user: User) -> list[Project]:
    authorize(build_context(current_user, "project:list", "project"))

    statement = (
        select(Project)
        .join(ProjectMember, ProjectMember.project_id == Project.id)
        .where(ProjectMember.user_id == current_user.id)
        .options(selectinload(Project.owner))
        .order_by(Project.created_at.desc())
    )
    return list(db.scalars(statement).all())


def get_project(db: Session, current_user: User, project_id: uuid.UUID) -> Project:
    project = _get_project(db, project_id)
    membership = _get_membership(db, project.id, current_user.id)
    _authorize_project(current_user, "project:read", project, membership)
    return _project_with_owner(db, project.id)


def update_project(
    db: Session, current_user: User, project_id: uuid.UUID, data: ProjectUpdate
) -> Project:
    project = _get_project(db, project_id)
    membership = _get_membership(db, project.id, current_user.id)
    _authorize_project(current_user, "project:update", project, membership)

    if "name" in data.model_fields_set and data.name is not None:
        project.name = data.name
    if "description" in data.model_fields_set and data.description is not None:
        project.description = data.description
    db.commit()
    return _project_with_owner(db, project.id)


def delete_project(db: Session, current_user: User, project_id: uuid.UUID) -> None:
    project = _get_project(db, project_id)
    membership = _get_membership(db, project.id, current_user.id)
    _authorize_project(current_user, "project:delete", project, membership)

    db.delete(project)
    db.commit()


# --------------------------------------------------------------------------- members


def list_members(db: Session, current_user: User, project_id: uuid.UUID) -> list[MemberRead]:
    project = _get_project(db, project_id)
    membership = _get_membership(db, project.id, current_user.id)
    _authorize_member(current_user, "member:list", project, membership)

    statement = (
        select(ProjectMember, User)
        .join(User, User.id == ProjectMember.user_id)
        .where(ProjectMember.project_id == project.id)
        .order_by(ProjectMember.joined_at.asc(), User.name.asc())
    )
    return [_to_member_read(member, user) for member, user in db.execute(statement).all()]


def add_member(
    db: Session, current_user: User, project_id: uuid.UUID, email: str
) -> MemberRead:
    project = _get_project(db, project_id)
    membership = _get_membership(db, project.id, current_user.id)
    _authorize_member(current_user, "member:add", project, membership)

    user = get_user_by_email(db, email)
    if user is None:
        raise NotFoundError("User not found.")
    if _get_membership(db, project.id, user.id) is not None:
        raise ConflictError("The user is already a member of this project.")

    member = ProjectMember(project_id=project.id, user_id=user.id)
    db.add(member)
    try:
        db.commit()
    except IntegrityError:
        # Covers a concurrent add of the same member.
        db.rollback()
        raise ConflictError("The user is already a member of this project.") from None
    db.refresh(member)
    return _to_member_read(member, user)


def remove_member(
    db: Session, current_user: User, project_id: uuid.UUID, target_user_id: uuid.UUID
) -> None:
    project = _get_project(db, project_id)
    membership = _get_membership(db, project.id, current_user.id)
    # Pass the path user ID as the target fact so the policy can decide even
    # before the user row is loaded (missing targets still fail closed).
    _authorize_member(
        current_user, "member:remove", project, membership, target_user_id=target_user_id
    )

    target_user = get_user_by_id(db, target_user_id)
    target_membership = _get_membership(db, project.id, target_user_id)
    if target_user is None or target_membership is None:
        raise NotFoundError("Member not found.")

    has_open_tasks = db.scalar(
        select(Task.id)
        .where(
            Task.project_id == project.id,
            Task.assignee_id == target_user_id,
            Task.status != TaskStatus.COMPLETED,
        )
        .limit(1)
    )
    if has_open_tasks is not None:
        raise ConflictError(
            "Cannot remove a member who is assigned to non-completed tasks."
        )

    db.delete(target_membership)
    db.commit()
