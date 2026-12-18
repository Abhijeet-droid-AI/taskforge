# TaskForge Architecture

This document describes the structure of TaskForge: the runtime components,
the backend layers, the data model, the request lifecycle, and the main design
decisions.

Related docs:

- [README](../README.md): features, stack, and environment variables
- [QUICKSTART](../QUICKSTART.md): setup steps
- [API reference](API.md): endpoints and examples
- [PBAC reference](PBAC.md): access control rules

## 1. System overview

TaskForge has three runtime components: a Next.js frontend, a FastAPI backend,
and a PostgreSQL database.

```
Browser
  |
  |  HTTP on the frontend origin (port 3000)
  v
Next.js frontend
  |  /api/* rewrite (server-side proxy)
  v
FastAPI backend (port 8000)
  |  routers -> services -> authorization -> models/session
  v
PostgreSQL (port 5432)
```

- **Browser**: sends requests only to the frontend origin. It never calls the
  backend origin directly.
- **Frontend**: serves the pages and proxies `/api/*` to the backend. The auth
  cookie stays first-party because the browser sees one origin.
- **Backend**: exposes the JSON API under `/api/v1`, checks authentication and
  authorization on every protected request, and holds all business logic.
- **Database**: stores users, projects, memberships, tasks, and revoked
  tokens.

## 2. Runtime components

| Component | Image / runtime | Port | Health check |
| --- | --- | --- | --- |
| `db` | `postgres:16-alpine` | 5432 (internal only in Compose) | `pg_isready` |
| `backend` | `python:3.12-slim`, runs as non-root user `app` | 8000 | `GET /health` checks `SELECT 1` |
| `frontend` | `node:22-alpine`, runs as non-root user `nextjs` | 3000 | Depends on the backend health check |

Compose starts `backend` after `db` is healthy and `frontend` after `backend`
is healthy. The backend container runs `alembic upgrade head` in
`docker-entrypoint.sh` before it starts Uvicorn.

## 3. Backend structure and layering

```
backend/app/
|-- main.py                # app factory, middleware, routers, /health
|-- authorization/         # PBAC engine, facts, loader, policies.yaml
|-- core/                  # config, exceptions, security, rate limit, logging
|-- database/              # engine, session, declarative base
|-- middleware/            # request ID and access log
|-- models/                # SQLAlchemy 2.0 models
|-- modules/               # auth, users, projects, tasks, dashboard
|   `-- <module>/
|       |-- router.py      # thin HTTP layer
|       `-- service.py     # business logic
`-- schemas/               # Pydantic v2 request and response models
```

Layering rules:

1. **Routers are thin.** They parse the path, query, body, and cookie, then
   call one service function. They contain no business logic and no access
   checks.
2. **Services hold the logic.** A service loads rows, builds authorization
   facts, calls the authorization layer, checks domain rules, and commits.
3. **Authorization is centralized.** All policy code lives in
   `app/authorization/`. Routers and services never compare user IDs or
   project ownership to grant access. They call `authorize(...)` or
   `is_allowed(...)`.
4. **Schemas validate input and shape output.** Pydantic schemas reject bad
   input with one error format. Response schemas never include
   `password_hash`.

Database sessions are synchronous SQLAlchemy 2.0 sessions with psycopg 3.
FastAPI runs synchronous endpoints in a thread pool. `get_db` yields one
session per request and always closes it.

## 4. Data model

Five tables. All primary keys are UUIDs. All timestamps are timezone-aware.

```
users 1 -------- * projects (owner_id, RESTRICT)
  |                  |
  | 1                | 1
  |                  |
  * project_members *  (composite PK: project_id, user_id)
  |                  |
  | 1                | 1
  |                  |
  * tasks * ----------+  (project_id CASCADE)
    creator_id  -> users.id (RESTRICT)
    assignee_id -> users.id (SET NULL)

