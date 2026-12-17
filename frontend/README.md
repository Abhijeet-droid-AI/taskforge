# TaskForge frontend

Next.js (App Router) + React + TypeScript + Tailwind CSS + shadcn/ui client.

## Scripts

```bash
npm install
npm run dev      # http://localhost:3000
npm run build
npm run start
npm run lint
npm test         # Vitest + React Testing Library
```

## API connection

The browser calls `/api/*` on the frontend origin. `next.config.ts` rewrites those
requests to the FastAPI backend using `BACKEND_URL` (default `http://localhost:8000`).
The backend HttpOnly auth cookie stays first-party.

For local development, start the backend on port 8000 and run `npm run dev` here.
