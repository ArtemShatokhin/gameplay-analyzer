# backend

Every server-side package: the processing (contracts, frame work, steps, the job graph, the chat) and the service
around it (database, API, worker). One PostgreSQL database and one S3 bucket.

| Folder | Package | Role |
|---|---|---|
| `core/` | `gameplay-core` | Contracts: models, roles, step interface and registry, settings, protocols |
| `media/` | `gameplay-media` | Frames from video: cut at t, thumbnails, contact sheets |
| `steps/` | several | The pipeline steps, grouped by stage, and the agent kit they share (`backend/steps/AGENTS.md`) |
| `pipeline/` | `gameplay-pipeline` | The job graph: stage subgraphs, the step wrapper, start, resume and rerun |
| `chat/` | `gameplay-chat` | The analyst's chat, its own LangGraph graph; the API runs it |
| `db/` | `gameplay-db` | Tables, migrations, repositories (implements `core` protocols), S3 store |
| `api/` | `gameplay-api` | FastAPI: uploads, jobs, results, frames, plugins, chat |
| `worker/` | `gameplay-worker` | Claims queued jobs and runs the job graph |

## Commands
```bash
docker compose -f deploy/docker-compose.yml up -d postgres s3         # from the repo root, for integration tests
uv run --package gameplay-<pkg> pytest backend/<folder>
uv run --package gameplay-<pkg> pytest backend/<folder> -m integration
```

## How the parts share Postgres
- App tables (videos, jobs, step runs, findings and so on) are created by Alembic in `db/`.
- The job queue is the `jobs` table itself: the API inserts, and the worker claims with `FOR UPDATE SKIP LOCKED`. There
  is no separate broker.
- The `plugins` table lists what the workers can run: each worker writes its plugins when it starts, and the API
  lists them from there.
- LangGraph checkpoints use the tables `PostgresSaver.setup()` creates. Alembic does not manage them.
- The API and the worker never call each other. They meet only in the database and in S3.

## Rules
- Repositories return `core` models, never SQLAlchemy objects outside `db/`.
- Settings come from `core` (environment variables, listed in `deploy/.env.example`).
- A frame is (video id, t) in every table, never image bytes.
