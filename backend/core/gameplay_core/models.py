"""The shapes every package agrees on. JSON-serializable: they travel through LangGraph state and the API. A frame is
never image bytes: it is a video and a time (seconds from the start, t = frame index / fps)."""

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from gameplay_core.roles import ROLES, SECTION_TYPES


class FrameKind(StrEnum):
    first = "first"  # a scene's first frame
    settled = "settled"  # a scene's last frame before the next cut
    heatmap = "heatmap"  # a small event found by the activity maps
    grab = "grab"  # any other moment an agent looked at


class Video(BaseModel):
    id: str
    storage_key: str
    filename: str
    duration: float | None = None
    fps: float | None = None
    frame_count: int | None = None
    width: int | None = None
    height: int | None = None
    codec: str | None = None
    game_id: str | None = None  # the UI's grouping; the agents never see it (the prompts never name the game)


class Game(BaseModel):
    id: str
    name: str
    icon_key: str | None = None  # the icon's object key; without one the UI shows a frame of a recording
    recordings: int = 0
    analysed: int = 0  # recordings with at least one run that finished as succeeded


class FrameRef(BaseModel):
    model_config = ConfigDict(frozen=True)
    video_id: str
    t: float = Field(ge=0)
    kind: FrameKind


class KeyFrame(FrameRef):
    """A job's key frame with the step that found it, for the run page's frames per step."""

    slot: str


class ArtifactRef(BaseModel):
    """A large file in the object store (for example the change maps), passed by key."""

    key: str
    kind: str


class SectionSource(StrEnum):
    first_pass = "first_pass"
    agent = "agent"


class Section(BaseModel):
    video_id: str
    start: float = Field(ge=0)
    end: float
    type: str
    source: SectionSource
    reason: str | None = None

    @model_validator(mode="after")
    def _check(self) -> "Section":
        if self.type not in SECTION_TYPES:
            raise ValueError(f"section type {self.type!r} is not one of {list(SECTION_TYPES)}")
        if self.end <= self.start:
            raise ValueError(f"a section must end after it starts ({self.start} to {self.end})")
        return self


class Evidence(StrEnum):
    read = "read"
    inferred = "inferred"


class FindingField(BaseModel):
    name: str
    value: str


class Finding(BaseModel):
    role: str
    item: str
    summary: str
    t_start: float
    t_end: float | None = None
    level: str | None = None
    fields: list[FindingField] = []
    evidence: Evidence
    confidence: float = Field(ge=0, le=1)
    proof: FrameRef
    note: str | None = None  # for the reader: anything useful about it the other fields don't hold

    @model_validator(mode="after")
    def _check(self) -> "Finding":
        if self.role not in ROLES:
            raise ValueError(f"role {self.role!r} is not one of {list(ROLES)}")
        if self.item not in ROLES[self.role].items:
            raise ValueError(f"item {self.item!r} is not on the {self.role} checklist: {list(ROLES[self.role].items)}")
        return self


class Report(BaseModel):
    role: str
    text: str


class Verdict(StrEnum):
    supported = "supported"
    partly = "partly"
    wrong = "wrong"
    not_checkable = "not_checkable"


class ProofCheck(BaseModel):
    finding: int  # index into the job's findings, in the order the analysis step returned them
    verdict: Verdict
    reason: str
    moved_proof: FrameRef | None = None  # set when the claim is true but its frame misses the moment


class HeatmapRun(BaseModel):
    """The run of 10/s samples above the cut that a heatmap frame is the peak of: the segments step spans a burst from
    its first run's start to its last run's end."""

    t: float  # the heatmap frame, the run's peak
    start: float
    end: float


class Segment(BaseModel):
    """A part inside a section (a popup, a tutorial, a shop visit): heatmap bursts a model named and judged to be one
    part. start and end are its first and last heatmap frame."""

    video_id: str
    start: float = Field(ge=0)
    end: float
    kinds: list[str]  # each burst's type, in time order
    burst_ends: list[float]  # where each burst's last run ends; the default set adds the 2/s sample after each


class DefaultReason(StrEnum):
    """Why a frame is in the default set."""

    section_edge = "section_edge"  # a section's first or last key frame
    return_trip = "return_trip"  # an innermost return trip's edge, or a home screen two trips share
    segment_edge = "segment_edge"  # a segment's first or last heatmap frame
    after_burst = "after_burst"  # the first 2/s sample after a burst the model named
    uncovered_scene = "uncovered_scene"  # the first frame of a scene outside ads that nothing else covers


class DefaultFrame(BaseModel):
    """A frame the analysis agent sees by default; every other key frame stays available on request."""

    video_id: str
    t: float = Field(ge=0)
    reasons: list[DefaultReason]


