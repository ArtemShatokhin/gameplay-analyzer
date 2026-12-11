"""ingest.stub: reads nothing and fills in fixed values, for tests of everything after ingest. Stub-only values: a
video ingested by the stub keeps them (its duration is 60 s whatever the file's length) until a real ingest runs."""

from gameplay_core.steps import IngestInput, IngestOutput, StepContext
from gameplay_core.stubs import paced

FAKE = dict(duration=60.0, fps=30.0, frame_count=1800, width=1080, height=1920, codec="stub")


class StubIngest:
    slot, name, version = "ingest", "stub", "1"

    def run(self, ctx: StepContext, inputs: IngestInput) -> IngestOutput:
        for _ in paced(ctx, ["Opening the recording (stub)", "Reading its length, frame rate and size (stub)"]):
            pass
        return IngestOutput(video=inputs.video.model_copy(update=FAKE))
