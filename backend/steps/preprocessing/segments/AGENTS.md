# backend/steps/preprocessing/segments (`gameplay-segments`, slot `segments`)

Splits each first-pass section into its parts (a popup, a tutorial, a tooltip) and names them. Runs after `heatmap`,
before `default_set`. Plugins: `gemini` (model calls) and `stub` (no segments).

## Commands
```bash
uv run --package gameplay-segments pytest backend/steps/preprocessing/segments
```

## What `gemini` does
1. **Bursts** (`bursts.py`): the heatmap frames of each section, split where the section changes or the gap to the
   next frame is longer than the pause cut. The cut is Otsu's on log10 of the gaps between consecutive heatmap frames
   of one section, per section type, measured peak to peak; a type with fewer than two distinct gaps groups nothing.
   A burst spans from its first frame's run start to its last frame's run end (the heatmap's `HeatmapRun`s).
2. **Classify** (`prompts.py`, the measured wording without the game's name): one Gemini Decision 1 request per
   burst, a text block (the first-pass label, the burst's times) then the burst's contact sheet at `ultra_high`:
   `CONTEXT` (2) samples at 2/s before the burst, every heatmap frame of it, 2 after, on `gameplay_media`'s sheets.
   17 options; `nothing_new` leaves.
3. **Merge**: consecutive kept bursts of one section, the second within `WINDOW` (10 s) of the first, get one sheet
   with both bursts' frames and a one/two question; "one" joins bursts in a chain.
4. **Output**: `Segment`s: first and last heatmap frame, each burst's type, each burst's run end (the default set adds
   the key sample after each).
Requests run `gemini_parallel_requests` at once (classify all, then merge all). The frames around each burst are
decoded in one pass (`frames_at`); those no earlier step stored are stored as thumbnails.

## Regression check (run by hand, no model call; data not in the repo)
Replay the reference run's saved answers (classes and merges) through the plugin with that run's heatmap frames, run
extents and sections, and compare the segments. Classes from a new run are not deterministic (73 of 429 Clash of
Clans bursts changed type between two runs), so compare a paid run by coverage, never exact match.

## Known gaps
- Some bursts are named by the screen that opens after them (Pixel Flow 0:29.8); a panel opening in a burst's last
  frame can come back `nothing_new` (Settings, Pixel Flow 3:49). The wording was kept.
- Monopoly GO: 67% of bursts `nothing_new`; a merged tutorial keeps only its first and last frame (the default set's
  frame after each burst recovers most guide lines).
- The prompts never name the game; the measured runs named it.
