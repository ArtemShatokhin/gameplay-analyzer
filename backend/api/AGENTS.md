# backend/api (`gameplay-api`)

The FastAPI app the frontend talks to. It stores uploads, queues jobs, serves results and frames, lists plugins,
and streams the chat. It never runs a job.

## Commands
```bash
uv run --package gameplay-api pytest backend/api                    # SQLite and an in-memory object store
uv run --package gameplay-api uvicorn gameplay_api.main:app --reload   # local run; docs at /docs
```

## Routes (the contract the frontend's generated client is built from)
| Route | Does |
|---|---|
| `GET /health` | checks the database |
| `POST /videos` (form, optional `game_id`) | stores an upload in S3, streamed in parts, as `videos/<id>/source.<ext>` (the job's `ingest` step probes it, so a broken file fails visibly as a step). For local runs and the tests only: the hosted UI cannot send a recording through the API (`deploy/AGENTS.md`), so it uses `/uploads` |
| `GET /videos?game_id=` | videos newest first, each with its latest run (id, status, created, finished, cost); one game's when `game_id` is given |
| `PATCH /videos/{id}` | `{"game_id": ...}` puts a video in a game, or out of one with null |
| `POST /uploads`, `POST /uploads/{id}/complete` | the browser's upload: `POST /uploads {filename}` returns the video's id and a signed PUT link straight to the bucket (`upload_link_seconds`, 1 hour); the browser PUTs the file there; `complete {filename, game_id}` registers the video once the object exists (409 before that, and on a second call). The bucket allows PUT from the frontend's addresses (`s3_cors_origins`, set by `python -m gameplay_worker setup`) |
| `POST /jobs`, `GET /jobs`, `GET /jobs/{id}` | queues a job (video, plugin per slot, `fail_steps`); lists jobs; shows one with its step runs |
| `POST /jobs/{id}/retry` | queues a stopped job again, failed or over its budget (Retry always retries); the worker resumes it at the step that stopped. Optional body `{"fail_steps": {...}}` replaces the fault injection (`{}` clears it) |
| `POST /jobs/{id}/rerun?from=<stage>` | queues a finished job to run that stage (`preprocessing`, `analysis`, `review`) and every later one again. Per stage: LangGraph cannot fork inside a subgraph |
| `GET /jobs/{id}/findings`, `/reports`, `/sections`, `/frames` | results; findings filter by role and item, and carry the proof check next to the proof. Frames carry the step that found them (`slot`) and filter by it (`?slot=heatmap`). Sections: the first pass in time order, then the agent's relabels in the order it made them; laid over the first pass in that order, a later relabel wins where two overlap (the agent's own view, `sections()` in `backend/steps/analysis`) |
| `GET /videos/{id}/frame?t=&size=` | a JPEG cut on demand through `gameplay-media`, cached in S3 |
| `GET /plugins` | slots, stages, the plugins the workers registered (`plugins` table), the default per slot, and each slot's title, description and output kinds (`steps`, from `core`'s `STEP_INFO`), so the UI never hard-codes the steps |
| `GET /roles` | the five roles: title, question, checklist items |
| `GET /games?q=`, `POST /games` | games by name with recording counts (all, and analysed: at least one succeeded run), filtered by part of the name in any case; creates a game (409 when the name exists in any case) |
| `PUT /games/{id}/icon`, `GET /games/{id}/icon` | a game's optional icon (PNG, JPEG, WebP or GIF; no SVG, which can carry scripts), stored as `games/<id>/icon.<ext>`; without one the UI uses a frame of a recording |
| `GET /videos/{id}` | one video (file name, duration, codec, size) |
| `GET /videos/{id}/playback` | the video player's `src`: a 307 to a signed link to the bucket. Chrome seeks on that link itself, so the player loads the route again when the link has expired |
| `GET /jobs/{id}/segments`, `/default-frames` | the parts the segments step found inside the sections, in time order: first and last heatmap frame (`start`, `end`), each burst's type (`kinds`) and where each burst's last run ends (`burst_ends`); the frames the analysis reads first, in time order, each with its `reasons` (`section_edge`, `return_trip`, `segment_edge`, `after_burst`, `uncovered_scene`) |
| `PATCH /videos/{id}` with `filename`, `DELETE /videos/{id}` | rename (only the fields sent change; an empty name is 422); delete (204) removes the video's runs, steps, findings, reports, conversations, its objects in the bucket (`videos/<id>/`, `frames/<id>/`, `jobs/<job>/`), the LangGraph checkpoints of its jobs and chats, and the API's local copy; 409 with a plain message while a run is queued or running |
| `GET /jobs/{id}/activity?after=` | the agents' tool calls as they happen (tool, input, the text it got back, error or not, the step), oldest first; poll with `after` = the last id seen. A step's progress and cost so far are on `GET /jobs/{id}`'s steps |
| `GET /jobs/{id}/conversations`, `POST /jobs/{id}/conversations` | a run's chat conversations, newest first (title = the first question, mode, cost); starts one: 201, 409 while the run is queued or running. Mode `continued` continues the analysis conversation, `fresh` starts from the analysis set-up with read-only tools (backend/chat/AGENTS.md) |
| `GET /conversations/{id}` | one conversation |
| `GET /conversations/{id}/messages` | its messages as the UI shows them: `user` (the question), `assistant` (text and tool calls with their input), `tool` (a tool's text result, `tool_use_id`); the analysis's own messages and the rules are left out |
| `POST /conversations/{id}/messages` | `{"text": ...}` asks a question; the answer comes as server-sent events, one `ChatEvent` JSON per `data:` line: `text` pieces, `tool` (a call with its input and result text), then `done` (status, the conversation's cost so far) or `error`. 409 while it answers another question. `fetch` with a stream reader, not `EventSource` (that only sends GET) |
| `GET /costs` | the total of every run (failed ones too), hours of video and cost per hour over the succeeded runs, each step's cost per hour, and each run with its cost by step and by model (requests, tokens, cost). Chat costs apart: `chat_usd` per run and in total, not in the runs' cost or the cost per hour |

## Rules
- **Typed responses.** Every route declares a `response_model`. The OpenAPI schema is the frontend's contract, so a
  route change means `npm --prefix frontend run gen:api` in the same change.
- **Progress by polling.** Job progress uses `GET /jobs/{id}` polling (TanStack Query in the UI). Only the chat
  streams.
- **Auth.** Every route depends on `current_user`. With `GA_ACCESS_TEAM_DOMAIN` and `GA_ACCESS_AUD` set (hosted,
  behind Cloudflare Access) it checks the `Cf-Access-Jwt-Assertion` token (`access.py`, Cloudflare's "Validate
  JWTs" steps) and returns the email; no valid token is 401. Unset (Docker Compose): a fixed analyst. `/health` is
  behind it too, so a Railway healthcheck on it would fail.
- **Frames.** The frame route reads the video from S3 into a local cache and never sends whole videos to the browser.
  Playback and uploads go between the browser and the bucket through presigned URLs, never through the API.
  Presigned URLs use the storage address the browser can reach, a setting of its own (inside Docker Compose the API
  reaches storage at `http://s3:9000`).
- **The chat runs here:** its own LangGraph graph with the Postgres checkpointer, one thread
  per conversation (`backend/chat/AGENTS.md`). The API needs the checkpointer the worker already has.
- **Planned routes** are marked "not built" in the table; `frontend/DESIGN.md` says which screen uses each.
- **Errors:** a retry or rerun the job's state does not allow is 409; an unreadable video or a time outside it
  is 422; an unknown plugin or slot in `POST /jobs` is 422.
- **Thin routes.** Business logic stays out of route functions: they call repositories and `core` services.
- **Retry and rerun** only write a request to the database. The worker does the work.
