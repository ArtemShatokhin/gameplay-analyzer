from gameplay_core.models import Video
from gameplay_core.steps import SamplingInput
from gameplay_core.testing import run_contract, watched
from gameplay_sampling.stub import FRAMES, StubSampling


def test_stub_spreads_its_key_frames_over_the_video_in_time_order():
    video = Video(id="v1", storage_key="k", filename="a.mp4", duration=100.0)
    ctx, _, progress = watched()
    out = run_contract(StubSampling(), SamplingInput(video=video), ctx)
    assert len(progress) == FRAMES  # one progress report per key frame, for the run page
    ts = [f.t for f in out.frames]
    assert len(ts) == FRAMES and ts == sorted(ts) and 0 < ts[0] and ts[-1] < 100
    assert out.change_maps is None
