import pytest

from gameplay_agent_kit.calls import MAX_TOKENS, THINKING, image_block
from gameplay_agent_kit.loop import BUDGET, DONE, Agent, AgentConfig
from gameplay_agent_kit.testing import FakeClient, reply, text, tool_use
from gameplay_core.models import ToolCall

CONFIG = AgentConfig(model="claude-sonnet-5-5", effort="high", budget_usd=20.0)


class Box:
    """A toolbox: `echo` returns its text, `picture` returns an image, `fail` raises; done once `finish` ran."""

    tools = [{"name": n, "input_schema": {"type": "object"}, "strict": True} for n in ("echo", "picture", "fail")]

    def __init__(self):
        self.finished = False

    def run(self, name, args):
        if name == "echo":
            if args.get("finish"):
                self.finished = True
            return args["text"]
        if name == "picture":
            return [text("a picture"), image_block(b"\xff\xd8jpeg")]
        raise ValueError("t must be between 0 and 10.0 s")

    def unfinished(self):
        return None if self.finished else "Reports still missing for: producer."


def agent(replies, box=None, budget=20.0, **kw):
    usage = []
    client = FakeClient(replies)
    config = AgentConfig("claude-sonnet-5-5", "high", budget)
    a = Agent(client, config, "You analyse.", box or Box(), usage.append, **kw)
    return a, client, usage


def test_a_tool_error_goes_back_to_the_model_as_an_error_result_and_the_loop_goes_on():
    a, client, _ = agent(
        [
            reply(tool_use("fail", {}, "t1"), stop="tool_use"),
            reply(tool_use("echo", {"text": "ok", "finish": True}, "t2"), stop="tool_use"),
            reply(text("done")),
        ]
    )
    assert a.run("Begin.") == DONE
    result = client.requests[1]["messages"][-1]["content"][0]
    assert result["is_error"] is True and "t must be between 0 and 10.0 s" in result["content"][0]["text"]


def test_ending_before_the_work_is_done_is_answered_with_what_is_missing():
    a, client, _ = agent(
        [
            reply(text("finished?")),
            reply(tool_use("echo", {"text": "report", "finish": True}, "t1"), stop="tool_use"),
            reply(text("done")),
        ]
    )
    assert a.run("Begin.") == DONE
    assert client.requests[1]["messages"][-1] == {"role": "user", "content": "Reports still missing for: producer."}


def test_the_run_stops_with_budget_once_its_cost_passes_the_limit_without_running_the_tools():
    box = Box()
    # 1M input tokens on Sonnet 5.5 cost $2.00, over a $1.00 budget
    a, client, usage = agent(
        [
            reply(
                tool_use("echo", {"text": "x", "finish": True}, "t1"),
                stop="tool_use",
                input_tokens=1_000_000,
                output_tokens=0,
            )
        ],
        box,
        budget=1.0,
    )
    assert a.run("Begin.") == BUDGET
    assert not box.finished and usage[0].cost_usd == pytest.approx(2.0)


def test_any_other_stop_reason_fails_the_run():
    a, _, _ = agent([reply(text("cut"), stop="max_tokens")])
    with pytest.raises(RuntimeError, match="max_tokens"):
        a.run("Begin.")


def test_requests_stream_with_caching_adaptive_thinking_effort_and_the_toolbox():
    a, client, usage = agent(
        [reply(tool_use("echo", {"text": "x", "finish": True}, "t1"), stop="tool_use"), reply(text("done"))]
    )
    a.run("Begin.")
    r = client.requests[0]
    assert r["model"] == "claude-sonnet-5-5" and r["max_tokens"] == MAX_TOKENS
    assert r["system"] == [{"type": "text", "text": "You analyse.", "cache_control": {"type": "ephemeral"}}]
    assert r["cache_control"] == {"type": "ephemeral"} and r["thinking"] == THINKING
    assert r["output_config"] == {"effort": "high"} and r["tools"] == Box.tools
    assert len(usage) == 2 and all(u.model == "claude-sonnet-5-5" for u in usage)


def test_the_conversation_is_append_only_and_images_reach_the_model_but_never_the_state():
    a, client, _ = agent(
        [
            reply(tool_use("picture", {}, "t1"), stop="tool_use"),
            reply(tool_use("echo", {"text": "x", "finish": True}, "t2"), stop="tool_use"),
            reply(text("done")),
        ]
    )
    a.run([text("Begin."), image_block(b"\xff\xd8first")])
    first, second, third = (r["messages"] for r in client.requests)
    assert second[: len(first)] == first and third[: len(second)] == second  # each request extends the last one
    assert third[2]["content"][0]["content"][1] == image_block(b"\xff\xd8jpeg")
    assert third[0]["content"][1] == image_block(b"\xff\xd8first")
    blocks = [b for m in a.messages if isinstance(m["content"], list) for b in m["content"]]
    blocks += [c for b in blocks if b.get("type") == "tool_result" for c in b["content"]]
    assert all(b.get("type") != "image" for b in blocks)
    for data in (b"\xff\xd8first", b"\xff\xd8jpeg"):
        assert image_block(data)["source"]["data"] not in str(a.messages)


def test_a_long_run_is_not_stopped_by_a_step_limit():
    turns = [reply(tool_use("echo", {"text": str(i)}, f"t{i}"), stop="tool_use") for i in range(40)]
    a, _, _ = agent(
        [*turns, reply(tool_use("echo", {"text": "x", "finish": True}, "tz"), stop="tool_use"), reply(text("done"))]
    )
    assert a.run("Begin.") == DONE  # LangGraph's default limit of 25 steps would stop this run at turn 13


def test_a_run_can_end_on_the_tool_call_that_finishes_the_work_without_another_model_call():
    a, client, usage = agent(
        [reply(tool_use("echo", {"text": "verdict", "finish": True}, "t1"), stop="tool_use")], stop_when_done=True
    )
    assert a.run("Begin.") == DONE
    assert len(client.requests) == 1 and len(usage) == 1
    assert a.messages[-1]["content"][0]["tool_use_id"] == "t1"  # the result is kept, though never sent


def test_each_tool_call_is_reported_as_it_ends_with_its_text_and_whether_it_failed():
    """The run page's live feed of the agent's actions; images are not repeated (the input says which frames)."""
    calls = []
    a, _, _ = agent(
        [
            reply(tool_use("fail", {}, "t1"), tool_use("picture", {}, "t2"), stop="tool_use"),
            reply(tool_use("echo", {"text": "ok", "finish": True}, "t3"), stop="tool_use"),
            reply(text("done")),
        ],
        on_tool_call=calls.append,
    )
    assert a.run("Begin.") == DONE
    assert calls == [
        ToolCall(tool="fail", input={}, output="Error: t must be between 0 and 10.0 s", is_error=True),
        ToolCall(tool="picture", input={}, output="a picture"),
        ToolCall(tool="echo", input={"text": "ok", "finish": True}, output="ok"),
    ]
