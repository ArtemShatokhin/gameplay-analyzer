# frontend (React 19 + TypeScript + Vite)

The analyst's UI. It lists jobs, uploads a recording and starts a job, follows its steps, and retries or reruns a
failed step. It shows findings by role next to their proof frames, shows the reports, and hosts the chat.

## Commands (from the repo root)
```bash
npm --prefix frontend ci
npm --prefix frontend run dev          # Vite dev server; /api goes to VITE_API_URL (default http://127.0.0.1:8000)
npm --prefix frontend run test         # Vitest + Testing Library
npm --prefix frontend run typecheck
npm --prefix frontend run gen:api      # regenerate src/api/generated/schema.ts (openapi-typescript) from the running API
```

## Screens
`DESIGN.md` describes the screens (games, run page with video, role breakdowns, chat, run progress, costs) and
their design rules.

## Layout
- `src/api/generated/`: the generated API types. Never edit them by hand; regenerate after any API change.
  `src/api/client.ts` wraps them with openapi-fetch.
- `src/pages/`: games, one game's recordings, a run (steps, findings, reports and sections) and costs. Routing is the
  URL hash.
- `src/components/`: the parts of those pages: steps, findings with their proof frames, player, timeline, chat and
  dialogs.
- Server state goes through TanStack Query only: no copies in component state, and polling for job progress.

## Screens and what each must show
- **New job:** upload with progress, a plugin per slot (from `GET /plugins`, defaults preselected), and a fault
  injection option clearly marked as a demo of the failure path.
- **Job detail:** every step with its status, attempt, time, cost and error text. Retry for a stopped job (failed or
  budget): it sends `{"fail_steps": {}}`, so an injected fault is cleared and Retry always retries.
  "Rerun from here" on a step.
- **Findings:** grouped by role, then checklist item. Each finding shows its proof frame image (from
  `GET /videos/{id}/frame?t=`), its time and whether it was read or inferred. A proof-check flag shows when present.
- **Chat:** streamed answers. Frame references in an answer render as images.

## Rules
- **Frames load from the API.** Images come from the frame route URL, never as base64 in state.
- **UI text:** plain words for a game-studio reader, no em dashes, never "proof of concept".
- **Tests:** test what the analyst sees (Testing Library queries by role and text), not component internals.
- **Ask first:** new dependencies.
