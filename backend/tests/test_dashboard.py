"""Dashboard API tests: auth, scoping to member projects, active counts."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import create_access_token
from app.models.user import User
from tests.helpers import API_PREFIX, auth_cookie_header, create_user

PROJECTS = f"{API_PREFIX}/projects"
TASKS = f"{API_PREFIX}/tasks"
DASHBOARD = f"{API_PREFIX}/dashboard"


def auth_headers(user: User) -> dict[str, str]:
    return auth_cookie_header(create_access_token(user.id))


def create_project(client: TestClient, owner: User, name: str = "Alpha") -> dict:
    response = client.post(
        PROJECTS,
        json={"name": name, "description": "Project description"},
        headers=auth_headers(owner),
    )
    assert response.status_code == 201, response.text
    return response.json()


def add_member(client: TestClient, owner: User, project_id: str, user: User) -> None:
    response = client.post(
        f"{PROJECTS}/{project_id}/members",
        json={"email": user.email},
        headers=auth_headers(owner),
    )
    assert response.status_code == 201, response.text


def create_task(
    client: TestClient,
    user: User,
    project_id: str,
    *,
    title: str = "Task",
    assignee_id: str | None = None,
) -> dict:
    response = client.post(
        f"{PROJECTS}/{project_id}/tasks",
        json={
            "title": title,
            "description": "Task details",
            "assignee_id": assignee_id,
            "due_date": "2026-12-31",
        },
        headers=auth_headers(user),
    )
    assert response.status_code == 201, response.text
    return response.json()


def transition(client: TestClient, user: User, task_id: str, status: str) -> dict:
    response = client.patch(
        f"{TASKS}/{task_id}/status",
        json={"status": status},
        headers=auth_headers(user),
    )
    assert response.status_code == 200, response.text
    return response.json()


def get_dashboard(client: TestClient, user: User) -> dict:
    response = client.get(DASHBOARD, headers=auth_headers(user))
    assert response.status_code == 200, response.text
    return response.json()


def test_dashboard_requires_authentication(client: TestClient) -> None:
    response = client.get(DASHBOARD)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "authentication_failed"


def test_dashboard_is_zero_for_new_user(client: TestClient, db_session: Session) -> None:
    user = create_user(db_session, email="new@example.com", name="New User")

    assert get_dashboard(client, user) == {
        "total_projects": 0,
        "active_projects": 0,
        "total_tasks": 0,
        "completed_tasks": 0,
        "pending_tasks": 0,
    }


def test_dashboard_counts_only_member_projects(
    client: TestClient, db_session: Session
) -> None:
    owner = create_user(db_session, email="owner@example.com", name="Owner")
    member = create_user(db_session, email="member@example.com", name="Member")
    outsider = create_user(db_session, email="outsider@example.com", name="Outsider")

    # Shared project: one open task and one completed task -> active.
    shared = create_project(client, owner, "Shared")
    add_member(client, owner, shared["id"], member)
    shared_open = create_task(client, owner, shared["id"], title="Open", assignee_id=str(member.id))
    _ = shared_open
    shared_done = create_task(
        client, owner, shared["id"], title="Done", assignee_id=str(member.id)
    )
    assert transition(client, owner, shared_done["id"], "completed")["status"] == "completed"

    # Project with only a completed task -> not active.
    done_only = create_project(client, owner, "Done Only")
    done_task = create_task(
        client, owner, done_only["id"], title="Finished", assignee_id=str(owner.id)
    )
    assert transition(client, owner, done_task["id"], "completed")["status"] == "completed"

    # Empty project -> not active.
    create_project(client, owner, "Empty")

    # Project owned by an outsider with an open task -> never visible to owner/member.
    outsider_project = create_project(client, outsider, "Outsider Project")
    outsider_open = create_task(
        client, outsider, outsider_project["id"], title="Outsider Task"
    )
    _ = outsider_open

    # The owner is a member of three projects. The added member is a member
    # only of the shared project, so the other owner projects do not count.
    assert get_dashboard(client, owner) == {
        "total_projects": 3,
        "active_projects": 1,
        "total_tasks": 3,
        "completed_tasks": 2,
        "pending_tasks": 1,
    }
    assert get_dashboard(client, member) == {
        "total_projects": 1,
        "active_projects": 1,
        "total_tasks": 2,
        "completed_tasks": 1,
        "pending_tasks": 1,
    }
    assert get_dashboard(client, outsider) == {
        "total_projects": 1,
        "active_projects": 1,
        "total_tasks": 1,
        "completed_tasks": 0,
        "pending_tasks": 1,
    }


def test_dashboard_updates_after_completion_and_member_removal(
    client: TestClient, db_session: Session
) -> None:
    owner = create_user(db_session, email="owner@example.com", name="Owner")
    member = create_user(db_session, email="member@example.com", name="Member")
    project = create_project(client, owner)
    add_member(client, owner, project["id"], member)
    task = create_task(client, owner, project["id"], assignee_id=str(member.id))

    assert get_dashboard(client, member) == {
        "total_projects": 1,
        "active_projects": 1,
        "total_tasks": 1,
        "completed_tasks": 0,
        "pending_tasks": 1,
    }

    transition(client, member, task["id"], "completed")
    assert get_dashboard(client, member) == {
        "total_projects": 1,
        "active_projects": 0,
        "total_tasks": 1,
        "completed_tasks": 1,
        "pending_tasks": 0,
    }

    # Removing the member also removes the project from their dashboard.
    removed = client.delete(
        f"{PROJECTS}/{project['id']}/members/{member.id}", headers=auth_headers(owner)
    )
    assert removed.status_code == 204
    assert get_dashboard(client, member) == {
        "total_projects": 0,
        "active_projects": 0,
        "total_tasks": 0,
        "completed_tasks": 0,
        "pending_tasks": 0,
    }

    # The owner keeps the counts. Reopening the task makes the project active again.
    assert get_dashboard(client, owner) == {
        "total_projects": 1,
        "active_projects": 0,
        "total_tasks": 1,
        "completed_tasks": 1,
        "pending_tasks": 0,
    }
    reopened = transition(client, owner, task["id"], "todo")
    assert reopened["status"] == "todo"
    assert reopened["completed_at"] is None
    assert get_dashboard(client, owner) == {
        "total_projects": 1,
        "active_projects": 1,
        "total_tasks": 1,
        "completed_tasks": 0,
        "pending_tasks": 1,
    }
