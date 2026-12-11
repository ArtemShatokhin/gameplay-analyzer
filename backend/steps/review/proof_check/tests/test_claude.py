from types import SimpleNamespace

import pytest

from gameplay_agent_kit.testing import FakeClient, reply, tool_use
from gameplay_core.models import Evidence, Finding, FrameKind, FrameRef, ProofCheck, Video
from gameplay_core.steps import BudgetExceeded, ProofCheckInput
from gameplay_core.testing import FakeObjectStore, context, run_contract
from gameplay_media.testing import make_clip
from gameplay_proof_check.claude import VERDICT_TOOL, CheckTools, ClaudeProofCheck, system_prompt

SETTINGS = SimpleNamespace(
    proof_check_model="claude-haiku-5-5", proof_check_effort="high", proof_check_budget_usd=20.0, look_resolution=70
)
VIDEO = Video(
    id="v1",
    storage_key="videos/v1/source.mp4",
    filename="Pixel Flow! [Playtest] Day 1 #1.mp4",
    duration=3.0,
    fps=10.0,
    frame_count=30,
    width=160,
    height=320,
    codec="mpeg4",
)
FRAMES = [FrameRef(video_id="v1", t=i / 10, kind=FrameKind.settled) for i in range(0, 30, 5)]


def finding(proof_t=0.5):
    return Finding(
        role="economy_designer",
        item="balance_reading",
        summary="Start state: 5 lives and 1000 coins",
        t_start=0.5,
        fields=[{"name": "coins", "value": "1000"}],
        evidence=Evidence.read,
        confidence=0.9,
        proof=FrameRef(video_id="v1", t=proof_t, kind=FrameKind.settled),
    )


def verdict(v, moved_t=None, id="v"):
    return reply(
        tool_use("verdict", {"verdict": v, "reason": "what the frame shows", "moved_t": moved_t}, id), stop="tool_use"
    )


@pytest.fixture
def clip(tmp_path):
    return make_clip(tmp_path / "clip.mp4")  # 10 fps, 30 frames, 160x320


def test_each_finding_gets_its_own_check_from_its_proof_frame_and_the_check_ends_at_the_verdict(clip):
    client = FakeClient(
        [
            verdict("supported", id="a1"),
            reply(tool_use("grab", {"t": 1.2}, "b1"), stop="tool_use"),
            verdict("wrong", moved_t=1.2, id="b2"),
        ]
    )
    ctx = context(clip, SETTINGS)
    ctx.on_tool_call = (calls := []).append
    inputs = ProofCheckInput(video=VIDEO, frames=FRAMES, findings=[finding(), finding(proof_t=1.0)])
    out = run_contract(ClaudeProofCheck(client), inputs, ctx)
    assert [(c.finding, c.verdict) for c in out.checks] == [(0, "supported"), (1, "wrong")]
    assert out.checks[0].moved_proof is None
    assert out.checks[1].moved_proof == FrameRef(video_id="v1", t=1.2, kind=FrameKind.grab)
    first = client.requests[0]["messages"][0]["content"]
    assert VIDEO.filename in first[0]["text"] and "Start state: 5 lives and 1000 coins" in first[0]["text"]
    assert "coins: 1000" in first[0]["text"] and "for the economy designer:" in first[0]["text"]
    assert first[-2]["text"] == "0.50s 0:00 at full size" and first[-1]["type"] == "image"  # the proof frame
    assert len(client.requests) == 3  # no model turn after a verdict
    assert len(client.requests[1]["messages"]) == 1  # the second finding starts a conversation of its own
    assert all(r["model"] == "claude-haiku-5-5" and r["tools"][-1] == VERDICT_TOOL for r in client.requests)
    assert len(ctx.usage) == 3
    assert [c.tool for c in calls] == ["verdict", "grab", "verdict"]  # each tool call reaches the run page's feed
    # the feed tells which finding a verdict is on (the model never reads this reply: the check ends at the verdict)
    assert [c.output for c in calls if c.tool == "verdict"] == [f"Saved the verdict on finding #{n}." for n in (1, 2)]


def test_a_moved_proof_must_be_a_frame_the_checker_has_looked_at(clip):
    tools = CheckTools(FakeObjectStore(), VIDEO, lambda: clip, FRAMES, 70, index=4)
    with pytest.raises(ValueError, match="not a frame you have looked at"):
        tools.run("verdict", {"verdict": "wrong", "reason": "r", "moved_t": 2.0})
    assert tools.unfinished() == "Give your verdict with the verdict tool."
    tools.run("look", {"start": 1.9, "end": 2.1})
    tools.run("verdict", {"verdict": "wrong", "reason": "r", "moved_t": 2.0})
    assert tools.check.finding == 4 and tools.check.moved_proof.kind == FrameKind.settled
    assert tools.unfinished() is None


def test_the_budget_is_shared_by_all_findings_and_passing_it_keeps_the_checks_so_far(clip):
    settings = SimpleNamespace(**{**vars(SETTINGS), "proof_check_model": "claude-sonnet-5-5"})
    expensive = reply(*verdict("supported").content, stop="tool_use", input_tokens=11_000_000)  # $22 on Sonnet 5.5
    inputs = ProofCheckInput(video=VIDEO, frames=FRAMES, findings=[finding(), finding(), finding()])
    with pytest.raises(BudgetExceeded) as e:
        ClaudeProofCheck(FakeClient([verdict("partly"), expensive])).run(context(clip, settings), inputs)
    assert [(c.finding, c.verdict) for c in e.value.output.checks] == [(0, "partly")]
    assert "checked 1 of 3 findings" in str(e.value)


def test_each_verdict_is_saved_as_it_is_made_and_findings_checked_before_are_skipped(clip):
    client = FakeClient([verdict("partly", id="c1")])
    ctx = context(clip, SETTINGS)
    ctx.on_output = (saved := []).append
    done = [
        ProofCheck(finding=0, verdict="supported", reason="shown"),
        ProofCheck(finding=2, verdict="wrong", reason="no"),
    ]
    inputs = ProofCheckInput(video=VIDEO, frames=FRAMES, findings=[finding(), finding(1.0), finding(1.5)], done=done)
    out = run_contract(ClaudeProofCheck(client), inputs, ctx)
    assert len(client.requests) == 1 and "1.0 s" in client.requests[0]["messages"][0]["content"][0]["text"]
    assert [(c.finding, c.verdict) for c in out.checks] == [(0, "supported"), (2, "wrong"), (1, "partly")]
    assert [[c.finding for c in o.checks] for o in saved] == [[0, 2, 1]]


def test_the_system_prompt_ports_the_rubric_without_a_game_name():
    s = system_prompt(70)
    assert all(f"- {v}:" in s for v in ("supported", "partly", "wrong", "not_checkable"))
    assert "a mobile game for the first time" in s and "at 70% of their size" in s and "{" not in s


def test_the_verdict_tool_is_strict_and_takes_the_four_verdicts():
    props = VERDICT_TOOL["input_schema"]["properties"]
    assert VERDICT_TOOL["strict"] is True and props["verdict"]["enum"] == [
        "supported",
        "partly",
        "wrong",
        "not_checkable",
    ]
