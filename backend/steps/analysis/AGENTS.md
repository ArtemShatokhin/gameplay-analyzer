# backend/steps/analysis (`gameplay-analysis`, slot `analysis`)

One Claude Sonnet 5.5 agent reads a prepared recording and writes findings and a report for each of the five roles.
It moves through the timeline itself: it reads sections, looks at contact sheets of key frames, grabs full-size
frames, relabels sections it sees are wrong, and records findings with a proof frame as it goes. It was chosen over
five Haiku specialists after the comparison in `evals/`.

## Commands
```bash
uv run --package gameplay-analysis pytest backend/steps/analysis
# paid: the first SECONDS of Pixel Flow Day 1 #1 (evals/data/pf_day1_1); about $1.4 per hour of video; ask first
uv run --package gameplay-evals python evals/scripts/analysis_smoke.py --until 180 --out <folder>
```

## Plugins
- `stub`: one placeholder finding and report per role; no model.
- `sonnet` (`sonnet.py`, prompt in `prompts/system.md`), on the shared loop in `backend/steps/agent_kit`:
  - **No game name.** The prompt says "a mobile game"; the first message gives the video's metadata (file name,
    length, size, fps, codec). The system prompt is the same for every video, so one cache entry serves every job.
  - **relabel_section's type is an enum** of the section types: `Section` refuses any other type.
  - **record_findings refuses a proof time outside the video**: the output contract refuses such frames, which
    would fail the whole step at its end.
  - **Proof frame kind:** the key frame's kind when the proof time is a key frame, otherwise `grab`.
  - **Over budget:** the step raises `BudgetExceeded` carrying what was recorded so far; the job ends with status
    `budget` and keeps it.
  - **White space between the tiles of a `look` sheet** (`GAP` in `backend/media/sheets.py`). In every full-hour
    run without it the agent wasn't sure whether a time label belonged to the tile above or below it, and in one run
    that put a finding's proof 8.5 s late (blind card C037). Not yet measured with the model.
  - **A method in the prompt, with findings recorded on the spot.** Without one (the prompt said "You decide what
    to look at, in what order and how closely"), in all three full-hour runs the agent looked through the whole hour
    first and recorded all its findings at the end, picking proof times from sheets seen about 20 requests earlier.
    The prompt now says: learn the game first, go through the recording a stretch at a time, record every finding of
    a stretch before looking further (a finding that rests on several stretches, building on the findings already
    recorded for them, as soon as the last of them is seen), correct a finding with `update_finding`, write the
    reports last. Not yet measured with the model.
  - **No `save_note`.** A note "to yourself" had no reader: the agent used it for a running list of facts that it
    turned into findings at the end. It is gone with the job notes (step output, the `notes` table, dropped by
    migration 0003, and `GET /jobs/{id}/notes`). A note for the readers sits on its finding.
  - **A finding has an optional free-text `note`**: for the people reading the findings, anything useful the other
    fields don't hold; never the agent's own memory. Stored in `findings.note` (migration 0002) and shown on the
    finding card.
  - **Every occurrence gets its own finding; summaries come on top.** The earlier wording "Record one finding per
    occurrence ..., not one per kind" read as "exactly one finding per event". The rule in `backend/core/roles.py`
    FINDING_RULES now says each occurrence gets its own finding with its own time and proof, a summary across several
    is an extra finding and never replaces theirs, and one occurrence can give several findings. In one full-hour
    run, six of twelve shop visits existed only as a list of times inside one finding.
  - **A finding waits until its proof frame has been seen.** `record_findings` and `update_finding` save a finding
    only if its proof time is a frame shown to the agent in this run (by look or grab); otherwise the reply says it
    was not saved and sends the agent to look at the recording around that time first. A one-line warning that saved
    the finding anyway was not enough: in one full-hour run the agent gave 11 level wins proof times it had never seen
    and went on past the warning. The check counts any frame shown earlier in the run, so it cannot catch a real frame
    picked for the wrong moment (the blind check's 6 wrong proofs).
  - **`update_finding(number, finding)`**: `record_findings` returns the numbers of the findings it saved, and
    `update_finding` replaces one in place with a corrected version, with the same checks; its role stays. There is
    no way to delete a finding.

## Settings and their sources
- Model `claude-sonnet-5-5`; effort `high` (Anthropic's recommended minimum for intelligence-sensitive work and
  Sonnet 5.5's default).
- Thinking `{"type": "adaptive", "display": "summarized"}`. max_tokens 128,000, the model's output limit.
- Budget $20 per step; the loop stops when it is passed (a measured hour cost $1.42-1.64).
- `look` sheets default to 70% of thumbnail size, with 70 as the floor and 100 as the top (chosen, not measured).
  `look` keeps its `resolution` input. `grab` is always full size: the agent asked above the default in 34 of 39
  grabs, so the input was removed.

## The default set (built; on in every run, the recall check not yet done)
`AnalysisInput.default_frames` comes from the `default_set` step. When it has frames, `look` shows only them unless
`all_frames` is true (then every key frame in the range too), the timeline says how many more each section has
(`, N more with all_frames`), the first message counts both, and the system prompt's key-frames paragraph describes
the set (`DEFAULT_KEY_FRAMES` in `sonnet.py`; `KEY_FRAMES` otherwise). A default time need not be a key frame (the
sample after a change): `look` shows it all the same, as a `grab`.
- **On by default:** every run is a live run, so `default_set.trips` runs. The recall check (an agent run on the
  default set, about $1) has not been done; `default_set.stub` (no frames: the agent reads every key frame) stays
  selectable.
- The segments' types are not shown to the agent (showing them was never measured).
- The chat builds the same tools from the run's stored default frames, so a continued conversation keeps its tools.

## The loop (keep these behaviours)
- **Tools:** `timeline`, `look(start, end, resolution?)`, `grab(t)`, `relabel_section`, `record_findings(role,
  findings)`, `update_finding(number, finding)`, `write_report(role, text)`, all strict.
- **Item checks:** `record_findings` rejects items that are not on the role's checklist. Its result lists proof times
  the agent has not looked at.
- **Ending:** `end_turn` ends the run only when all five reports exist. Otherwise the loop tells the agent which are
  missing. Any other stop reason fails the step.
- **Caching:** the system prompt has `cache_control`, and each request also sets the top-level `cache_control`.
  Messages are append-only and keep the thinking blocks unchanged. Any edit to earlier turns breaks the cache.
- **Images:** graph state keeps text and image references, never image bytes. The image blocks stay in the
  `Agent` object for the run (`backend/steps/agent_kit`), and replies go back serialized as the SDK sends them.
  Measured in the smoke run: from turn 2 on, each turn's cache read equals the previous turn's read plus its write,
  with 2 uncached input tokens per turn.

## Measured results (Pixel Flow Day 1 #1, 65.8 min)
- **A full-hour run with sheets at 100%:** $1.42, about 10 min, 100 findings, all 5 reports. Recall was 41 of 48
  reference items (4 of them with an error; `evals/data/ftue_eval/recall_by_eye.md`).
- **Blind proof-frame check on 80 of that run's findings:** 50 of 59 checkable were supported (85%), 3 partly, 6
  wrong. 21 could not be checked from one frame (summaries across many levels).
- **Most common wrong verdict:** a true claim whose proof frame misses the moment by seconds. This was checked and is
  not a time-base error. `proof_check` exists for it.
- **Smoke run of `sonnet`** (first 3:00, 152 key frames from `evals/data/pf_day1_1`): $0.212, 2.0 min, 9 turns, 29
  findings, 5 reports, 1 relabel (the Loom splash, 0-6.4 s, as `system`). The reports name the game from the file
  name.
- **A full-hour run at the 70% floor in use now:** $1.427, 12.5 min, 103 findings. It has not been through the blind
  check.
- **Its misses:** the "Are you sure?" username dialog (41.3-43.3 s) has a frame at 43.03 s, so the agent missed it.
  The Pixel Pass tooltip (about 0.3 s near 71.7 s) has no frame, so that one is a preprocessing miss.

## Saved for the chat
When the step ends, done or stopped by the budget, it saves its conversation through the kit
(`conversation_prefix(job_id)` = `jobs/<job id>/analysis/` in S3), so the chat can continue it
(`backend/chat/AGENTS.md`). A rerun of the analysis stage saves over it; a chat already started keeps its own copy.

## Ideas not built
- **`retrieve_timeline(filter?)` instead of the whole timeline in the first message.** The first message lists
  every section with its type and key-frame count: 155 lines for Pixel Flow's 65.8 min, so a longer recording makes
  it long. A tool that returns the timeline, optionally filtered (by section type, for example only the ads), would
  let the agent pull the part it needs. Fine as it is for an hour; revisit for longer videos.
