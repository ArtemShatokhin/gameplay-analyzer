import pytest

from gameplay_core.models import FrameKind, FrameRef, ModelUsage, StepProgress, ToolCall, Video
from gameplay_core.steps import (
    CONTRACTS,
    SLOTS,
    STAGES,
    STEP_INFO,
    AnalysisOutput,
    SamplingOutput,
    Step,
    StepContext,
    check_output,
)


def test_slots_and_stages_in_job_order():
    assert SLOTS == (
        "ingest", "sampling", "first_pass", "heatmap", "segments", "default_set", "analysis", "proof_check"
    )  # fmt: skip
    assert [s for stage in STAGES.values() for s in stage] == list(SLOTS)
    assert list(STAGES) == ["preprocessing", "analysis", "review"]
    assert set(CONTRACTS) == set(SLOTS)


class Fake:
    slot, name, version = "sampling", "fake", "1"

    def run(self, ctx, inputs):
        return SamplingOutput(frames=[], change_maps=None)


def test_a_plain_class_with_slot_name_version_and_run_is_a_step():
    assert isinstance(Fake(), Step)


def test_check_output_rejects_the_wrong_model_and_frames_of_another_video():
    video = Video(id="v1", storage_key="videos/v1/source.mp4", filename="a.mp4", duration=10.0)
    ok = SamplingOutput(frames=[FrameRef(video_id="v1", t=1.0, kind=FrameKind.first)], change_maps=None)
    check_output("sampling", video, ok)
    with pytest.raises(TypeError):
        check_output("first_pass", video, ok)
    bad = SamplingOutput(frames=[FrameRef(video_id="v2", t=1.0, kind=FrameKind.first)], change_maps=None)
    with pytest.raises(ValueError, match="another video"):
        check_output("sampling", video, bad)
    late = SamplingOutput(frames=[FrameRef(video_id="v1", t=11.0, kind=FrameKind.first)], change_maps=None)
    with pytest.raises(ValueError, match="after the video ends"):
        check_output("sampling", video, late)


def test_budget_exceeded_carries_the_partial_output_and_is_not_retried_by_langgraphs_default():
    from gameplay_core.steps import BudgetExceeded

    e = BudgetExceeded("spent $20.10 of $20.00", output=None)
    assert isinstance(e, RuntimeError)  # LangGraph's default_retry_on never retries a RuntimeError
    assert e.output is None and "20.10" in str(e)


def test_the_analysis_output_has_no_notes():
    """save_note was a note to the agent itself, which nobody reads; a note for the readers sits on its finding."""
    assert set(AnalysisOutput.model_fields) == {"findings", "reports", "sections"}


def test_every_slot_has_a_title_a_description_and_the_kinds_of_output_its_contract_returns():
    """The UI lists steps and shows each one's output by its kind, so a new step needs no frontend work."""
    assert list(STEP_INFO) == list(SLOTS)
    assert all(i.title and i.description for i in STEP_INFO.values())
    assert STEP_INFO["ingest"].outputs == ["video"]
    assert STEP_INFO["sampling"].outputs == ["frames"]  # change maps are the heatmap's input, not shown
    assert STEP_INFO["first_pass"].outputs == ["sections"]
    assert STEP_INFO["analysis"].outputs == ["findings", "reports", "sections"]
    assert STEP_INFO["proof_check"].outputs == ["checks"]


def test_a_step_context_passes_model_calls_tool_calls_and_progress_on_as_they_happen():
    seen = []
    ctx = StepContext(
        job_id="j",
        settings=None,
        store=None,
        video_path=None,
        on_usage=seen.append,
        on_tool_call=seen.append,
        on_progress=seen.append,
    )
    usage, call = ModelUsage(model="m", cost_usd=0.1), ToolCall(tool="look", input={"start": 1.0}, output="ok")
    ctx.record_usage(usage)
    ctx.record_tool_call(call)
    ctx.progress("Decoding the recording", done=30, total=60)
    assert seen == [usage, call, StepProgress(message="Decoding the recording", done=30, total=60)]
    assert ctx.usage == [usage]


def test_a_step_context_without_listeners_still_works():
    ctx = StepContext(job_id="j", settings=None, store=None, video_path=None)
    ctx.record_tool_call(ToolCall(tool="look", input={}, output=""))
    ctx.progress("Decoding the recording")
