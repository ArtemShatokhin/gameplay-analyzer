from types import SimpleNamespace

import pytest

from gameplay_agent_kit.saved import load_conversation
from gameplay_agent_kit.testing import FakeClient, reply, text, tool_use
from gameplay_analysis.sonnet import TOOLS, AnalysisTools, SonnetAnalysis, system_prompt
from gameplay_core.models import DefaultFrame, DefaultReason, FrameKind, FrameRef, Section, SectionSource, Video
from gameplay_core.roles import ROLES
from gameplay_core.steps import AnalysisInput, BudgetExceeded
from gameplay_core.testing import FakeObjectStore, context, run_contract
from gameplay_media.testing import make_clip

SETTINGS = SimpleNamespace(
    analysis_model="claude-sonnet-5-5", analysis_effort="high", analysis_budget_usd=20.0, look_resolution=70
)
VIDEO = Video(
    id="v1",
    storage_key="videos/v1/source.mp4",
    filename="Pixel Flow! [Playtest] Day 1 #1 21.07.2026 10_13 (1280p_28fps_H264-128kbit_AAC).mp4",
    duration=3.0,
    fps=10.0,
    frame_count=30,
    width=160,
    height=320,
    codec="mpeg4",
)
FRAMES = [FrameRef(video_id="v1", t=i / 10, kind=FrameKind.settled) for i in range(0, 30, 5)]
FIRST_PASS = [
    Section(video_id="v1", start=0.0, end=1.5, type="menu", source=SectionSource.first_pass),
    Section(video_id="v1", start=1.5, end=3.0, type="gameplay", source=SectionSource.first_pass),
]


def finding(item="other", proof_t=0.5, **kw):
    return dict(
        item=item,
        summary="Start state",
        t_start=0.5,
        t_end=None,
        level=None,
        fields=[],
        evidence="read",
        confidence=0.9,
        proof_t=proof_t,
        **{"note": None, **kw},
    )


@pytest.fixture
def clip(tmp_path):
    return make_clip(tmp_path / "clip.mp4")  # 10 fps, 30 frames, 160x320


@pytest.fixture
def tools(clip):
    return AnalysisTools(FakeObjectStore(), VIDEO, lambda: clip, FRAMES, FIRST_PASS, floor=70)


def test_the_timeline_lays_the_agents_relabels_over_the_first_pass_and_counts_key_frames(tools):
    assert tools.run("timeline", {}) == "1. 0:00.0-0:01.5 menu, 3 key frames\n2. 0:01.5-0:03.0 gameplay, 3 key frames"
    out = tools.run("relabel_section", {"start": 0.5, "end": 1.0, "type": "loading", "reason": "spinner"})
    assert out == "0:00.5-0:01.0 is now loading (was menu)."
    assert tools.run("timeline", {}).splitlines()[:3] == [
        "1. 0:00.0-0:00.5 menu, 1 key frames",
        "2. 0:00.5-0:01.0 loading, 1 key frames",
        "3. 0:01.0-0:01.5 menu, 1 key frames",
    ]
    assert tools.relabels[0].source == SectionSource.agent and tools.relabels[0].reason == "spinner"


def test_with_a_default_set_the_timeline_counts_it_and_how_many_more_all_frames_adds(clip):
    tools = AnalysisTools(FakeObjectStore(), VIDEO, lambda: clip, FRAMES, FIRST_PASS, floor=70, default=[0.0, 1.6])
    assert tools.run("timeline", {}) == (
        "1. 0:00.0-0:01.5 menu, 1 key frames, 2 more with all_frames\n"
        "2. 0:01.5-0:03.0 gameplay, 1 key frames, 3 more with all_frames"
    )
    assert "all_frames" in tools.tools[1]["input_schema"]["properties"]
    assert tools.run("look", {"start": 0, "end": 3.0, "all_frames": True})[0]["text"].startswith("7 key frames")


def test_a_relabel_to_an_unknown_type_is_refused(tools):
    with pytest.raises(ValueError, match="section type"):
        tools.run("relabel_section", {"start": 0.5, "end": 1.0, "type": "tutorial", "reason": "hand"})


def test_findings_off_the_roles_checklist_are_refused(tools):
    with pytest.raises(ValueError, match="checklist"):
        tools.run("record_findings", {"role": "producer", "findings": [finding(item="offer")]})


