# backend/steps/agent_kit (`gameplay-agent-kit`)

What the agents share, so they never import each other: the streamed Claude call, the tool loop, and the `look` and
`grab` tools. Used by `analysis`, `proof_check` and the first pass's `haiku` plugin. No slot of its own.

## Commands
```bash
uv run --package gameplay-agent-kit pytest backend/steps/agent_kit
uv run mypy backend/steps/agent_kit/gameplay_agent_kit
```

## What is here
- `calls.py`: `call()` streams one request (max_tokens 128,000, the output limit of Sonnet 5.5 and Haiku 5.5),
  prices its usage from `core` and records it. `dump_block()` serializes a reply's block exactly as the SDK sends it
  back (`openapi_model_dump`), so cached prefixes stay byte-identical. `THINKING` is adaptive, summarized thinking.
- `loop.py`: `Agent` runs a model node and a tools node as a LangGraph graph until the toolbox has nothing left
  (`DONE`) or the cost passes the budget (`BUDGET`). Its behaviour:
  - tool errors go back as `is_error` results;
  - an early `end_turn` is answered with the toolbox's `unfinished()` text;
  - any other stop reason raises;
  - with `stop_when_done`, the run ends right after the tool call that leaves nothing unfinished (the proof
    check's verdict), instead of one more model turn whose output nobody reads.
- `gemini.py`: what the Gemini steps share (`first_pass.gemini`, `segments.gemini`): `MODEL` (Gemini Decision 1),
  `RECORDING` (never the game's name), the client, image and text blocks, `ask` (one choice question) and `usage`.
- `parallel.py`: `in_parallel(fn, items, workers, on_result)`, results in input order; `on_result` runs in the
  calling thread, so usage and progress are recorded there. The Gemini steps run `gemini_parallel_requests` (a
  setting, 16, not measured) requests at once.
- `frames.py`: `FrameTools.look` / `grab` and their strict tool definitions. The look resolution floor comes from
  settings (`look_resolution`, 70, chosen, not measured). `grab` stores the full frame in the frame cache, so the
  UI's proof frame is already there.
- `frames.py` also has `metadata(video)` (the agents get the file name and the video's properties, not a game
  name) and `FrameTools.ref(t)`, the frame at t with its key frame's kind, or `grab`.
- **Saved conversations, `saved.py`:** `save_conversation` writes an agent's model, effort, `system` blocks, `tools`
  and messages (with `image_ref`s) to `<prefix>/conversation.json`, and each image block to `<prefix>/images/<ref>`
  (refs are the API's tool-use id and the block's index, so they never clash between runs).
  `load_conversation` reads it back, `copy_conversation` copies it, and `StoredImages` is the `images` mapping that
  reads image blocks from the store. For the chat, `Agent(..., system_blocks=, images=, checkpointer=, on_text=)`
  compiles the same loop with a checkpointer; `turn(thread_id, new, seed=)` continues a thread (seeded from a saved
  conversation on its first turn) and `history(thread_id)` reads it. `on_text` gets the answer's text as it streams.
- `testing.py`: `FakeClient`, `reply`, `text`, `tool_use` for unit tests that replay scripted replies.

## Rules
- **Caching:** the system prompt and the request carry `cache_control`. Messages are append-only, and replies go back
  unchanged, thinking blocks included. A test checks that each request extends the previous one.
- **No image bytes in graph state.** Tool results hold `image_ref`s, and the blocks stay in the `Agent` for the
  run. A test checks it.
- **No checkpointer in the steps** (`compile(checkpointer=False)`; the chat's graph has one). A step that stops
  part-way runs again from its start (untested against real crashes). LangGraph's default recursion limit (25 steps)
  would stop a run after 12 turns, so the limit is set to `sys.maxsize` and the budget is the only stop.
- **Retries:** API errors that survive the SDK's own retries go up to LangGraph's retry policy, which reruns the whole
  step. The budget applies per attempt.
