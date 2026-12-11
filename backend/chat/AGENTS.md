# backend/chat (`gameplay-chat`)

The chat the analyst uses in the UI about one finished run: "what did the economy designer get?", "show me the
first shop visit", "why is this finding flagged?". It continues the analysis agent's own conversation. Tested with
scripted model replies only: no real chat question has been asked yet (a paid call).

## Where things are
- `gameplay_chat.Chat` (`chat.py`): `start(job_id)` picks the mode and adds the `conversations` row, `ask(id,
  question, on_event)` answers one question and sends events, `messages(id)` reads the UI's messages from the
  thread. One question at a time per conversation (`ChatBusy`): two turns would start from the same checkpoint and
  the later save would drop the other question.
- `prompts/continued.md` and `prompts/fresh.md`: the rules message after the first question. Continued gets the
  proof check's verdicts; fresh gets the recording's metadata, sections and the verdicts.
- The kit does the conversation work: `gameplay_agent_kit.saved` (save, load, `StoredImages`) and `Agent.turn` /
  `Agent.history` on a checkpointed thread, `on_text` for the streamed text.
- Routes in `backend/api` (`/jobs/{id}/conversations`, `/conversations/{id}`, `/conversations/{id}/messages`);
  `gameplay_api.main` builds the chat with LangGraph's Postgres checkpointer on its own pool.

## Commands
```bash
uv run --package gameplay-chat pytest backend/chat
```

## Shape
- A conversation starts from the run's saved analysis conversation (`backend/steps/analysis` saves it when its step ends):
  the same model, effort, `system` prompt and `tools`, and the whole history, images included. The reviewer's
  question is appended as a user message.
- **Its own LangGraph graph, not a node of the job graph.** The job graph is a run with an end
  (the worker sets the job's final status when it returns), and one run has many conversations; as forks of the
  job's thread they would mix into the history `Runner.rerun` searches. So the chat is the kit's model-and-tools
  loop compiled with the Postgres checkpointer, one thread per conversation (thread id = conversation id).
  `backend/api` runs it. A conversation's thread starts from the saved analysis conversation; each question
  resumes the thread, and the checkpointer keeps the history. Nothing is saved by hand.
- **Append-only, frozen prefix.** Sonnet 5.5 binds each thinking block to the conversation before it: the `system`
  prompt, the set of `tools` and every earlier message. Changing any of them gets the request rejected (400) or the
  thinking dropped (`claude-api` skill, model migration, preserved thinking). So the `system` prompt and `tools`
  are sent exactly as saved, and the chat's own instructions go in a `role: "system"` message after the question
  (mid-conversation system messages): a reviewer is asking about your analysis; answer from it; cite times and
  finding numbers; you can look and grab again; the proof check's verdicts on your findings are ...
- **Read-only by execution, not by the tool list.** The recording tools (`record_findings`, `update_finding`,
  `relabel_section`, `write_report`) stay in `tools` (removing them would change the prefix) and are refused when
  called in a chat. `timeline`, `look` and `grab` work as in the analysis.
- **Each conversation branches** from the end of the analysis: a new thread seeded with the same saved
  conversation, so conversations never see each other.
- **Images stay out of the state** (the kit's rule). The thread holds `image_ref`s; the image blocks go to S3 by
  ref as they are made, the analysis's and each chat turn's, so any API process can rebuild a request byte for
  byte. Rebuilding must not re-cut frames: the bytes have to stay identical.
- **The UI's messages come from the thread** (`graph.get_state`), from the message the conversation started at
  (kept on its `conversations` row): no second copy of the text in another table.
- **A fresh conversation when continuing is not possible.** Built: a run with no saved conversation (runs made
  before the analysis saved its conversation), or one whose analysis stopped at its budget with tool calls
  unanswered. Not built: a history that would pass the 1M-token context, or a replay the API rejects (today that
  ends the answer with an error event). It gets the analysis set-up (system prompt, roles) with read-only tools:
  `findings`, `reports`, plus `timeline`, `look` and `grab`. The conversation's `mode` says which one the reviewer
  got.
- **Not measured:** how large the checkpoints get. A history the size of the one measured below is about 225,000
  tokens, and a checkpoint may store the whole message list at every step.
- **Cost (measured on one analysis of a 1-hour recording):** the saved history is about 225,000 tokens. With the
  5-minute cache, the first question, and any question after 5 minutes idle, writes it again: about $0.56 ($2.50
  per million tokens). Questions while the cache is warm cost $0.04 to $0.10. Longer recordings cost more. Chat
  usage goes to `model_calls` with the conversation's id and shows in `GET /costs`.
- Answers stream to the UI as server-sent events: FastAPI's `StreamingResponse`, one JSON `ChatEvent` per `data:`
  line (`text`, `tool`, then `done` or `error`), no extra dependency. The answer runs in its own thread, so it
  finishes and is kept even if the browser goes away. Tool events carry the call's input, so the UI shows a grabbed
  frame from the API's frame route (video id, t).

## Rules
- **Read-only.** It never writes, edits or deletes findings, reports or sections. Corrections belong to the
  analysis run or the analyst.
- **Grounded answers.** Every claim cites a time or a finding id. When the job's data does not answer a question, it
  says so.
- **One job.** It sees only its own job, enforced in the tools, not the prompt.
- **Still open (ask the project owner):** a budget per conversation (`chat_budget_usd`, none by default: the API
  key's own spending limit), and how to keep the cache warm for reviewers who pause (today: the 5-minute cache,
  nothing more): the 1-hour cache (writes at twice the input price: about $0.90 for that history), or re-sending the
  last request with `max_tokens: 0` before the 5 minutes run out while the chat is open (a cache read, about $0.02
  for that history; `claude-api` skill, prompt caching).
