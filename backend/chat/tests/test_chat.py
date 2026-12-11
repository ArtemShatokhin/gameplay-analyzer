import pytest

from gameplay_agent_kit.testing import reply, text, tool_use
from gameplay_chat import ChatBusy
from gameplay_core.models import ChatMode, Finding, FrameRef, ProofCheck, Report
from gameplay_core.steps import AnalysisOutput, ProofCheckOutput


def finding(t=1.5):
    proof = FrameRef(video_id="v1", t=t, kind="settled")
    return Finding(
        role="producer", item="other", summary="a shop", t_start=t, evidence="read", confidence=1, proof=proof
    )


def test_a_conversation_continues_the_run_s_own_analysis_conversation(world):
    analysis = world.analysed()
    world.db.save_output(world.job, "analysis", AnalysisOutput(findings=[finding()], reports=[]))
    world.db.save_output(
        world.job, "proof_check", ProofCheckOutput(checks=[ProofCheck(finding=0, verdict="wrong", reason="a menu")])
    )
    chat, client = world.chat(
        [reply(tool_use("grab", {"t": 1.0}, "c1"), stop="tool_use"), reply(text("A menu at 0:01."))]
    )
    conv = chat.start(world.job)
    assert (conv.mode, conv.start) == (ChatMode.continued, len(analysis.messages))
    events = []
    chat.ask(conv.id, "What is at 0:01?", events.append)
    sent = client.requests[0]
    assert sent["system"] == analysis.system and [t["name"] for t in sent["tools"]] == [
        t["name"] for t in analysis.toolbox.tools
    ]
    assert sent["messages"][-2] == {"role": "user", "content": "What is at 0:01?"}
    rules = sent["messages"][-1]
    assert rules["role"] == "system" and "#1: wrong (a menu)" in rules["content"]  # the proof check's verdicts
    assert [e.type for e in events] == ["tool", "text", "done"]
    assert events[1].text == "A menu at 0:01." and events[0].tool == "grab"
    got = world.db.conversation(conv.id)
    assert got.title == "What is at 0:01?" and got.cost_usd > 0


def test_a_second_question_continues_the_same_thread_without_repeating_the_rules(world):
    world.analysed()
    chat, client = world.chat([reply(text("One.")), reply(text("Two."))])
    conv = chat.start(world.job)
    chat.ask(conv.id, "First?", lambda e: None)
    chat.ask(conv.id, "Second?", lambda e: None)
    second = client.requests[1]["messages"]
    assert second[-1] == {"role": "user", "content": "Second?"}
    assert sum(m["role"] == "system" for m in second) == 1


def test_recording_tools_are_refused_and_nothing_is_written(world):
    world.analysed()
    chat, client = world.chat(
        [
            reply(tool_use("write_report", {"role": "producer", "text": "new"}, "c1"), stop="tool_use"),
            reply(text("Sorry.")),
        ]
    )
    conv = chat.start(world.job)
    chat.ask(conv.id, "Rewrite the producer report.", lambda e: None)
    result = client.requests[1]["messages"][-1]["content"][0]
    assert result["is_error"] is True and "off" in result["content"][0]["text"]
    assert world.db.reports(world.job) == []


def test_the_ui_gets_the_conversation_s_own_messages(world):
    world.analysed()
    chat, _ = world.chat([reply(tool_use("grab", {"t": 1.0}, "c1"), stop="tool_use"), reply(text("A menu."))])
    conv = chat.start(world.job)
    chat.ask(conv.id, "What is at 0:01?", lambda e: None)
    got = chat.messages(conv.id)  # no analysis messages, no rules: what the reviewer and the agent said
    assert [(m.role, [c.name for c in m.tool_calls]) for m in got] == [
        ("user", []),
        ("assistant", ["grab"]),
        ("tool", []),
        ("assistant", []),
    ]
    assert (got[0].text, got[3].text) == ("What is at 0:01?", "A menu.") and got[2].text.endswith("at full size")
    assert got[1].tool_calls[0].input == {"t": 1.0} and got[2].tool_use_id == "c1"


def test_a_run_without_a_saved_conversation_gets_a_fresh_one_with_read_only_tools(world):
    world.db.save_output(
        world.job,
        "analysis",
        AnalysisOutput(findings=[finding()], reports=[Report(role="producer", text="Shops at 0:01.")]),
    )
    chat, client = world.chat(
        [reply(tool_use("reports", {"role": "producer"}, "c1"), stop="tool_use"), reply(text("Shops."))]
    )
    conv = chat.start(world.job)
    assert (conv.mode, conv.start) == (ChatMode.fresh, 0)
    chat.ask(conv.id, "What did the producer get?", lambda e: None)
    sent = client.requests[0]
    assert [t["name"] for t in sent["tools"]] == ["timeline", "look", "grab", "findings", "reports"]
    assert sent["messages"][0] == {"role": "user", "content": "What did the producer get?"}
    assert sent["messages"][1]["role"] == "system" and "clip.mp4" in sent["messages"][1]["content"]
    assert client.requests[1]["messages"][-1]["content"][0]["content"][0]["text"] == "Shops at 0:01."


def test_an_analysis_stopped_at_its_budget_is_not_continued(world):
    analysis = world.analysed()
    analysis.messages.append({"role": "assistant", "content": [tool_use("grab", {"t": 1.0}, "x")]})
    from gameplay_agent_kit.saved import save_conversation
    from gameplay_analysis.sonnet import conversation_prefix

    save_conversation(world.objects, conversation_prefix(world.job), analysis)
    chat, _ = world.chat([])
    assert chat.start(world.job).mode == ChatMode.fresh  # its last turn waits for tool results


def test_a_second_question_while_one_is_answered_is_refused(world):
    """Both turns would start from the same checkpoint, and the later one's save would drop the other question."""
    world.analysed()
    chat, _ = world.chat([reply(text("One."))])
    conv = chat.start(world.job)
    refused = []

    def on_event(e):
        if e.type == "text":
            with pytest.raises(ChatBusy):
                chat.ask(conv.id, "Meanwhile?", lambda e: None)
            refused.append(True)

    chat.ask(conv.id, "First?", on_event)
    assert refused == [True]
    assert conv.id not in chat.busy  # the first answer has ended: the conversation takes questions again


def test_a_rerun_of_the_analysis_leaves_a_started_conversation_as_it_was(world):
    analysis = world.analysed()
    chat, client = world.chat([reply(text("One."))])
    conv = chat.start(world.job)
    analysis.system = [{"type": "text", "text": "a rerun's prompt"}]  # the rerun saves over the analysis
    from gameplay_agent_kit.saved import save_conversation
    from gameplay_analysis.sonnet import conversation_prefix

    save_conversation(world.objects, conversation_prefix(world.job), analysis)
    chat.ask(conv.id, "First?", lambda e: None)
    assert client.requests[0]["system"][0]["text"] != "a rerun's prompt"
