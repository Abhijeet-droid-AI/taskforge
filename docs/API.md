# TaskForge API Reference

The TaskForge API is a JSON REST API. This page is a written reference with
examples. The interactive reference is served by the backend:

- Swagger UI: `/docs`
- ReDoc: `/redoc`
- OpenAPI JSON: `/openapi.json`

For the access rules behind each action, see [PBAC.md](PBAC.md).

## Base URL

| How you call the API | Base URL |
| --- | --- |
| Direct to the backend | `http://localhost:8000/api/v1` |
| Through the frontend proxy | `http://localhost:3000/api/v1` |

The frontend uses the proxy so the auth cookie stays first-party. Tools such
as curl can call the backend directly and send the cookie themselves.

All endpoints except `/health` and the auth endpoints need a valid session
cookie. `/health` is on the backend root: `GET /health`.

## Conventions

- **Content type**: send and receive `application/json`.
- **IDs**: UUID strings.
- **Dates**: `YYYY-MM-DD` for `due_date`.
- **Timestamps**: ISO 8601 in UTC, for example `2025-01-15T10:30:00Z`.
- **Request ID**: every response has an `X-Request-ID` header. Send your own
  `X-Request-ID` header to keep it for tracing.
- **Empty responses**: `DELETE` endpoints and logout return `204` with no
  body.

## Authentication

Register or log in to get an auth cookie. The cookie is
`HttpOnly`, `SameSite=Lax`, and named `taskforge_access_token`. It lasts 30
minutes by default. The token is a JWT with a random ID (`jti`). Logout adds
the `jti` to a denylist, so the token stops working before it expires.

With curl, save and send the cookie with a cookie jar:

```bash
# Register saves the cookie
curl -i -c cookies.txt -X POST http://localhost:8000/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email":"alice@example.com","name":"Alice","password":"password123"}'

# Next request sends it
curl -b cookies.txt http://localhost:8000/api/v1/auth/me
```

### POST /api/v1/auth/register

Create an account and sign in. Returns `201`.

Request body:

| Field | Type | Rules |
| --- | --- | --- |
| `email` | string | Valid email, max 320 characters. Stored trimmed and lowercase. |
| `name` | string | 1 to 100 characters. Must not be blank after trimming. |
| `password` | string | 8 to 128 characters. |

Response `201`:

```json
{
  "user": {
    "id": "6b1f0e2c-8d4a-4c5e-9f10-1a2b3c4d5e6f",
    "email": "alice@example.com",
    "name": "Alice",
    "created_at": "2025-01-15T10:30:00Z",
    "updated_at": "2025-01-15T10:30:00Z"
  }
}
```

Errors: `409` if the email is already registered, `422` for invalid fields.

### POST /api/v1/auth/login

Sign in and set the auth cookie. Returns `200` with the same body shape as
register.

Request body: `{"email": "...", "password": "..."}`.

Errors:

- `401` `authentication_failed`: wrong email or password.
- `429` `too_many_requests`: more than `LOGIN_RATE_LIMIT` attempts (default 5)
  in `LOGIN_RATE_LIMIT_WINDOW_SECONDS` (default 60) for the same client IP and
  email. All login attempts count, including successful ones.
- `422` `validation_failed`: missing or invalid fields.

### POST /api/v1/auth/logout

Clear the cookie and revoke the token. Returns `204` with no body. This
endpoint needs no session. It always returns `204`, so a stale cookie is
cleared too.

### GET /api/v1/auth/me

Return the signed-in user. Returns `200` with a `UserRead` object:

```json
{
  "id": "6b1f0e2c-8d4a-4c5e-9f10-1a2b3c4d5e6f",
  "email": "alice@example.com",
  "name": "Alice",
  "created_at": "2025-01-15T10:30:00Z",
  "updated_at": "2025-01-15T10:30:00Z"
}
```

Errors: `401` when the cookie is missing, invalid, revoked, or expired.

## Dashboard

### GET /api/v1/dashboard

Return counts for projects where the signed-in user is a member. Returns
`200`:

```json
{
  "total_projects": 3,
  "active_projects": 2,
  "total_tasks": 14,
  "completed_tasks": 9,
  "pending_tasks": 5
}
```

