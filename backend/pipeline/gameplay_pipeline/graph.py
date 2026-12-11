"""The job graph. A job runs eight steps in order, grouped into three stages:

    preprocessing: ingest -> sampling -> first_pass -> heatmap -> segments -> default_set
    analysis:      analysis
    review:        proof_check

LangGraph carries the job's state from step to step and saves it after each one (the checkpoint), so a job that
fails resumes at the step that failed. `JobSteps` has one method per step: it takes what the step needs from the
state, runs the step through `run_step`, and returns what the step adds to the state. `run_step` does the same
bookkeeping for every step (see its docstring).

The state is plain JSON (dicts and lists), so checkpoints are simple to store.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import RetryPolicy, default_retry_on
from pydantic import BaseModel

from gameplay_core.models import FaultMode, StepStatus, Video
from gameplay_core.protocols import ObjectStore, PipelineStore
from gameplay_core.registry import Registry
from gameplay_core.steps import (
    STAGES,
    AnalysisInput,
    BudgetExceeded,
    DefaultSetInput,
    FirstPassInput,
    HeatmapInput,
    IngestInput,
    ProofCheckInput,
    ProofCheckOutput,
    SamplingInput,
    SegmentsInput,
    StepContext,
    check_output,
)

type StepInput = (
    IngestInput
    | SamplingInput
    | FirstPassInput
    | HeatmapInput
    | SegmentsInput
    | DefaultSetInput
    | AnalysisInput
    | ProofCheckInput
)


class InjectedFailure(Exception):
    """Raised by fault injection (`fail_steps`). Retried (see `temporary`), so `once` shows a recovery."""


# HTTP statuses that mean "try again later": request timeout and rate limit, plus every 5xx (HTTP's own meanings).
TRY_AGAIN = {408, 429}


def temporary(e: Exception) -> bool:
    """Whether a step that raised `e` can pass on a second try, so the retry policy runs it again. Yes for the failure
    demo, lost connections, timeouts, and model API errors whose status says to try again. No for the other 4xx
    statuses: a bad request, no credit or a bad key fails the same way again (the first live run retried "credit
    balance is too low" 3 times). Anything else is LangGraph's default: no for programming errors and a step over its
    budget (a RuntimeError), yes for the rest."""
    if isinstance(e, InjectedFailure | ConnectionError | TimeoutError):
        return True
    status = getattr(e, "status_code", None)  # the Anthropic SDK's errors
    if status is None:
        status = getattr(e, "code", None)  # the Gemini SDK's errors
    if isinstance(status, int):
        return status in TRY_AGAIN or status >= 500
    return default_retry_on(e)


# LangGraph's defaults (3 attempts, 0.5 s first wait, doubling, jitter), retrying only errors that can pass on a
# second try.
RETRY = RetryPolicy(retry_on=temporary)


class JobState(TypedDict, total=False):
    job_id: str
    video: dict
    frames: list[dict]
    change_maps: dict | None
    sections: list[dict]
    heatmap_runs: list[dict]
    segments: list[dict]
    default_frames: list[dict]
    findings: list[dict]
    reports: list[dict]
    relabels: list[dict]
    checks: list[dict]


@dataclass
class Deps:
    registry: Registry
    store: PipelineStore
    objects: ObjectStore
    settings: Any  # gameplay_core.settings.Settings, or anything with plugin_for(slot)
    video_path: Callable[[Video], Path]
    retry: RetryPolicy = RETRY


def build_job_graph(deps: Deps, checkpointer: Any) -> Any:
    """Each stage is a subgraph that runs its steps in order, and the job runs the stages in order (both orders come
    from STAGES in core). Only the job gets the checkpointer; the stage subgraphs inherit it."""
    steps = JobSteps(deps)
    job = StateGraph(JobState)
    for stage, slots in STAGES.items():
        stage_graph = StateGraph(JobState)
        for slot in slots:
            stage_graph.add_node(slot, getattr(steps, slot), retry_policy=deps.retry)
        _in_order(stage_graph, slots)
        job.add_node(stage, stage_graph.compile())
    _in_order(job, list(STAGES))
    return job.compile(checkpointer=checkpointer)


def _in_order(graph: StateGraph, nodes: Sequence[str]) -> None:
    """Edges START -> first node -> ... -> last node -> END."""
    for a, b in pairwise([START, *nodes, END]):
        graph.add_edge(a, b)


class JobSteps:
    """The graph's nodes: one method per step, named after its slot."""

    def __init__(self, deps: Deps):
        self.deps = deps

    def ingest(self, state: JobState) -> dict:
        out = self.run_step("ingest", state, IngestInput(video=_video(state)))
        return {"video": _json(out.video)}

    def sampling(self, state: JobState) -> dict:
        out = self.run_step("sampling", state, SamplingInput(video=_video(state)))
        return {"frames": _json(out.frames), "change_maps": _json(out.change_maps)}

    def first_pass(self, state: JobState) -> dict:
        out = self.run_step("first_pass", state, FirstPassInput(video=_video(state), frames=state["frames"]))
        return {"sections": _json(out.sections)}

    def heatmap(self, state: JobState) -> dict:
        inputs = HeatmapInput(
            video=_video(state),
            frames=state["frames"],
            sections=state["sections"],
            change_maps=state.get("change_maps"),
        )
        out = self.run_step("heatmap", state, inputs)
        frames = state["frames"] + _json(out.frames)  # the heatmap's frames join sampling's, in time order
        return {"frames": sorted(frames, key=lambda f: f["t"]), "heatmap_runs": _json(out.runs)}

    def segments(self, state: JobState) -> dict:
        inputs = SegmentsInput(
            video=_video(state),
            frames=state["frames"],
            sections=state["sections"],
            heatmap_runs=state.get("heatmap_runs", []),
            change_maps=state.get("change_maps"),
        )
        return {"segments": _json(self.run_step("segments", state, inputs).segments)}

    def default_set(self, state: JobState) -> dict:
        inputs = DefaultSetInput(
            video=_video(state),
            frames=state["frames"],
            sections=state["sections"],
            segments=state.get("segments", []),
            change_maps=state.get("change_maps"),
        )
        return {"default_frames": _json(self.run_step("default_set", state, inputs).default_frames)}

    def analysis(self, state: JobState) -> dict:
        inputs = AnalysisInput(
            video=_video(state),
            frames=state["frames"],
            sections=state["sections"],
            default_frames=state.get("default_frames", []),
        )
        out = self.run_step("analysis", state, inputs)
        return {"findings": _json(out.findings), "reports": _json(out.reports), "relabels": _json(out.sections)}

    def proof_check(self, state: JobState) -> dict:
        """After an attempt that failed part-way, the check starts from the verdicts it saved. Otherwise (the first
        run, or a rerun after a finished check) it starts over, and the earlier verdicts are cleared first, so the
        verdicts saved always belong to this check."""
        store, job_id = self.deps.store, state["job_id"]
        if store.last_status(job_id, "proof_check") == StepStatus.failed:
            done = store.checks(job_id)
        else:
            done = []
            store.save_output(job_id, "proof_check", ProofCheckOutput(checks=[]))
        inputs = ProofCheckInput(video=_video(state), frames=state["frames"], findings=state["findings"], done=done)
        out = self.run_step("proof_check", state, inputs)
        return {"checks": _json(out.checks)}

    def run_step(self, slot: str, state: JobState, inputs: StepInput) -> Any:
        """Runs the job's plugin for `slot` and returns its output. In order: picks the plugin (the job's choice, else
        the default), records the step's start, fails on purpose when the job asks for it (the failure demo), runs
        the plugin, checks the output against the slot's contract, saves it and records success. On an error it
        records the failure and raises it again, so LangGraph's retry policy can run the step again."""
        store, job_id = self.deps.store, state["job_id"]
        spec = store.job_spec(job_id)  # read fresh: a cleared fault or a new plugin choice applies on retry
        name = spec.plugins.get(slot) or self.deps.settings.plugin_for(slot)
        attempt = store.attempts(job_id, slot) + 1
        try:
            plugin = self.deps.registry.get(slot, name)
        except Exception as e:  # an unknown plugin still shows on the run page as a failed step
            store.step_failed(store.step_started(job_id, slot, name, "-", attempt), _error(e))
            raise
        run_id = store.step_started(job_id, slot, plugin.name, plugin.version, attempt)
        try:
            fault = spec.fail_steps.get(slot)
            if fault == FaultMode.always or (fault == FaultMode.once and attempt == 1):
                raise InjectedFailure(f"fault injected into {slot} ({fault}, attempt {attempt})")
            out = plugin.run(self._context(job_id, run_id, slot, inputs.video), inputs)
            check_output(slot, inputs.video, out)
            store.save_output(job_id, slot, out)
        except Exception as e:
            if isinstance(e, BudgetExceeded) and e.output is not None:  # keep what the agent found before it stopped
                check_output(slot, inputs.video, e.output)
                store.save_output(job_id, slot, e.output)
            store.step_failed(run_id, _error(e))
            raise
        store.step_succeeded(run_id)
        return out

    def _context(self, job_id: str, run_id: int, slot: str, video: Video) -> StepContext:
        """What the plugin works with. Each model call, tool call and progress message is stored the moment the plugin
        reports it, so the run page shows them while the step runs. Output the plugin saves part-way is checked
        against the slot's contract and written to the slot's tables, so a later failure keeps it."""
        store = self.deps.store

        def save_partial(out: BaseModel) -> None:
            check_output(slot, video, out)
            store.save_output(job_id, slot, out)

        return StepContext(
            job_id=job_id,
            settings=self.deps.settings,
            store=self.deps.objects,
            video_path=self.deps.video_path,
            on_usage=lambda usage: store.record_model_call(run_id, usage),
            on_tool_call=lambda call: store.record_tool_call(run_id, call),
            on_progress=lambda progress: store.set_progress(run_id, progress),
            on_output=save_partial,
        )


def _video(state: JobState) -> Video:
    return Video.model_validate(state["video"])


def _json(value: Any) -> Any:
    """A step's output (a model, a list of models or None) as the state's plain JSON."""
    if isinstance(value, list):
        return [item.model_dump(mode="json") for item in value]
    return value.model_dump(mode="json") if isinstance(value, BaseModel) else value


def _error(e: Exception) -> str:
    return f"{type(e).__name__}: {e}"