def test_a_finding_whose_proof_frame_was_never_shown_waits_until_the_agent_has_looked(tools):
    """In one full-hour run the agent gave 11 level wins proof times it had never seen and went on past the warning.
    Such a finding is not saved; the reply sends the agent to look at that moment first."""
    tools.run("look", {"start": 0, "end": 1})  # shows 0.0 and 0.5
    unseen = {**finding(proof_t=2.2), "summary": "Lives refill"}
    out = tools.run("record_findings", {"role": "producer", "findings": [finding(proof_t=0.5), unseen]})
    assert out == (
        "Saved 1 findings for producer: #1. Not saved, because you have not looked at their proof times: "
        '2.2 ("Lives refill"). Look at the recording around those times first, then record them with a proof frame '
        "you have seen."
    )
    tools.run("grab", {"t": 2.2})
    out = tools.run("record_findings", {"role": "producer", "findings": [unseen]})
    assert out == "Saved 1 findings for producer: #2."
    assert [(f.proof.t, f.proof.kind) for f in tools.findings] == [(0.5, FrameKind.settled), (2.2, FrameKind.grab)]


def test_a_finding_keeps_the_agents_note(tools):
    tools.run("look", {"start": 0, "end": 1})
    tools.run("record_findings", {"role": "producer", "findings": [finding(note="seen again at 2.0"), finding()]})
    assert [f.note for f in tools.findings] == ["seen again at 2.0", None]


def test_update_finding_replaces_a_finding_by_its_number_and_keeps_its_role(tools):
    """A finding that later footage changes is corrected in place, not recorded again."""
    tools.run("look", {"start": 0, "end": 1})  # shows 0.0 and 0.5
    tools.run("record_findings", {"role": "producer", "findings": [finding(), finding(item="timer")]})
    corrected = {**finding(item="timer", proof_t=2.2), "summary": "Lives refill in 30 min"}
    out = tools.run("update_finding", {"number": 2, "finding": corrected})
    assert out == (
        "Finding #2 is not updated, because you have not looked at its proof time 2.2. Look at the recording around "
        "it first, then update it with a proof frame you have seen."
    )
    assert tools.findings[1].summary == "Start state"
    tools.run("grab", {"t": 2.2})
    assert tools.run("update_finding", {"number": 2, "finding": corrected}) == "Updated finding #2."
    assert [(f.role, f.item, f.summary, f.proof.t) for f in tools.findings] == [
        ("producer", "other", "Start state", 0.5),
        ("producer", "timer", "Lives refill in 30 min", 2.2),
    ]


def test_update_finding_refuses_an_unknown_number_and_an_item_off_its_roles_checklist(tools):
    tools.run("look", {"start": 0, "end": 1})
    tools.run("record_findings", {"role": "producer", "findings": [finding()]})
    with pytest.raises(ValueError, match="no finding #2"):
        tools.run("update_finding", {"number": 2, "finding": finding()})
    with pytest.raises(ValueError, match="checklist"):
        tools.run("update_finding", {"number": 1, "finding": finding(item="offer")})


def test_a_proof_time_outside_the_video_is_refused(tools):
    with pytest.raises(ValueError, match="between 0 and 3.0"):
        tools.run("record_findings", {"role": "producer", "findings": [finding(proof_t=7.0)]})


def test_the_reports_are_unfinished_until_all_five_roles_have_one(tools):
    for role in list(ROLES)[:4]:
        tools.run("write_report", {"role": role, "text": "r"})
    assert tools.unfinished() == f"Reports still missing for: {list(ROLES)[4]}."
    tools.run("write_report", {"role": list(ROLES)[4], "text": "r"})
    assert tools.unfinished() is None


def test_the_agent_has_its_seven_tools_all_strict():
    assert [t["name"] for t in TOOLS] == [
        "timeline",
        "look",
        "grab",
        "relabel_section",
        "record_findings",
        "update_finding",
        "write_report",
    ]
    assert all(t["strict"] for t in TOOLS)


def test_the_system_prompt_names_no_game_and_states_the_look_default():
    s = system_prompt(70)
    assert "a mobile game for the first time" in s and "at 70% of the images' size" in s
    assert "{" not in s and all(r.title in s for r in ROLES.values())


