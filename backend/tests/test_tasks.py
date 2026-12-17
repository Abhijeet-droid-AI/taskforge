"""Task API tests: CRUD, search, filters, pagination, policies and transitions."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import create_access_token
from app.models.project import ProjectMember
from app.models.user import User
from tests.helpers import API_PREFIX, auth_cookie_header, create_user

PROJECTS = f"{API_PREFIX}/projects"
TASKS = f"{API_PREFIX}/tasks"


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


def task_payload(**overrides) -> dict:
    payload = {
        "title": "Build login page",
        "description": "Add the form and validation.",
        "priority": "medium",
        "due_date": "2026-12-31",
    }
    payload.update(overrides)
    return payload


def create_task(
    client: TestClient,
    user: User,
    project_id: str,
    *,
    expected_status: int = 201,
    **overrides,
) -> dict:
    response = client.post(
        f"{PROJECTS}/{project_id}/tasks",
        json=task_payload(**overrides),
        headers=auth_headers(user),
    )
    assert response.status_code == expected_status, response.text
    return response.json()


def transition(client: TestClient, user: User, task_id: str, status: str):
    return client.patch(
        f"{TASKS}/{task_id}/status",
        json={"status": status},
        headers=auth_headers(user),
    )


# --------------------------------------------------------------------------- create


def test_create_task_defaults_and_relations(client: TestClient, db_session: Session) -> None:
    owner = create_user(db_session, email="owner@example.com", name="Owner")
    member = create_user(db_session, email="member@example.com", name="Member")
    project = create_project(client, owner)
    add_member(client, owner, project["id"], member)

    response = client.post(
        f"{PROJECTS}/{project['id']}/tasks",
        json={"title": "  First task  ", "assignee_id": str(member.id)},
        headers=auth_headers(member),
    )

    assert response.status_code == 201
    body = response.json()
    assert body["project_id"] == project["id"]
    assert body["title"] == "First task"
    assert body["description"] == ""
    assert body["priority"] == "medium"
    assert body["status"] == "todo"
    assert body["due_date"] is None
    assert body["completed_at"] is None
    assert body["creator_id"] == str(member.id)
    assert body["creator"]["id"] == str(member.id)
    assert body["assignee_id"] == str(member.id)
    assert body["assignee"]["email"] == "member@example.com"
    assert {"id", "created_at", "updated_at"} <= set(body)


def test_create_task_validates_input(client: TestClient, db_session: Session) -> None:
    owner = create_user(db_session, email="owner@example.com", name="Owner")
    outsider = create_user(db_session, email="outsider@example.com", name="Outsider")
    project = create_project(client, owner)

    bad_payloads = [
        {},
        {"title": ""},
        {"title": "   "},
        {"title": "x" * 201},
        {"title": "Valid", "description": "x" * 5001},
        {"title": "Valid", "priority": "urgent"},
        {"title": "Valid", "due_date": "not-a-date"},
    ]
    for payload in bad_payloads:
        response = client.post(
            f"{PROJECTS}/{project['id']}/tasks",
            json=payload,
            headers=auth_headers(owner),
        )
        assert response.status_code == 422, payload
        assert response.json()["error"]["code"] == "validation_failed"

    # Assignees must be members of the project.
    for assignee_id in (str(outsider.id), str(uuid.uuid4())):
        response = client.post(
            f"{PROJECTS}/{project['id']}/tasks",
            json={"title": "Valid", "assignee_id": assignee_id},
            headers=auth_headers(owner),
        )
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "validation_failed"

    assert client.post(
        f"{PROJECTS}/{project['id']}/tasks", json={"title": "Valid"}
    ).status_code == 401

    assert client.post(
        f"{PROJECTS}/{uuid.uuid4()}/tasks",
        json={"title": "Valid"},
        headers=auth_headers(owner),
    ).status_code == 404


def test_outsider_cannot_create_task(client: TestClient, db_session: Session) -> None:
    owner = create_user(db_session, email="owner@example.com", name="Owner")
    outsider = create_user(db_session, email="outsider@example.com", name="Outsider")
    project = create_project(client, owner)

    response = client.post(
        f"{PROJECTS}/{project['id']}/tasks",
        json={"title": "Intruder task"},
        headers=auth_headers(outsider),
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "permission_denied"


# --------------------------------------------------------------------------- list/search/filter/pagination


def _build_task_set(client: TestClient, db_session: Session):
    owner = create_user(db_session, email="owner@example.com", name="Owner")
    member = create_user(db_session, email="member@example.com", name="Member")
    outsider = create_user(db_session, email="outsider@example.com", name="Outsider")
    project = create_project(client, owner)
    add_member(client, owner, project["id"], member)

    todo_low = create_task(
        client,
        owner,
        project["id"],
        title="Fix login bug",
        description="Auth issue",
        priority="low",
        assignee_id=str(member.id),
    )
    in_progress_high = create_task(
        client,
        owner,
        project["id"],
        title="Write docs",
        description="Update README",
        priority="high",
    )
    assert transition(client, owner, in_progress_high["id"], "in_progress").status_code == 200

    completed = create_task(
        client,
        owner,
        project["id"],
        title="Deploy 100% service",
        description="Release to production",
        priority="medium",
        assignee_id=str(member.id),
    )
    assert transition(client, owner, completed["id"], "completed").status_code == 200

    return owner, member, outsider, project, todo_low, in_progress_high, completed


def test_list_tasks_filters_search_and_pagination(
    client: TestClient, db_session: Session
) -> None:
    owner, member, outsider, project, todo_low, in_progress_high, completed = _build_task_set(
        client, db_session
    )
    url = f"{PROJECTS}/{project['id']}/tasks"

    all_tasks = client.get(url, headers=auth_headers(member))
    assert all_tasks.status_code == 200
    body = all_tasks.json()
    assert body["total"] == 3
    assert body["page"] == 1
    assert body["page_size"] == 20
    assert body["pages"] == 1
    assert {item["id"] for item in body["items"]} == {
        todo_low["id"],
        in_progress_high["id"],
        completed["id"],
    }

    # Pagination.
    page_one = client.get(url, params={"page": 1, "page_size": 2}, headers=auth_headers(member)).json()
    page_two = client.get(url, params={"page": 2, "page_size": 2}, headers=auth_headers(member)).json()
    assert page_one["total"] == 3
    assert page_one["pages"] == 2
    assert len(page_one["items"]) == 2
    assert len(page_two["items"]) == 1
    assert {item["id"] for item in page_one["items"]} | {
        item["id"] for item in page_two["items"]
    } == {todo_low["id"], in_progress_high["id"], completed["id"]}
    beyond = client.get(url, params={"page": 5, "page_size": 2}, headers=auth_headers(member)).json()
    assert beyond["items"] == []
    assert beyond["total"] == 3

    # Search in title and description, case-insensitive.
    by_title = client.get(url, params={"search": "LOGIN"}, headers=auth_headers(member)).json()
    assert [item["id"] for item in by_title["items"]] == [todo_low["id"]]
    by_description = client.get(url, params={"search": "readme"}, headers=auth_headers(member)).json()
    assert [item["id"] for item in by_description["items"]] == [in_progress_high["id"]]
    # '%' is a literal character, not a wildcard.
    by_percent = client.get(url, params={"search": "100%"}, headers=auth_headers(member)).json()
    assert [item["id"] for item in by_percent["items"]] == [completed["id"]]

    # Filters.
    by_status = client.get(url, params={"status": "in_progress"}, headers=auth_headers(member)).json()
    assert [item["id"] for item in by_status["items"]] == [in_progress_high["id"]]
    by_priority = client.get(url, params={"priority": "low"}, headers=auth_headers(member)).json()
    assert [item["id"] for item in by_priority["items"]] == [todo_low["id"]]
    by_assignee = client.get(
        url, params={"assignee_id": str(member.id)}, headers=auth_headers(member)
    ).json()
    assert {item["id"] for item in by_assignee["items"]} == {todo_low["id"], completed["id"]}

    combined = client.get(
        url,
        params={"status": "completed", "priority": "medium", "search": "deploy"},
        headers=auth_headers(member),
    ).json()
    assert combined["total"] == 1
    assert combined["items"][0]["id"] == completed["id"]

    # Empty result shape is stable.
    empty = client.get(url, params={"search": "no-such-task"}, headers=auth_headers(member)).json()
    assert empty == {"items": [], "total": 0, "page": 1, "page_size": 20, "pages": 0}


def test_list_tasks_validates_query_and_access(client: TestClient, db_session: Session) -> None:
    owner = create_user(db_session, email="owner@example.com", name="Owner")
    outsider = create_user(db_session, email="outsider@example.com", name="Outsider")
    project = create_project(client, owner)
    url = f"{PROJECTS}/{project['id']}/tasks"

    for params in (
        {"page": 0},
        {"page": -1},
        {"page_size": 0},
        {"page_size": 101},
        {"status": "urgent"},
        {"priority": "critical"},
    ):
        response = client.get(url, params=params, headers=auth_headers(owner))
        assert response.status_code == 422, params
        assert response.json()["error"]["code"] == "validation_failed"

    denied = client.get(url, headers=auth_headers(outsider))
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "permission_denied"
    assert client.get(url).status_code == 401
    assert (
        client.get(f"{PROJECTS}/{uuid.uuid4()}/tasks", headers=auth_headers(owner)).status_code
        == 404
    )


# --------------------------------------------------------------------------- read


def test_get_task_members_only(client: TestClient, db_session: Session) -> None:
    owner = create_user(db_session, email="owner@example.com", name="Owner")
    member = create_user(db_session, email="member@example.com", name="Member")
    outsider = create_user(db_session, email="outsider@example.com", name="Outsider")
    project = create_project(client, owner)
    add_member(client, owner, project["id"], member)
    task = create_task(client, owner, project["id"], assignee_id=str(member.id))

    for user in (owner, member):
        response = client.get(f"{TASKS}/{task['id']}", headers=auth_headers(user))
        assert response.status_code == 200
        assert response.json()["title"] == task["title"]

    denied = client.get(f"{TASKS}/{task['id']}", headers=auth_headers(outsider))
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "permission_denied"

    assert client.get(f"{TASKS}/{uuid.uuid4()}", headers=auth_headers(owner)).status_code == 404
    assert client.get(f"{TASKS}/{task['id']}").status_code == 401


# --------------------------------------------------------------------------- update


def test_update_task_creator_or_assignee_only(
    client: TestClient, db_session: Session
) -> None:
    owner = create_user(db_session, email="owner@example.com", name="Owner")
    creator = create_user(db_session, email="creator@example.com", name="Creator")
    assignee = create_user(db_session, email="assignee@example.com", name="Assignee")
    other_member = create_user(db_session, email="other@example.com", name="Other")
    outsider = create_user(db_session, email="outsider@example.com", name="Outsider")
    project = create_project(client, owner)
    for user in (creator, assignee, other_member):
        add_member(client, owner, project["id"], user)

    task = create_task(
        client,
        creator,
        project["id"],
        title="Original",
        description="Original description",
        assignee_id=str(assignee.id),
    )
    url = f"{TASKS}/{task['id']}"

    # Creator can update.
    by_creator = client.patch(
        url, json={"title": "Renamed by creator"}, headers=auth_headers(creator)
    )
    assert by_creator.status_code == 200
    assert by_creator.json()["title"] == "Renamed by creator"

    # Assignee can update.
    by_assignee = client.patch(
        url,
        json={"priority": "high", "due_date": "2027-01-15"},
        headers=auth_headers(assignee),
    )
    assert by_assignee.status_code == 200
    assert by_assignee.json()["priority"] == "high"
    assert by_assignee.json()["due_date"] == "2027-01-15"

    # The owner is neither creator nor assignee, so update is denied.
    for user in (owner, other_member, outsider):
        denied = client.patch(url, json={"title": "Hacked"}, headers=auth_headers(user))
        assert denied.status_code == 403, user.email
        assert denied.json()["error"]["code"] == "permission_denied"

    # Moving the assignment changes who may edit.
    reassigned = client.patch(
        url, json={"assignee_id": str(other_member.id)}, headers=auth_headers(creator)
    )
    assert reassigned.status_code == 200
    assert reassigned.json()["assignee_id"] == str(other_member.id)
    assert client.patch(
        url, json={"title": "Old assignee edit"}, headers=auth_headers(assignee)
    ).status_code == 403
    assert client.patch(
        url, json={"title": "New assignee edit"}, headers=auth_headers(other_member)
    ).status_code == 200

    # Unassign and clear the due date with explicit null.
    cleared = client.patch(
        url,
        json={"assignee_id": None, "due_date": None, "description": "Cleared details"},
        headers=auth_headers(creator),
    )
    assert cleared.status_code == 200
    assert cleared.json()["assignee_id"] is None
    assert cleared.json()["assignee"] is None
    assert cleared.json()["due_date"] is None
    assert cleared.json()["description"] == "Cleared details"


def test_update_task_validates_input(client: TestClient, db_session: Session) -> None:
    owner = create_user(db_session, email="owner@example.com", name="Owner")
    outsider = create_user(db_session, email="outsider@example.com", name="Outsider")
    project = create_project(client, owner)
    task = create_task(client, owner, project["id"])
    url = f"{TASKS}/{task['id']}"

    for payload in (
        {},
        {"title": None},
        {"description": None},
        {"priority": None},
        {"title": ""},
        {"title": "   "},
        {"title": "x" * 201},
        {"priority": "urgent"},
        {"due_date": "not-a-date"},
        {"assignee_id": str(outsider.id)},
        {"assignee_id": str(uuid.uuid4())},
    ):
        response = client.patch(url, json=payload, headers=auth_headers(owner))
        assert response.status_code == 422, payload
        assert response.json()["error"]["code"] == "validation_failed"

    assert client.patch(
        f"{TASKS}/{uuid.uuid4()}", json={"title": "X"}, headers=auth_headers(owner)
    ).status_code == 404


def test_update_completed_task_keeps_completion_fields(
    client: TestClient, db_session: Session
) -> None:
    owner = create_user(db_session, email="owner@example.com", name="Owner")
    member = create_user(db_session, email="member@example.com", name="Member")
    project = create_project(client, owner)
    add_member(client, owner, project["id"], member)
    task = create_task(
        client, owner, project["id"], description="Complete task", assignee_id=str(member.id)
    )
    assert transition(client, owner, task["id"], "completed").status_code == 200
    url = f"{TASKS}/{task['id']}"

    for payload in (
        {"description": ""},
        {"due_date": None},
        {"assignee_id": None},
    ):
        response = client.patch(url, json=payload, headers=auth_headers(owner))
        assert response.status_code == 422, payload
        assert response.json()["error"]["code"] == "validation_failed"

    # Other fields can still be edited.
    renamed = client.patch(url, json={"title": "Edited title"}, headers=auth_headers(owner))
    assert renamed.status_code == 200
    assert renamed.json()["title"] == "Edited title"
    assert renamed.json()["status"] == "completed"


# --------------------------------------------------------------------------- transitions


def test_status_transitions_and_completed_at(client: TestClient, db_session: Session) -> None:
    owner = create_user(db_session, email="owner@example.com", name="Owner")
    member = create_user(db_session, email="member@example.com", name="Member")
    outsider = create_user(db_session, email="outsider@example.com", name="Outsider")
    project = create_project(client, owner)
    add_member(client, owner, project["id"], member)
    task = create_task(
        client,
        member,
        project["id"],
        description="Has all details",
        assignee_id=str(member.id),
        due_date="2026-12-31",
    )

    to_progress = transition(client, member, task["id"], "in_progress")
    assert to_progress.status_code == 200
    assert to_progress.json()["status"] == "in_progress"
    assert to_progress.json()["completed_at"] is None

    back_to_todo = transition(client, member, task["id"], "todo")
    assert back_to_todo.status_code == 200
    assert back_to_todo.json()["status"] == "todo"
    assert back_to_todo.json()["completed_at"] is None

    completed = transition(client, member, task["id"], "completed")
    assert completed.status_code == 200
    assert completed.json()["status"] == "completed"
    assert completed.json()["completed_at"] is not None

    # Completed tasks can only move back to Todo.
    for target in ("in_progress", "completed"):
        invalid = transition(client, member, task["id"], target)
        assert invalid.status_code == 409, target
        assert invalid.json()["error"]["code"] == "conflict"

    reopened = transition(client, member, task["id"], "todo")
    assert reopened.status_code == 200
    assert reopened.json()["status"] == "todo"
    assert reopened.json()["completed_at"] is None

    # Repeated or backwards transitions are conflicts too.
    in_progress = transition(client, member, task["id"], "in_progress")
    assert in_progress.status_code == 200
    assert transition(client, member, task["id"], "in_progress").status_code == 409
    assert transition(client, member, task["id"], "todo").status_code == 200
    assert transition(client, member, task["id"], "todo").status_code == 409

    invalid_value = transition(client, member, task["id"], "done")
    assert invalid_value.status_code == 422
    assert invalid_value.json()["error"]["code"] == "validation_failed"

    denied = transition(client, outsider, task["id"], "in_progress")
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "permission_denied"

    assert transition(client, member, str(uuid.uuid4()), "in_progress").status_code == 404
    assert client.patch(
        f"{TASKS}/{task['id']}/status", json={"status": "in_progress"}
    ).status_code == 401


def test_complete_requires_assignee_description_and_due_date(
    client: TestClient, db_session: Session
) -> None:
    owner = create_user(db_session, email="owner@example.com", name="Owner")
    member = create_user(db_session, email="member@example.com", name="Member")
    project = create_project(client, owner)
    add_member(client, owner, project["id"], member)

    incomplete_payloads = [
        task_payload(assignee_id=None),
        task_payload(assignee_id=str(member.id), description=""),
        task_payload(assignee_id=str(member.id), description="   "),
        task_payload(assignee_id=str(member.id), due_date=None),
    ]
    for payload in incomplete_payloads:
        task = create_task(client, owner, project["id"], **payload)
        response = transition(client, owner, task["id"], "completed")
        assert response.status_code == 422, payload
        body = response.json()
        assert body["error"]["code"] == "validation_failed"
        assert "assignee" in body["error"]["message"]
        # The task stays in Todo.
        current = client.get(f"{TASKS}/{task['id']}", headers=auth_headers(owner)).json()
        assert current["status"] == "todo"
        assert current["completed_at"] is None


def test_complete_requires_assignee_to_be_project_member(
    client: TestClient, db_session: Session
) -> None:
    owner = create_user(db_session, email="owner@example.com", name="Owner")
    member = create_user(db_session, email="member@example.com", name="Member")
    project = create_project(client, owner)
    add_member(client, owner, project["id"], member)
    task = create_task(
        client, owner, project["id"], description="All details", assignee_id=str(member.id)
    )

    # Edge case: remove the membership row directly so the task points at a non-member.
    db_session.delete(db_session.get(ProjectMember, (uuid.UUID(project["id"]), member.id)))
    db_session.commit()

    response = transition(client, owner, task["id"], "completed")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_failed"
    assert "assignee" in response.json()["error"]["message"]


def test_any_project_member_can_complete_a_ready_task(
    client: TestClient, db_session: Session
) -> None:
    owner = create_user(db_session, email="owner@example.com", name="Owner")
    creator = create_user(db_session, email="creator@example.com", name="Creator")
    other_member = create_user(db_session, email="other@example.com", name="Other")
    project = create_project(client, owner)
    add_member(client, owner, project["id"], creator)
    add_member(client, owner, project["id"], other_member)
    task = create_task(
        client, creator, project["id"], description="Ready", assignee_id=str(creator.id)
    )

    response = transition(client, other_member, task["id"], "completed")
    assert response.status_code == 200
    assert response.json()["status"] == "completed"
    assert response.json()["completed_at"] is not None


# --------------------------------------------------------------------------- delete


def test_delete_task_owner_and_todo_only(client: TestClient, db_session: Session) -> None:
    owner = create_user(db_session, email="owner@example.com", name="Owner")
    creator = create_user(db_session, email="creator@example.com", name="Creator")
    other_member = create_user(db_session, email="other@example.com", name="Other")
    outsider = create_user(db_session, email="outsider@example.com", name="Outsider")
    project = create_project(client, owner)
    for user in (creator, other_member):
        add_member(client, owner, project["id"], user)

    task = create_task(client, creator, project["id"], title="Owner deletes this")
    url = f"{TASKS}/{task['id']}"

    # Non-owners cannot delete, even the creator.
    for user in (creator, other_member, outsider):
        denied = client.delete(url, headers=auth_headers(user))
        assert denied.status_code == 403, user.email
        assert denied.json()["error"]["code"] == "permission_denied"

    # The owner can delete a Todo task.
    removed = client.delete(url, headers=auth_headers(owner))
    assert removed.status_code == 204
    assert removed.content == b""
    assert client.get(url, headers=auth_headers(owner)).status_code == 404

    # The owner cannot delete a task that is not Todo.
    second = create_task(client, creator, project["id"], title="Not todo yet")
    assert transition(client, owner, second["id"], "in_progress").status_code == 200
    blocked = client.delete(f"{TASKS}/{second['id']}", headers=auth_headers(owner))
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "permission_denied"
    assert transition(client, owner, second["id"], "todo").status_code == 200
    assert client.delete(f"{TASKS}/{second['id']}", headers=auth_headers(owner)).status_code == 204

    assert client.delete(f"{TASKS}/{uuid.uuid4()}", headers=auth_headers(owner)).status_code == 404
    assert client.delete(f"{TASKS}/{second['id']}").status_code == 401
