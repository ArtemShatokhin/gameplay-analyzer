"""sampling.stub: key frames spread evenly over the video, no decoding. Stub-only values."""

from gameplay_core.models import FrameKind, FrameRef
from gameplay_core.steps import SamplingInput, SamplingOutput, StepContext
from gameplay_core.stubs import paced

FRAMES = 10  # how many key frames the stub returns


class StubSampling:
    slot, name, version = "sampling", "stub", "1"

    def run(self, ctx: StepContext, inputs: SamplingInput) -> SamplingOutput:
        v = inputs.video
        if not v.duration:
            raise ValueError(f"video {v.id} has no duration; run ingest first")
        ts = [round(v.duration * (i + 0.5) / FRAMES, 2) for i in paced(ctx, ["Picking key frames (stub)"] * FRAMES)]
        return SamplingOutput(frames=[FrameRef(video_id=v.id, t=t, kind=FrameKind.settled) for t in ts])
