"""Project and member API tests: CRUD, visibility and membership rules."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import create_access_token
from app.models.project import ProjectMember
from app.models.task import Task, TaskStatus
from app.models.user import User
from tests.helpers import API_PREFIX, auth_cookie_header, create_user

PROJECTS = f"{API_PREFIX}/projects"


def auth_headers(user: User) -> dict[str, str]:
    return auth_cookie_header(create_access_token(user.id))


def create_project(
    client: TestClient,
    user: User,
    *,
    name: str = "Alpha",
    description: str = "First project",
) -> dict:
    response = client.post(
        PROJECTS,
        json={"name": name, "description": description},
        headers=auth_headers(user),
    )
    assert response.status_code == 201, response.text
    return response.json()


def add_member(client: TestClient, owner: User, project_id: str, email: str):
    return client.post(
        f"{PROJECTS}/{project_id}/members",
        json={"email": email},
        headers=auth_headers(owner),
    )


# --------------------------------------------------------------------------- create


def test_create_project_sets_owner_and_adds_owner_membership(
    client: TestClient, db_session: Session
) -> None:
    owner = create_user(db_session, email="owner@example.com", name="Owner")

    response = client.post(
        PROJECTS,
        json={"name": "  Alpha  ", "description": "  First project  "},
        headers=auth_headers(owner),
    )

    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "Alpha"
    assert body["description"] == "First project"
    assert body["owner_id"] == str(owner.id)
    assert body["owner"]["id"] == str(owner.id)
    assert body["owner"]["email"] == "owner@example.com"
    assert {"id", "created_at", "updated_at"} <= set(body)

    _ = body["created_at"], body["updated_at"]
    membership = db_session.get(ProjectMember, (uuid.UUID(body["id"]), owner.id))
    assert membership is not None


def test_create_project_requires_authentication(client: TestClient) -> None:
    response = client.post(PROJECTS, json={"name": "Alpha"})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "authentication_failed"


def test_create_project_validates_input(client: TestClient, db_session: Session) -> None:
    owner = create_user(db_session)

    for payload in (
        {"name": "   "},
        {"name": ""},
        {"name": "x" * 121},
        {"name": "Valid", "description": "x" * 2001},
        {},
    ):
        response = client.post(PROJECTS, json=payload, headers=auth_headers(owner))
        assert response.status_code == 422, payload
        assert response.json()["error"]["code"] == "validation_failed"


# --------------------------------------------------------------------------- list


def test_list_projects_returns_only_member_projects(
    client: TestClient, db_session: Session
) -> None:
    owner = create_user(db_session, email="owner@example.com", name="Owner")
    member = create_user(db_session, email="member@example.com", name="Member")
    outsider = create_user(db_session, email="outsider@example.com", name="Outsider")

    owner_project = create_project(client, owner, name="Owner Project")
    assert add_member(client, owner, owner_project["id"], member.email).status_code == 201
    outsider_project = create_project(client, outsider, name="Outsider Project")

    owner_list = client.get(PROJECTS, headers=auth_headers(owner))
    assert owner_list.status_code == 200
    assert [p["id"] for p in owner_list.json()] == [owner_project["id"]]

    member_list = client.get(PROJECTS, headers=auth_headers(member))
    assert member_list.status_code == 200
    assert [p["id"] for p in member_list.json()] == [owner_project["id"]]

    outsider_list = client.get(PROJECTS, headers=auth_headers(outsider))
    assert [p["id"] for p in outsider_list.json()] == [outsider_project["id"]]


def test_list_projects_requires_authentication(client: TestClient) -> None:
    assert client.get(PROJECTS).status_code == 401


# --------------------------------------------------------------------------- read


def test_get_project_allows_members_and_denies_outsiders(
    client: TestClient, db_session: Session
) -> None:
    owner = create_user(db_session, email="owner@example.com", name="Owner")
    member = create_user(db_session, email="member@example.com", name="Member")
    outsider = create_user(db_session, email="outsider@example.com", name="Outsider")
    project = create_project(client, owner)
    assert add_member(client, owner, project["id"], member.email).status_code == 201

    for user in (owner, member):
        response = client.get(f"{PROJECTS}/{project['id']}", headers=auth_headers(user))
        assert response.status_code == 200
        assert response.json()["name"] == "Alpha"

    denied = client.get(f"{PROJECTS}/{project['id']}", headers=auth_headers(outsider))
    assert denied.status_code == 403
    body = denied.json()
    assert body["error"]["code"] == "permission_denied"
    assert body["error"]["message"] == "You are not allowed to perform this action."
    assert "request_id" in body


def test_get_unknown_project_returns_404(client: TestClient, db_session: Session) -> None:
    user = create_user(db_session)
    response = client.get(f"{PROJECTS}/{uuid.uuid4()}", headers=auth_headers(user))
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_get_project_requires_authentication(client: TestClient) -> None:
    assert client.get(f"{PROJECTS}/{uuid.uuid4()}").status_code == 401


# --------------------------------------------------------------------------- update


def test_update_project_owner_only(client: TestClient, db_session: Session) -> None:
    owner = create_user(db_session, email="owner@example.com", name="Owner")
    member = create_user(db_session, email="member@example.com", name="Member")
    outsider = create_user(db_session, email="outsider@example.com", name="Outsider")
    project = create_project(client, owner)
    assert add_member(client, owner, project["id"], member.email).status_code == 201

    updated = client.patch(
        f"{PROJECTS}/{project['id']}",
        json={"name": "Renamed", "description": "Updated"},
        headers=auth_headers(owner),
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "Renamed"
    assert updated.json()["description"] == "Updated"

    # Partial update keeps the other field.
    partial = client.patch(
        f"{PROJECTS}/{project['id']}",
        json={"description": "Only description"},
        headers=auth_headers(owner),
    )
    assert partial.status_code == 200
    assert partial.json()["name"] == "Renamed"
    assert partial.json()["description"] == "Only description"

    for user in (member, outsider):
        denied = client.patch(
            f"{PROJECTS}/{project['id']}",
            json={"name": "Hacked"},
            headers=auth_headers(user),
        )
        assert denied.status_code == 403
        assert denied.json()["error"]["code"] == "permission_denied"


def test_update_project_validates_payload(client: TestClient, db_session: Session) -> None:
    owner = create_user(db_session)
    project = create_project(client, owner)

    for payload in ({}, {"name": None}, {"name": "   "}, {"name": "x" * 121}):
        response = client.patch(
            f"{PROJECTS}/{project['id']}", json=payload, headers=auth_headers(owner)
        )
        assert response.status_code == 422, payload
        assert response.json()["error"]["code"] == "validation_failed"


def test_update_unknown_project_returns_404(client: TestClient, db_session: Session) -> None:
    user = create_user(db_session)
    response = client.patch(
        f"{PROJECTS}/{uuid.uuid4()}", json={"name": "X"}, headers=auth_headers(user)
    )
    assert response.status_code == 404


# --------------------------------------------------------------------------- delete


def test_delete_project_owner_only_and_cascades(
    client: TestClient, db_session: Session
) -> None:
    owner = create_user(db_session, email="owner@example.com", name="Owner")
    member = create_user(db_session, email="member@example.com", name="Member")
    outsider = create_user(db_session, email="outsider@example.com", name="Outsider")
    project = create_project(client, owner)
    assert add_member(client, owner, project["id"], member.email).status_code == 201
    project_id = uuid.UUID(project["id"])

    for user in (member, outsider):
        denied = client.delete(f"{PROJECTS}/{project_id}", headers=auth_headers(user))
        assert denied.status_code == 403
        assert denied.json()["error"]["code"] == "permission_denied"

    response = client.delete(f"{PROJECTS}/{project_id}", headers=auth_headers(owner))
    assert response.status_code == 204
    assert response.content == b""

    assert client.get(f"{PROJECTS}/{project_id}", headers=auth_headers(owner)).status_code == 404
    assert db_session.get(ProjectMember, (project_id, owner.id)) is None
    assert db_session.get(ProjectMember, (project_id, member.id)) is None


def test_delete_unknown_project_returns_404(client: TestClient, db_session: Session) -> None:
    user = create_user(db_session)
    response = client.delete(f"{PROJECTS}/{uuid.uuid4()}", headers=auth_headers(user))
    assert response.status_code == 404


# --------------------------------------------------------------------------- members: add/list


def test_add_member_owner_only(client: TestClient, db_session: Session) -> None:
    owner = create_user(db_session, email="owner@example.com", name="Owner")
    member = create_user(db_session, email="member@example.com", name="Member")
    outsider = create_user(db_session, email="outsider@example.com", name="Outsider")
    new_user = create_user(db_session, email="new@example.com", name="New User")
    project = create_project(client, owner)
    assert add_member(client, owner, project["id"], member.email).status_code == 201

    for user in (member, outsider):
        denied = add_member(client, user, project["id"], new_user.email)
        assert denied.status_code == 403
        assert denied.json()["error"]["code"] == "permission_denied"

    added = add_member(client, owner, project["id"], "NEW@Example.COM")
    assert added.status_code == 201
    body = added.json()
    assert body["project_id"] == project["id"]
    assert body["user_id"] == str(new_user.id)
    assert body["user"]["email"] == "new@example.com"
    assert body["joined_at"]


def test_add_member_conflicts_and_unknown_user(client: TestClient, db_session: Session) -> None:
    owner = create_user(db_session, email="owner@example.com", name="Owner")
    member = create_user(db_session, email="member@example.com", name="Member")
    project = create_project(client, owner)

    first = add_member(client, owner, project["id"], member.email)
    assert first.status_code == 201
    duplicate = add_member(client, owner, project["id"], member.email)
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "conflict"

    unknown = add_member(client, owner, project["id"], "nobody@example.com")
    assert unknown.status_code == 404
    assert unknown.json()["error"]["code"] == "not_found"

    invalid = add_member(client, owner, project["id"], "not-an-email")
    assert invalid.status_code == 422


def test_member_routes_unknown_project_returns_404(
    client: TestClient, db_session: Session
) -> None:
    owner = create_user(db_session, email="owner@example.com", name="Owner")
    member = create_user(db_session, email="member@example.com", name="Member")
    missing = uuid.uuid4()

    assert client.get(
        f"{PROJECTS}/{missing}/members", headers=auth_headers(owner)
    ).status_code == 404
    assert add_member(client, owner, str(missing), member.email).status_code == 404
    assert client.delete(
        f"{PROJECTS}/{missing}/members/{member.id}", headers=auth_headers(owner)
    ).status_code == 404


def test_list_members_members_only(client: TestClient, db_session: Session) -> None:
    owner = create_user(db_session, email="owner@example.com", name="Owner")
    member = create_user(db_session, email="member@example.com", name="Member")
    outsider = create_user(db_session, email="outsider@example.com", name="Outsider")
    project = create_project(client, owner)
    assert add_member(client, owner, project["id"], member.email).status_code == 201

    for user in (owner, member):
        response = client.get(
            f"{PROJECTS}/{project['id']}/members", headers=auth_headers(user)
        )
        assert response.status_code == 200
        members = response.json()
        assert {entry["user_id"] for entry in members} == {str(owner.id), str(member.id)}

    denied = client.get(
        f"{PROJECTS}/{project['id']}/members", headers=auth_headers(outsider)
    )
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "permission_denied"


# --------------------------------------------------------------------------- members: remove


def test_remove_member_owner_only(client: TestClient, db_session: Session) -> None:
    owner = create_user(db_session, email="owner@example.com", name="Owner")
    member = create_user(db_session, email="member@example.com", name="Member")
    other = create_user(db_session, email="other@example.com", name="Other")
    outsider = create_user(db_session, email="outsider@example.com", name="Outsider")
    project = create_project(client, owner)
    assert add_member(client, owner, project["id"], member.email).status_code == 201
    assert add_member(client, owner, project["id"], other.email).status_code == 201
    project_id = uuid.UUID(project["id"])

    # A member cannot remove another member or the owner.
    member_attempt = client.delete(
        f"{PROJECTS}/{project_id}/members/{other.id}", headers=auth_headers(member)
    )
    assert member_attempt.status_code == 403
    member_removes_owner = client.delete(
        f"{PROJECTS}/{project_id}/members/{owner.id}", headers=auth_headers(member)
    )
    assert member_removes_owner.status_code == 403

    # The owner cannot be removed, even by themselves.
    owner_self = client.delete(
        f"{PROJECTS}/{project_id}/members/{owner.id}", headers=auth_headers(owner)
    )
    assert owner_self.status_code == 403
    assert owner_self.json()["error"]["code"] == "permission_denied"

    # Outsiders are denied.
    outsider_attempt = client.delete(
        f"{PROJECTS}/{project_id}/members/{member.id}", headers=auth_headers(outsider)
    )
    assert outsider_attempt.status_code == 403

    # Owner removes a member.
    removed = client.delete(
        f"{PROJECTS}/{project_id}/members/{member.id}", headers=auth_headers(owner)
    )
    assert removed.status_code == 204
    assert removed.content == b""
    assert db_session.get(ProjectMember, (project_id, member.id)) is None

    # The removed member no longer has access.
    assert (
        client.get(f"{PROJECTS}/{project_id}", headers=auth_headers(member)).status_code
        == 403
    )
    # The owner is still a member.
    assert db_session.get(ProjectMember, (project_id, owner.id)) is not None


def test_remove_member_not_found(client: TestClient, db_session: Session) -> None:
    owner = create_user(db_session, email="owner@example.com", name="Owner")
    non_member = create_user(db_session, email="nonmember@example.com", name="Non Member")
    project = create_project(client, owner)

    not_member = client.delete(
        f"{PROJECTS}/{project['id']}/members/{non_member.id}", headers=auth_headers(owner)
    )
    assert not_member.status_code == 404
    assert not_member.json()["error"]["code"] == "not_found"

    unknown = client.delete(
        f"{PROJECTS}/{project['id']}/members/{uuid.uuid4()}", headers=auth_headers(owner)
    )
    assert unknown.status_code == 404


def test_remove_member_with_open_assigned_task_returns_409(
    client: TestClient, db_session: Session
) -> None:
    owner = create_user(db_session, email="owner@example.com", name="Owner")
    member = create_user(db_session, email="member@example.com", name="Member")
    project = create_project(client, owner)
    assert add_member(client, owner, project["id"], member.email).status_code == 201
    project_id = uuid.UUID(project["id"])

    task = Task(
        project_id=project_id,
        title="Open task",
        creator_id=owner.id,
        assignee_id=member.id,
        status=TaskStatus.IN_PROGRESS,
    )
    db_session.add(task)
    db_session.commit()

    blocked = client.delete(
        f"{PROJECTS}/{project_id}/members/{member.id}", headers=auth_headers(owner)
    )
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "conflict"
    assert db_session.get(ProjectMember, (project_id, member.id)) is not None

    # After the task completes, removal is allowed.
    task.status = TaskStatus.COMPLETED
    task.completed_at = datetime.now(timezone.utc)
    db_session.commit()

    removed = client.delete(
        f"{PROJECTS}/{project_id}/members/{member.id}", headers=auth_headers(owner)
    )
    assert removed.status_code == 204
    assert db_session.get(ProjectMember, (project_id, member.id)) is None
