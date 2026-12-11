# backend/steps/review/proof_check (`gameplay-proof-check`, slot `proof_check`)

Checks that each finding's proof frame shows what the finding claims. It exists because, in the blind check, the
analysis agent's most common wrong verdict was a true claim whose proof frame missed the moment by seconds.

**Status: built and unit-tested; not yet scored on the blind cards.**

## Commands
```bash
uv run --package gameplay-proof-check pytest backend/steps/review/proof_check
# paid: scores it on the blind cards (evals/AGENTS.md); state the cost and ask first
uv run --package gameplay-evals python evals/scripts/proof_cards.py --model claude-haiku-5-5 --limit 10 --out <dir>
```

## Plugins
- `stub`: every finding `not_checkable`, nothing moved; no model.
- `claude` (`claude.py`, prompt in `prompts/system.md`):
  - **One short conversation per finding**, on the shared loop in `backend/steps/agent_kit`. It starts from the video's
    metadata, the finding as the blind cards showed it (with the checklist's words for its item) and its proof
    frame at full size. The checker then looks at whatever else it needs with `look` and `grab` (no fixed window).
    It ends with the strict `verdict` tool: verdict, reason, `moved_t` or null.
  - **The verdict is on the cited frame**, with the reviewers' rubric (`evals/data/ftue_eval/proof_check_rubric.md`),
    so it compares with the reviewers' verdicts. `moved_t` is extra: a frame that shows the claim when the cited one
    misses it. It becomes `moved_proof`; the old proof stays on the finding.
  - **A moved proof must be a frame the checker looked at**, because it becomes the finding's proof in the UI.
    Otherwise it would be a guess, so the tool refuses it.
  - **The run ends at the verdict** (`stop_when_done`). The verdict is the output, so another model turn would only
    cost money.
  - **It never rewrites a finding.** The finding is the analysis agent's output (builder, not worker); what is
    wrong goes in the reason.
  - **Settings:** `proof_check_model` (`claude-sonnet-5-5` until the blind cards pick Haiku 5.5 or Sonnet 5.5),
    `proof_check_effort` (high), and `proof_check_budget_usd` ($20 per step, shared by all findings: each check
    gets what is left). Over budget, the step raises `BudgetExceeded` with the checks done so far.
  - **Each verdict is saved as it is made** (`ctx.save_partial`), so a failure keeps the verdicts so far. After an
    attempt that failed part-way, the pipeline passes them in `ProofCheckInput.done`: skip their findings and return
    them with the new ones, so a retry pays only for the rest. A first run or a rerun after a finished check gets
    `done = []`, and the pipeline clears the old verdicts first.
  - Findings are checked one after another. A concurrency value would be new: measure the time per finding first,
    then propose one.

## Before trusting it
- Score it against the 180 blind cards in `evals/`: 100 from the five Haiku specialists and 80 from the single Sonnet
  agent, judged by 4 reviewer agents. Reviewer strictness varies, so compare verdict rates, not single cards.
- The bar to beat is the reviewers' own result on the single Sonnet agent: 50 of 59 checkable supported, 3 partly,
  6 wrong.
- Of the 6 wrong, 2 were checked by eye and were true claims with frames off by 6 s and by 0.5 s. One had a wrong time
  inside the claim. Three showed a loading or black screen.
- The pipeline runs this step after analysis, so the analysis agent never sees the verdicts; they mark findings for
  the analyst.
