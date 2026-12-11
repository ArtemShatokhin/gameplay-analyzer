# backend/steps

The pipeline's steps, one plugin package per step, grouped by the stage that runs them (`STAGES` in
`backend/core`). `backend/pipeline` composes them into the job graph and finds them by name through the registry;
a step never imports another step.

| Folder | Package | Stage | Slot |
|---|---|---|---|
| `preprocessing/ingest/` | `gameplay-ingest` | preprocessing | `ingest` |
| `preprocessing/sampling/` | `gameplay-sampling` | preprocessing | `sampling` |
| `preprocessing/first_pass/` | `gameplay-first-pass` | preprocessing | `first_pass` |
| `preprocessing/heatmap/` | `gameplay-heatmap` | preprocessing | `heatmap` |
| `preprocessing/segments/` | `gameplay-segments` | preprocessing | `segments` |
| `preprocessing/default_set/` | `gameplay-default-set` | preprocessing | `default_set` |
| `analysis/` | `gameplay-analysis` | analysis | `analysis` (one Claude Sonnet 5.5 agent) |
| `review/proof_check/` | `gameplay-proof-check` | review | `proof_check` (`claude` built; not yet scored on the blind cards) |
| `agent_kit/` | `gameplay-agent-kit` | none | not a step: the call, tool loop, look and grab shared by the agent steps and `backend/chat` |

A new step: its name in `STAGES` and its title and description in `STEP_INFO` (`core`), a method named after its slot
on `JobSteps` in `backend/pipeline/gameplay_pipeline/graph.py` (what it reads from the state and returns to it), a saver for its output in `backend/db`, and its package in its stage's
folder here, added to the workspace members. A step that takes more than a few seconds reports what it is doing with
`ctx.progress(message, done, total)` (say, seconds decoded of the recording's length); the run page shows it.

The stubs report progress over their own work (key frames, sections, findings) through `gameplay_core.stubs.paced`,
spread over `GA_STUB_STEP_SECONDS` (0 by default: instant). The stub analysis and proof check also report sample
tool calls whose inputs fit the real tools' schemas (tested), so the run page's live views can be tried locally
without a model. No real step reports progress yet; the new preprocessing steps will be the first.

## Commands
```bash
uv run --package gameplay-<step> pytest backend/steps/<path>       # unit; agents use a fake client, recorded responses
uv run --package gameplay-<step> pytest backend/steps/<path> -m paid   # real API: state the cost and ask first
```

## Conventions for every agent (the agent steps here and `backend/chat`)
- **Use the Anthropic Python SDK directly** (`anthropic` 2.18) inside the model node, not a LangChain chat model
  wrapper. Prompt caching, strict tools, adaptive thinking and image blocks then behave exactly as measured.
  LangGraph supplies the loop, checkpoints and retries.
- **Stream every call** and take `get_final_message()`. With max_tokens at 128,000 a non-streamed call can hit the
  request time-out.
- **Tools are strict** (`"strict": true`, `additionalProperties: false`).
- **Tool errors** go back to the model as `tool_result` with `is_error: true` and the message. Never raise them out
  of the graph; the model corrects itself.
- **Model ids, effort and budgets** come from settings, and their defaults carry their source. Changing them is
  "ask first".
- **Prompts** live in text files next to the code, under version control. A prompt change is a behaviour change.
- **Cost:** every call's usage (input, output, cache write, cache read) is priced from `core`'s table and recorded on
  the step run with `ctx.record_usage` as the call ends. Check the budget after each call; when it is passed, stop
  with status `budget`.
- **Activity:** pass `on_tool_call=ctx.record_tool_call` to the kit's `Agent`, so each tool call reaches the run
  page's live feed as it ends.
- **Builder, not worker:** when an agent's output is wrong, fix its instructions, tools, context or workflow and run
  it again. Never edit findings or reports by hand.
- **Trust the model's judgment:** tools check their inputs (a range, a checklist item) and do not second-guess what
  the model saw.
- **Unit tests** use a fake client that replays recorded responses. No unit test touches the network.