| Field | Meaning |
| --- | --- |
| `total_projects` | Projects where the user is a member |
| `active_projects` | Member projects with at least one task that is not completed |
| `total_tasks` | Tasks in member projects |
| `completed_tasks` | Tasks with status `completed` in member projects |
| `pending_tasks` | `total_tasks - completed_tasks` |

## Projects

A `ProjectRead` object has this shape:

```json
{
  "id": "0d3c9f7a-2b41-4e88-9c15-7a6b5c4d3e2f",
  "name": "Website launch",
  "description": "Public site work",
  "owner_id": "6b1f0e2c-8d4a-4c5e-9f10-1a2b3c4d5e6f",
  "created_at": "2025-01-15T10:31:00Z",
  "updated_at": "2025-01-15T10:31:00Z",
  "owner": {
    "id": "6b1f0e2c-8d4a-4c5e-9f10-1a2b3c4d5e6f",
    "email": "alice@example.com",
    "name": "Alice",
    "created_at": "2025-01-15T10:30:00Z",
    "updated_at": "2025-01-15T10:30:00Z"
  }
}
```

### POST /api/v1/projects

Create a project. The signed-in user becomes the owner and the first member.
Returns `201` with `ProjectRead`.

Request body:

| Field | Type | Rules |
| --- | --- | --- |
| `name` | string | Required. 1 to 120 characters. Must not be blank. |
| `description` | string | Optional. Default `""`. Max 2000 characters. |

```bash
curl -b cookies.txt -X POST http://localhost:8000/api/v1/projects \
  -H "Content-Type: application/json" \
  -d '{"name":"Website launch","description":"Public site work"}'
```

### GET /api/v1/projects

List the signed-in user's member projects, newest first. Returns `200` with a
JSON array of `ProjectRead`. This list is not paginated.

### GET /api/v1/projects/{project_id}

Return one project. Returns `200` with `ProjectRead`.

- `404` `not_found`: the project does not exist.
- `403` `permission_denied`: the project exists but the user is not a member.

### PATCH /api/v1/projects/{project_id}

Update a project. Only the owner can do this. Returns `200` with
`ProjectRead`.

Request body: `name` and/or `description`. Send at least one field. A field
that is present must not be `null`.

```bash
curl -b cookies.txt -X PATCH \
  http://localhost:8000/api/v1/projects/0d3c9f7a-2b41-4e88-9c15-7a6b5c4d3e2f \
  -H "Content-Type: application/json" \
  -d '{"name":"Website launch v2"}'
```

Errors: `403` (not the owner), `404`, `422` (no fields, or null value).

### DELETE /api/v1/projects/{project_id}

Delete a project. Only the owner can do this. The database also deletes the
project's members and tasks. Returns `204`.

Errors: `403` (not the owner), `404`.

## Members

A `MemberRead` object has this shape:

```json
{
  "project_id": "0d3c9f7a-2b41-4e88-9c15-7a6b5c4d3e2f",
  "user_id": "b7c8d9e0-1f2a-4b3c-8d9e-0f1a2b3c4d5e",
  "joined_at": "2025-01-15T10:35:00Z",
  "user": {
    "id": "b7c8d9e0-1f2a-4b3c-8d9e-0f1a2b3c4d5e",
    "email": "bob@example.com",
    "name": "Bob",
    "created_at": "2025-01-15T10:32:00Z",
    "updated_at": "2025-01-15T10:32:00Z"
  }
}
```

### GET /api/v1/projects/{project_id}/members

List project members. Any member can do this. Returns `200` with a JSON array
of `MemberRead`, ordered by join time, then name.

### POST /api/v1/projects/{project_id}/members

Add a member by email. Only the owner can do this. Returns `201` with
`MemberRead`.

Request body: `{"email": "bob@example.com"}`.

Errors:

- `404` `not_found`: the project does not exist, or no user has that email
  (`"User not found."`).
- `403`: the user is not the project owner.
- `409` `conflict`: the user is already a member.

### DELETE /api/v1/projects/{project_id}/members/{user_id}

Remove a member. Only the owner can do this. Returns `204`.

Errors:

- `403`: not the owner, or the target is the project owner. The owner cannot
  be removed.