revoked_tokens (jti PK, expires_at, revoked_at)   -- no FK
```

### users

| Column | Type | Notes |
| --- | --- | --- |
| `id` | UUID | Primary key |
| `email` | varchar(320) | Unique index. Stored trimmed and lowercase. |
| `name` | varchar(100) | Display name |
| `password_hash` | varchar(255) | Argon2id hash |
| `created_at`, `updated_at` | timestamptz | Set by the database |

### projects

| Column | Type | Notes |
| --- | --- | --- |
| `id` | UUID | Primary key |
| `name` | varchar(120) | |
| `description` | text | Default empty string |
| `owner_id` | UUID | FK to `users.id`, `ON DELETE RESTRICT`, indexed |
| `created_at`, `updated_at` | timestamptz | |

One owner per project. Deleting a project cascades to its members and tasks.

### project_members

| Column | Type | Notes |
| --- | --- | --- |
| `project_id` | UUID | FK to `projects.id`, `ON DELETE CASCADE`, part of the PK |
| `user_id` | UUID | FK to `users.id`, `ON DELETE CASCADE`, part of the PK, indexed |
| `joined_at` | timestamptz | Default `now()` |

There is no role column. The table only records membership. The owner is
inserted as a member when the project is created, because member-based
policies need that row.

### tasks

| Column | Type | Notes |
| --- | --- | --- |
| `id` | UUID | Primary key |
| `project_id` | UUID | FK to `projects.id`, `ON DELETE CASCADE` |
| `title` | varchar(200) | |
| `description` | text | Default empty string |
| `creator_id` | UUID | FK to `users.id`, `ON DELETE RESTRICT`, indexed |
| `assignee_id` | UUID | Nullable FK to `users.id`, `ON DELETE SET NULL`, indexed |
| `priority` | `task_priority` enum | `low`, `medium`, `high`; default `medium` |
| `status` | `task_status` enum | `todo`, `in_progress`, `completed`; default `todo` |
| `due_date` | date | Nullable |
| `completed_at` | timestamptz | Nullable |
| `created_at`, `updated_at` | timestamptz | |

Constraints and indexes:

- Check constraint `completed_at_matches_status`:
  `(status = 'completed') = (completed_at IS NOT NULL)`. A completed task
  always has `completed_at`. No other status has it.
- Indexes on `(project_id, status)`, `(project_id, priority)`, and
  `(project_id, due_date)` for filtered task lists.

### revoked_tokens

| Column | Type | Notes |
| --- | --- | --- |
| `jti` | varchar(64) | Primary key: the token ID |
| `expires_at` | timestamptz | Indexed |
| `revoked_at` | timestamptz | Default `now()` |

Logout inserts the token `jti` here. Expired rows are deleted during logout.

Migrations live in `backend/migrations/versions/`. Apply them with
`alembic upgrade head`.

## 5. Request lifecycle

For a protected request such as `PATCH /api/v1/tasks/{id}/status`:

1. **CORS middleware** runs outermost, so even error responses carry CORS
   headers.
2. **Request ID middleware** takes `X-Request-ID` from the request or makes
   one. It stores the ID in a context variable, adds it to logs, and returns
   it in the response header.
3. **Router** parses the path, body, and query with Pydantic. Unknown
   resources return `404` from the service after loading.
4. **Auth dependency** reads the auth cookie, checks the JWT signature, expiry,
   and claims, checks the `jti` against `revoked_tokens`, and loads the user
   from the database. A missing cookie, bad token, or revoked token returns
   `401`.
5. **Service** loads the rows it needs, such as the task, its project, and the
   caller's membership row.
6. **Authorization** receives only the facts that exist. A non-member has no
   `membership` fact, so member rules do not match. No match means deny.
7. **Domain checks** run after authorization. Examples: valid status
   transition, assignee is a member, required fields for completion. Failures
   return `409` or `422`.
8. **Commit** writes the change. Integrity errors from concurrent requests are
   caught, rolled back, and returned as `409`.
9. **Response** is a Pydantic schema. Every error has one shape:
   `{"error": {"code", "message", "details"?}, "request_id"}`.

Authorization failures return `403` with a generic message. The policy ID and
reason go to the server log only.

## 6. Authentication and sessions

- **Registration** hashes the password with Argon2id (64 MiB, 3 passes,
  parallelism 4), creates the user, and sets the auth cookie.
- **Login** is rate limited per client IP and email with a sliding window
  (default 5 attempts per 60 seconds, in memory). An unknown email still
  verifies a dummy hash, so response time does not show whether an email
  exists. Bad credentials return `401`.
- **Token**: JWT with `sub`, `type`, `iat`, `exp`, and a random `jti`. The
  default lifetime is 30 minutes.
- **Cookie**: `HttpOnly`, `SameSite=Lax`, and `Secure` when `COOKIE_SECURE`
  is true. The cookie name defaults to `taskforge_access_token`.
- **Logout** adds the `jti` to `revoked_tokens`, removes expired rows, and
  clears the cookie.
- **Same-origin proxy**: the browser calls `/api/*` on the frontend origin,
  and Next.js forwards the request to the backend. The cookie is first-party,
  so no browser CORS setup is needed and `SameSite=Lax` works.

Production guards in `core/config.py`: when `ENVIRONMENT=production`, the app
refuses to start if `JWT_SECRET_KEY` is missing, shorter than 32 characters,
or a known development value, or if `COOKIE_SECURE` is not `true`.

## 7. Authorization integration

Every protected service call builds an authorization context and calls
`authorize(...)`. The engine matches `(resource, action)` against the rules in
`backend/app/authorization/policies.yaml`. Rules are indexed by resource and
action, an explicit deny always wins, and no match, missing fact, or
evaluation error means deny. The policy file is loaded and validated at
startup. A bad file stops the app.

Services decide *who* can act. Services also enforce *whether the change is
valid*: status transitions, member removal with open tasks, and completion
fields. The completion field rule is a PBAC policy used through `is_allowed`,
so the service can return a helpful `422` to a member instead of a generic
`403`.

For the policy format, facts, operators, and all 16 bundled policies, see
[PBAC.md](PBAC.md).

## 8. Frontend architecture

The frontend is a Next.js 15 App Router app with React 19, TypeScript,
Tailwind CSS v4, and shadcn/ui.

- **Routes**: `(auth)` group for `/login` and `/register`; `(app)` group for
  `/dashboard`, `/projects`, `/projects/[id]`, and `/tasks/[id]`, all inside
  `AppShell`.
- **Session check**: `AppShell` calls `useCurrentUser()`. A missing or expired
  session redirects to `/login`.
- **API client**: `src/lib/api.ts` sends requests to relative `/api/v1/*`
  paths with `credentials: "include"`. Error responses become `ApiError` with
  the backend code, message, details, and request ID. `4xx` responses are not
  retried; other failures are retried once.
- **Server state**: `src/lib/queries.ts` has one TanStack Query hook per API
  operation. Mutations invalidate the related query keys so lists and counts
  refresh.
- **Forms**: React Hook Form with Zod schemas in `src/lib/schemas.ts`. The
  backend validates the same rules again.
- **Proxy**: `next.config.ts` rewrites `/api/:path*` to
  `${BACKEND_URL}/api/:path*`. Next.js fixes the destination at build time.
  In Docker, the image is built with `BACKEND_URL=http://backend:8000`.
- **UI permissions**: buttons for edit, delete, complete, and member actions
  are hidden when the current user cannot do the action. This is for
  usability only. The backend checks every request.

See [frontend/README.md](../frontend/README.md) for scripts, routes, and tests.

## 9. Configuration and startup validation

Settings come from environment variables and an optional `.env` file, read by
Pydantic Settings. See the environment variable table in the
[README](../README.md).

The app fails fast at startup on these errors:

- An invalid PBAC policy file (`PolicyConfigurationError`).
- Production mode with a weak or default `JWT_SECRET_KEY`.
- Production mode with `COOKIE_SECURE=false`.
- An invalid enum value in a variable that uses a fixed set of values, such as
  `ENVIRONMENT`.

## 10. Build, CI, and deployment

**Backend image**: `backend/Dockerfile` copies the app and migrations into
`python:3.12-slim`, installs `requirements.txt`, and runs as user `app`. The
entrypoint applies migrations, then starts Uvicorn.

**Frontend image**: `frontend/Dockerfile` is a three-stage build on
`node:22-alpine`: `deps` runs `npm ci`; `builder` runs `npm run build` with
`ARG BACKEND_URL=http://backend:8000`; `runner` copies the standalone output
and static files, runs as user `nextjs`, and starts `node server.js`.

**Compose**: `docker-compose.yml` defines `db`, `backend`, and `frontend` with
health checks and `depends_on` conditions. The database port is not published
to the host. Ports and secrets come from `.env`.

**CI**: `.github/workflows/ci.yml` runs on pushes to `main` and on pull
requests:

- `backend`: Ruff lint and Pytest against a PostgreSQL 16 service container.
- `frontend`: ESLint, Vitest, and the Next.js production build.
- `docker`: validates the Compose file and builds both images.

**Production checklist**:

1. Set `ENVIRONMENT=production`.
2. Set a strong `JWT_SECRET_KEY` (32+ characters).
3. Set `COOKIE_SECURE=true` and serve the app over HTTPS.
4. Set `POSTGRES_PASSWORD` to a strong password, and keep the database port
   private.
5. Set `CORS_ORIGINS` to your real frontend origin if browsers call the API
   directly. With the same-origin proxy, this is not needed.
6. Make sure the backend applies migrations before it serves traffic. The
   container entrypoint already does this.

## 11. Design decisions and trade-offs

| Decision | Why | Trade-off |
| --- | --- | --- |
| Policy-Based Access Control in YAML | Rules depend on relationships: owner, creator, assignee, task status. Roles cannot express these well. | Rules that need new operators need Python code and tests. |
| Facts passed only when they exist, fail closed | A missing fact can never grant access. A bug in a condition denies instead of allows. | Deny messages are generic to the client. Debugging needs server logs. |
| Sync SQLAlchemy with FastAPI | Simple and safe for this app size. FastAPI runs sync endpoints in a thread pool. | No async database access. |
| JWT in an HttpOnly cookie, same-origin proxy | JavaScript cannot read the token. No CORS problems in production. | The token cannot be read for cross-origin API clients. Those clients can send the cookie directly. |
| No refresh tokens | Small token surface. Tokens last 30 minutes. | Users sign in again when the token expires. |
| Logout denylist table | Makes logout effective before token expiry without extra services. | The table grows until logouts clean expired rows. |
| In-memory login rate limiter | No extra service is allowed. | The limit is per backend process. |
| One owner per project | Matches the domain and keeps rules simple. | No ownership transfer or multiple owners. |
| Database constraints for invariants | Bugs in application code cannot break them. | Migrations must change to change the constraints. |
| No real-time updates | TanStack Query refetches on mutations and focus. | Other users see changes after a refetch, not live. |

## 12. Known limits and next steps

- Add refresh tokens or token rotation.
- Move the rate limiter to a shared store when the backend runs more than one
  process.
- Add a scheduled job to clean expired revoked tokens.
- Add ownership transfer and multiple owners.
- Paginate the project list when a user can belong to many projects.
- Add live updates with WebSocket or polling.
