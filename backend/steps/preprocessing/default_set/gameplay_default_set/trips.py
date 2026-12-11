"""default_set.trips: the frames the analysis agent sees by default, each with its reasons; every other key frame and
heatmap frame stays available on request. No model calls. The union of:
  1. each first-pass section's first and last key frame;
  2. the innermost return trips' edges and the home screens two trips share (rules.py), outside ads;
  3. each segment's first and last heatmap frame;
  4. the first key sample after each named burst;
  5. the first frame of every scene outside ads that none of the above covers.
It reads each scene's first and settled time and the settled screen's small HSV image from sampling's change maps."""

import io
import json

import numpy as np

from gameplay_core.models import DefaultFrame, DefaultReason
from gameplay_core.roles import SKIPPED_SECTIONS
from gameplay_core.sections import section_indices
from gameplay_core.steps import DefaultSetInput, DefaultSetOutput, StepContext
from gameplay_default_set.rules import (
    after_burst_times,
    home_frames,
    kept_trips,
    return_trips,
    section_edges,
    shared_homes,
    trip_frames,
    uncovered_starts,
    with_reasons,
)


class TripsDefaultSet:
    slot, name, version = "default_set", "trips", "1"

    def run(self, ctx: StepContext, inputs: DefaultSetInput) -> DefaultSetOutput:
        if inputs.change_maps is None:
            raise ValueError("no change maps: the default set needs sampling.scenes")
        ctx.progress("Choosing the frames the analysis reads first")
        prefix = inputs.change_maps.key
        samples = json.loads(ctx.store.get_bytes(f"{prefix}/samples.json"))
        settled = np.load(io.BytesIO(ctx.store.get_bytes(f"{prefix}/settled.npy")))
        first_t, last_t = samples["key_cut_t"], samples["key_settled_t"]
        ordered = sorted(inputs.sections, key=lambda s: s.start)
        scene_sec = section_indices(ordered, first_t)
        scene_types = [ordered[i].type if i >= 0 else "" for i in scene_sec]
        key_times = sorted(set(first_t) | set(last_t))

        trips = kept_trips(return_trips(list(settled), scene_sec), scene_types, SKIPPED_SECTIONS)
        parts = {
            DefaultReason.section_edge: section_edges(key_times, section_indices(ordered, key_times)),
            DefaultReason.return_trip: trip_frames(first_t, last_t, trips)
            | home_frames(first_t, last_t, shared_homes(trips)),
            DefaultReason.segment_edge: {t for s in inputs.segments for t in (s.start, s.end)},
            DefaultReason.after_burst: after_burst_times(
                [e for s in inputs.segments for e in s.burst_ends], samples["key_sample_t"]
            ),
        }
        covered = set().union(*parts.values())
        parts[DefaultReason.uncovered_scene] = set(
            uncovered_starts(first_t, last_t, scene_types, covered, SKIPPED_SECTIONS)
        )
        frames = [
            DefaultFrame(video_id=inputs.video.id, t=t, reasons=[DefaultReason(r) for r in reasons])
            for t, reasons in with_reasons({str(k): v for k, v in parts.items()})
        ]
        return DefaultSetOutput(default_frames=frames)
