# backend/steps/preprocessing/default_set (`gameplay-default-set`, slot `default_set`)

Picks the frames the analysis agent sees by default, each with its reasons; every other key frame stays available on
request (`look` with `all_frames`). Runs last in preprocessing. No model calls. Plugins: `trips` and `stub` (chooses
nothing, so the agent reads every key frame). `trips` is the default (every run is live); the recall check is still
to do (`backend/steps/analysis/AGENTS.md`).

## Commands
```bash
uv run --package gameplay-default-set pytest backend/steps/preprocessing/default_set
```

## The set (`trips`): the union of
1. `section_edge`: each first-pass section's first and last key frame (every scene's first and settled time);
2. `return_trip`: the innermost return trips' first frame after leaving and settled frame before coming back, and both
   frames of a home screen two trips share, outside ads (`rules.py`; "came back" is sampling's scene cut, 27);
3. `segment_edge`: each segment's first and last heatmap frame;
4. `after_burst`: the first 2/s sample after each named burst ends;
5. `uncovered_scene`: the first frame of every scene outside ads that none of the above covers.
It reads each scene's first and settled time (`key_cut_t`, `key_settled_t`) and settled screen (`settled.npy`, the
small HSV image) from sampling's change maps.

## Regression check (run by hand)
The reference run's default sets (data not in the repo): Pixel Flow 605 frames, Clash of Clans (first 40 min)
1,012, Monopoly GO 2,752. Given the same scenes and segments the set is deterministic.

## Known gaps
- Trips stop at first-pass section borders, so a wrong border can split a visit.
- On Monopoly GO the camera follows the token, so passing a spot seen 20 s earlier counts as a return.
