import pytest

from gameplay_core.models import Video
from gameplay_core.steps import IngestInput
from gameplay_core.testing import context, run_contract, watched
from gameplay_ingest.pyav import PyAVIngest
from gameplay_ingest.stub import StubIngest
from gameplay_media.testing import make_clip
from gameplay_media.video import VideoError

VIDEO = Video(id="v1", storage_key="videos/v1/source.mp4", filename="clip.mp4")


def test_pyav_ingest_fills_in_what_the_probe_reads(tmp_path):
    clip = make_clip(tmp_path / "clip.mp4")
    out = run_contract(PyAVIngest(), IngestInput(video=VIDEO), context(clip))
    v = out.video
    assert (v.id, v.fps, v.frame_count, v.width, v.height) == ("v1", 10, 30, 160, 320)
    assert v.duration == pytest.approx(3.0)


def test_pyav_ingest_fails_loudly_on_a_broken_file(tmp_path):
    bad = tmp_path / "bad.mp4"
    bad.write_bytes(b"nope")
    with pytest.raises(VideoError):
        PyAVIngest().run(context(bad), IngestInput(video=VIDEO))


def test_stub_ingest_reads_nothing_and_keeps_the_videos_id():
    ctx, _, progress = watched()
    out = run_contract(StubIngest(), IngestInput(video=VIDEO), ctx)
    assert out.video.id == "v1" and out.video.duration and out.video.fps
    assert progress  # the run page shows the step working
