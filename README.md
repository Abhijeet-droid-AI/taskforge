# TaskForge

TaskForge is a project and task management web application. Teams create
projects, add members, assign tasks, move tasks through a workflow, and track
progress on a dashboard.

Access control is handled by a centralized, YAML-configurable Policy-Based
Access Control (PBAC) engine. There are no roles such as admin or member.
Each request is checked against policies that use facts about the user, the
resource, and the action.

New here? Start with the [Quick Start guide](QUICKSTART.md).

## Features

- **Authentication**: register, login, logout, and current-user session.
  Passwords are hashed with Argon2id. Sessions use a JWT stored in an
  HttpOnly cookie. Logout revokes the token. Login is rate limited.
- **Projects**: create, list, view, update, and delete projects. Users see only
  projects where they are a member. The project owner is added as a member
  when the project is created.
- **Members**: owners and members can list members. Owners can add and remove
  members. The owner cannot be removed. A member with non-completed assigned
  tasks cannot be removed.
- **Tasks**: create, view, update, delete, search, filter, and paginate tasks.
  Tasks have a priority, due date, assignee, and status.
  - Status workflow: `todo -> in_progress -> completed`, plus reopen from
    `completed` to `todo`.
  - A task can be completed only if it has an assignee, a description, and a
    due date. The assignee must still be a project member.
  - Only the task creator or assignee can edit the task.
  - Only the project owner can delete a task, and only while it is `todo`.
- **Dashboard**: counts of projects and tasks for the current user, limited to
  projects where the user is a member.
- **Frontend**: responsive UI with auth pages, dashboard, projects, project
  detail (members and tasks), and task detail pages.
- **API docs**: interactive Swagger UI and ReDoc.

## Tech stack

| Layer | Tools |
| --- | --- |
| Frontend | Next.js 15 (App Router), React 19, TypeScript, Tailwind CSS v4, shadcn/ui (Base UI), TanStack Query, React Hook Form, Zod, Lucide |
| Backend | FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, psycopg 3, PyJWT, argon2-cffi |
| Database | PostgreSQL 16 |
| Auth | JWT in an HttpOnly cookie, Argon2id password hashing |
| Access control | Custom PBAC engine with YAML policies |
| Tests | Pytest, HTTPX, Vitest, React Testing Library |
| Tooling | Ruff, ESLint, Docker, Docker Compose, GitHub Actions |

## Architecture

```
Browser
  |
  v
Next.js frontend (port 3000)
  |  /api/* rewrites (server-side proxy)
  v
FastAPI backend (port 8000)
  |  routers -> services -> models
  v
PostgreSQL (port 5432)
```

- **Routers** are thin. They parse requests and call services.
- **Services** hold the business logic and call the authorization layer.
- **Authorization** lives only in `backend/app/authorization/`. Policies are
  loaded from `policies.yaml` and checked with facts about the user
  (`subject`), the project, the user's membership, the task, and the action.
  Services pass a fact only when it exists, so a non-member has no
  `membership` fact and fails the member rules.
- **Fail closed**: a missing fact or an unknown operator denies the request.
  Deny rules override allow rules.
- The browser talks to `/api/*` on the frontend origin. Next.js forwards those
  requests to the backend, so the auth cookie stays first-party.

## Project structure

