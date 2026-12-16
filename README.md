# TaskForge

A production-oriented project management platform (inspired by Jira and Trello) built for the Finbase Full Stack Engineer assignment. TaskForge uses a centralized, YAML-configurable Policy-Based Access Control (PBAC) layer instead of role-based access control.

> **Status:** Under active development. Full documentation is added at the end of the build.

## Planned stack

| Layer | Technology |
|---|---|
| Frontend | Next.js (App Router), React, TypeScript, Tailwind CSS, shadcn/ui, TanStack Query, React Hook Form, Zod |
| Backend | Python, FastAPI, Pydantic, SQLAlchemy 2.0, Alembic |
| Database | PostgreSQL |
| Auth | JWT in an HttpOnly cookie, Argon2id password hashing |
| Authorization | Custom PBAC engine, policies in YAML |
| Tests | Pytest, HTTPX, Vitest, React Testing Library |
| DevOps | Docker, Docker Compose, GitHub Actions |

Full README sections (architecture, API, PBAC, setup, tests, trade-offs) will be documented once the implementation is complete and verified.
