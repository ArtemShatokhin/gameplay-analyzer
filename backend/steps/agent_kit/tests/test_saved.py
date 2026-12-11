"""A conversation saved at the end of a step and continued later (the chat): its prefix must come back byte for byte,
images included, or the model rejects the thinking blocks or the cache misses (backend/chat/AGENTS.md)."""

import json

from langgraph.checkpoint.memory import InMemorySaver

from gameplay_agent_kit.calls import image_block
from gameplay_agent_kit.loop import DONE, Agent, AgentConfig
from gameplay_agent_kit.saved import StoredImages, load_conversation, save_conversation
from gameplay_agent_kit.testing import FakeClient, reply, text, tool_use
from gameplay_core.testing import FakeObjectStore

CONFIG = AgentConfig(model="claude-sonnet-5-5", effort="high", budget_usd=20.0)


class Box:
    tools = [{"name": "picture", "input_schema": {"type": "object"}, "strict": True}]

    def run(self, name, args):
        return [text("a picture"), image_block(b"\xff\xd8jpeg" + json.dumps(args).encode())]

    def unfinished(self):
        return None


def finished_run(objects):
    client = FakeClient([reply(tool_use("picture", {"n": 1}, "t1"), stop="tool_use"), reply(text("Done."))])
    agent = Agent(client, CONFIG, "You analyse.", Box(), lambda u: None)
    assert agent.run("Begin.") == DONE
    save_conversation(objects, "jobs/j1/analysis", agent)
    return client


def test_a_saved_conversation_comes_back_as_it_was_sent():
    objects = FakeObjectStore()
    client = finished_run(objects)
    saved = load_conversation(objects, "jobs/j1/analysis")
    last = client.requests[-1]
    assert (saved.model, saved.effort, saved.system, saved.tools) == (
        "claude-sonnet-5-5",
        "high",
        last["system"],
        last["tools"],
    )
    assert saved.messages[-1] == {"role": "assistant", "content": [text("Done.")]}
    images = StoredImages(objects, read=["jobs/j1/analysis"])
    ref = saved.messages[2]["content"][0]["content"][1]["ref"]  # the tool result's image, kept by reference
    assert images[ref] == last["messages"][2]["content"][0]["content"][1]  # the same bytes the model saw


def test_nothing_saved_loads_as_none():
    assert load_conversation(FakeObjectStore(), "jobs/none/analysis") is None


def test_a_conversation_continues_on_its_thread_after_the_saved_history():
    objects = FakeObjectStore()
    first = finished_run(objects)
    saved = load_conversation(objects, "jobs/j1/analysis")
    client = FakeClient(
        [
            reply(tool_use("picture", {"n": 2}, "c1"), stop="tool_use"),
            reply(text("It shows the shop.")),
            reply(text("Yes.")),
        ]
    )
    images = StoredImages(objects, read=["conversations/c9", "jobs/j1/analysis"], write="conversations/c9")
    streamed = []
    chat = Agent(
        client,
        AgentConfig(saved.model, saved.effort, 20.0),
        "",
        Box(),
        lambda u: None,
        system_blocks=saved.system,
        images=images,
        checkpointer=InMemorySaver(),
        on_text=streamed.append,
    )
    question = [{"role": "user", "content": "What is at 0:05?"}, {"role": "system", "content": "Answer briefly."}]
    assert chat.turn("c9", question, seed=saved.messages) == DONE
    sent = client.requests[0]
    assert sent["system"] == first.requests[-1]["system"] and sent["tools"] == first.requests[-1]["tools"]
    assert sent["messages"][: len(saved.messages)] == [*first.requests[-1]["messages"], saved.messages[-1]]
    assert sent["messages"][len(saved.messages) :] == question
    assert streamed == ["It shows the shop."]
    assert "conversations/c9/images/c1#1" in objects.objects  # the chat's own images, for the next question
    assert chat.turn("c9", [{"role": "user", "content": "Sure?"}]) == DONE  # the thread keeps the history
    assert client.requests[2]["messages"][-3:] == [
        {"role": "user", "content": client.requests[1]["messages"][-1]["content"]},
        {"role": "assistant", "content": [text("It shows the shop.")]},
        {"role": "user", "content": "Sure?"},
    ]
