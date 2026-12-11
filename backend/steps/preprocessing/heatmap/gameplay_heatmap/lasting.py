"""heatmap.lasting: extra key frames for small changes that whole-screen change misses (a tooltip, a hint, a dialog
over a busy screen), keeping only changes that last. Each section type gets an activity map of where its pixels
usually change; a change in a usually still zone is an event, and its peak is kept when the still zone looks different
after it than before it. The functions are in events.py.

Reads sampling's change maps; decodes the video once more at their rate for the screens around each event and the
peaks' thumbnails (the 64 px HSV images of every sample would be about 950 MB an hour to keep).
"""

import json
import tempfile
from collections.abc import Iterator
from pathlib import Path

import numpy as np

from gameplay_core.models import FrameKind, FrameRef, HeatmapRun
from gameplay_core.steps import CHANGE_MAPS_RATE, HeatmapInput, HeatmapOutput, StepContext
from gameplay_heatmap.events import (
    above,
    images_needed,
    keep_lasting,
    keys_from,
    runs_of,
    section_types,
    signal,
    still_zones,
    trigger,
)
from gameplay_media.changes import small_hsv
from gameplay_media.frames import encode_frame, frame_key
from gameplay_media.parallel import ordered_map
from gameplay_media.video import Frame, sampled_frames, to_bgr

PROGRESS_EVERY = 60.0  # s of recording between progress reports while decoding, as sampling reports


class LastingHeatmap:
    slot, name, version = "heatmap", "lasting", "1"

    def run(self, ctx: StepContext, inputs: HeatmapInput) -> HeatmapOutput:
        video, maps = inputs.video, inputs.change_maps
        if maps is None:
            raise ValueError("no change maps: the heatmap reads the ones sampling.scenes stores")
        with tempfile.TemporaryDirectory() as tmp:
            ctx.progress("Reading the change maps")
            path = Path(tmp) / "maps.npy"
            ctx.store.get_file(f"{maps.key}/maps.npy", path)
            D = np.load(path, mmap_mode="r")
            times = json.loads(ctx.store.get_bytes(f"{maps.key}/samples.json"))
            t = np.asarray(times["t"], float)
            if len(D) != len(t):
                raise ValueError(f"{len(D)} change maps for {len(t)} times")
            key, start = keys_from(t, times["key_sample_t"], times["key_cut_t"])
            types = section_types(inputs.sections, t)
            ctx.progress("Learning where each section type usually changes")
            static = still_zones(D, key, start, types)
            sig = signal(D, static, types)
            del D
        ev, cuts = trigger(sig, types, key)
        on = above(sig, np.array([cuts[str(x)] for x in types]), key)
        peaks = {int(i) + 1: float(t[i]) for i in np.flatnonzero(ev)}  # sample index -> its row's time
        images, thumbs = self._decode(ctx, inputs, images_needed(on), peaks)
        kept = keep_lasting(ev, on, types, images, static, cuts)
        run_of = {i: (s, e) for s, e in runs_of(on) for i in range(s, e + 1)}
        frames, runs = [], []
        for i in np.flatnonzero(kept):
            ft = float(t[i])
            ctx.store.put_bytes(frame_key(video.id, ft, "thumb"), thumbs[ft], "image/jpeg")
            frames.append(FrameRef(video_id=video.id, t=ft, kind=FrameKind.heatmap))
            s, e = run_of[int(i)]
            runs.append(HeatmapRun(t=ft, start=float(t[s]), end=float(t[e])))
        return HeatmapOutput(frames=frames, runs=runs)

    @staticmethod
    def _decode(
        ctx: StepContext, inputs: HeatmapInput, want: set[int], peaks: dict[int, float]
    ) -> tuple[dict[int, np.ndarray], dict[float, bytes]]:
        """One pass over the video at the change maps' rate: the small HSV images of the samples in `want`, and the
        thumbnails of the peaks (held as JPEG until the filter decides which are kept). Only those samples are
        converted, on a thread pool while this thread decodes."""
        video = inputs.video
        duration = round(video.duration or 0)
        last = max([*want, *peaks], default=-1)
        label = "Reading the recording again for the screens around each change"

        def needed() -> Iterator[tuple[int, Frame]]:
            report_at = 0.0
            for k, (st, frame, _) in enumerate(sampled_frames(ctx.video_path(video), [CHANGE_MAPS_RATE])):
                if k > last:
                    break
                if st >= report_at:
                    ctx.progress(label, round(st), duration)
                    report_at += PROGRESS_EVERY
                if k in want or k in peaks:
                    yield k, frame

        def prepared(item: tuple[int, Frame]) -> tuple[int, np.ndarray | None, bytes | None]:
            k, frame = item
            img = to_bgr(frame)
            return k, small_hsv(img) if k in want else None, encode_frame(img, "thumb") if k in peaks else None

        images: dict[int, np.ndarray] = {}
        thumbs: dict[float, bytes] = {}
        for k, hsv, thumb in ordered_map(prepared, needed()):
            if hsv is not None:
                images[k] = hsv
            if thumb is not None:
                thumbs[peaks[k]] = thumb
        ctx.progress(label, duration, duration)
        return images, thumbs