- `404`: no member with that user ID.
- `409`: the member is assigned to a task that is not `completed`. Complete or
  reassign those tasks first.

## Tasks

A `TaskRead` object has this shape:

```json
{
  "id": "9a8b7c6d-5e4f-4a3b-8c2d-1e0f9a8b7c6d",
  "project_id": "0d3c9f7a-2b41-4e88-9c15-7a6b5c4d3e2f",
  "title": "Write home page copy",
  "description": "Cover the product and the pricing page.",
  "creator_id": "6b1f0e2c-8d4a-4c5e-9f10-1a2b3c4d5e6f",
  "assignee_id": "b7c8d9e0-1f2a-4b3c-8d9e-0f1a2b3c4d5e",
  "priority": "high",
  "status": "todo",
  "due_date": "2025-01-20",
  "completed_at": null,
  "created_at": "2025-01-15T10:40:00Z",
  "updated_at": "2025-01-15T10:40:00Z",
  "creator": {
    "id": "6b1f0e2c-8d4a-4c5e-9f10-1a2b3c4d5e6f",
    "email": "alice@example.com",
    "name": "Alice",
    "created_at": "2025-01-15T10:30:00Z",
    "updated_at": "2025-01-15T10:30:00Z"
  },
  "assignee": {
    "id": "b7c8d9e0-1f2a-4b3c-8d9e-0f1a2b3c4d5e",
    "email": "bob@example.com",
    "name": "Bob",
    "created_at": "2025-01-15T10:32:00Z",
    "updated_at": "2025-01-15T10:32:00Z"
  }
}
```

`assignee` and `assignee_id` are `null` when the task has no assignee.

### POST /api/v1/projects/{project_id}/tasks

Create a task in a project. Any project member can do this. The signed-in user
is the creator. Returns `201` with `TaskRead`.

Request body:

| Field | Type | Rules |
| --- | --- | --- |
| `title` | string | Required. 1 to 200 characters. Must not be blank. |
| `description` | string | Optional. Default `""`. Max 5000 characters. |
| `assignee_id` | UUID or null | Optional. Must be a project member. |
| `priority` | string | `low`, `medium`, or `high`. Default `medium`. |
| `due_date` | date or null | Optional. `YYYY-MM-DD`. |

```bash
curl -b cookies.txt -X POST \
  http://localhost:8000/api/v1/projects/0d3c9f7a-2b41-4e88-9c15-7a6b5c4d3e2f/tasks \
  -H "Content-Type: application/json" \
  -d '{"title":"Write home page copy","description":"Cover the product and the pricing page.","assignee_id":"b7c8d9e0-1f2a-4b3c-8d9e-0f1a2b3c4d5e","priority":"high","due_date":"2025-01-20"}'
```

Errors: `403` (not a member), `404` (project not found), `422` (invalid
fields, or the assignee is not a project member).

### GET /api/v1/projects/{project_id}/tasks

List, filter, search, and paginate tasks in a project. Any project member can
do this. Returns `200`:

```json
{
  "items": [ { "id": "...", "...": "TaskRead" } ],
  "total": 1,
  "page": 1,
  "page_size": 20,
  "pages": 1
}
```

Query parameters:

| Parameter | Type | Default | Notes |
| --- | --- | --- | --- |
| `status` | `todo`, `in_progress`, `completed` | none | Filter by status |
| `priority` | `low`, `medium`, `high` | none | Filter by priority |
| `search` | string, max 200 | none | Case-insensitive match in `title` or `description` |
| `assignee_id` | UUID | none | Filter by assignee |
| `page` | integer, 1 or more | `1` | Page number |
| `page_size` | integer, 1 to 100 | `20` | Items per page |

Order: newest first (`created_at` descending). `pages` is `0` when `total` is
`0`.

Errors: `403` (not a member), `404` (project not found), `422` (bad query
value, such as `page=0` or an unknown status).

### GET /api/v1/tasks/{task_id}

Return one task. Any member of the task's project can do this. Returns `200`
with `TaskRead`.

Errors: `404` (task not found), `403` (not a project member).

### PATCH /api/v1/tasks/{task_id}

