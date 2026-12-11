# media (`gameplay-media`)

Everything that turns a video and a time into pixels: decoding, cutting a frame at t, thumbnails, the time strip
and contact sheets. Used by the preprocessing steps, the agents and the API's frame route.

## Commands
```bash
uv run --package gameplay-media pytest backend/media
uv run mypy backend/media/gameplay_media
```

## Measured or sourced values
- **Time** = frame index / fps (the stream's average rate), so a constant frame rate is assumed. A frame at t is the
  one at index `round(t * fps)`, and the function returns that frame's own time (index / fps). A decoded frame's
  index is `round((pts - start) * fps)`, which is how OpenCV numbered frames when it seeked. On Pixel Flow Day 1 #1
  index / fps matches the container's presentation times within 0.025 s over all 109,062 frames.
  PyAV and OpenCV 4.12 gave identical frames (pixel difference 0.00) and times at 18 points across the three
  games.
- **Thumbnail:** 180 px on its short side (popups then read at the same size in portrait and landscape
  recordings), `INTER_AREA`, JPEG quality 80.
- **Full-size frame (grab):** JPEG quality 95.
- **Time strip:** a black strip 28 px high (one row of Claude's 28x28 px visual tokens) above the image, with 3 px
  of padding. The text is `"<t:.2f>s m:ss"`, set at the largest font size that fits. The strip keeps its height
  when the image is scaled down, so the time stays readable.
- **Scaling for sheets:** a percent of width and height, LANCZOS. Go through PNG in between so the frame is
  JPEG-encoded only once; the stamped frame is JPEG quality 95.
- **Contact sheet grid:** the most cells that fit one image without the API shrinking it. That means a long edge of
  at most 2576 px and at most 4784 visual tokens, counting one token per 28x28 px patch (Anthropic's vision docs for
  the high-resolution tier). Frames run in time order, left to right, then top to bottom.
- **White space between tiles:** `GAP` = 18 px, across and down, plus the same margin above the first row and below
  the last. With the tiles touching, the next row's time strip sat right under a tile and read as its caption; the
  agent paired tiles with the wrong times in every full-hour run on such sheets. A full-size sheet holds
  8 x 5 = 40 frames (6 rows would be 2,592 px tall), a 70% sheet 10 x 8 = 80.

## Also here
- `sheets.py`: `sheet_grid` and `sheets`, the contact sheets.
- `video.samples(path, rates)`: one decoding pass sampled at several rates (sampling's 2/s and 10/s).
- `video.sampled_frames(path, rates)`: the same pass with the frames left unconverted; `video.to_bgr(frame)`
  converts one. A step that needs only some samples, or converts on threads, uses these (sampling, heatmap).
- `parallel.ordered_map(fn, items)`: `fn` over a stream on one thread per CPU, results in order, at most one
  item per thread read ahead. Frame work (conversion, `small_hsv`, JPEG) is CPU-bound and releases the GIL:
  sampling on a 60-min 2400 x 1080 AV1 recording went from 357 s to 187 s in the worker container (measured).
- `video.frames_at(path, times)`: the frames at many times in one pass, each the frame `frame_at` would return (the
  segments step's sheets).
- `changes.py`: `small_hsv`, `change`, `pixel_change` and `SCENE_CUT` (27), shared by sampling, the heatmap and the
  default set's return trips.
- `frames.save_frame` and `frame_key`: sampling stores the key-frame thumbnails it decodes, so later steps and the UI
  never decode them again. `cached_frame` takes a callable for the local video, called only on a cache miss.

## Rules
- **Fonts:** the strip uses Pillow's bundled scalable font, so Windows and the Linux containers render the same
  strip. A different font changes the strip's text width, so re-check the strip tests after a change.
- **Deterministic output:** the same input gives the same bytes. The analysis agent rebuilds old images when it
  builds a request, and its prompt cache only holds if those bytes match. Keep a test that renders twice and compares
  the bytes, and pin Pillow.
- **Decoding:** PyAV (`av`), pinned to 19.0.2 (see the root file). It reads a local file. Steps get a local copy of
  the video through `StepContext`; never stream S3 into the decoder. OpenCV is for image work only.
- **AV1:** the Clash of Clans recordings are AV1. PyAV decodes them on Windows and in the Linux images (libdav1d);
  OpenCV's Linux wheel cannot. The tests cover MPEG-4, H.264 and AV1 with synthetic clips
  (`gameplay_media.testing.make_clip(codec=...)`).
- **No storage:** this package never writes to Postgres or S3. Callers decide what to cache.
