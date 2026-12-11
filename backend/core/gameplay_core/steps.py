"""The step plugin interface: the slots in job order, each slot's input and output model, and what a step gets to
work with. A plugin is any class with `slot`, `name`, `version` and `run(ctx, inputs)`."""

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel

from gameplay_core.models import (
    ArtifactRef,
    DefaultFrame,
    Finding,
    FrameRef,
    HeatmapRun,
    ModelUsage,
    ProofCheck,
    Report,
    Section,
    Segment,
    StepProgress,
    ToolCall,
    Video,
)
from gameplay_core.protocols import ObjectStore

STAGES: dict[str, tuple[str, ...]] = {
    "preprocessing": ("ingest", "sampling", "first_pass", "heatmap", "segments", "default_set"),
    "analysis": ("analysis",),
    "review": ("proof_check",),
}
SLOTS: tuple[str, ...] = tuple(s for stage in STAGES.values() for s in stage)
STUB = "stub"  # the name of every slot's stub plugin: no model calls; a run with any stub step is not a live run


class IngestInput(BaseModel):
    video: Video


class IngestOutput(BaseModel):
    video: Video  # with duration, fps, frame count, size and codec filled in


class SamplingInput(BaseModel):
    video: Video


# The change maps sampling writes and the later steps read: an ArtifactRef of kind CHANGE_MAPS whose key is a prefix
# with three objects under it:
#   <key>/maps.npy      n x h x w uint8: per-pixel change between consecutive 10/s samples (row i: samples i and i+1)
#   <key>/settled.npy   scenes x h x w x 3 uint8: each scene's settled sample as the small HSV image the scores use
#                       (gameplay_media.changes.small_hsv), for the default set's return trips
#   <key>/samples.json  {"t": [time of the later sample of each row, n of them],
#                        "key_sample_t": [times of the 2/s samples after the first one],
#                        "key_cut_t": [times of the 2/s samples that start a scene],
#                        "key_settled_t": [each scene's settled time, in the order of key_cut_t]}
CHANGE_MAPS = "change_maps"
CHANGE_MAPS_FILES = ("maps.npy", "settled.npy", "samples.json")
# Samples a second of the change maps (short tooltips are on screen in some 10/s sample). The heatmap decodes the video
# again at this rate, so its sample k is the k-th sample here: row i is samples i and i + 1.
CHANGE_MAPS_RATE = 10.0
KEY_RATE = 2.0  # samples a second for key frames (the first pass names the 2/s key frames)


class SamplingOutput(BaseModel):
    frames: list[FrameRef]  # key frames: first and settled frame of each scene
    change_maps: ArtifactRef | None = None  # per-pixel change at the heatmap's rate (layout above)


class FirstPassInput(BaseModel):
    video: Video
    frames: list[FrameRef]


class FirstPassOutput(BaseModel):
    sections: list[Section]


class HeatmapInput(BaseModel):
    video: Video
    frames: list[FrameRef]
    sections: list[Section]
    change_maps: ArtifactRef | None = None


class HeatmapOutput(BaseModel):
    frames: list[FrameRef]  # extra key frames for small events
    runs: list[HeatmapRun] = []  # each frame's run of samples, for the segments step


class SegmentsInput(BaseModel):
    video: Video
    frames: list[FrameRef]  # sampling's and the heatmap's
    sections: list[Section]
    heatmap_runs: list[HeatmapRun]
    change_maps: ArtifactRef | None = None


class SegmentsOutput(BaseModel):
    segments: list[Segment]


class DefaultSetInput(BaseModel):
    video: Video
    frames: list[FrameRef]  # sampling's and the heatmap's
    sections: list[Section]
    segments: list[Segment]
    change_maps: ArtifactRef | None = None


class DefaultSetOutput(BaseModel):
    default_frames: list[DefaultFrame]


class AnalysisInput(BaseModel):
    video: Video
    frames: list[FrameRef]  # every key frame: sampling's and the heatmap's
    sections: list[Section]
    default_frames: list[DefaultFrame] = []  # what look shows unless asked for all_frames; none: every key frame


class AnalysisOutput(BaseModel):
    findings: list[Finding]
    reports: list[Report]
    sections: list[Section] = []  # the agent's relabels, kept beside the first pass


class ProofCheckInput(BaseModel):
    video: Video
    frames: list[FrameRef]
    findings: list[Finding]
    # Verdicts saved by an earlier attempt that failed part-way: the step skips their findings and returns them with
    # the new ones, so a retry pays only for the findings not yet checked.
    done: list[ProofCheck] = []


class ProofCheckOutput(BaseModel):
    checks: list[ProofCheck]


CONTRACTS: dict[str, tuple[type[BaseModel], type[BaseModel]]] = {
    "ingest": (IngestInput, IngestOutput),
    "sampling": (SamplingInput, SamplingOutput),
    "first_pass": (FirstPassInput, FirstPassOutput),
    "heatmap": (HeatmapInput, HeatmapOutput),
    "segments": (SegmentsInput, SegmentsOutput),
    "default_set": (DefaultSetInput, DefaultSetOutput),
    "analysis": (AnalysisInput, AnalysisOutput),
    "proof_check": (ProofCheckInput, ProofCheckOutput),
}


