"""Pixel Flow Day 1 #1 (65.8 min) with the agents' prepared inputs in data/pf_day1_1: each scene's first frame (when
it has its own image) and settled frame at 2 samples/s, the heatmap's frames, and the Gemini first-pass sections.
The video stays out of the repo, so its path is an argument (default: the task's own copy)."""

import csv
import json
import os
from pathlib import Path

from gameplay_core.models import FrameKind, FrameRef, Section, SectionSource, Video
from gameplay_media.video import probe

TASK = Path(__file__).resolve().parents[3]  # the take-home's folder, which holds the videos and .env
DATA = Path(__file__).resolve().parents[1] / "data"
VIDEO_ID = "pf_day1_1"
VIDEO_PATH = (
    TASK
    / "AI - тестовое задание"
    / "Pixel Flow (4h)"
    / ("Pixel Flow! [Playtest] Day 1 #1 21.07.2026 10_13 (1280p_28fps_H264-128kbit_AAC).mp4")
)
_INPUTS = DATA / VIDEO_ID


def load_key(name: str = "ANTHROPIC_API_KEY") -> None:
    """Puts an API key from the task's .env into the environment, without showing it."""
    if os.environ.get(name):
        return
    for line in (TASK / ".env").read_text(encoding="utf-8").splitlines():
        key, _, value = line.partition("=")
        if key.strip() == name:
            os.environ[name] = value.strip().strip('"')


def video(path: Path = VIDEO_PATH, until: float | None = None) -> Video:
    """The video's record as ingest makes it. With `until`, the video ends there for the agents."""
    p = probe(path)
    return Video(
        id=VIDEO_ID,
        storage_key="local",
        filename=path.name,
        duration=p.duration if until is None else min(until, p.duration),
        fps=p.fps,
        frame_count=p.frame_count,
        width=p.width,
        height=p.height,
        codec=p.codec,
    )


def frames(until: float | None = None) -> list[FrameRef]:
    """The prepared key frames (heatmap, first and settled), in time order."""
    with open(_INPUTS / "frames.csv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    heatmap = json.loads((_INPUTS / "heatmap_times.json").read_text(encoding="utf-8"))["ev"]
    out = [(round(float(t), 2), FrameKind.heatmap) for t in heatmap]
    for r in rows:
        if r["first_frame"]:
            out.append((float(r["t"]), FrameKind.first))
        out.append((float(r["shot_t"]), FrameKind.settled))
    return [FrameRef(video_id=VIDEO_ID, t=t, kind=k) for t, k in sorted(out) if until is None or t <= until]


def sections(end: float) -> list[Section]:
    """The Gemini first-pass sections of video s1: each section lasts until the next starts, the last until `end`."""
    lines = [ln.split() for ln in (_INPUTS / "sections.txt").read_text(encoding="utf-8").splitlines() if ln.strip()]
    rows = sorted((float(s), kind) for v, s, kind in lines if v == "s1")
    ranges = [(s, rows[i + 1][0] if i + 1 < len(rows) else end, kind) for i, (s, kind) in enumerate(rows)]
    return [
        Section(video_id=VIDEO_ID, start=s, end=min(e, end), type=kind, source=SectionSource.first_pass)
        for s, e, kind in ranges
        if s < end
    ]
