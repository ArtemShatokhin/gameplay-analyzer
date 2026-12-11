"""heatmap.lasting on synthetic change maps and a clip whose screen changes for good at 1.5 s."""

import io
import json

import numpy as np
import pytest

from gameplay_core.models import ArtifactRef, FrameKind, Section, SectionSource, Video
from gameplay_core.steps import CHANGE_MAPS, HeatmapInput
from gameplay_core.testing import run_contract, watched
from gameplay_heatmap.lasting import LastingHeatmap
from gameplay_media.frames import frame_key
from gameplay_media.testing import make_clip


def maps_in_store(store, rows):
    """4 s of 10/s change maps at the clip's 64 x 128 size, with scene cuts every second; `rows` change a block."""
    D = np.zeros((39, 128, 64), np.uint8)
    for r in rows:
        D[r, :8, :8] = 9  # a small block in a corner, once per row given
    buf = io.BytesIO()
    np.save(buf, D)
    store.put_bytes("jobs/job-test/change_maps/maps.npy", buf.getvalue(), "application/octet-stream")
    times = {
        "t": [round(0.1 * i, 2) for i in range(1, 40)],
        "key_sample_t": [0.5 * i for i in range(1, 8)],
        "key_cut_t": [0.0, 1.0, 2.0, 3.0],
    }
    store.put_bytes("jobs/job-test/change_maps/samples.json", json.dumps(times).encode(), "application/json")
    return ArtifactRef(key="jobs/job-test/change_maps", kind=CHANGE_MAPS)


def test_a_change_in_a_still_zone_that_lasts_is_kept_and_one_that_goes_away_is_not(tmp_path):
    clip = make_clip(tmp_path / "clip.mp4", levels=[0] * 15 + [200] * 25)  # the screen changes for good at 1.5 s
    video = Video(id="v1", storage_key="k", filename="clip.mp4", duration=4.0, fps=10)
    ctx, _, progress = watched(video_path=clip)
    # the block changes at 1.5 s (row 14), where the screen then stays changed, and at 2.5 s (row 24), where it
    # looks the same before and after: once in two of the menu's four stretches, so the block is a still zone
    maps = maps_in_store(ctx.store, rows=[14, 24])
    section = Section(video_id="v1", start=0.0, end=4.0, type="menu", source=SectionSource.first_pass)

    out = run_contract(
        LastingHeatmap(), HeatmapInput(video=video, frames=[], sections=[section], change_maps=maps), ctx
    )

    assert [(f.t, f.kind) for f in out.frames] == [(1.5, FrameKind.heatmap)]
    assert [(r.t, r.start, r.end) for r in out.runs] == [(1.5, 1.5, 1.5)]  # a run of one sample
    assert ctx.store.exists(frame_key("v1", 1.5, "thumb"))
    assert progress and progress[-1].done == progress[-1].total


def test_ad_sections_add_no_frames(tmp_path):
    clip = make_clip(tmp_path / "clip.mp4", levels=[0] * 15 + [200] * 25)
    video = Video(id="v1", storage_key="k", filename="clip.mp4", duration=4.0, fps=10)
    ctx, _, _ = watched(video_path=clip)
    maps = maps_in_store(ctx.store, rows=[14, 24])
    ad = Section(video_id="v1", start=0.0, end=4.0, type="ad", source=SectionSource.first_pass)
    out = LastingHeatmap().run(ctx, HeatmapInput(video=video, frames=[], sections=[ad], change_maps=maps))
    assert out.frames == []


def test_without_change_maps_the_step_fails():
    video = Video(id="v1", storage_key="k", filename="clip.mp4", duration=4.0, fps=10)
    ctx, _, _ = watched()
    with pytest.raises(ValueError, match="change maps"):
        LastingHeatmap().run(ctx, HeatmapInput(video=video, frames=[], sections=[]))
