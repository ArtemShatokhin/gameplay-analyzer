"""The `look` and `grab` tools over one video. `look` shows the key frames of a time range as contact sheets of stamped
thumbnails; `grab` shows any moment at full size. Both are read-only, so the analysis agent and the proof check share
them."""

from collections.abc import Callable, Sequence
from pathlib import Path

from gameplay_agent_kit.calls import image_block
from gameplay_core.models import FrameKind, FrameRef, Video
from gameplay_core.protocols import ObjectStore
from gameplay_media.frames import cached_frame, save_frame
from gameplay_media.images import clock, label, stamped
from gameplay_media.sheets import sheets
from gameplay_media.video import frame_at

NUM = {"type": "number"}


def look_tool(floor: int, all_frames: bool = False) -> dict:
    """The look tool; with `all_frames` (a run with a default set) it also takes all_frames."""
    resolution = {
        "type": "integer",
        "description": f"Percent of the full size, from {floor} (the default) to 100. Keep the default; ask again "
        "higher only when you cannot make out what is on the image.",
    }
    properties: dict = {"start": NUM, "end": NUM, "resolution": resolution}
    description = (
        "The key frames between start and end (seconds) as contact sheets of small images, each with its time in a "
        "black strip above it and white space between the images. resolution 100 is the most a sheet shows; for more "
        "detail, grab."
    )
    if all_frames:
        properties["all_frames"] = {
            "type": "boolean",
            "description": "Also show every other key frame in the range (default false).",
        }
        description += " all_frames true also shows every other key frame in the range."
    return {
        "name": "look",
        "description": description,
        "input_schema": {
            "type": "object",
            "properties": properties,
            "required": ["start", "end"],
            "additionalProperties": False,
        },
        "strict": True,
    }


def metadata(video: Video) -> str:
    """What an agent knows about the video besides its frames: the file name (which often names the game) and the
    video's properties. The prompts never name the game; they give the metadata instead."""
    return (
        f"The video: file {video.filename!r}, {clock(video.duration or 0)} long, {video.width}x{video.height} px, "
        f"{video.fps:.2f} fps, codec {video.codec}."
    )


GRAB_TOOL = {
    "name": "grab",
    "description": "The video at time t (seconds) at full size. Use it for small text, prices and counters, or for a "
    "moment between key frames.",
    "input_schema": {"type": "object", "properties": {"t": NUM}, "required": ["t"], "additionalProperties": False},
    "strict": True,
}


class FrameTools:
    def __init__(
        self,
        objects: ObjectStore,
        video: Video,
        video_path: Callable[[], Path],
        frames: list[FrameRef],
        floor: int,
        default: Sequence[float] = (),
    ):
        """`frames` are every key frame; `default`, when given, the times look shows unless asked for all_frames (the
        default set). A default time need not be a key frame (the sample after a change settles)."""
        if video.duration is None:
            raise ValueError(f"video {video.id} has no duration; ingest must run first")
        self.objects, self.video, self.video_path, self.floor = objects, video, video_path, floor
        self.frames = sorted(frames, key=lambda f: f.t)
        self.end = video.duration
        self.shown: set[float] = set()  # times shown to the model, to 0.01 s
        self._kinds = {round(f.t, 2): f.kind for f in self.frames}
        self.default_frames = [self.ref(t) for t in sorted({round(t, 2) for t in default})]
        chosen = {f.t for f in self.default_frames}
        self.other_frames = [f for f in self.frames if round(f.t, 2) not in chosen]  # what all_frames adds

    def ref(self, t: float) -> FrameRef:
        """The frame at time t: a key frame's kind when t is one (to 0.01 s), otherwise a grab."""
        return FrameRef(video_id=self.video.id, t=t, kind=self._kinds.get(round(t, 2), FrameKind.grab))

    def frames_in(self, start: float, end: float, all_frames: bool = True) -> list[FrameRef]:
        """The frames look shows in a range: the default set's, plus every other key frame with all_frames or when
        there is no default set."""
        pool = self.default_frames
        if all_frames or not pool:
            pool = sorted(self.default_frames + self.other_frames, key=lambda f: f.t)
        return [f for f in pool if start <= f.t <= end]

    def look(
        self, start: float, end: float, resolution: int | None = None, all_frames: bool = False
    ) -> str | list[dict]:
        resolution = self.floor if resolution is None else resolution
        if not self.floor <= resolution <= 100:
            raise ValueError(
                f"resolution is a percent of the full size, from {self.floor} (the default) to 100; got {resolution}"
            )
        frames = self.frames_in(start, min(end, self.end), all_frames)
        if not frames:
            return f"No key frames between {clock(start)} and {clock(end)}; grab(t) shows any moment."
        thumbs = [(f.t, cached_frame(self.objects, self.video, f.t, "thumb", self.video_path)) for f in frames]
        self.shown |= {round(f.t, 2) for f in frames}
        out: list[dict] = [
            {
                "type": "text",
                "text": f"{len(frames)} key frames from {clock(start)} to {clock(end)} at {resolution}% resolution, "
                "read left to right, top to bottom.",
            }
        ]
        for times, jpeg in sheets(thumbs, resolution):
            out += [{"type": "text", "text": f"Sheet: {label(times[0])} to {label(times[-1])}"}, image_block(jpeg)]
        return out

    def grab(self, t: float) -> list[dict]:
        if not 0 <= t <= self.end:
            raise ValueError(f"t must be between 0 and {self.end:.1f} s")
        img, own = frame_at(self.video_path(), t)
        jpeg = save_frame(self.objects, self.video.id, own, img, "full")  # cached for the UI's proof frame too
        self.shown.add(round(own, 2))
        return [{"type": "text", "text": f"{label(own)} at full size"}, image_block(stamped(jpeg, own))]
