# TaskForge Quick Start

Get TaskForge running in a few minutes. This page has the short path. For full
configuration, see the [README](README.md). For design details, see
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Before you start

You need one of these setups:

- **Docker path (recommended)**: Docker Desktop with Compose v2.
- **Local path**: Python 3.12, Node.js 22, and PostgreSQL 16.

## Option A: Docker (recommended)

1. Copy the environment file:

   ```bash
   cp .env.example .env
   ```

2. Open `.env` and set a secret. Generate one with:

   ```bash
   python -c "import secrets; print(secrets.token_urlsafe(48))"
   ```

   Paste the value into `JWT_SECRET_KEY`. Keep the other values as given.
   `DATABASE_URL` uses the `db` service name. `BACKEND_URL` is
   `http://backend:8000`.

3. Start the stack:

   ```bash
   docker compose up --build
   ```

   The first build takes a few minutes. Compose waits for the database health
   check. The backend container runs `alembic upgrade head`, then starts the
   API. The frontend starts after the backend is healthy.

4. Open these links:

   | What | URL |
   | --- | --- |
   | App | http://localhost:3000 |
   | API docs (Swagger) | http://localhost:8000/docs |
   | API docs (ReDoc) | http://localhost:8000/redoc |
   | Health check | http://localhost:8000/health |

### Try the app in five minutes

1. Open http://localhost:3000 and register an account.
2. Create a project. You become the owner and the first member.
3. Open the project and add a second user by email. Use a private window to
   register that second account first.
4. Create a task in the project. Set a title, an assignee, a description, and
   a due date.
5. Move the task from `todo` to `in_progress` to `completed`.
   - Completion needs an assignee, a description, and a due date.
   - Only the creator or the assignee can edit a task.
   - Only the owner can delete a task, and only while it is `todo`.

### Stop and reset

| Command | What it does |
| --- | --- |
| `Ctrl+C` | Stops the stack |
| `docker compose down` | Stops and removes the containers. Data stays. |
| `docker compose down -v` | Also deletes the database volume. The next start is empty. |

## Option B: Local development

Use this path when you want hot reload for both apps.

### 1. Prepare the environment

```bash
cp .env.example .env
```

Edit `.env` for local runs. The example file uses Docker host names, so change
two values:

```dotenv
DATABASE_URL=postgresql+psycopg://taskforge:test@localhost:5432/taskforge
BACKEND_URL=http://localhost:8000
```

Set `JWT_SECRET_KEY` to a random value as in Option A.

Make sure PostgreSQL has the user, password, and database in your
`DATABASE_URL`. Create the database first if needed:

```bash
psql -U postgres -c "CREATE USER taskforge WITH PASSWORD 'test' CREATEDB;"
psql -U postgres -c "CREATE DATABASE taskforge OWNER taskforge;"
```

The `CREATEDB` right lets the backend tests create and drop their test
database.

### 2. Start the backend

Run from the repository root:

```bash
python -m venv .venv
.venv/Scripts/activate        # Windows (Git Bash)
# source .venv/bin/activate   # macOS / Linux
pip install -r backend/requirements-dev.txt

cd backend
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

Check http://localhost:8000/health. It returns `{"status": "ok"}`.

### 3. Start the frontend

Open a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:3000. The dev server sends `/api/*` to `BACKEND_URL`.

## Run the checks

Backend, from `backend/`:

```bash
../.venv/Scripts/python -m ruff check app tests migrations
../.venv/Scripts/python -m pytest -q
```

Frontend, from `frontend/`:

```bash
npm run lint
npm test
npm run build
```

Notes:

- Pytest uses a separate database. Its name is the `DATABASE_URL` name plus
  `_test`, or `TEST_DATABASE_URL` when set. The test run drops and recreates
  this database. Do not point it at real data.
- Do not run `npm run build` while `npm run dev` is running. Both use the
  `.next` folder.

## Troubleshooting

| Symptom | Cause | Fix |
| --- | --- | --- |
| `POSTGRES_PASSWORD must be set in .env` | `.env` is missing or has no password | Copy `.env.example` to `.env` and set `POSTGRES_PASSWORD` |
| Backend exits: `JWT_SECRET_KEY must be a strong secret (32+ chars) in production.` | `ENVIRONMENT=production` with a short or default secret | Set a random secret of 32 or more characters |
| Backend exits: `COOKIE_SECURE must be true in production.` | `ENVIRONMENT=production` with `COOKIE_SECURE=false` | Set `COOKIE_SECURE=true` or use `ENVIRONMENT=development` |
| Backend exits with a policy error | `policies.yaml` or `AUTHORIZATION_POLICY_PATH` is invalid | Read the error, fix the YAML, restart the backend |
| `/health` returns `503` | The database is not reachable | Wait for the database, or check `DATABASE_URL` and the password |
| Login returns `429` | More than `LOGIN_RATE_LIMIT` attempts in the window | Wait 60 seconds. Raise `LOGIN_RATE_LIMIT` if you need more. |
| The app loads, but data requests fail | The backend is down, or `BACKEND_URL` is wrong | Start the backend. In Docker, rebuild the frontend after changing `BACKEND_URL`. |
| `docker compose up` fails: port is in use | Another process uses port 3000 or 8000 | Set `FRONTEND_PORT` or `BACKEND_PORT` in `.env` |
| `npm run build` fails after running dev | `.next` output is mixed | Stop dev, delete `frontend/.next`, then build again |
| `alembic` cannot connect | PostgreSQL is not running, or the URL or password is wrong | Start PostgreSQL. Check `DATABASE_URL` in `.env`. |
| `psql: FATAL: database "taskforge" does not exist` | The database was not created | Run the two `psql` commands in Option B |

## Next steps

- [README](README.md): features, stack, environment variables, API overview.
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): layers, data model, request
  flow, deployment.
- [docs/API.md](docs/API.md): endpoint reference with examples.
- [docs/PBAC.md](docs/PBAC.md): access control rules and policy format.
- Swagger UI at http://localhost:8000/docs: try endpoints in the browser.
