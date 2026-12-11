from gameplay_core.models import Section, SectionSource, Video
from gameplay_core.steps import SegmentsInput
from gameplay_core.testing import run_contract, watched
from gameplay_segments.stub import StubSegments


def test_stub_finds_no_segments():
    video = Video(id="v1", storage_key="k", filename="a.mp4", duration=90.0)
    sections = [Section(video_id="v1", start=0, end=90, type="gameplay", source=SectionSource.first_pass)]
    ctx, _, progress = watched()
    out = run_contract(StubSegments(), SegmentsInput(video=video, frames=[], sections=sections, heatmap_runs=[]), ctx)
    assert out.segments == [] and len(progress) == len(sections)
