"""default_set.trips on change maps written as sampling writes them."""

import io
import json

import numpy as np
import pytest

from gameplay_core.models import ArtifactRef, DefaultReason, Section, SectionSource, Segment, Video
from gameplay_core.steps import CHANGE_MAPS, DefaultSetInput
from gameplay_core.testing import run_contract, watched
from gameplay_default_set.trips import TripsDefaultSet

FIRST = [0.0, 1.0, 2.0, 3.0, 4.0]  # each scene's first sample
SETTLED = [0.5, 1.5, 2.5, 3.5, 4.5]  # and its settled one
LEVELS = [0, 100, 5, 200, 210]  # the settled screens: scene 2 is scene 0 again (5 < 27), a trip through scene 1


def _inputs(ctx, section_type="menu"):
    prefix = "jobs/j1/change_maps"
    samples = {"t": [], "key_sample_t": [0.5 * k for k in range(1, 10)], "key_cut_t": FIRST, "key_settled_t": SETTLED}
    ctx.store.put_bytes(f"{prefix}/samples.json", json.dumps(samples).encode(), "application/json")
    buf = io.BytesIO()
    np.save(buf, np.stack([np.full((4, 2, 3), v, np.uint8) for v in LEVELS]))
    ctx.store.put_bytes(f"{prefix}/settled.npy", buf.getvalue(), "application/octet-stream")
    video = Video(id="v1", storage_key="k", filename="a.mp4", duration=5.0)
    sections = [Section(video_id="v1", start=0, end=5.0, type=section_type, source=SectionSource.first_pass)]
    segments = [Segment(video_id="v1", start=2.2, end=2.4, kinds=["tutorial"], burst_ends=[2.4])]
    return DefaultSetInput(
        video=video,
        frames=[],
        sections=sections,
        segments=segments,
        change_maps=ArtifactRef(key=prefix, kind=CHANGE_MAPS),
    )


def test_the_set_is_the_union_of_its_parts_each_frame_with_its_reasons():
    ctx, _, _ = watched()
    out = run_contract(TripsDefaultSet(), _inputs(ctx), ctx)
    R = DefaultReason
    assert [(f.t, f.reasons) for f in out.default_frames] == [
        (0.0, [R.section_edge]),
        (1.0, [R.return_trip]),  # the trip's first frame after leaving scene 0
        (1.5, [R.return_trip]),  # and its last before coming back
        (2.2, [R.segment_edge]),
        (2.4, [R.segment_edge]),
        (2.5, [R.after_burst]),  # the first key sample after the burst ends
        (3.0, [R.uncovered_scene]),  # scene 3 had no frame
        (4.5, [R.section_edge]),
    ]


def test_ad_sections_get_no_trips_and_no_uncovered_scenes():
    ctx, _, _ = watched()
    out = run_contract(TripsDefaultSet(), _inputs(ctx, section_type="ad"), ctx)
    assert [f.t for f in out.default_frames] == [0.0, 2.2, 2.4, 2.5, 4.5]


def test_without_change_maps_the_step_fails_loudly():
    ctx, _, _ = watched()
    inputs = _inputs(ctx).model_copy(update={"change_maps": None})
    with pytest.raises(ValueError, match="change maps"):
        TripsDefaultSet().run(ctx, inputs)