Edit a task. Only the task creator or the assignee can do this. Returns `200`
with `TaskRead`.

Request body: `title`, `description`, `assignee_id`, `priority`, `due_date`.
Send at least one field.

Rules:

- `title`, `description`, and `priority` must not be `null` when present.
- `assignee_id: null` clears the assignee. A new assignee must be a project
  member.
- `due_date: null` clears the due date.
- A `completed` task must keep an assignee, a non-empty description, and a
  due date. An edit that would remove one returns `422`.

Errors: `403` (not the creator or assignee), `404`, `422`.

### PATCH /api/v1/tasks/{task_id}/status

Change the task status. Any project member can do this. Returns `200` with
`TaskRead`.

Request body: `{"status": "in_progress"}`.

Allowed moves:

| From | To |
| --- | --- |
| `todo` | `in_progress`, `completed` |
| `in_progress` | `todo`, `completed` |
| `completed` | `todo` |

Rules:

- Moving to `completed` needs an assignee, a non-empty description, and a due
  date. If one is missing, the request returns `422` with the message
  `"A task must have an assignee, a description, and a due date before it can be completed."`
- The assignee must still be a project member. Otherwise the request returns
  `422`.
- A move that is not in the table above, including a move to the same status,
  returns `409` `conflict`.
- `completed_at` is set on completion and cleared when the task is reopened.

Errors: `403` (not a member), `404`, `409`, `422`.

### DELETE /api/v1/tasks/{task_id}

Delete a task. Only the project owner can do this, and only while the task is
`todo`. Returns `204`.

Errors: `403` (not the owner, or the task is not `todo`), `404`.

## Error format

All errors use one shape:

```json
{
  "error": {
    "code": "validation_failed",
    "message": "The request contains invalid data.",
    "details": [
      { "field": "title", "message": "Field required" }
    ]
  },
  "request_id": "8f0c2f0e5b9a4d7c8e1f2a3b4c5d6e7f"
}
```

`details` is present only when the error has field details. Each item has
`field` and `message`.

### Status codes and error codes

| Status | `error.code` | When |
| --- | --- | --- |
| `401` | `authentication_failed` | No cookie, invalid or revoked token, or deleted user |
| `401` | `token_expired` | The JWT has expired. Sign in again. |
| `403` | `permission_denied` | The resource exists, but the policy denied the action |
| `404` | `not_found` | The resource or user does not exist |
| `405` | `method_not_allowed` | Wrong HTTP method for the path |
| `409` | `conflict` | Duplicate email or member, invalid status move, member with open tasks |
| `415` | `unsupported_media_type` | Body is not JSON |
| `422` | `validation_failed` | Bad input, assignee not a member, completion requirements not met |
| `429` | `too_many_requests` | Login rate limit reached |
| `500` | `internal_error` | Unexpected server error. Details are in the server log. |
| `503` | `service_unavailable` | `/health` cannot reach the database |

### `404` and `403` order

The service loads the resource first, then checks the policy:

- Resource does not exist: `404`.
- Resource exists, user has no access: `403`.

A user who is not a member can still tell whether a project ID exists. This
is deliberate for clear API errors.

## Permission summary

The backend checks every request. If you change `policies.yaml`, this table
may no longer match the code. The source of truth is
`backend/app/authorization/policies.yaml` and [PBAC.md](PBAC.md).

| Action | Allowed when |
| --- | --- |
| View dashboard | Signed in |
| Create project | Signed in |
| List projects | Signed in (only member projects are returned) |
| Read project, list members | Member of the project |
| Update or delete project, add or remove member | Member and project owner |
| Remove member | Owner, and the target is not the owner (service also blocks open tasks) |
| Read, list, create task | Member of the task's project |
| Edit task | Member, and task creator or assignee |
| Change task status | Member of the task's project |
| Delete task | Member, project owner, and task is `todo` |

## Interactive testing

Use Swagger UI at http://localhost:8000/docs to call endpoints from the
browser:

1. Call `POST /api/v1/auth/register` or `POST /api/v1/auth/login`.
2. The browser stores the `HttpOnly` cookie from the response.
3. Call any other endpoint. Swagger sends the cookie with each request.

If the cookie is missing, the endpoint returns `401`.
