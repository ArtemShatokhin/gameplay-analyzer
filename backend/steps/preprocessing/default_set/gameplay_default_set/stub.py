"""default_set.stub: chooses no frames, so the analysis reads every key frame. No model."""

from gameplay_core.steps import DefaultSetInput, DefaultSetOutput, StepContext
from gameplay_core.stubs import paced


class StubDefaultSet:
    slot, name, version = "default_set", "stub", "1"

    def run(self, ctx: StepContext, inputs: DefaultSetInput) -> DefaultSetOutput:
        for _ in paced(ctx, [f"Choosing frames for {s.start:.0f}-{s.end:.0f} s (stub)" for s in inputs.sections]):
            pass
        return DefaultSetOutput(default_frames=[])
