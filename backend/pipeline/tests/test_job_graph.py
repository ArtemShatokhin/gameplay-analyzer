from types import SimpleNamespace

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from gameplay_core.models import (
    Evidence,
    FaultMode,
    Finding,
    FrameKind,
    FrameRef,
    JobSpec,
    ModelUsage,
    ProofCheck,
    StepProgress,
    StepStatus,
    ToolCall,
    Verdict,
    Video,
)
from gameplay_core.registry import Registry, UnknownPlugin
from gameplay_core.steps import SLOTS, AnalysisOutput, BudgetExceeded, ProofCheckOutput
from gameplay_core.testing import FakeObjectStore, FakePipelineStore
from gameplay_media.testing import make_clip
from gameplay_pipeline import RETRY, Deps, InjectedFailure, Runner, temporary

FAST = RETRY._replace(initial_interval=0, jitter=False)  # the pipeline's policy (3 attempts); no waiting in tests


class BrokeAnalysis:
    """An analysis plugin that passes its budget after one finding."""

    slot, name, version = "analysis", "broke", "1"

    def run(self, ctx, inputs):
        proof = FrameRef(video_id=inputs.video.id, t=0.5, kind=FrameKind.grab)
        f = Finding(
            role="producer", item="other", summary="x", t_start=0.5, evidence=Evidence.read, confidence=1, proof=proof
        )
        raise BudgetExceeded("spent $20.10 of $20.00", output=AnalysisOutput(findings=[f], reports=[]))


class ChattyAnalysis:
    """An analysis plugin that calls a model twice, uses a tool and reports progress; `seen` is what the store held
    at the second model call."""

    slot, name, version = "analysis", "chatty", "1"
    store: FakePipelineStore
    seen: tuple = ()

    def run(self, ctx, inputs):
        ctx.record_usage(ModelUsage(model="m", cost_usd=0.5))
        ctx.record_tool_call(ToolCall(tool="look", input={"start": 0.0, "end": 1.0}, output="2 frames"))
        ctx.progress("Looking", done=1, total=2)
        run_id = len(self.store.runs) - 1
        self.seen = (
            list(self.store.model_calls[run_id]),
            list(self.store.tool_calls[run_id]),
            self.store.progress[run_id],
        )
        ctx.record_usage(ModelUsage(model="m", cost_usd=0.25))
        return AnalysisOutput(findings=[], reports=[])


CHATTY = ChattyAnalysis()


class StatusError(Exception):
    """A model API's error with an HTTP status, as the Anthropic SDK raises it (`status_code`)."""

    def __init__(self, status_code: int):
        super().__init__(f"Error code: {status_code}")
        self.status_code = status_code


class CodeError(Exception):
    """A model API's error with an HTTP status, as the Gemini SDK raises it (`code`)."""

    def __init__(self, code: int):
        super().__init__(f"{code}")
        self.code = code


class RefusedAnalysis:
    """An analysis plugin whose model API refuses the request (Anthropic's "credit balance is too low" is a 400)."""

    slot, name, version = "analysis", "refused", "1"

    def run(self, ctx, inputs):
        raise StatusError(400)


class OutOfCreditCheck:
    """A proof check that saves each verdict as it makes it and runs out of credit after `stop_after` findings on its
    first run. `seen` is the input of each run."""

    slot, name, version = "proof_check", "credit", "1"

    def __init__(self):
        self.stop_after, self.seen = 2, []

    def run(self, ctx, inputs):
        self.seen.append(inputs)
        checks = list(inputs.done)
        checked = {c.finding for c in checks}
        for i, _ in enumerate(inputs.findings):
            if i in checked:
                continue
            if len(self.seen) == 1 and len(checks) == self.stop_after:
                raise StatusError(400)
            checks.append(ProofCheck(finding=i, verdict=Verdict.supported, reason="shown"))
            ctx.save_partial(ProofCheckOutput(checks=checks))
        return ProofCheckOutput(checks=checks)


CREDIT = OutOfCreditCheck()


