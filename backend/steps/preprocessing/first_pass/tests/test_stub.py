from gameplay_core.models import Video
from gameplay_core.steps import FirstPassInput
from gameplay_core.testing import run_contract, watched
from gameplay_first_pass.stub import StubFirstPass


def test_stub_covers_the_whole_video_with_sections_that_touch():
    video = Video(id="v1", storage_key="k", filename="a.mp4", duration=90.0)
    ctx, _, progress = watched()
    out = run_contract(StubFirstPass(), FirstPassInput(video=video, frames=[]), ctx)
    s = out.sections
    assert len(progress) == len(s)  # one progress report per section
    assert s[0].start == 0 and s[-1].end == 90.0
    assert all(a.end == b.start for a, b in zip(s, s[1:], strict=False))
