"""segments.stub: finds no parts inside the sections. No model."""

from gameplay_core.steps import SegmentsInput, SegmentsOutput, StepContext
from gameplay_core.stubs import paced


class StubSegments:
    slot, name, version = "segments", "stub", "1"

    def run(self, ctx: StepContext, inputs: SegmentsInput) -> SegmentsOutput:
        for _ in paced(ctx, [f"Naming the parts of {s.start:.0f}-{s.end:.0f} s (stub)" for s in inputs.sections]):
            pass
        return SegmentsOutput(segments=[])