def test_with_a_default_set_the_system_prompt_says_what_look_shows_and_what_all_frames_adds():
    without, with_default = system_prompt(70), system_prompt(70, default_set=True)
    assert "all_frames" not in without and "the first and the settled frame of each scene" in without
    assert "look(start, end, all_frames=true)" in with_default and "{" not in with_default
    assert "short visit away from a screen and back" in with_default


def test_the_system_prompt_gives_a_method_that_records_findings_on_the_spot():
    """In every earlier full-hour run the agent looked through the whole hour first and recorded all its findings at
    the end, picking proof times from sheets seen 20 requests earlier."""
    s = system_prompt(70)
    assert "How to work" in s and "Record findings on the spot" in s
    assert "never hold findings back" not in s  # it contradicted the several-stretch rule
    assert "update_finding" in s and "save_note" not in s  # notes are for the readers, not the agent's memory


def scripted_run():
    reports = [tool_use("write_report", {"role": r, "text": f"Report for {r}"}, f"r{i}") for i, r in enumerate(ROLES)]
    return [
        reply(tool_use("look", {"start": 0, "end": 3}, "t1"), stop="tool_use"),
        reply(tool_use("record_findings", {"role": "producer", "findings": [finding()]}, "t2"), stop="tool_use"),
        reply(
            tool_use("relabel_section", {"start": 0.5, "end": 1.0, "type": "loading", "reason": "spinner"}, "t3"),
            stop="tool_use",
        ),
        reply(text("Done.")),  # too early: the reports are missing
        reply(*reports, stop="tool_use"),
        reply(text("All five reports written.")),
    ]


def test_a_run_gives_findings_reports_and_relabels_and_meets_the_contract(clip):
    client = FakeClient(scripted_run())
    ctx = context(clip, SETTINGS)
    ctx.on_tool_call = (calls := []).append
    out = run_contract(SonnetAnalysis(client), AnalysisInput(video=VIDEO, frames=FRAMES, sections=FIRST_PASS), ctx)
    assert [f.role for f in out.findings] == ["producer"] and [r.role for r in out.reports] == list(ROLES)
    assert [(s.start, s.end, s.type) for s in out.sections] == [(0.5, 1.0, "loading")]
    first = client.requests[0]["messages"][0]["content"]
    assert VIDEO.filename in first and "1280p" in first and "0:03.0" in first and "6 key frames" in first
    # no default set given: look shows every key frame
    assert "all_frames" not in client.requests[0]["system"][0]["text"]
    assert client.requests[4]["messages"][-1]["content"].startswith("Reports still missing for:")
    assert len(ctx.usage) == 6 and all(u.model == "claude-sonnet-5-5" for u in ctx.usage)
    assert calls and calls[-1].tool == "write_report"  # each tool call reaches the run page's feed
    saved = load_conversation(ctx.store, "jobs/job-test/analysis")  # for the chat to continue
    assert saved.model == "claude-sonnet-5-5" and saved.system == client.requests[-1]["system"]
    assert saved.messages[-1] == {"role": "assistant", "content": [text("All five reports written.")]}


def test_a_run_with_a_default_set_starts_from_it(clip):
    client = FakeClient(scripted_run())
    default = [DefaultFrame(video_id="v1", t=t, reasons=[DefaultReason.section_edge]) for t in (0.0, 1.5, 2.5)]
    inputs = AnalysisInput(video=VIDEO, frames=FRAMES, sections=FIRST_PASS, default_frames=default)
    run_contract(SonnetAnalysis(client), inputs, context(clip, SETTINGS))
    first = client.requests[0]["messages"][0]["content"]
    assert "3 key frames, 3 more with look(all_frames=true)" in first
    assert "look(start, end, all_frames=true)" in client.requests[0]["system"][0]["text"]


def test_passing_the_budget_stops_the_step_with_what_was_found_so_far(clip):
    replies = scripted_run()[:1] + [  # 11M input tokens cost $22 on Sonnet 5.5
        reply(tool_use("timeline", {}, "t2"), stop="tool_use", input_tokens=11_000_000)
    ]
    ctx = context(clip, SETTINGS)
    with pytest.raises(BudgetExceeded) as e:
        SonnetAnalysis(FakeClient(replies)).run(ctx, AnalysisInput(video=VIDEO, frames=FRAMES, sections=FIRST_PASS))
    assert "of $20.00" in str(e.value) and e.value.output.reports == []
    assert load_conversation(ctx.store, "jobs/job-test/analysis") is not None  # saved even when stopped
