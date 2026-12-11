"""sampling.scenes: the key frames, the scene cuts and the change maps."""

import io
import json

import numpy as np
import pytest

from gameplay_core.models import FrameKind, Video
from gameplay_core.steps import CHANGE_MAPS, SamplingInput
from gameplay_core.testing import run_contract, watched
from gameplay_media.frames import frame_key
from gameplay_media.testing import make_clip
from gameplay_sampling.scenes import PixelLog, SceneCuts, SceneSampling


def cuts(levels, threshold=27.0):
    """Scene-change flags for a run of flat frames, one brightness level each."""
    d = SceneCuts(threshold)
    return [d.update(np.full((2, 2, 3), v, np.int16))[0] for v in levels]


@pytest.mark.parametrize(
    "levels, expected",
    [
        ([0], [True]),  # the first sample starts a stretch
        ([7] * 5, [True, False, False, False, False]),  # a still screen never cuts
        ([0, 0, 90, 90], [True, False, True, False]),  # a sharp change cuts
        # each step changes by 10, below 27; the change since the last key frame passes 27 every third step
        ([0, 10, 20, 30, 40, 50, 60], [True, False, False, True, False, False, True]),
        # 25 differs from the previous sample (75) by 50 but from the key frame (50) only by 25
        ([50, 75, 25], [True, False, True]),
    ],
)
def test_scene_cuts(levels, expected):
    assert cuts(levels) == expected


def test_update_returns_both_scores():
    d = SceneCuts(27.0)
    d.update(np.full((2, 2, 3), 0, np.int16))
    d.update(np.full((2, 2, 3), 10, np.int16))
    assert d.update(np.full((2, 2, 3), 15, np.int16)) == (False, 5.0, 15.0)


def test_pixel_log_streams_maps_to_an_npy_file(tmp_path):
    maps = [np.full((2, 3), i, np.uint8) for i in range(3)]
    log = PixelLog(tmp_path / "p.npy")
    for m in maps:
        log.add(m)
    log.close()
    assert np.array_equal(np.load(tmp_path / "p.npy"), np.stack(maps))


def run(tmp_path, levels, fps=10):
    clip = make_clip(tmp_path / "clip.mp4", fps=fps, levels=levels)
    video = Video(id="v1", storage_key="k", filename="clip.mp4", duration=len(levels) / fps, fps=fps)
    ctx, _, progress = watched(video_path=clip)
    return run_contract(SceneSampling(), SamplingInput(video=video), ctx), ctx, progress


def test_two_scenes_give_each_a_first_and_a_settled_frame_and_store_their_thumbnails(tmp_path):
    out, ctx, progress = run(tmp_path, [0] * 20 + [200] * 20)  # 4 s at 10 fps: black for 2 s, then light grey
    assert [(f.t, f.kind) for f in out.frames] == [
        (0.0, FrameKind.first),
        (1.5, FrameKind.settled),  # the last 2/s sample before the cut at 2.0
        (2.0, FrameKind.first),
        (3.5, FrameKind.settled),
    ]
    assert all(ctx.store.exists(frame_key("v1", f.t, "thumb")) for f in out.frames)
    assert progress and progress[-1].done == progress[-1].total  # the run page sees the whole recording read


def test_the_change_maps_and_their_times_are_stored_for_the_heatmap(tmp_path):
    out, ctx, _ = run(tmp_path, [0] * 20 + [200] * 20)
    assert out.change_maps is not None and out.change_maps.kind == CHANGE_MAPS
    maps = np.load(io.BytesIO(ctx.store.get_bytes(f"{out.change_maps.key}/maps.npy")))
    times = json.loads(ctx.store.get_bytes(f"{out.change_maps.key}/samples.json"))
    assert maps.dtype == np.uint8 and maps.shape == (39, 128, 64)  # 40 samples at 10/s; 64 px wide, portrait clip
    assert times["t"] == [round(0.1 * i, 2) for i in range(1, 40)]  # each row's later sample
    assert times["key_sample_t"] == [0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5]  # the 2/s samples after the first
    assert times["key_cut_t"] == [0.0, 2.0]  # the 2/s samples that start a scene
    assert maps[18].max() == 0 and maps[19].min() > 0  # still until the cut, then the whole screen changes
    assert times["key_settled_t"] == [1.5, 3.5]  # each scene's settled sample, in the order of key_cut_t
    settled = np.load(io.BytesIO(ctx.store.get_bytes(f"{out.change_maps.key}/settled.npy")))
    assert settled.dtype == np.uint8 and settled.shape == (2, 128, 64, 3)  # each scene's settled screen, small HSV
    assert settled[0].max() == 0 and settled[1, ..., 2].min() > 0  # black, then light grey (HSV value)


def test_a_scene_of_one_sample_keeps_only_its_settled_frame(tmp_path):
    out, _, _ = run(tmp_path, [50] * 3)  # 0.3 s: one 2/s sample
    assert [(f.t, f.kind) for f in out.frames] == [(0.0, FrameKind.settled)]
