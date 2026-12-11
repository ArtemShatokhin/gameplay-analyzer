"""ingest.pyav: probes the stored recording (duration, fps, frame count, size, codec) with PyAV, through
`gameplay-media`."""

from gameplay_core.steps import IngestInput, IngestOutput, StepContext
from gameplay_media.video import probe


class PyAVIngest:
    slot, name, version = "ingest", "pyav", "1"

    def run(self, ctx: StepContext, inputs: IngestInput) -> IngestOutput:
        p = probe(ctx.video_path(inputs.video))
        return IngestOutput(
            video=inputs.video.model_copy(
                update=dict(
                    duration=p.duration,
                    fps=p.fps,
                    frame_count=p.frame_count,
                    width=p.width,
                    height=p.height,
                    codec=p.codec,
                )
            )
        )
