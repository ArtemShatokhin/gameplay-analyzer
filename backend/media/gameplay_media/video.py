"""Reading a video with PyAV: probing it and cutting the frame at a time. PyAV's wheels bundle FFmpeg with libdav1d,
so the AV1 recordings (Clash of Clans) decode in Linux containers too; OpenCV's Linux wheel cannot decode them.

Time = frame index / fps, so a constant frame rate is assumed; on Pixel Flow Day 1 #1 this matches the container's
presentation times within 0.025 s over all 109,062 frames. A frame's index comes from its presentation time,
round((pts - start) * fps), which is how OpenCV numbered frames when it seeked."""

from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import cast

import av
import numpy as np

Frame = av.VideoFrame  # a decoded frame, converted with to_bgr


class VideoError(ValueError):
    """The file cannot be read as a video, or a time is outside it. A ValueError, so LangGraph's default retry policy
    does not retry it: reading the same file again gives the same answer."""


@dataclass(frozen=True)
class Probe:
    duration: float
    fps: float
    frame_count: int
    width: int
    height: int
    codec: str


def _open(path: Path) -> av.container.InputContainer:
    try:
        container = av.open(str(path))
    except (av.error.FFmpegError, OSError) as e:
        raise VideoError(f"cannot open {Path(path).name} as a video: {e}") from e
    if not container.streams.video:
        container.close()
        raise VideoError(f"{Path(path).name} has no video stream")
    return container


def _timing(path: Path, stream: av.video.stream.VideoStream) -> tuple[Fraction, int]:
    """(fps, frame count). The count comes from the container's index (MP4 has one); without it, from the duration."""
    fps = stream.average_rate or stream.guessed_rate
    count = stream.frames
    if not count and stream.duration and fps:
        count = round(stream.duration * stream.time_base * fps)
    if not fps or not count:
        raise VideoError(f"{Path(path).name} reports {fps} fps and {count} frames; cannot time its frames")
    return cast(Fraction, fps), int(count)  # PyAV gives rates as Fractions; its stubs call them AVRational


def probe(path: Path) -> Probe:
    with _open(path) as container:
        stream = container.streams.video[0]
        fps, count = _timing(path, stream)
        ctx = stream.codec_context
        return Probe(
            duration=float(count / fps),
            fps=float(fps),
            frame_count=count,
            width=ctx.width,
            height=ctx.height,
            codec=ctx.codec.canonical_name,  # "h264", "av1": the codec, not the decoder (libdav1d)
        )


def frame_at(path: Path, t: float) -> tuple[np.ndarray, float]:
    """(BGR image, the frame's own time) of the frame at index round(t * fps). Seeks to the keyframe before it, then
    decodes forward."""
    with _open(path) as container:
        stream = container.streams.video[0]
        fps, count = _timing(path, stream)
        index = round(t * fps)
        if t < 0 or index >= count:
            raise VideoError(f"{t} s is outside {Path(path).name}")
        start = stream.start_time or 0
        time_base = stream.time_base
        assert time_base is not None
        container.seek(start + int(index / fps / time_base), stream=stream, backward=True, any_frame=False)
        for frame in container.decode(stream):
            if frame.pts is None:
                continue
            own = round((frame.pts - start) * time_base * fps)
            if own >= index:
                return frame.to_ndarray(format="bgr24"), float(own / fps)
        raise VideoError(f"could not read {Path(path).name} at {t} s (frame {index})")


def sampled_frames(path: Path, rates: Sequence[float]) -> Iterator[tuple[float, Frame, frozenset[float]]]:
    """One decoding pass, sampled at several rates: (t, decoded frame, the rates this sample is for). For each rate, a
    sample is the first frame whose t reaches (within 1e-9) the next multiple of 1 / rate, with t = index / fps. Every
    frame is decoded (inter-frame coding needs it); none is converted here, so a step converts only the samples it
    needs (`to_bgr`), on as many threads as it likes."""
    with _open(path) as container:
        stream = container.streams.video[0]
        stream.thread_type = "AUTO"  # decode with several threads; the frames are the same
        fps, _ = _timing(path, stream)
        start = stream.start_time or 0
        time_base = stream.time_base
        assert time_base is not None
        next_t = dict.fromkeys(rates, 0.0)
        for frame in container.decode(stream):
            if frame.pts is None:
                continue
            t = float(round((frame.pts - start) * time_base * fps) / fps)
            hits = frozenset(r for r in rates if t + 1e-9 >= next_t[r])
            if not hits:
                continue
            for r in hits:
                next_t[r] += 1 / r
            yield t, frame, hits


def to_bgr(frame: Frame) -> np.ndarray:
    """A decoded frame as a full-size BGR image."""
    return frame.to_ndarray(format="bgr24")


def samples(path: Path, rates: Sequence[float]) -> Iterator[tuple[float, np.ndarray, frozenset[float]]]:
    """`sampled_frames`, each converted to a BGR image."""
    for t, frame, hits in sampled_frames(path, rates):
        yield t, to_bgr(frame), hits


def frames_at(path: Path, times: Iterable[float]) -> Iterator[tuple[float, np.ndarray]]:
    """(t, BGR image) for each of these times, in time order, in one decoding pass: the frame frame_at would return
    (the first whose own index reaches round(t * fps)). Times after the video's last frame are skipped. Stops after the
    last frame it needs."""
    with _open(path) as container:
        stream = container.streams.video[0]
        stream.thread_type = "AUTO"  # decode with several threads; the frames are the same
        fps, _ = _timing(path, stream)
        start = stream.start_time or 0
        time_base = stream.time_base
        assert time_base is not None
        wanted: dict[int, list[float]] = {}
        for t in sorted(set(times)):
            wanted.setdefault(round(t * fps), []).append(t)
        pending = sorted(wanted)
        for frame in container.decode(stream):
            if not pending:
                return
            if frame.pts is None:
                continue
            own = round((frame.pts - start) * time_base * fps)
            if own < pending[0]:
                continue
            img = frame.to_ndarray(format="bgr24")
            while pending and pending[0] <= own:
                for t in wanted.pop(pending.pop(0)):
                    yield t, img
