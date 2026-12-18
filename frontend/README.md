# TaskForge frontend

Next.js 15 (App Router) client for TaskForge. It uses React 19, TypeScript,
Tailwind CSS v4, and shadcn/ui (Base UI). Server state uses TanStack Query.
Forms use React Hook Form and Zod.

For the full project (backend, database, Docker), see the root
[README](../README.md).

## Requirements

- Node.js 22
- npm
- The FastAPI backend running on port 8000 (or set `BACKEND_URL`)

## Quick start

```bash
npm install
npm run dev
```

Open http://localhost:3000. The dev server proxies `/api/*` to
`BACKEND_URL` (default `http://localhost:8000`). Start the backend first.

## Scripts

| Script | What it does |
| --- | --- |
| `npm run dev` | Start the dev server with Turbopack on port 3000 |
| `npm run build` | Production build (`output: "standalone"`) |
| `npm run start` | Serve the production build |
| `npm run lint` | ESLint |
| `npm test` | Vitest in run mode (React Testing Library, jsdom) |

## API connection and auth

The browser never calls the backend origin directly. `apiFetch` in
`src/lib/api.ts` sends requests to `/api/v1/*` with `credentials: "include"`.
`next.config.ts` rewrites `/api/:path*` to `${BACKEND_URL}/api/:path*`.

Because the call is same-origin, the backend HttpOnly auth cookie stays
first-party. JavaScript cannot read the token, and no CORS setup is needed in
the browser.

Protected pages are wrapped in `AppShell`. It calls `useCurrentUser()`. When
the session is missing or expired, it redirects to `/login`.

Errors are parsed into `ApiError` with the backend code, message, details,
and `request_id`. Failed `4xx` responses are not retried. Other failures are
retried once.

## Environment variables

| Variable | Used by | Default | Notes |
| --- | --- | --- | --- |
| `BACKEND_URL` | Next.js server | `http://localhost:8000` | Destination of the `/api/*` rewrite |

There are no `NEXT_PUBLIC_*` variables. The browser always uses relative
`/api/v1` paths.

`next.config.ts` reads `BACKEND_URL` at build time. In Docker, the image is
built with `ARG BACKEND_URL=http://backend:8000`, and the runner serves the
standalone build with `node server.js` on port 3000.

## Routes

| Path | Page |
| --- | --- |
| `/` | Entry page; redirects to `/dashboard` when signed in, else `/login` |
| `/login` | Sign in |
| `/register` | Create an account |
| `/dashboard` | Counts for the current user |
| `/projects` | Project list and create dialog |
| `/projects/[id]` | Project detail: members and task list |
| `/tasks/[id]` | Task detail: edit, status moves, delete |
| any other | Not-found page |

`src/app/(auth)/` holds the auth pages with their own layout.
`src/app/(app)/` holds the signed-in pages inside `AppShell`.

## Project structure

```
src/
|-- app/
|   |-- (auth)/            # login, register
|   |-- (app)/             # dashboard, projects, tasks (signed-in area)
|   |-- layout.tsx         # root layout, fonts, providers
|   `-- globals.css        # Tailwind v4 and theme tokens
|-- components/
|   |-- app-shell.tsx      # header, navigation, account menu
|   |-- providers.tsx      # TanStack Query client and toaster
|   |-- ui/                # shadcn/ui primitives
|   |-- auth/              # login and register forms
|   |-- projects/          # project form, members card, add-member dialog
|   `-- tasks/             # task list, task form dialog, badges
|-- lib/
|   |-- api.ts             # apiFetch, ApiError, error helpers
|   |-- queries.ts         # query keys and TanStack Query hooks
|   |-- schemas.ts         # Zod form schemas
|   |-- types.ts           # shared TypeScript types
|   `-- format.ts, utils.ts
`-- test/setup.ts          # Vitest setup
```

## Data flow

- `src/lib/api.ts`: one fetch wrapper. It adds JSON headers, sends cookies,
  turns error responses into `ApiError`, and skips retries on `4xx` errors.
- `src/lib/queries.ts`: one hook per API operation (`useProjects`,
  `useTasks`, `useCreateTask`, `useTransitionTask`, ...). Mutations
  invalidate the related `queryKeys` so lists and counts refetch.
- `src/lib/schemas.ts`: Zod schemas shared by the forms. The same rules are
  checked again by the backend.
- Permission-sensitive buttons (edit, delete, complete, member actions) are
  shown based on the current user and resource facts. This is only for
  usability. The backend checks every request with PBAC.

## Tests

Vitest with jsdom and React Testing Library. The suite has 11 tests:

- `src/lib/__tests__/api.test.ts` — error helpers and form schemas
- `src/components/auth/__tests__/login-form.test.tsx` — login validation and
  submit behavior
- `src/components/tasks/__tests__/task-badges.test.tsx` — status and priority
  badges

```bash
npm test
```

## Linting and build checks

```bash
npm run lint
npm run build
```

Do not run `npm run build` while `npm run dev` is running. Both use the
`.next` folder and can corrupt each other's output.

## Docker

The `Dockerfile` is a multi-stage build on `node:22-alpine`:

1. Install dependencies with `npm ci`.
2. Build with `ARG BACKEND_URL=http://backend:8000` and `npm run build`.
3. Copy the standalone output and static files into a `node:22-alpine`
   runner image. The runner runs as the non-root user `nextjs` and starts
   with `node server.js` on port 3000.

The Compose service `frontend` depends on `backend` and sets `BACKEND_URL`
to `http://backend:8000`. To change the backend URL after a build, rebuild
the image, because the rewrite is fixed at build time.
