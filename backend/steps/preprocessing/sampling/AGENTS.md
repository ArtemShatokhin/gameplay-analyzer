# backend/steps/preprocessing/sampling (`gameplay-sampling`, slot `sampling`)

Reads the video once and produces two things:
- **Key frames:** for each scene, its first frame and its settled frame, from samples taken 2 times per second.
- **Change maps:** per-pixel change between consecutive samples at 10 per second, stored in S3 for `heatmap`, with
  the sample times and each scene's settled screen as the small HSV image (`settled.npy`, for the default set's
  return trips). The layout is in `core`'s `steps.py` (`CHANGE_MAPS_FILES`).

## Commands
```bash
uv run --package gameplay-sampling pytest backend/steps/preprocessing/sampling
```

## Measured values (cite them in code comments)
- **Sampling:** `grab()` every frame and `retrieve()` only the sampled ones. A sample is taken when t reaches the next
  multiple of 1 / rate, with t = index / fps.
- **Decoding:** through `gameplay-media` (PyAV), never OpenCV's `VideoCapture`, whose Linux wheel cannot decode
  the AV1 recordings. PyAV's version of `grab()` without `retrieve()`: decode every frame (inter-frame coding
  needs it) and convert to an array only the sampled ones.
- **Rates:** 2/s for key frames and 10/s for change maps (short tooltips are still on screen in some 10/s sample).
  0.5 s sampling was planned once and never tested.
- **Scene score:** the mean absolute HSV difference after shrinking the frame to 64 px wide (`INTER_AREA`, int16), as
  in PySceneDetect's ContentDetector.
- **Scene cut:** the score against the previous sample, or against the last key frame, is above 27. 27 is
  PySceneDetect's default. With the last-key-frame comparison, the catches stop depending on the rate. Pixel Flow:
  90 of 91 labelled borders at 10/s, at 2/s and on every frame. Clash of Clans: 151, 151 and 149 of 163. The first
  sample always cuts.
- **Two images per stretch**: the first frame, kept only when the stretch is longer than one sample, and the
  settled frame, the last sample before the next cut. The settled frame catches popups that fade in.
- **Change map:** per pixel, the mean absolute difference over the 3 HSV channels, rounded to uint8. At 64x138 that
  is about 349 MB per hour at 10/s. Stream it to the artifact and never hold it whole in memory (`PixelLog`).
- **Images:** see `backend/media/AGENTS.md` (180 px thumbnails at JPEG quality 80).

## Regression check (run by hand)
Pixel Flow Day 1 #1: the 2/s pass gave 551 key frames, 385 with a first frame (`evals/data/pf_day1_1/frames.csv`),
and the 10/s pass 39,506 samples (data not in the repo). The same video and settings must reproduce their times.
Those were two separate passes. Doing both in one pass is untested, so compare against both before relying on it.

## Known gaps (do not paper over them)
- 27 is fixed. The aim is a dynamic or universal cut-off; per-video Otsu on the scores and a share-of-screen rule
  both failed.
- Tutorial overlays that change the frame by only 4.5-22 are missed. One Clash of Clans tutorial sequence
  (0:44.5-0:50.0) is lost entirely.
- The Pixel Pass tooltip (about 0.3 s, near 71.7 s) falls between frames.
