"""segments.gemini: heatmap bursts named by Gemini Decision 1, then close bursts asked whether they are one segment.

1. Bursts (bursts.py): the heatmap frames of each first-pass section, split at pauses.
2. Classify: one request per burst, `gemini_parallel_requests` in flight at once: a text block (the first-pass label
   and the burst's times), then the burst's contact sheet: CONTEXT key samples before the burst, every heatmap frame of
   the burst, CONTEXT after it, on gameplay_media's sheets. A choice over 17 options (prompts.py); a nothing_new burst
   leaves.
3. Merge: consecutive kept bursts of one section, the second within WINDOW s of the first, get one sheet with both
   bursts' frames and a one/two question, all pairs at once; "one" joins bursts in a chain.
Output: the segments, each with every burst's type and where each burst's last run ends (the default set adds the key
sample after each).
"""

from typing import Any

from gameplay_agent_kit.gemini import ask, gemini_client, image_block, text_block, usage
from gameplay_agent_kit.parallel import in_parallel
from gameplay_core.models import FrameKind, Segment, Video
from gameplay_core.sections import section_indices
from gameplay_core.steps import KEY_RATE, SegmentsInput, SegmentsOutput, StepContext
from gameplay_media.frames import encode_frame, frame_key
from gameplay_media.sheets import sheets
from gameplay_media.video import frames_at
from gameplay_segments.bursts import Burst, bursts, make_bursts, merge_pairs, merged, pause_cuts, sheet_times
from gameplay_segments.prompts import classify_question, classify_text, merge_question

CONTEXT = 2  # key samples before and after a burst: at 2/s, 1 s on each side
WINDOW = 10.0  # s between two bursts that are asked whether they are one segment
RESOLUTION = "ultra_high"  # the Decisions API's highest image setting: a sheet holds up to 28 small frames, so the
#                            first pass's "low" (one 180 px frame per image) would leave a few tokens per frame
PROGRESS_EVERY = 60.0  # s of video between two progress reports while the frames are decoded


class GeminiSegments:
    slot, name, version = "segments", "gemini", "1"

    def __init__(self, client: Any = None):
        self.client = client  # a fake in tests; the real client is built on first use

    def run(self, ctx: StepContext, inputs: SegmentsInput) -> SegmentsOutput:
        video = inputs.video
        bs = self._bursts(inputs)
        if not bs:
            return SegmentsOutput(segments=[])
        client = self.client or gemini_client()
        step = 1 / KEY_RATE
        shown = [sheet_times(b, CONTEXT, step) for b in bs]
        thumbs = self._thumbs(ctx, video, {t for ts in shown for t in ts}, {round(f.t, 2) for f in inputs.frames})

        def sheet_blocks(times: list[float]) -> list[dict]:
            frames = [(t, thumbs[t]) for t in times if t in thumbs]
            return [image_block(jpeg, RESOLUTION) for _, jpeg in sheets(frames)]

        def classify(k: int) -> tuple[tuple[str, float], int]:
            return ask(client, [text_block(classify_text(bs[k])), *sheet_blocks(shown[k])], classify_question())

        answers = self._asked(ctx, "Naming each burst of small events", classify, list(range(len(bs))))
        for b, ((kind, _), _) in zip(bs, answers, strict=True):
            b.kind = kind

        pairs = merge_pairs(bs, WINDOW)

        def same(pair: tuple[int, int]) -> tuple[tuple[str, float], int]:
            i, j = pair
            return ask(client, sheet_blocks(sorted(set(shown[i]) | set(shown[j]))), merge_question(bs[i], bs[j]))

        judged = self._asked(ctx, "Asking which bursts belong together", same, pairs)
        chains = merged(bs, {p: answer == "one" for p, ((answer, _), _) in zip(pairs, judged, strict=True)})
        return SegmentsOutput(segments=[_segment(video, [bs[i] for i in chain]) for chain in chains])

    @staticmethod
    def _bursts(inputs: SegmentsInput) -> list[Burst]:
        heat = sorted(round(f.t, 2) for f in inputs.frames if f.kind == FrameKind.heatmap)
        ordered = sorted(inputs.sections, key=lambda s: s.start)
        sec = section_indices(ordered, heat)
        types = [ordered[i].type if i >= 0 else "" for i in sec]
        groups = bursts(heat, sec, types, pause_cuts(heat, sec, types))
        first = {t: k for k, t in enumerate(heat)}
        runs = {round(r.t, 2): (r.start, r.end) for r in inputs.heatmap_runs}
        return make_bursts(groups, runs, [sec[first[g[0]]] for g in groups], [types[first[g[0]]] for g in groups])

    @staticmethod
    def _thumbs(ctx: StepContext, video: Video, times: set[float], stored: set[float]) -> dict[float, bytes]:
        """Thumbnails of these times from one pass through the video; those no earlier step stored are stored too,
        so the run page and the agents can show them."""
        out: dict[float, bytes] = {}
        total = round(video.duration or 0)
        report_at = 0.0
        for t, img in frames_at(ctx.video_path(video), times):
            if t >= report_at:
                ctx.progress("Reading the frames around each burst", round(t), total)
                report_at += PROGRESS_EVERY
            out[t] = encode_frame(img, "thumb")
            if t not in stored:
                ctx.store.put_bytes(frame_key(video.id, t, "thumb"), out[t], "image/jpeg")
        return out

    @staticmethod
    def _asked[T](ctx: StepContext, message: str, fn: Any, items: list[T]) -> list[tuple[tuple[str, float], int]]:
        """fn over the items, `gemini_parallel_requests` at once; each answer's usage and progress recorded as it
        comes."""
        done = 0

        def record(_: int, answer: tuple[tuple[str, float], int]) -> None:
            nonlocal done
            done += 1
            ctx.record_usage(usage(answer[1]))
            ctx.progress(message, done, len(items))

        if items:
            ctx.progress(message, 0, len(items))
        return in_parallel(fn, items, ctx.settings.gemini_parallel_requests, record)


def _segment(video: Video, members: list[Burst]) -> Segment:
    return Segment(
        video_id=video.id,
        start=members[0].frames[0],
        end=members[-1].frames[-1],
        kinds=[b.kind for b in members],
        burst_ends=[b.end for b in members],
    )