# The kinds of output the UI knows how to show. A slot's kinds are the fields of its output model that are one of
# these, so a new step whose output has `frames` gets the frames view without frontend work.
OUTPUT_KINDS = ("video", "frames", "sections", "segments", "default_frames", "findings", "reports", "checks")


@dataclass(frozen=True)
class StepInfo:
    title: str  # what the step is doing, in plain words, for the run page
    description: str
    outputs: list[str]


def _info(slot: str, title: str, description: str) -> StepInfo:
    fields = CONTRACTS[slot][1].model_fields
    return StepInfo(title, description, [k for k in fields if k in OUTPUT_KINDS])


STEP_INFO: dict[str, StepInfo] = {
    "ingest": _info("ingest", "Reading the recording", "Reads the recording's length, frame rate, size and codec."),
    "sampling": _info(
        "sampling",
        "Picking key frames",
        "Finds where the scene changes and keeps the first and the settled frame of each scene.",
    ),
    "first_pass": _info(
        "first_pass",
        "Sorting the recording into sections",
        "Labels each stretch of the recording as gameplay, menu, loading, ad or system screen.",
    ),
    "heatmap": _info(
        "heatmap",
        "Finding small events",
        "Adds key frames where only a small part of the screen changes, such as a popup or a counter.",
    ),
    "segments": _info(
        "segments",
        "Naming the parts inside each section",
        "Groups each section's small events into bursts, has a model name each one (a tutorial, a popup, a tooltip) "
        "or drop it, and joins bursts that belong together.",
    ),
    "default_set": _info(
        "default_set",
        "Choosing the frames the analysis reads first",
        "Keeps each section's edges, the screens the game leaves and comes back to, each part's edges, and the first "
        "frame of any scene nothing else covers. The other frames stay available on request.",
    ),
    "analysis": _info(
        "analysis",
        "Analysing for each role",
        "An agent looks through the recording and records findings and a report for each of the five roles.",
    ),
    "proof_check": _info(
        "proof_check",
        "Checking the proof frames",
        "An agent checks that each finding's proof frame shows what the finding says, and moves or flags it.",
    ),
}


class BudgetExceeded(RuntimeError):
    """An agent passed its spending limit. Carries what the step produced until then, which the pipeline saves before
    the job stops with status `budget`. A RuntimeError, so LangGraph's default retry policy does not retry it (a retry
    would spend the budget again)."""

    def __init__(self, message: str, output: BaseModel | None = None):
        super().__init__(message)
        self.output = output


def _ignore(_: Any) -> None:
    pass


@dataclass
class StepContext:
    """What a step works with. The pipeline sets the `on_*` listeners to store each model call, tool call and
    progress message the moment it happens, so the run page shows them while the step runs."""

    job_id: str
    settings: Any  # gameplay_core.settings.Settings; Any so steps can be tested with a plain namespace
    store: ObjectStore
    video_path: Callable[[Video], Path]  # a local copy of the video, downloaded once per job
    usage: list[ModelUsage] = field(default_factory=list)  # model calls made by this step, priced
    on_usage: Callable[[ModelUsage], None] = _ignore
    on_tool_call: Callable[[ToolCall], None] = _ignore
    on_progress: Callable[[StepProgress], None] = _ignore
    on_output: Callable[[BaseModel], None] = _ignore

    def record_usage(self, usage: ModelUsage) -> None:
        self.usage.append(usage)
        self.on_usage(usage)

    def record_tool_call(self, call: ToolCall) -> None:
        self.on_tool_call(call)

    def progress(self, message: str, done: float | None = None, total: float | None = None) -> None:
        """Says what a long step is doing; `done` of `total` when it knows them (seconds decoded, say)."""
        self.on_progress(StepProgress(message=message, done=done, total=total))

    def save_partial(self, output: BaseModel) -> None:
        """Saves everything the step has produced so far, in its output model, so a failure later in the step loses
        none of it. The pipeline writes it to the step's tables, replacing the previous partial output."""
        self.on_output(output)


@runtime_checkable
class Step(Protocol):
    slot: str
    name: str
    version: str

    def run(self, ctx: StepContext, inputs: Any) -> BaseModel: ...


def _frames_in(output: BaseModel) -> list[FrameRef | DefaultFrame]:
    out: list[FrameRef | DefaultFrame] = []
    for name in ("frames", "default_frames"):
        out += getattr(output, name, [])
    out += [f.proof for f in getattr(output, "findings", [])]
    out += [c.moved_proof for c in getattr(output, "checks", []) if c.moved_proof]
    return out


def check_output(slot: str, video: Video, output: BaseModel) -> None:
    """Raises when a step's output breaks its slot's contract: the wrong model, or a frame of another video or past
    the video's end. The pipeline calls it after every step; plugins' tests call it too."""
    expected = CONTRACTS[slot][1]
    if not isinstance(output, expected):
        raise TypeError(f"{slot} must return {expected.__name__}, got {type(output).__name__}")
    for f in _frames_in(output):
        if f.video_id != video.id:
            raise ValueError(f"{slot} returned a frame of another video ({f.video_id}, expected {video.id})")
        if video.duration is not None and f.t > video.duration:
            raise ValueError(f"{slot} returned a frame at {f.t} s, after the video ends ({video.duration} s)")
