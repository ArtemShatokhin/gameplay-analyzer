# gameplay-analyzer

Turns gameplay recordings of a mobile game into findings for five studio roles (game designer, level designer,
economy designer, producer, monetization and LiveOps manager). Each finding has a proof frame, which is a video and
a time. Each role also gets one report. An analyst uploads a recording, starts a job and follows it step by step.
They can retry or rerun a failed step, read findings next to their frames, and ask a chat agent about the results.

The design and its measurements are in `docs/design.md`, the service structure in `docs/service.md` (both in Russian).

## Map
Two sides: `frontend/` (the UI) and `backend/` (every server-side package). The steps sit in `backend/steps/`,
grouped by the pipeline stage that runs them.

| Folder | Package | What it holds |
|---|---|---|
| `frontend/` | npm | React 19 + TypeScript + Vite UI |
| `backend/core/` | `gameplay-core` | Contracts only: Pydantic models, roles and checklists, step plugin interface and registry, settings, storage and repository protocols |
| `backend/media/` | `gameplay-media` | Video decoding and frame work: cut a frame at t, thumbnails, time strip, contact sheets (the steps and the API's frame route use it) |
| `backend/steps/agent_kit/` | `gameplay-agent-kit` | Shared by the agents (the agent steps and the chat): streamed Claude call, tool loop, look and grab. Not a step |
| `backend/steps/preprocessing/ingest/` | `gameplay-ingest` | Probes the stored upload: duration, frame rate, size, codec (plugins `pyav`, `stub`) |
| `backend/steps/preprocessing/sampling/` | `gameplay-sampling` | Key frames (first and settled frame of each scene) and per-pixel change maps |
| `backend/steps/preprocessing/first_pass/` | `gameplay-first-pass` | Screen types to sections (plugins `gemini`, `stub`) |
| `backend/steps/preprocessing/heatmap/` | `gameplay-heatmap` | Activity maps per screen type and an event trigger that adds frames |
| `backend/steps/preprocessing/segments/` | `gameplay-segments` | The parts inside each section (popup, tutorial, tooltip), named by Gemini (plugins `gemini`, `stub`) |
| `backend/steps/preprocessing/default_set/` | `gameplay-default-set` | The frames the analysis agent sees by default, each with its reasons (plugins `trips`, `stub`) |
| `backend/steps/analysis/` | `gameplay-analysis` | The analysis agent: Sonnet 5.5 moving through the timeline, as a LangGraph subgraph |
| `backend/steps/review/proof_check/` | `gameplay-proof-check` | Checks each finding's proof frame; moves or flags it |
| `backend/pipeline/` | `gameplay-pipeline` | The job graph only: composes the stage subgraphs; plugin selection, retries, fault injection |
| `backend/chat/` | `gameplay-chat` | The analyst's chat: continues the analysis agent's conversation, its own LangGraph graph; the API runs it |
| `backend/db/` | `gameplay-db` | SQLAlchemy models, Alembic migrations, repositories |
| `backend/api/` | `gameplay-api` | FastAPI app |
| `backend/worker/` | `gameplay-worker` | Takes jobs off the queue and runs the job graph |
| `deploy/` | none | Docker Compose stack, Dockerfiles, `.env.example` |
| `evals/` | `gameplay-evals` | Offline evaluation, not part of the running service: reference sets, blind proof-check cards, scoring |
| `docs/` | none | Design document and service walkthrough (Russian), their figures and PDF build |

- Each Python folder is a uv workspace member with its own `pyproject.toml`, `gameplay_<name>/` (the package) and `tests/`.
- Distribution names use hyphens (`gameplay-first-pass`). Import names use underscores (`gameplay_first_pass`).
- The nearest AGENTS.md wins. Read the file in the folder you change before you change anything there.
- Paths in every AGENTS.md are relative to this folder (the repo root), wherever the file sits:
  `backend/media/AGENTS.md` is the media file.

### Dependency direction
`core` <- `media` <- steps (`backend/steps/*`) <- `pipeline` <- `backend/worker`
- `core` imports nothing internal. `media` imports only `core`.
- A step imports `core` and `media`, and an agent step also `agent_kit`. It never imports `pipeline`, `db`,
  `api`, `worker` or another step. Steps exchange data
  only through `core` models.
- `pipeline` finds steps through the registry (entry points) and never imports a plugin module.
- `backend/db` implements the repository protocols defined in `core`.
- `backend/chat` uses `agent_kit` and the analysis step's tools and prompt (it continues that agent).
- `backend/api` uses `core`, `media`, `db`, `backend/chat` and the pipeline registry (to list plugins). It queues
  jobs and never runs them.
- `frontend` talks only to the API, through the generated client.
- `evals` may import any package. No package imports `evals`.

## How a job runs
1. The API stores the upload in S3 (RustFS in compose). It writes a `jobs` row with status `queued` and the chosen plugin for
   each slot.
2. The worker claims the job (`FOR UPDATE SKIP LOCKED`). It runs the job graph with `thread_id` = job id and the
   Postgres checkpointer.
3. The job graph is three stages: the preprocessing subgraph (ingest, sampling, first_pass, heatmap, segments,
   default_set), then the analysis subgraph, then the review subgraph (proof_check). Each step writes a `step_runs` row with its status,
   attempt, timings, cost and error.
4. When a step fails, its node's retry policy runs first (temporary errors only). If the step still fails, the job
   stops as `failed` (or `budget` when an agent passed its limit) and the UI shows the step and its error. Retry works
   on both and resumes the same thread, so finished steps do not run again. "Rerun from
   here" works per stage: it replays from the checkpoint taken before that stage, since LangGraph cannot fork
   inside a subgraph. Retry and rerun only queue a request in `jobs`; the worker does the work.
5. Results are stored as findings and reports. A finding holds its role, checklist item, times and proof frame
   (video + t). The UI gets frame images from the API, which cuts them on demand.

## Commands (run from this folder)
```bash
uv sync                                                    # install the whole workspace
uv run --package gameplay-sampling pytest backend/steps/preprocessing/sampling      # focused tests: one package
uv run --package gameplay-db pytest backend/db -m integration         # needs postgres + s3 (below), see markers
uv run ruff check <folder>
uv run ruff format <folder>
uv run mypy <folder>/gameplay_<name>
npm --prefix frontend ci
npm --prefix frontend run test        # also: typecheck, gen:api (no lint set up yet)
docker compose -f deploy/docker-compose.yml up -d postgres s3         # services for integration tests
docker compose -f deploy/docker-compose.yml up --build                # whole stack (ports: deploy/AGENTS.md)
```
Test markers:
- unmarked: unit tests, with no network and no model calls. A plain `pytest` runs only these.
- `integration`: needs Postgres and S3 from compose, reached through `GA_TEST_DATABASE_URL` (and `GA_S3_ENDPOINT_URL`,
  `GA_S3_ACCESS_KEY`, `GA_S3_SECRET_KEY` for the S3 test). See `backend/db/AGENTS.md`.
- `paid`: calls a real model API. Never run without the project owner's OK and a stated cost.

Docker Desktop must be running before any compose command.

## Done means
- While iterating, run only the changed package's tests. If you changed `core`, also run the tests of the packages
  that use what you changed.
- Ruff and mypy are clean on the folders you touched.
- The change is reachable: an API route, a registered and selectable plugin, or a UI path calls it. Passing unit tests
  alone is not done.
- Only before merging: the full suite, plus the compose end-to-end check (`uv run --package gameplay-api python
  deploy/e2e.py` against the running stack). On stub plugins, an uploaded fixture clip
  must finish its job with a proof frame showing in the UI. A job with an injected fault must show the failed step and
  succeed after a retry.

## Plugins
- Slots: `ingest`, `sampling`, `first_pass`, `heatmap`, `segments`, `default_set`, `analysis`, `proof_check`.
  Implementations register under the entry-point group `gameplay_analyzer.steps` as `<slot>.<name>`.
- Every slot has a `stub`: deterministic, no model calls, with output shaped like the real step's. The tests and
  `deploy/e2e.py` run on stubs and name them.
- **Every run is a live run:** a slot runs its real plugin (`LIVE_PLUGINS` in
  `backend/core/gameplay_core/settings.py`) unless `GA_DEFAULT_PLUGINS` or the job names another. The job records
  which plugin and version ran each step.
- Fault injection: the job option `fail_steps` makes the named steps raise, which shows and tests the failure path.
  It is off by default; the UI does not offer it (the tests and `deploy/e2e.py` use it).
- To add a plugin: write a module, add an entry point, and pass the slot's contract tests from `core`. Pipeline code
  does not change.

## Project rules
- Test first for backend code: write or adjust the test, see it fail, then implement it, following the package's
  test patterns.
- DRY: grep before writing a helper. Contracts belong in `core` and frame code in `media`; never copy them.
- No invented values. Every constant has a comment that says where its value comes from: a measurement and its
  result, a rule derived from data, or a library default. Comments and docs state the reason itself and never cite a
  development log, a person, a decision date or the earlier prototype. A new threshold, limit, timeout or count
  needs the project owner's OK before it is committed.
- Never hand-patch model output. When output is wrong, fix the prompt, tools, context or workflow, then run it again.
- Leave judgment to the models: no regex or rule checks for what a model can see itself. Deterministic code is for
  workflow control, tool-input validation and security.
- When stuck, give one problem, three options and one recommendation, then wait for the project owner.
- In docs and UI text: no em dashes.

## Boundaries
**Always**
- Keep a frame as (video id, t). Images go to S3 or are cut on demand, never into Postgres or graph state.
- Keep step inputs and outputs as `core` models so plugins stay swappable.
- Record each model call's tokens and cost on its step run.

**Ask first**
- A new dependency, or any Alembic migration.
- A change to a `core` contract.
- A change of model, effort level or price table.
- Any run that spends API money: state the estimated cost.
- Deleting data in S3 or Postgres.

**Never**
- Commit secrets or print keys. `.env` stays out of git; it holds `ANTHROPIC_API_KEY` and `GEMINI_API_KEY`.
- Edit generated code (the frontend API client) or a migration that has already been applied.
- Run `paid` tests or real-model jobs without the project owner's OK.

## Versions (latest releases as of December 2026)
- Python 3.12.
- langgraph 1.3 and langgraph-checkpoint-postgres 3.2. Node timeouts and error handlers need langgraph 1.2 or later.
- anthropic 2.18, google-genai 3.8.
- fastapi 0.166, sse-starlette 3.7, sqlalchemy 2.1, alembic 1.20, psycopg 3.3, pydantic-settings 2.16, boto3 1.44.
- av (PyAV) pinned to 19.0.2 for decoding: its wheels bundle FFmpeg with libdav1d, so AV1 decodes on Linux too.
  It gave the same frames and times as OpenCV 4.12 at 18 points across the three games (measured).
- opencv-python-headless pinned to 4.12 for image work (resize, JPEG) and the sampling measurements. 5.x is out;
  re-measure before moving to it.
- scikit-image 0.26.
- Frontend: React 19.3, TypeScript 5.9 (openapi-typescript needs 5.x), Vite 8.4, TanStack Query 5, Vitest 5.