class ModelUsage(BaseModel):
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    cache_creation_input_tokens: int = 0
    cache_read_input_tokens: int = 0
    cost_usd: float = 0.0


class JobStatus(StrEnum):
    queued = "queued"
    running = "running"
    succeeded = "succeeded"
    failed = "failed"
    budget = "budget"  # an agent passed its spending limit


class StepStatus(StrEnum):
    running = "running"
    succeeded = "succeeded"
    failed = "failed"


class FaultMode(StrEnum):
    once = "once"  # the step fails on its first attempt; the retry policy recovers
    always = "always"  # the step fails on every attempt until the fault is cleared


class JobSpec(BaseModel):
    video_id: str
    plugins: dict[str, str] = {}  # slot -> plugin name; slots left out use the settings' default
    fail_steps: dict[str, FaultMode] = {}  # fault injection, to show and test the failure path


class StoredFinding(Finding):
    """A finding as stored for a job: its place in the analysis step's list, and the proof check's verdict if one
    ran. The check sits next to the finding and never changes its proof."""

    index: int
    check: ProofCheck | None = None


class StepProgress(BaseModel):
    """What a running step says it is doing, for the run page: a message, and x of y when it knows them."""

    message: str
    done: float | None = None
    total: float | None = None


class ToolCall(BaseModel):
    """One tool call an agent made: the tool, its input, the text it got back (images left out: the input says
    which frames), and whether the tool raised."""

    tool: str
    input: dict[str, Any]
    output: str
    is_error: bool = False


class Activity(ToolCall):
    """A stored tool call, as the run page's live feed shows it."""

    id: int
    step_run_id: int
    slot: str
    created_at: datetime | None = None


class StepRun(BaseModel):
    id: int | None = None
    job_id: str
    slot: str
    plugin: str
    version: str
    attempt: int
    status: StepStatus
    started_at: datetime | None = None
    finished_at: datetime | None = None
    cost_usd: float = 0.0  # written as each model call ends, so it grows while the step runs
    error: str | None = None
    progress: StepProgress | None = None


class Job(JobSpec):
    id: str
    status: JobStatus
    rerun_from: str | None = None  # set by a rerun request: the stage the worker runs again from
    worker_id: str | None = None
    error: str | None = None
    created_at: datetime | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    steps: list[StepRun] = []


class ModelCost(BaseModel):
    model: str
    requests: int
    input_tokens: int
    output_tokens: int
    cache_creation_input_tokens: int
    cache_read_input_tokens: int
    cost_usd: float


class RunCost(BaseModel):
    job_id: str
    status: JobStatus
    created_at: datetime | None = None
    video_id: str
    filename: str
    duration: float | None = None  # seconds; None until ingest has run
    game_id: str | None = None
    game_name: str | None = None
    cost_usd: float
    cost_per_hour_usd: float | None = None  # None without a duration
    steps: dict[str, float]  # slot -> cost, every attempt included
    models: list[ModelCost]
    chat_usd: float = 0.0  # the run's conversations, kept apart from the run's own cost
    live: bool = True  # no step ran a stub plugin; only live runs count in the cost per hour


class CostSummary(BaseModel):
    """The costs page. Per hour of video counts succeeded live runs only (a run with a stub step costs nothing and
    would pull it down); the total counts every run, failed ones too. Hosting and storage are not counted."""

    total_usd: float  # the runs; the chat is chat_usd
    chat_usd: float = 0.0
    hours: float  # hours of video in the counted runs (succeeded and live)
    cost_per_hour_usd: float | None = None
    counted_runs: int = 0  # the runs the cost per hour comes from
    per_step: dict[str, float]  # slot -> cost per hour of video over the counted runs
    runs: list[RunCost]  # newest first


class ChatMode(StrEnum):
    continued = "continued"  # continues the run's saved analysis conversation
    fresh = "fresh"  # the analysis set-up with read-only tools, when continuing is not possible


class Conversation(BaseModel):
    """A chat about one run. Its id is its LangGraph thread id; the messages live in the thread, from `start` on
    (the ones before are the analysis's own)."""

    id: str
    job_id: str
    mode: ChatMode
    start: int
    title: str | None = None  # the first question
    created_at: datetime | None = None
    cost_usd: float = 0.0


class RunSummary(BaseModel):
    """A recording's latest run, as the games screen shows it."""

    id: str
    status: JobStatus
    created_at: datetime | None = None
    finished_at: datetime | None = None
    cost_usd: float = 0.0  # the run's step runs added up


class Recording(Video):
    latest_run: RunSummary | None = None
