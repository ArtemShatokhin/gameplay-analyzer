import pytest

from gameplay_media.testing import make_clip
from gameplay_media.video import VideoError, frame_at, frames_at, probe, sampled_frames, samples, to_bgr

# Encoder -> the codec name probe reports. AV1 is the Clash of Clans codec, H.264 the other games'.
CODECS = {"mpeg4": "mpeg4", "libx264": "h264", "libsvtav1": "av1"}


@pytest.fixture(scope="module", params=list(CODECS))
def coded(request, tmp_path_factory):
    path = tmp_path_factory.mktemp(request.param) / "clip.mp4"
    return request.param, make_clip(path, frames=30, codec=request.param)  # 10 fps, 160x320


def test_probe_reads_duration_fps_size_and_codec(coded):
    encoder, clip = coded
    p = probe(clip)
    assert (p.fps, p.frame_count, p.width, p.height) == (10, 30, 160, 320)
    assert p.duration == pytest.approx(3.0)
    assert p.codec == CODECS[encoder]


def test_probe_fails_loudly_on_a_file_that_is_not_a_video(tmp_path):
    bad = tmp_path / "bad.mp4"
    bad.write_bytes(b"not a video")
    with pytest.raises(VideoError, match="bad.mp4"):
        probe(bad)


@pytest.mark.parametrize("t, index", [(0.74, 7), (0.0, 0), (2.5, 25), (2.9, 29)])
def test_frame_at_returns_the_frame_at_round_t_times_fps_and_its_own_time(coded, t, index):
    img, own = frame_at(coded[1], t)
    assert own == pytest.approx(index / 10)
    assert img.shape == (320, 160, 3)
    assert abs(int(img.mean()) - 20 * (index % 12)) <= 4  # frame i is grey level 20 * (i % 12), give or take coding


def test_frame_at_outside_the_video_is_an_error(clip):
    for t in (99, 3.0, -1):  # 3.0 s is index 30: one past the last frame
        with pytest.raises(VideoError):
            frame_at(clip, t)


def test_samples_take_the_first_frame_at_or_after_each_multiple_of_1_over_rate_for_each_rate(clip):
    got = list(samples(clip, (2, 5)))  # 10 fps, 30 frames: 2/s takes frames 0, 5, 10 ...; 5/s takes 0, 2, 4 ...
    assert [round(t * 10) for t, _, _ in got] == [i for i in range(30) if i % 2 == 0 or i % 5 == 0]
    assert [round(t * 10) for t, _, hits in got if 2 in hits] == [0, 5, 10, 15, 20, 25]
    assert [round(t * 10) for t, _, hits in got if 5 in hits] == list(range(0, 30, 2))
    for t, img, _ in got:
        assert abs(int(img.mean()) - 20 * (round(t * 10) % 12)) <= 4  # each sample is its own frame


def test_sampled_frames_are_the_samples_unconverted_so_a_step_converts_only_the_ones_it_needs(clip):
    frames = list(sampled_frames(clip, (2, 5)))
    images = list(samples(clip, (2, 5)))
    assert [(t, hits) for t, _, hits in frames] == [(t, hits) for t, _, hits in images]
    assert all((to_bgr(f) == img).all() for (_, f, _), (_, img, _) in zip(frames, images, strict=True))


def test_a_rate_that_does_not_divide_the_frame_rate_takes_the_next_frame(clip):
    assert [round(t * 10) for t, _, _ in samples(clip, (3,))] == [0, 4, 7, 10, 14, 17, 20, 24, 27]


def test_frames_at_reads_many_times_in_one_pass_as_frame_at_would(tmp_path):
    path = make_clip(tmp_path / "levels.mp4", levels=[i * 8 for i in range(30)])  # frame i has grey level 8 i
    got = dict(frames_at(path, [2.0, 0.0, 1.04, 1.04, 2.9]))  # 1.04 s is frame round(10.4) = 10
    assert sorted(got) == [0.0, 1.04, 2.0, 2.9]
    assert {t: round(float(img.mean()) / 8) for t, img in got.items()} == {0.0: 0, 1.04: 10, 2.0: 20, 2.9: 29}


def test_frames_at_skips_times_after_the_video(tmp_path):
    path = make_clip(tmp_path / "short.mp4", frames=10)
    assert [t for t, _ in frames_at(path, [0.5, 5.0])] == [0.5]