```
.
|-- backend/
|   |-- app/
|   |   |-- authorization/       # PBAC engine, facts, policies.yaml
|   |   |-- core/                # config, exceptions, security, rate limit
|   |   |-- database/            # engine, session, base
|   |   |-- middleware/          # request ID
|   |   |-- models/              # SQLAlchemy models
|   |   |-- modules/             # auth, users, projects, tasks, dashboard
|   |   |-- schemas/             # Pydantic schemas
|   |   `-- main.py
|   |-- migrations/              # Alembic migrations
|   |-- tests/                   # pytest suite
|   |-- Dockerfile
|   `-- requirements.txt
|-- frontend/
|   |-- src/
|   |   |-- app/                 # Next.js routes
|   |   |-- components/          # UI and feature components
|   |   `-- lib/                 # API client, query hooks
|   |-- Dockerfile
|   `-- package.json
|-- docs/                        # PBAC reference and interview guide
|-- docker-compose.yml
`-- .github/workflows/ci.yml
```

## Quick start with Docker

Docker Compose starts the database, backend, and frontend together.

1. Create the environment file:

   ```bash
   cp .env.example .env
   ```

2. Set a strong `JWT_SECRET_KEY` in `.env`. You can generate one with:

   ```bash
   python -c "import secrets; print(secrets.token_urlsafe(48))"
   ```

3. Start the stack:

   ```bash
   docker compose up --build
   ```

4. Open the app:

   - Frontend: http://localhost:3000
   - API docs (Swagger): http://localhost:8000/docs
   - Health check: http://localhost:8000/health

The backend container runs `alembic upgrade head` before it starts the server.
The database port is not published to the host by default.

To stop the stack, press `Ctrl+C` or run `docker compose down`. Add `-v` to
also delete the database volume.

## Local development

### Requirements

- Python 3.12
- Node.js 22
- PostgreSQL 16

### 1. Configure the environment

Copy `.env.example` to `.env` and set the values for your machine. For local
development, `DATABASE_URL` should point to your local PostgreSQL, for
example:

```dotenv
DATABASE_URL=postgresql+psycopg://taskforge:test@localhost:5432/taskforge
```

### 2. Backend

```bash
python -m venv .venv
.venv/Scripts/activate        # Windows (Git Bash)
# source .venv/bin/activate   # macOS / Linux
pip install -r backend/requirements-dev.txt

cd backend
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

Swagger UI: http://localhost:8000/docs

### 3. Frontend

Open a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:3000. The dev server proxies `/api/*` to
`BACKEND_URL` (default `http://localhost:8000`).

## Environment variables

| Variable | Description | Default |
| --- | --- | --- |
| `ENVIRONMENT` | `development`, `test`, or `production` | `development` |
| `DEBUG` | Debug flag | `false` |
| `LOG_LEVEL` | Log level | `INFO` |
| `POSTGRES_USER` | Database user (Docker Compose) | `taskforge` |
| `POSTGRES_PASSWORD` | Database password (Docker Compose) | — |
| `POSTGRES_DB` | Database name (Docker Compose) | `taskforge` |
| `DATABASE_URL` | SQLAlchemy database URL | local PostgreSQL URL |
| `TEST_DATABASE_URL` | Database used by pytest | `DATABASE_URL` name + `_test` |
| `JWT_SECRET_KEY` | Secret for signing tokens | dev value |
| `JWT_ALGORITHM` | JWT algorithm | `HS256` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Token lifetime | `30` |
| `COOKIE_NAME` | Auth cookie name | `taskforge_access_token` |
| `COOKIE_SECURE` | Set cookie `Secure` flag; must be `true` in production | `false` |
| `LOGIN_RATE_LIMIT` | Login attempts per window | `5` |
| `LOGIN_RATE_LIMIT_WINDOW_SECONDS` | Rate limit window | `60` |
| `CORS_ORIGINS` | Comma-separated allowed browser origins | `http://localhost:3000` |
| `AUTHORIZATION_POLICY_PATH` | Optional custom PBAC policy file | bundled `policies.yaml` |
| `BACKEND_URL` | Backend URL used by the Next.js proxy | `http://localhost:8000` |

Production checks: when `ENVIRONMENT=production`, the backend refuses to start
if `JWT_SECRET_KEY` is missing, short (under 32 characters), or a known dev
value, or if `COOKIE_SECURE` is not `true`.

## API overview

