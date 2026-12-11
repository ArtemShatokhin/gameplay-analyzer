from gameplay_core.models import FrameKind, FrameRef, Section, SectionSource, Video
from gameplay_core.steps import DefaultSetInput
from gameplay_core.testing import run_contract, watched
from gameplay_default_set.stub import StubDefaultSet


def test_stub_chooses_nothing_so_the_analysis_reads_every_key_frame():
    video = Video(id="v1", storage_key="k", filename="a.mp4", duration=90.0)
    sections = [
        Section(video_id="v1", start=0, end=45, type="menu", source=SectionSource.first_pass),
        Section(video_id="v1", start=45, end=90, type="gameplay", source=SectionSource.first_pass),
    ]
    frames = [FrameRef(video_id="v1", t=t, kind=FrameKind.settled) for t in (0.0, 10.0, 44.5, 45.0, 60.0, 89.5)]
    ctx, _, _ = watched()
    out = run_contract(
        StubDefaultSet(), DefaultSetInput(video=video, frames=frames, sections=sections, segments=[]), ctx
    )
    assert out.default_frames == []
