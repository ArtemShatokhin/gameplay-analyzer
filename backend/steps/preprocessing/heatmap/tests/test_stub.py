from gameplay_core.models import Section, SectionSource, Video
from gameplay_core.steps import HeatmapInput
from gameplay_core.testing import run_contract, watched
from gameplay_heatmap.stub import StubHeatmap


def test_stub_adds_no_frames():
    video = Video(id="v1", storage_key="k", filename="a.mp4", duration=90.0)
    sections = [Section(video_id="v1", start=0, end=90, type="gameplay", source=SectionSource.first_pass)]
    ctx, _, progress = watched()
    assert run_contract(StubHeatmap(), HeatmapInput(video=video, frames=[], sections=sections), ctx).frames == []
    assert len(progress) == len(sections)  # one progress report per section
