# backend/steps/preprocessing/first_pass (`gameplay-first-pass`, slot `first_pass`)

A vision model names each key frame's section type, and the step turns those types into sections (time ranges).
The heatmap builds one activity map per type, and the analysis agent sees the sections as its timeline. The agent
can relabel a section; the first pass's version is kept beside the agent's.

## Commands
```bash
uv run --package gameplay-first-pass pytest backend/steps/preprocessing/first_pass
uv run --package gameplay-first-pass pytest backend/steps/preprocessing/first_pass -m paid   # state the cost and ask first
```

## Plugins
| Plugin | Model and setup | Measured |
|---|---|---|
| `gemini` (built) | `gemini-decision-1`, one request per scene (its first frame), low image resolution, `gemini_parallel_requests` at once; no game name in the prompt; then `join_ads` and ads under 25 s given to their neighbours (`rules.py`) | 94% on 496 hand-labelled frames, about $0.045 per hour of video, measured with the game's name |
| `haiku` (not built) | `claude-haiku-5-5`, batches of 20 frames, no earlier frames as context, a few words of description per image | 93%, about $0.013 per hour |
| `stub` | types read from a fixture file | none |

**Default plugin: `gemini`**, chosen after the section-type measurement below.
- `haiku` was to stay available as a plugin; it is not built yet.
- Both accuracies above were measured on the 21 detailed screen types, not on the 5 section types used now.
- **On the 5 section types**, frames agreeing with the hand labels, after `join_ads`:

  | | Pixel Flow (496 frames, 154 sections by hand) | Clash of Clans (214 frames, 32 sections) |
  |---|---|---|
  | `haiku` (no context, with descriptions) | 490 (98.8%), 154 sections, $0.014 | 168 (78.5%), 60 sections, $0.006 |
  | `gemini` (saved answers) | 492 (99.2%), 155 sections | 211 (98.6%), 34 sections |

- **Haiku's Clash of Clans misses:**
  - 33 are the village named `gameplay` while the player builds or upgrades in it.
  - 10 are fades and clouds over a screen that can still be recognised, named `loading`.
  - Both go against the section definitions (the village is `menu`, and a recognisable screen keeps its type).
  - On a base builder, Haiku would split the village into many short sections and mix village visits into the
    gameplay activity map.
- The heatmap and analysis results were measured on Gemini's sections: 155 sections, from 496 requests and 334,800
  input tokens.

## Rules
- Section types and their descriptions come from `core` (`gameplay`, `menu`, `loading`, `ad`, `system`). The prompt
  rule `SECTION_RULE` says a popup or overlay keeps the type of the screen underneath.
- `join_ads`: a gap between two ad sections with no menu in it becomes ad. This is deterministic workflow logic, so
  keep it in code.
- Sections are runs of the same type, written as `(start, type)` at each change. A section ends where the next one
  starts, and the last one ends with the video.
- Frames go to the model with the time strip from `media`.
- The model decides what a screen is. Do not add pixel or keyword rules to correct it. Fix the prompt instead.
- Record tokens and cost per call on the step run. Before any `paid` run, state the cost per hour of video.

## Known gaps
- Wrong section borders put samples into the wrong activity map downstream, so the heatmap depends on this step.
- The 496 labelled frames come from an older 2/s run, not from the 551-frame run that the rest of the pipeline
  used.
