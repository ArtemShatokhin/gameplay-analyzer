# evals (`gameplay-evals`)

Offline evaluation of the pipeline's output: proof-frame verdicts against the blind cards, smoke runs of the agents
on prepared inputs for one Pixel Flow recording, and later recall against a reference list and cost and time per
hour of video. Nothing imports this package.

## Commands
```bash
uv run --package gameplay-evals pytest evals                 # loading and scoring code only, no model calls
# paid scripts: state the cost to the project owner and wait for their OK before each run
uv run --package gameplay-evals python evals/scripts/analysis_smoke.py --until 180 --out <dir>
uv run --package gameplay-evals python evals/scripts/proof_cards.py --model claude-haiku-5-5 --limit 10 --out <dir>
```

## What is here
- `gameplay_evals/pixel_flow.py`: Pixel Flow Day 1 #1 with the agents' prepared inputs. It holds each scene's first
  and settled frames at 2 samples/s, the heatmap frames, the Gemini first-pass sections, and the video record (from
  a probe of the task's own copy).
- `gameplay_evals/proof_cards.py`: the blind cards as `Finding`s with their option and reviewer verdict, and
  `score` and `table`. They compute agreement, a confusion table, and supported of checkable per option.
- `scripts/`: the paid runs. `common.py` gives them a step context without a database (in-memory frame cache) and
  a client wrapper that keeps each reply. The API key comes from the task's `.env` and is never printed.

## Data
- `data/ftue_eval/`:
  - `reference_pf_day1_1.json`: 48 reference items for Pixel Flow Day 1 #1 (65.8 min).
  - `blind_cards.json`, `blind_key.csv`, `verdicts_part1-4.csv`: 180 blind proof-frame cards (100 from `option1`,
    five Haiku specialist agents, and 80 from `option2`, one Sonnet agent), drawn 20 per role per option (seed 1)
    and judged by 4 reviewer agents. Reviewers: 114 supported, 29 partly, 29 not checkable, 8 wrong.
  - `proof_check_rubric.md`: the verdict rubric (supported, partly, wrong, not checkable from one frame).
  - `recall_by_eye.md` and `proof_check_results.md`: the results these files produced.
- `data/pf_day1_1/`: the agents' prepared inputs for Pixel Flow Day 1 #1:
  - `frames.csv`: each scene's first and settled frame at 2 samples/s;
  - `heatmap_times.json`: the heatmap frames' times;
  - `sections.txt`: the Gemini first-pass sections.

## Rules
- **Circular reference:** the reference list was built from the same frames the agents read, so checks of frame
  coverage against it are circular. Count only gaps found another way, such as the Pixel Pass tooltip.
- **Reviewer strictness varies:** one reviewer marked 13 of its 30 `option1` cards "partly", another 1 of 22.
  Compare options judged by the same reviewers. Percentages are not precise.
- **Small sample:** one hour of one game. Say so wherever a number is reported, and add Monopoly GO and Clash of
  Clans before claiming anything general.
- **Videos stay out of the repo.** The scripts read the task's own copy (`pixel_flow.VIDEO_PATH`).
- **Scoring is code; judging is a model.** Scoring (matching, counting) is deterministic. Verdicts on frames come
  from model judges with the rubric. Never hand-edit a judge's verdicts; fix the rubric or prompt and rerun.
