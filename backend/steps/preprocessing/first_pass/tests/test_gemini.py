"""first_pass.gemini with a fake client: no test calls Google."""

import base64
import threading
from types import SimpleNamespace

import pytest

from gameplay_agent_kit.gemini import MODEL
from gameplay_core.models import FrameKind, FrameRef, Video
from gameplay_core.roles import SECTION_RULE, SECTION_TYPES
from gameplay_core.steps import FirstPassInput
from gameplay_core.testing import run_contract, watched
from gameplay_first_pass.gemini import RESOLUTION, GeminiFirstPass, decision_input, question
from gameplay_media.frames import frame_key

TOKENS = 700  # input tokens the fake reports per request
SETTINGS = SimpleNamespace(gemini_parallel_requests=4)


class FakeDecisions:
    """Answers each frame with the type its JPEG names (the tests store b"<type>" as each thumbnail)."""

    def __init__(self, together=None):
        self.requests = []
        self.together = together  # a barrier the requests wait at, to show they are in flight at the same time

    def create(self, model, input, questions):
        self.requests.append((model, input, questions))
        if self.together is not None:
            self.together.wait()
        label = base64.b64decode(input[0]["data"]).decode()
        answer = SimpleNamespace(choice=label.capitalize(), confidence=0.9)
        return SimpleNamespace(answers={"screen_type": answer}, usage=SimpleNamespace(total_input_tokens=TOKENS))


def test_the_question_is_one_choice_over_the_section_types_with_their_rule_and_no_game_name():
    q = question()
    assert q["type"] == "choice" and q["criteria"] == SECTION_TYPES
    assert q["instructions"] == (
        "The image is a key frame from a screen recording of a person playing a mobile game for the first time, "
        f"shrunk to low resolution. Which type of screen does it show? {SECTION_RULE}"
    )


def test_decision_input_is_the_frame_as_one_jpeg_at_the_chosen_resolution():
    (block,) = decision_input(b"jpeg-a")
    assert block["type"] == "image" and block["mime_type"] == "image/jpeg" and block["resolution"] == RESOLUTION
    assert base64.b64decode(block["data"]) == b"jpeg-a"


def test_each_scene_is_named_once_and_the_ad_rules_turn_the_answers_into_sections():
    video = Video(id="v1", storage_key="k", filename="a.mp4", duration=90.0)
    named = {0.0: "menu", 10.0: "gameplay", 20.0: "ad", 30.0: "loading", 35.0: "ad", 70.0: "menu", 80.0: "ad"}
    frames = []
    for t in named:
        frames += [
            FrameRef(video_id="v1", t=t, kind=FrameKind.first),
            FrameRef(video_id="v1", t=t + 4.5, kind=FrameKind.settled),
        ]
    ctx, _, progress = watched(SETTINGS)
    for fr in frames:  # what sampling stored; a settled frame would answer "settled" and fail read_answer
        ctx.store.put_bytes(frame_key("v1", fr.t, "thumb"), named.get(fr.t, "settled").encode(), "image/jpeg")
    client = SimpleNamespace(decisions=FakeDecisions())

    out = run_contract(GeminiFirstPass(client), FirstPassInput(video=video, frames=frames), ctx)

    # the loading between two ads joins the ad (join_ads); the last ad lasts 10 s, under 25, so it takes the menu's type
    assert [(s.start, s.end, s.type) for s in out.sections] == [
        (0.0, 10.0, "menu"), (10.0, 20.0, "gameplay"), (20.0, 70.0, "ad"), (70.0, 90.0, "menu")]  # fmt: skip
    assert len(client.decisions.requests) == len(named)  # one request per scene, on its first frame
    assert {r[0] for r in client.decisions.requests} == {MODEL}
    assert len(ctx.usage) == len(named) and ctx.usage[0].input_tokens == TOKENS
    assert ctx.usage[0].cost_usd == pytest.approx(TOKENS * 0.10e-6)  # core's price for gemini-decision-1
    assert progress[-1].done == progress[-1].total == len(named)


def test_a_video_without_duration_is_refused():
    video = Video(id="v1", storage_key="k", filename="a.mp4")
    ctx, _, _ = watched(SETTINGS)
    with pytest.raises(ValueError, match="duration"):
        GeminiFirstPass(SimpleNamespace(decisions=FakeDecisions())).run(ctx, FirstPassInput(video=video, frames=[]))


def test_the_scenes_are_named_by_parallel_requests():
    video = Video(id="v1", storage_key="k", filename="a.mp4", duration=40.0)
    frames = [FrameRef(video_id="v1", t=t, kind=FrameKind.first) for t in (0.0, 10.0, 20.0, 30.0)]
    ctx, _, _ = watched(SETTINGS)
    for fr in frames:
        ctx.store.put_bytes(frame_key("v1", fr.t, "thumb"), b"gameplay", "image/jpeg")
    client = SimpleNamespace(decisions=FakeDecisions(threading.Barrier(4, timeout=5)))  # breaks unless 4 run at once
    out = GeminiFirstPass(client).run(ctx, FirstPassInput(video=video, frames=frames))
    assert [(s.start, s.end, s.type) for s in out.sections] == [(0.0, 40.0, "gameplay")]
