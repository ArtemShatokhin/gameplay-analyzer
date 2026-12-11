"""segments.gemini with a fake client: no test calls Google."""

import base64
import re
import threading
from types import SimpleNamespace

from gameplay_agent_kit.gemini import MODEL
from gameplay_core.models import FrameKind, FrameRef, HeatmapRun, Section, SectionSource, Video
from gameplay_core.steps import SegmentsInput
from gameplay_core.testing import run_contract, watched
from gameplay_media.frames import frame_key
from gameplay_media.testing import make_clip
from gameplay_segments.bursts import NOTHING_NEW
from gameplay_segments.gemini import RESOLUTION, GeminiSegments

TOKENS = 3000  # input tokens the fake reports per request
SETTINGS = SimpleNamespace(gemini_parallel_requests=4)


class FakeDecisions:
    """Names each burst by its first heatmap frame's time (from the request's text) and answers each merge question
    with `merge`."""

    def __init__(self, kinds: dict[float, str], merge: str = "one", together: threading.Barrier | None = None):
        self.kinds, self.merge, self.together, self.requests = kinds, merge, together, []

    def create(self, model, input, questions):
        self.requests.append((model, input, questions))
        if self.together is not None:
            self.together.wait(timeout=5)
        (key,) = questions
        if input[0]["type"] == "text":
            first = float(re.search(r"(?:at|starts at) (\d+\.\d\d)s", input[0]["text"]).group(1))
            choice = self.kinds[first]
        else:
            choice = self.merge
        answer = SimpleNamespace(choice=choice, confidence=0.9)
        return SimpleNamespace(answers={key: answer}, usage=SimpleNamespace(total_input_tokens=TOKENS))


def _inputs(tmp_path, heat=(1.0, 1.2, 5.0)):
    path = make_clip(tmp_path / "v.mp4", levels=[i * 3 for i in range(80)])  # 8 s at 10 fps
    video = Video(id="v1", storage_key="k", filename="v.mp4", duration=8.0)
    sections = [Section(video_id="v1", start=0, end=8.0, type="menu", source=SectionSource.first_pass)]
    frames = [FrameRef(video_id="v1", t=0.0, kind=FrameKind.settled)]
    frames += [FrameRef(video_id="v1", t=t, kind=FrameKind.heatmap) for t in heat]
    runs = {1.0: (0.9, 1.1), 1.2: (1.2, 1.3), 5.0: (5.0, 5.0)}
    heatmap_runs = [HeatmapRun(t=t, start=runs[t][0], end=runs[t][1]) for t in heat]
    return path, SegmentsInput(video=video, frames=frames, sections=sections, heatmap_runs=heatmap_runs)


def _run(tmp_path, client, **kw):
    path, inputs = _inputs(tmp_path, **kw)
    ctx, _, progress = watched(settings=SETTINGS, video_path=path)
    return run_contract(GeminiSegments(client), inputs, ctx), ctx, progress


def test_bursts_named_and_judged_one_become_one_segment(tmp_path):
    client = SimpleNamespace(decisions=FakeDecisions({1.0: "tutorial", 5.0: "Dialog"}, merge="One"))
    out, ctx, _ = _run(tmp_path, client)
    (seg,) = out.segments
    assert (seg.start, seg.end, seg.kinds, seg.burst_ends) == (1.0, 5.0, ["tutorial", "dialog"], [1.3, 5.0])
    assert len(client.decisions.requests) == 3  # two bursts named, one pair asked
    assert [(u.model, u.input_tokens) for u in ctx.usage] == [(MODEL, TOKENS)] * 3


def test_bursts_judged_two_stay_two_segments(tmp_path):
    client = SimpleNamespace(decisions=FakeDecisions({1.0: "tutorial", 5.0: "dialog"}, merge="two"))
    out, _, _ = _run(tmp_path, client)
    assert [(s.start, s.end, s.kinds) for s in out.segments] == [(1.0, 1.2, ["tutorial"]), (5.0, 5.0, ["dialog"])]


def test_a_nothing_new_burst_leaves_and_is_never_asked_about(tmp_path):
    client = SimpleNamespace(decisions=FakeDecisions({1.0: NOTHING_NEW, 5.0: "tooltip"}))
    out, _, _ = _run(tmp_path, client)
    assert [(s.start, s.kinds) for s in out.segments] == [(5.0, ["tooltip"])]
    assert len(client.decisions.requests) == 2  # no pair: one burst left


def test_a_classify_request_is_the_text_then_the_bursts_sheet_at_the_highest_resolution(tmp_path):
    client = SimpleNamespace(decisions=FakeDecisions({1.0: "tutorial", 5.0: "dialog"}, merge="two"))
    _, ctx, _ = _run(tmp_path, client)
    model, blocks, questions = client.decisions.requests[0]
    assert model == MODEL and list(questions) == ["answer"]
    assert [b["type"] for b in blocks] == ["text", "image"] and blocks[1]["resolution"] == RESOLUTION
    assert base64.b64decode(blocks[1]["data"])[:2] == b"\xff\xd8"  # a JPEG sheet
    merge_blocks = client.decisions.requests[2][1]
    assert [b["type"] for b in merge_blocks] == ["image"]
    # the context frames were decoded and stored, so the run page and the agents can show them
    assert ctx.store.exists(frame_key("v1", 0.4, "thumb")) and ctx.store.exists(frame_key("v1", 5.5, "thumb"))


class _TwoThenOne(FakeDecisions):
    """The two classify requests wait for each other at the barrier; the one merge request goes alone."""

    def create(self, model, input, questions):
        if input[0]["type"] != "text":
            self.together = None
        return super().create(model, input, questions)


def test_the_requests_of_one_pass_are_in_flight_at_the_same_time(tmp_path):
    # one request after the other would leave the first waiting at the barrier until it times out
    client = SimpleNamespace(decisions=_TwoThenOne({1.0: "tutorial", 5.0: "dialog"}, together=threading.Barrier(2)))
    out, _, _ = _run(tmp_path, client)
    assert len(out.segments) == 1


def test_no_heatmap_frames_make_no_segments_and_no_requests(tmp_path):
    client = SimpleNamespace(decisions=FakeDecisions({}))
    out, _, _ = _run(tmp_path, client, heat=())
    assert out.segments == [] and client.decisions.requests == []
