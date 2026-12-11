"""Synthetic clips for tests, so no game footage goes into the repo."""

from collections.abc import Sequence
from pathlib import Path

import av
import numpy as np
from av.video.stream import VideoStream


def make_clip(
    path: Path,
    fps: int = 10,
    frames: int = 30,
    size: tuple[int, int] = (160, 320),
    codec: str = "mpeg4",
    levels: Sequence[int] | None = None,
) -> Path:
    """An MP4 whose frame i is filled with grey level 20 * (i % 12), so tests can tell frames apart, or with
    `levels[i]` when given (one level per frame; `frames` is then their count). `codec` is a PyAV encoder: mpeg4
    (fast), libx264 (H.264) or libsvtav1 (AV1, the Clash of Clans codec)."""
    if levels is not None:
        frames = len(levels)
    width, height = size
    with av.open(str(path), "w") as out:
        stream = out.add_stream(codec, rate=fps)
        assert isinstance(stream, VideoStream)
        stream.width, stream.height, stream.pix_fmt = width, height, "yuv420p"
        for i in range(frames):
            level = levels[i] if levels is not None else 20 * (i % 12)
            img = np.full((height, width, 3), level, np.uint8)
            for packet in stream.encode(av.VideoFrame.from_ndarray(img, format="bgr24")):
                out.mux(packet)
        for packet in stream.encode():
            out.mux(packet)
    return Path(path)
