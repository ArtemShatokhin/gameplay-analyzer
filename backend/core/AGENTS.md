# core (`gameplay-core`)

Contracts shared by every other package. When two packages need to agree on a shape, the shape lives here.
Contracts only: no I/O, no model calls, no video decoding.

## Commands
```bash
uv run --package gameplay-core pytest backend/core
uv run mypy backend/core/gameplay_core
```
After any change here, also run the tests of the packages that use what you changed (`grep -rl "<name>" --include=*.py .`).

## What lives here
- **Models** (Pydantic v2, JSON-serializable, since they travel through LangGraph state and the API):
  - `Video`: id, storage key, duration, fps, width, height.
  - `FrameRef`: video id, `t` in seconds from the start of the video, and kind (`first`, `settled`, `heatmap`,
    `grab`). A frame is never image bytes.
  - `Section`: video id, start, end, type, source (`first_pass` or `agent`) and the run that made it. The analysis
    agent's relabels are kept beside the first pass, never in place of it.
  - `Finding`: role, checklist item, summary, `t_start`, `t_end`, level, extra fields (name/value pairs), evidence
    (`read` or `inferred`), confidence, proof frame, and an optional free-text note.
  - `Report`, `Job`, `StepRun` (slot, plugin, version, status, attempt, timings, tokens, cost, error).
- **Roles and checklists**: the five roles (`game_designer`, `level_designer`, `economy_designer`, `producer`,
  `monetization`). Each has a title, the question it needs answered and its checklist items. The finding rules come
  along too (`ROLES` and `FINDING_RULES`). They must stay generic across genres: Pixel Flow (puzzle levels),
  Monopoly GO (board and dice with a meta layer) and Clash of Clans (base builder).
- **Section types**: `gameplay`, `menu`, `loading`, `ad`, `system`, with their descriptions (`SECTION_TYPES`).
- **Step interface**: a `Step` protocol with `slot`, `name`, `version` and `run(ctx, inputs) -> outputs`, plus one
  input model and one output model per slot. `StepContext` gives a step the object store, repositories, settings,
  a local path to the video, and a recorder for model-call cost.
- **For the UI:** `STEP_INFO` gives each slot a plain title, a description and the kinds of output it produces (the
  fields of its output model named in `OUTPUT_KINDS`: video, frames, sections, segments, findings, reports, checks),
  served by `GET /plugins`, so a new step shows in the UI without frontend work: give it an entry there. `Video` has
  `game_id` (the UI's games); the analysis agent still gets no game name (`metadata` in `backend/steps/agent_kit`).
  `StepContext` has listeners (`on_usage`, `on_tool_call`, `on_progress`, `on_output`) that the pipeline sets to
  store each model call, tool call, progress message and partial output (`save_partial`) the moment it happens.
- **Segments and the default set:** `STAGES` has `segments` and `default_set` after `heatmap`. `Segment` (video,
  start and end at its first and last heatmap frame, each burst's type, where each burst's last run ends) and
  `DefaultFrame` (t and its reasons). `AnalysisInput` carries the default frames.
- **Registry**: loads the entry-point group `gameplay_analyzer.steps`; names are `<slot>.<name>`. It looks plugins up
  by slot and name and lists them for the API.
- **Contract tests**: one reusable test suite per slot (under `gameplay_core.testing`). Every plugin of that slot runs
  it, which keeps plugins swappable.
- **Protocols**: `ObjectStore` (put, get, presigned URL) and the repositories that `backend/db` implements.
- **Settings**: pydantic-settings, read from environment variables. Every variable is listed in
  `deploy/.env.example`.
- **Prices**: the price table for each model that the cost recorder uses (`PRICES`). Changing it is "ask first".

## Rules
- Imports: the standard library, `pydantic` and `pydantic-settings` only. Nothing internal.
- Times are float seconds from the start of the video, with t = frame index / fps.
- A contract change is "ask first". Prefer additive, optional fields. When a slot's input or output changes, update
  its contract tests in the same change.
- Never put frame images, numpy arrays or SDK objects in a model. Large artifacts are referenced by object-store key.
