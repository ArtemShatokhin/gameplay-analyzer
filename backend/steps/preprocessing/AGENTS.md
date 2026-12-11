# backend/steps/preprocessing (stage)

This stage turns a recording into what the analysis agent reads: key frames (each one a video and a time) and
sections (time ranges with a screen type). Each step is its own plugin package in a subfolder, with its own AGENTS.md.

| Order | Folder | Slot | Output |
|---|---|---|---|
| 1 | `ingest/` | `ingest` | `Video` (stored, probed) |
| 2 | `sampling/` | `sampling` | key frames (first and settled frame of each scene) and the change-map artifact |
| 3 | `first_pass/` | `first_pass` | sections |
| 4 | `heatmap/` | `heatmap` | extra key frames for small events that last, and each one's run of samples |
| 5 | `segments/` | `segments` | the parts inside a section (a popup, a tutorial, a tooltip), each with its types |
| 6 | `default_set/` | `default_set` | the frames the analysis agent sees by default, each with its reasons |

`backend/pipeline/` wires the steps in this order as the preprocessing subgraph. The heatmap needs the first pass's
sections, and the first pass needs sampling's key frames.

## What the agent reads by default
Goal: keep accuracy and cut what the analysis agent reads by default to the edges of the important parts, the start
and end of each section and of each part inside it. The agent looks closer when it wants to. Measured: Pixel Flow 605
default frames (the agent read 1,654 before) with every reference item covered; Clash of Clans (first 40 min) 1,012
frames, 159 of 165 labelled visits; Monopoly GO 2,752. **Not yet checked by an agent run** (the recall check, about
$1). Every run is live, so `default_set.trips` runs by default.
- The lasting filter's 64 px images: the heatmap decodes the video again for the screens around each run. The default
  set's settled screens come from sampling (`settled.npy` in the change maps).
- Model calls run `gemini_parallel_requests` at once (first pass, burst classify, merge).

## Commands
```bash
uv run --package gameplay-<step> pytest backend/steps/preprocessing/<step>     # e.g. gameplay-first-pass, backend/steps/preprocessing/first_pass
```

## The reference result (Pixel Flow Day 1 #1, 65.8 min)
Without the default set the agent read 1,654 frames: 385 first frames and 551 settled frames from sampling at 2/s,
plus 718 heatmap frames (before the lasting filter). The first pass (Gemini) produced 155 sections. These counts are
the regression check (see each step's file); the frames and sections are in `evals/data/pf_day1_1`.

## Rules for every step here
- **Generic across genres.** No game-specific or ad-specific signals (ads can look like anything).
- **A cut-off is not a cost knob.** A filter has to pick the right frames, not over-trigger and leave the rest to
  the model. Do not trust values fitted on the same labels they are scored on.
- **Steps talk only through `core` models.** A step never imports another step.
- **Large artifacts stay out of LangGraph state.** The 10/s change maps are about 349 MB per hour, so they go to S3
  and only the key travels.
- **Audio is out** (Pixel Flow popups are silent, and Clash of Clans sound onsets do not line up with screen
  changes).
