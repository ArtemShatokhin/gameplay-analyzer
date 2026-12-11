# backend/steps/preprocessing/heatmap (`gameplay-heatmap`, slot `heatmap`)

Finds the small events that whole-frame change misses: tooltips, hints, and dialogs over busy screens. Each screen
type gets an activity map of where its pixels usually change. A change in a usually still zone adds a key frame.

## Commands
```bash
uv run --package gameplay-heatmap pytest backend/steps/preprocessing/heatmap
```

## The rule, with its reasons
1. **Inputs:** the 10/s change maps from `sampling`, sections from `first_pass`, and the key-frame times from the
   2/s pass.
2. **Noise:** a pixel has changed when its change is above 5 of 255. 4 is the lowest level that keeps every known
   event on both labelled games (measured), and 5 adds a margin. Clash of Clans pixels flicker by 1 level from
   compression.
3. **Occurrences:** for each screen type and pixel, count the separate changes, meaning the starts of a run of
   changed samples. Reset at each visit and skip key samples.
4. **Visits:** counted per scene (sampling's stretch) inside the sections (chosen, not measured).
5. **Static zone:** a pixel is routine when it changed at least once per visit. The other pixels are the type's
   static zone.
6. **Signal:** the number of static-zone pixels changed in a sample.
7. **Cut:** Otsu's method on log10 of the non-zero signals, separately for each screen type. When a type has 2 or
   fewer such samples, the cut is 0.
8. **Frames:** each run of samples above the cut, outside key samples, keeps its peak sample, the earliest one on a
   tie (a run's first sample often comes before the tooltip is drawn).
9. **Ad sections** are skipped (nothing in an ad belongs to the game), and so is a sample before the first section,
   which has no type (`section_types`, tested).

10. **Lasting changes only** (`heatmap.lasting`). A run above the cut keeps its peak only when the still zone differs
    between the screen just before the run and just after it. The step decodes the video once more at 10/s for those
    screens and the kept peaks' thumbnails. In the reference result Pixel Flow went from 718 frames to 472 (see the
    regression check).
11. **Runs:** each kept frame's run (`HeatmapRun`: the peak, the run's first and last sample) goes to `segments`.

## Regression check (run by hand)
Pixel Flow, with the reference sections (`evals/data/pf_day1_1`; the reference change maps are not in the repo). Both
the reference maps and key frames and the service's own give 718 peaks before the lasting filter, as the reference
result does. After it: on the reference maps 491 kept (reference 472), 464 the same. Every difference lies in three
stretches of that video (1124.6-1313.4 s, 2275.7-2626.9 s, 3442.2-3950.7 s) where a frame's own timestamp is one
frame ahead of its count: the service decodes by timestamp, the reference run by count, so the screens compared
differ by one frame. On the service's own maps 470 kept, 434 within one 10/s sample of the reference's (sampling's
small differences on top).

## Known gaps
- Maps are learned from the whole recording, the visit being scored included. Learning from other visits only gave
  767 frames instead of 664, with the same 7 of 7 events found. Not decided.
- 406 extra frames that come more than 0.65 s after a key frame have never been inspected. 186 trigger frames repeat a
  key frame's image from sampling.
- One peak frame can stand for several tooltips in one continuous run (the Pixel Pass case).
- Small changes of 1-5 px inside static zones have never been examined.
