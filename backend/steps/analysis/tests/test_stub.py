from gameplay_analysis.sonnet import TOOLS
from gameplay_analysis.stub import StubAnalysis
from gameplay_core.models import FrameKind, FrameRef, Section, SectionSource, Video
from gameplay_core.roles import ROLES
from gameplay_core.steps import AnalysisInput
from gameplay_core.testing import fits_schema, run_contract, watched

VIDEO = Video(id="v1", storage_key="k", filename="a.mp4", duration=90.0)
FRAMES = [FrameRef(video_id="v1", t=t, kind=FrameKind.settled) for t in (5.0, 40.0, 80.0)]
SECTIONS = [
    Section(video_id="v1", start=0, end=45, type="menu", source=SectionSource.first_pass),
    Section(video_id="v1", start=45, end=90, type="gameplay", source=SectionSource.first_pass),
]


def test_stub_gives_each_role_one_finding_on_a_key_frame_and_a_report():
    out = run_contract(StubAnalysis(), AnalysisInput(video=VIDEO, frames=FRAMES, sections=[]))
    assert [f.role for f in out.findings] == list(ROLES)
    assert all(f.proof in FRAMES and f.confidence == 0 for f in out.findings)
    assert [r.role for r in out.reports] == list(ROLES)


def test_stub_writes_a_sample_call_of_each_analysis_tool_as_the_real_tools_take_it():
    """For the run page's live views (activity feed, progress) on a local run without a model."""
    ctx, calls, progress = watched()
    out = run_contract(StubAnalysis(), AnalysisInput(video=VIDEO, frames=FRAMES, sections=SECTIONS), ctx)
    tools = {t["name"]: t for t in TOOLS}
    assert [c.tool for c in calls] == list(tools)
    assert all(fits_schema(tools[c.tool]["input_schema"], c.input) for c in calls), calls
    assert [c.is_error for c in calls].count(True) == 1 and all(c.output for c in calls)
    assert [(p.done, p.total) for p in progress] == [(i, len(tools)) for i in range(len(tools))]
    relabel = next(c.input for c in calls if c.tool == "relabel_section")  # what the feed says is what is stored
    assert [(s.start, s.end, s.type, s.source) for s in out.sections] == [
        (relabel["start"], relabel["end"], relabel["type"], SectionSource.agent)
    ]
