# backend/steps/preprocessing/ingest (`gameplay-ingest`, slot `ingest`)

Probes a recording the API already stored in S3: duration, frame rate, frame count, width, height and codec.
Its output is the `Video` that every later step reads.

## Commands
```bash
uv run --package gameplay-ingest pytest backend/steps/preprocessing/ingest
```

## Plugins
- `ingest.pyav`: probes the worker's local copy with PyAV (through `gameplay-media`). The deployment default.
- `ingest.stub`: fills in fixed made-up values without reading the file. Unit tests only: it writes those values
  over the recording's row.

## Facts about the inputs (the brief's recordings)
- Pixel Flow: 1280p portrait, 24-29 fps, H264, 370-400 MB per session.
- Monopoly GO: 1280p, 27-28 fps, H264, 470-630 MB. Day 2 #3 and #4 have no audio track.
- Clash of Clans: 1080p, 30 fps, AV1, 1.35-1.46 GB. Decodes in the Linux images through PyAV.

## Rules
- **Stream uploads.** Files reach 1.46 GB. The API streams them to S3 in parts; ingest never receives the bytes.
- **Generated ids.** The video id is generated, never derived from the file name (sorting files by a date in the
  name crashed on a file without one).
- **Fail loudly.** A file PyAV cannot open, or one reporting fps 0, fails the step with a clear error. Do not guess
  the values.
- **Variable frame rate** is not handled anywhere yet: times assume a constant frame rate. If you add detection,
  report it as a warning on the step run, and ask before it changes behaviour.