class WithBroke(Registry):
    def get(self, slot, name):
        extra = {
            ("analysis", "chatty"): CHATTY,
            ("analysis", "broke"): BrokeAnalysis(),
            ("analysis", "refused"): RefusedAnalysis(),
            ("proof_check", "credit"): CREDIT,
        }
        return extra.get((slot, name)) or super().get(slot, name)


def setup(tmp_path, **spec):
    clip = make_clip(tmp_path / "clip.mp4")
    store = FakePipelineStore({"job1": JobSpec(video_id="v1", **spec)})
    deps = Deps(
        registry=WithBroke(),
        store=store,
        objects=FakeObjectStore(),
        settings=SimpleNamespace(plugin_for=lambda slot: "stub"),
        video_path=lambda video: clip,
        retry=FAST,
    )
    video = Video(id="v1", storage_key="videos/v1/source.mp4", filename="clip.mp4")
    return Runner(deps, InMemorySaver()), store, video


def runs(store, slot):
    return [(r.attempt, r.status) for r in store.runs if r.slot == slot]


def test_a_job_runs_every_slot_in_order_and_saves_each_output(tmp_path):
    runner, store, video = setup(tmp_path)
    state = runner.start("job1", video)
    assert [r.slot for r in store.runs] == list(SLOTS)
    assert all(r.status == StepStatus.succeeded for r in store.runs)
    assert {slot for _, slot in store.outputs} == set(SLOTS)
    assert len(state["findings"]) == 5 and len(state["checks"]) == 5 and len(state["sections"]) == 2
    assert runner.pending("job1") == ()


def test_a_fault_once_is_recovered_by_the_retry_policy(tmp_path):
    runner, store, video = setup(tmp_path, fail_steps={"first_pass": FaultMode.once})
    runner.start("job1", video)
    assert runs(store, "first_pass") == [(1, StepStatus.failed), (2, StepStatus.succeeded)]
    assert "InjectedFailure" in store.runs[2].error


def test_a_fault_always_fails_the_job_and_retry_resumes_at_the_failed_step(tmp_path):
    runner, store, video = setup(tmp_path, fail_steps={"analysis": FaultMode.always})
    with pytest.raises(InjectedFailure):
        runner.start("job1", video)
    assert runs(store, "analysis") == [(1, StepStatus.failed), (2, StepStatus.failed), (3, StepStatus.failed)]
    assert runs(store, "proof_check") == []
    assert runner.pending("job1") == ("analysis",)

    store.specs["job1"].fail_steps = {}  # the analyst clears the fault, then retries
    runner.resume("job1")
    assert runs(store, "analysis")[-1] == (4, StepStatus.succeeded)
    assert all(len(runs(store, s)) == 1 for s in SLOTS if s != "analysis")


def test_rerun_from_a_stage_runs_it_and_every_later_stage_again(tmp_path):
    runner, store, video = setup(tmp_path)
    runner.start("job1", video)
    runner.rerun("job1", "analysis")
    assert [len(runs(store, s)) for s in SLOTS] == [1, 1, 1, 1, 1, 1, 2, 2]
    with pytest.raises(ValueError, match="stage"):
        runner.rerun("job1", "first_pass")


def test_a_job_can_pick_another_plugin_for_a_slot(tmp_path):
    runner, store, video = setup(tmp_path, plugins={"ingest": "pyav"})
    state = runner.start("job1", video)
    assert state["video"]["duration"] == pytest.approx(3.0)  # probed from the clip, not the stub's 60 s
    assert store.runs[0].plugin == "pyav"


def test_an_unknown_plugin_fails_its_step_visibly_and_is_not_retried(tmp_path):
    runner, store, video = setup(tmp_path, plugins={"heatmap": "nope"})
    with pytest.raises(UnknownPlugin):
        runner.start("job1", video)
    assert runs(store, "heatmap") == [(1, StepStatus.failed)]
    assert "heatmap.nope" in store.runs[-1].error


