"""heatmap.stub: adds no frames."""

from gameplay_core.steps import HeatmapInput, HeatmapOutput, StepContext
from gameplay_core.stubs import paced


class StubHeatmap:
    slot, name, version = "heatmap", "stub", "1"

    def run(self, ctx: StepContext, inputs: HeatmapInput) -> HeatmapOutput:
        for _ in paced(
            ctx, [f"Looking for small changes in {s.start:.0f}-{s.end:.0f} s (stub)" for s in inputs.sections]
        ):
            pass
        return HeatmapOutput(frames=[])