All endpoints are under `/api/v1` except `/health`. Authentication uses the
`taskforge_access_token` HttpOnly cookie.

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/health` | Liveness and database check |
| `POST` | `/api/v1/auth/register` | Create an account and sign in |
| `POST` | `/api/v1/auth/login` | Sign in |
| `POST` | `/api/v1/auth/logout` | Sign out and revoke the token |
| `GET` | `/api/v1/auth/me` | Current user |
| `GET` | `/api/v1/dashboard` | Dashboard counts for the current user |
| `POST` | `/api/v1/projects` | Create a project |
| `GET` | `/api/v1/projects` | List projects where the user is a member |
| `GET` | `/api/v1/projects/{project_id}` | Get a project |
| `PATCH` | `/api/v1/projects/{project_id}` | Update a project |
| `DELETE` | `/api/v1/projects/{project_id}` | Delete a project (owner) |
| `GET` | `/api/v1/projects/{project_id}/members` | List project members |
| `POST` | `/api/v1/projects/{project_id}/members` | Add a member (owner) |
| `DELETE` | `/api/v1/projects/{project_id}/members/{user_id}` | Remove a member (owner) |
| `POST` | `/api/v1/projects/{project_id}/tasks` | Create a task |
| `GET` | `/api/v1/projects/{project_id}/tasks` | List, search, filter, and paginate tasks |
| `GET` | `/api/v1/tasks/{task_id}` | Get a task |
| `PATCH` | `/api/v1/tasks/{task_id}` | Edit a task (creator or assignee) |
| `PATCH` | `/api/v1/tasks/{task_id}/status` | Change task status |
| `DELETE` | `/api/v1/tasks/{task_id}` | Delete a task (owner, `todo` only) |

Task list query parameters: `status`, `priority`, `search`, `assignee_id`,
`page`, `page_size` (max 100).

### Error format

Errors use one shape for all endpoints:

```json
{
  "error": {
    "code": "validation_failed",
    "message": "The request contains invalid data.",
    "details": [{ "field": "title", "message": "Field required" }]
  },
  "request_id": "8f0c2f0e..."
}
```

Each response also carries an `X-Request-ID` header. Unknown resources return
`404`. Known resources without permission return `403`.

## Access control

Policies live in `backend/app/authorization/policies.yaml`. The file defines a
version, a default effect (`deny`), and a list of policy rules (16 bundled
policies). Each rule has an action, a resource, an effect (`allow` or `deny`),
and conditions. Conditions support `all`, `any`, and `not`, and the operators
`eq`, `ne`, `in`, `exists`, and `is_null`.

To change access rules, edit the YAML file or set `AUTHORIZATION_POLICY_PATH` to
a custom file. The policy file is validated at startup. An invalid file stops
the server. See [docs/PBAC.md](docs/PBAC.md) for the full policy reference.

## Testing and checks

Backend (from `backend/`):

```bash
../.venv/Scripts/python -m ruff check app tests migrations
../.venv/Scripts/python -m pytest -q
```

Frontend (from `frontend/`):

```bash
npm run lint
npm test
npm run build
```

The backend tests use a separate test database. It is created, migrated, and
dropped automatically. Set `TEST_DATABASE_URL` to override the default.

## Continuous integration

`.github/workflows/ci.yml` runs on pushes to `main` and on pull requests:

- **backend**: Ruff lint and Pytest against a PostgreSQL 16 service container.
- **frontend**: ESLint, Vitest, and the Next.js production build.
- **docker**: validates the Compose file and builds both Docker images.

## Docs

- [Quick Start guide](QUICKSTART.md): the short setup path, a five-minute
  tour, checks, and troubleshooting.
- [Architecture](docs/ARCHITECTURE.md): components, layers, data model,
  request flow, security, and design trade-offs.
- [API reference](docs/API.md): every endpoint with request and response
  examples, error codes, and permission summary.
- [PBAC reference](docs/PBAC.md): policy format, facts, operators, bundled
  policies, and how to change a rule.
- [Interview and demo guide](docs/INTERVIEW_GUIDE.md): architecture, request
  flow, design decisions, trade-offs, and a demo script.
- [Frontend guide](frontend/README.md): frontend setup, structure, and tests.
- Swagger UI: `/docs` on the backend
- ReDoc: `/redoc` on the backend
- OpenAPI JSON: `/openapi.json` on the backend
