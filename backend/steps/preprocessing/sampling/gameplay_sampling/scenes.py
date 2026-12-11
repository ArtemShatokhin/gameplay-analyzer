"""sampling.scenes: one decoding pass that finds the scene changes (the key frames) and stores the per-pixel change
maps the heatmap reads. The scores are in gameplay_media.changes.

Key frames: every scene (a stretch from one cut to the next, at 2 samples a second) keeps its first frame, when it lasts
longer than one sample, and its settled frame, the last sample before the next cut (the settled frame catches popups
that fade in). Change maps: per pixel, the change between consecutive samples at 10 a second, stored with their times
under `jobs/<job>/change_maps` (layout in gameplay_core.steps).
"""

import json
import tempfile
from pathlib import Path

import numpy as np

from gameplay_core.models import ArtifactRef, FrameKind, FrameRef
from gameplay_core.steps import CHANGE_MAPS, CHANGE_MAPS_RATE, KEY_RATE, SamplingInput, SamplingOutput, StepContext
from gameplay_media.changes import SCENE_CUT, change, pixel_change, small_hsv
from gameplay_media.frames import save_frame
from gameplay_media.parallel import ordered_map
from gameplay_media.video import Frame, sampled_frames, to_bgr

PROGRESS_EVERY = 60.0  # s of recording between progress reports, so the run page counts minutes read

type Sample = tuple[float, np.ndarray]  # (t rounded to 0.01 s, BGR image)


def _prepared(sample: tuple[float, Frame, frozenset[float]]) -> tuple[float, np.ndarray, frozenset[float], np.ndarray]:
    """A decoded sample as a full-size BGR image (for the key frames' thumbnails) and its small HSV image, the one every
    comparison in this step uses."""
    t, frame, rates = sample
    img = to_bgr(frame)
    return t, img, rates, small_hsv(img)


class SceneCuts:
    """A sample is a scene change when its score against the previous sample OR against the last key frame (the first
    frame of the current stretch) is above the threshold. Comparing with the key frame lets a slow fade add up;
    comparing with the previous sample keeps a sharp change that lands close to a half-drawn key frame."""

    def __init__(self, threshold: float):
        self.threshold = threshold
        self.prev: np.ndarray | None = None
        self.ref: np.ndarray | None = None

    def update(self, hsv: np.ndarray) -> tuple[bool, float | None, float | None]:
        """(is a scene change, score vs the previous sample, score vs the last key frame); the scores are None on the
        first sample, which always starts a stretch."""
        if self.prev is None or self.ref is None:
            self.prev = self.ref = hsv
            return True, None, None
        step, drift = change(hsv, self.prev), change(hsv, self.ref)
        self.prev = hsv
        cut = step > self.threshold or drift > self.threshold
        if cut:
            self.ref = hsv
        return cut, step, drift


class PixelLog:
    """Streams equal-sized uint8 maps to an .npy file without holding them in memory (an hour at 10 samples a second
    is about 350 MB): raw bytes first, the .npy written once the row count is known."""

    def __init__(self, path: Path):
        self.path, self.raw_path = Path(path), Path(f"{path}.raw")
        self.raw = self.raw_path.open("wb")
        self.n, self.shape = 0, (0, 0)

    def add(self, m: np.ndarray) -> None:
        self.raw.write(m.tobytes())
        self.n, self.shape = self.n + 1, m.shape

    def close(self) -> None:
        self.raw.close()
        shape = (self.n, *self.shape)
        out = np.lib.format.open_memmap(self.path, "w+", np.uint8, shape)
        if self.n:
            out[:] = np.memmap(self.raw_path, np.uint8, "r", shape=shape)
        out.flush()
        del out
        self.raw_path.unlink()


class SceneSampling:
    slot, name, version = "sampling", "scenes", "1"

    def run(self, ctx: StepContext, inputs: SamplingInput) -> SamplingOutput:
        video = inputs.video
        if not video.duration:
            raise ValueError(f"video {video.id} has no duration; run ingest first")
        prefix = f"jobs/{ctx.job_id}/change_maps"
        frames: list[FrameRef] = []
        times: dict[str, list[float]] = {"t": [], "key_sample_t": [], "key_cut_t": [], "key_settled_t": []}
        cuts = SceneCuts(SCENE_CUT)
        scene: list[Sample] = []  # [first sample, last sample] of the current scene
        prev_map: np.ndarray | None = None
        last_hsv: np.ndarray | None = None  # the current scene's last 2/s sample, small HSV
        report_at = 0.0
        with tempfile.TemporaryDirectory() as tmp:
            maps, settled = PixelLog(Path(tmp) / "maps.npy"), PixelLog(Path(tmp) / "settled.npy")

            def close_scene() -> None:
                nonlocal frames
                assert last_hsv is not None
                frames += self._scene_frames(ctx, video.id, scene)
                settled.add(last_hsv.astype(np.uint8))  # HSV of a uint8 image fits uint8
                times["key_settled_t"].append(scene[1][0])

            # Converting and shrinking full-size frames is most of the step's time (2400 x 1080 AV1: 9.0 of 10.9 s per
            # 2 minutes of video in the worker container), so it runs on a thread pool while this thread decodes.
            for t_exact, img, rates, hsv in ordered_map(
                _prepared, sampled_frames(ctx.video_path(video), (KEY_RATE, CHANGE_MAPS_RATE))
            ):
                t = round(t_exact, 2)
                if t >= report_at:
                    ctx.progress("Reading the recording", round(t), round(video.duration))
                    report_at += PROGRESS_EVERY
                if CHANGE_MAPS_RATE in rates:
                    if prev_map is not None:
                        maps.add(pixel_change(hsv, prev_map))
                        times["t"].append(t)
                    prev_map = hsv
                if KEY_RATE in rates:
                    cut, score, _ = cuts.update(hsv)
                    if score is not None:
                        times["key_sample_t"].append(t)
                    if cut:
                        times["key_cut_t"].append(t)
                        if scene:
                            close_scene()
                        scene = [(t, img), (t, img)]
                    scene[1], last_hsv = (t, img), hsv
            if scene:
                close_scene()
            for log in (maps, settled):
                log.close()
                ctx.store.put_file(f"{prefix}/{log.path.name}", log.path)
        ctx.store.put_bytes(f"{prefix}/samples.json", json.dumps(times).encode(), "application/json")
        ctx.progress("Reading the recording", round(video.duration), round(video.duration))
        return SamplingOutput(frames=frames, change_maps=ArtifactRef(key=prefix, kind=CHANGE_MAPS))

    @staticmethod
    def _scene_frames(ctx: StepContext, video_id: str, scene: list[Sample]) -> list[FrameRef]:
        """The scene's first frame (when it lasts longer than one sample) and its settled frame, each stored as the
        thumbnail the agent and the UI read."""
        (first_t, first_img), (last_t, last_img) = scene
        out = []
        if last_t > first_t:
            save_frame(ctx.store, video_id, first_t, first_img, "thumb")
            out.append(FrameRef(video_id=video_id, t=first_t, kind=FrameKind.first))
        save_frame(ctx.store, video_id, last_t, last_img, "thumb")
        out.append(FrameRef(video_id=video_id, t=last_t, kind=FrameKind.settled))
        return out
