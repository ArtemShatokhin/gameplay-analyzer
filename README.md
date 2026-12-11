# Gameplay Analyzer

A service that turns a gameplay recording of a mobile game into findings for five studio roles: game designer,
level designer, economy designer, producer, and monetization and LiveOps manager. Each finding comes with the frame
that proves it, and each role gets a report. An analyst uploads a recording, follows the run step by step, reads the
findings next to the video and asks a chat about the results.

## Documents

- `docs/design.pdf`: the design document (part 1 of the task).
- `docs/service.pdf`: how the parts of the service connect in code, and what happens when a step fails (part 2).

Both are in Russian, like the task. Their sources are `docs/design.md` and `docs/service.md`.

## Try it

Hosted: https://gameplay-analyzer.artemy-shatohin.workers.dev. Sign in with a `@sensortower.com` email address; a
one-time code is sent to it. The recordings from the task are already uploaded.

Locally, with Docker:

```bash
cp deploy/.env.example deploy/.env      # add ANTHROPIC_API_KEY and GEMINI_API_KEY
docker compose -f deploy/docker-compose.yml --env-file deploy/.env up -d --build
uv run --frozen python deploy/e2e.py    # end-to-end check on stub steps (no model calls)
```

The UI opens at http://127.0.0.1:8080, and the API is under `/api` on the same address.

## Layout

- `backend/`: the Python packages (one uv workspace): contracts in `core`, the pipeline steps in `steps/`, the job
  graph in `pipeline`, plus `db`, `api`, `worker` and `chat`.
- `frontend/`: the UI (React, TypeScript, Vite).
- `deploy/`: Docker Compose, Dockerfiles and the Cloudflare Worker that serves the hosted UI.
- `evals/`: offline quality evaluation, not part of the running service.
- `docs/`: the two documents, their figures and the PDF build.

`AGENTS.md` files in each folder describe that part of the code in more detail.

## Tests

```bash
uv sync
uv run pytest                    # backend unit tests: no network, no model calls
npm --prefix frontend ci
npm --prefix frontend run test
```
