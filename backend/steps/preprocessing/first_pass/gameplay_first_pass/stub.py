"""first_pass.stub: the first half of the video is menu, the second half gameplay. No model. Stub-only values."""

from gameplay_core.models import Section, SectionSource
from gameplay_core.steps import FirstPassInput, FirstPassOutput, StepContext
from gameplay_core.stubs import paced


class StubFirstPass:
    slot, name, version = "first_pass", "stub", "1"

    def run(self, ctx: StepContext, inputs: FirstPassInput) -> FirstPassOutput:
        v = inputs.video
        if not v.duration:
            raise ValueError(f"video {v.id} has no duration; run ingest first")
        half = round(v.duration / 2, 2)
        sections = [
            Section(video_id=v.id, start=0, end=half, type="menu", source=SectionSource.first_pass),
            Section(video_id=v.id, start=half, end=v.duration, type="gameplay", source=SectionSource.first_pass),
        ]
        for _ in paced(ctx, [f"Naming {s.start:.0f}-{s.end:.0f} s (stub)" for s in sections]):
            pass
        return FirstPassOutput(sections=sections)