def test_run_starts_a_new_job_continues_a_started_one_and_reruns_on_request(tmp_path):
    runner, store, video = setup(tmp_path, fail_steps={"analysis": FaultMode.always})
    with pytest.raises(InjectedFailure):
        runner.run("job1", video)
    store.specs["job1"].fail_steps = {}
    runner.run("job1", video)  # has a checkpoint, so it continues at analysis
    assert [len(runs(store, s)) for s in SLOTS] == [1, 1, 1, 1, 1, 1, 4, 1]
    runner.run("job1", video, rerun_from="review")
    assert [len(runs(store, s)) for s in SLOTS] == [1, 1, 1, 1, 1, 1, 4, 2]


def test_a_step_over_budget_saves_what_it_found_fails_once_and_stops_the_job(tmp_path):
    runner, store, video = setup(tmp_path, plugins={"analysis": "broke"})
    with pytest.raises(BudgetExceeded):
        runner.start("job1", video)
    assert runs(store, "analysis") == [(1, StepStatus.failed)]  # not retried: a retry would spend the budget again
    assert "BudgetExceeded" in store.runs[-1].error
    assert len(store.outputs[("job1", "analysis")].findings) == 1
    assert runs(store, "proof_check") == []

    store.specs["job1"].plugins = {}  # Retry on a budget stop resumes at the step that stopped, with a fresh budget
    runner.resume("job1")
    assert runs(store, "analysis") == [(1, StepStatus.failed), (2, StepStatus.succeeded)]
    assert runs(store, "proof_check") == [(1, StepStatus.succeeded)]


def test_a_step_s_model_calls_tool_calls_and_progress_are_stored_while_it_runs(tmp_path):
    """The run page shows a step's cost, actions and progress before the step ends."""
    runner, store, video = setup(tmp_path, plugins={"analysis": "chatty"})
    CHATTY.store = store
    runner.start("job1", video)
    assert CHATTY.seen == (
        [ModelUsage(model="m", cost_usd=0.5)],
        [ToolCall(tool="look", input={"start": 0.0, "end": 1.0}, output="2 frames")],
        StepProgress(message="Looking", done=1, total=2),
    )
    [run_id] = [i for i, r in enumerate(store.runs) if r.slot == "analysis"]
    assert [u.cost_usd for u in store.model_calls[run_id]] == [0.5, 0.25]


@pytest.mark.parametrize(
    "error, retried",
    [
        (InjectedFailure("fault"), True),  # the failure demo shows a retry
        (StatusError(429), True),  # rate limit
        (StatusError(408), True),  # request timeout
        (StatusError(500), True),
        (StatusError(529), True),  # Anthropic: overloaded
        (CodeError(503), True),
        (ConnectionError(), True),
        (TimeoutError(), True),
        (StatusError(400), False),  # bad request, such as "credit balance is too low": the same request fails again
        (StatusError(401), False),
        (CodeError(403), False),
        (BudgetExceeded("over"), False),  # a retry would spend the budget again
        (ValueError("bad output"), False),
    ],
)
def test_only_errors_that_can_pass_on_a_second_try_are_retried(error, retried):
    assert temporary(error) is retried


def test_a_request_the_model_api_refuses_fails_the_step_once(tmp_path):
    runner, store, video = setup(tmp_path, plugins={"analysis": "refused"})
    with pytest.raises(StatusError):
        runner.start("job1", video)
    assert runs(store, "analysis") == [(1, StepStatus.failed)]
    assert runner.pending("job1") == ("analysis",)


def test_verdicts_saved_while_the_check_runs_survive_its_failure_and_a_retry_checks_only_the_rest(tmp_path):
    CREDIT.__init__()
    runner, store, video = setup(tmp_path, plugins={"proof_check": "credit"})
    with pytest.raises(StatusError):
        runner.start("job1", video)
    assert [c.finding for c in store.outputs[("job1", "proof_check")].checks] == [0, 1]  # kept on the failed run

    state = runner.resume("job1")
    assert [c.finding for c in CREDIT.seen[1].done] == [0, 1]  # the retry starts from the saved verdicts
    assert [c["finding"] for c in state["checks"]] == [0, 1, 2, 3, 4]
    assert runs(store, "proof_check") == [(1, StepStatus.failed), (2, StepStatus.succeeded)]

    runner.rerun("job1", "review")  # a rerun after a finished check starts over
    assert CREDIT.seen[2].done == []
