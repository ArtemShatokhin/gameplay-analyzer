"""The app's tables. Alembic creates them (`migrations/`); LangGraph's checkpoint tables are not here. A frame is
always (video id, t), never image bytes. Times are float seconds, as in `core`."""

import threading
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

_last = datetime.min.replace(tzinfo=UTC)
_lock = threading.Lock()


def now() -> datetime:
    """The current time, always later than the last one this process handed out. Windows' clock moves in steps of
    about 0.5 ms (measured), so rows made back to back would tie and sort by their random ids; one microsecond is the
    smallest step a Postgres timestamp keeps."""
    global _last
    with _lock:
        _last = max(datetime.now(UTC), _last + timedelta(microseconds=1))
        return _last


class Base(DeclarativeBase):
    type_annotation_map = {
        dict[str, Any]: JSON().with_variant(JSONB(), "postgresql"),
        list[dict[str, Any]]: JSON().with_variant(JSONB(), "postgresql"),
        list[str]: JSON().with_variant(JSONB(), "postgresql"),
        list[float]: JSON().with_variant(JSONB(), "postgresql"),
        datetime: DateTime(timezone=True),
    }


def job_ref() -> ForeignKey:
    return ForeignKey("jobs.id", ondelete="CASCADE")


class GameRow(Base):
    __tablename__ = "games"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(Text, unique=True)
    icon_key: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(default=now)


class VideoRow(Base):
    __tablename__ = "videos"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    storage_key: Mapped[str] = mapped_column(Text)
    filename: Mapped[str] = mapped_column(Text)
    duration: Mapped[float | None] = mapped_column(Float)
    fps: Mapped[float | None] = mapped_column(Float)
    frame_count: Mapped[int | None] = mapped_column(Integer)
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    codec: Mapped[str | None] = mapped_column(String(16))
    game_id: Mapped[str | None] = mapped_column(ForeignKey("games.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(default=now)


class JobRow(Base):
    """A job, and also the queue: the worker claims `queued` rows with FOR UPDATE SKIP LOCKED."""

    __tablename__ = "jobs"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    video_id: Mapped[str] = mapped_column(ForeignKey("videos.id"), index=True)
    status: Mapped[str] = mapped_column(String(16), index=True)
    plugins: Mapped[dict[str, Any]] = mapped_column(default=dict)
    fail_steps: Mapped[dict[str, Any]] = mapped_column(default=dict)
    rerun_from: Mapped[str | None] = mapped_column(String(32))
    worker_id: Mapped[str | None] = mapped_column(Text)
    error: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(default=now, index=True)
    started_at: Mapped[datetime | None] = mapped_column()
    finished_at: Mapped[datetime | None] = mapped_column()


class StepRunRow(Base):
    __tablename__ = "step_runs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[str] = mapped_column(job_ref(), index=True)
    slot: Mapped[str] = mapped_column(String(32))
    plugin: Mapped[str] = mapped_column(Text)
    version: Mapped[str] = mapped_column(Text)
    attempt: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16))
    started_at: Mapped[datetime] = mapped_column(default=now)
    finished_at: Mapped[datetime | None] = mapped_column()
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    error: Mapped[str | None] = mapped_column(Text)
    progress: Mapped[dict[str, Any] | None] = mapped_column()  # StepProgress, the latest a running step reported


class ConversationRow(Base):
    """A chat about one run; the id is its LangGraph thread id (the messages live in the checkpoint tables)."""

    __tablename__ = "conversations"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    job_id: Mapped[str] = mapped_column(job_ref(), index=True)
    mode: Mapped[str] = mapped_column(String(16))
    start: Mapped[int] = mapped_column(Integer)
    title: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(default=now)


def conversation_ref() -> ForeignKey:
    return ForeignKey("conversations.id", ondelete="CASCADE")


class ModelCallRow(Base):
    """One model request, of a step run or of a chat conversation."""

    __tablename__ = "model_calls"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    step_run_id: Mapped[int | None] = mapped_column(ForeignKey("step_runs.id", ondelete="CASCADE"), index=True)
    conversation_id: Mapped[str | None] = mapped_column(conversation_ref(), index=True)
    model: Mapped[str] = mapped_column(Text)
    stop_reason: Mapped[str | None] = mapped_column(Text)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cache_creation_input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cache_read_input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    seconds: Mapped[float | None] = mapped_column(Float)
    request: Mapped[dict[str, Any] | None] = mapped_column()
    response: Mapped[dict[str, Any] | None] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(default=now)


class ToolCallRow(Base):
    __tablename__ = "tool_calls"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    step_run_id: Mapped[int | None] = mapped_column(ForeignKey("step_runs.id", ondelete="CASCADE"), index=True)
    conversation_id: Mapped[str | None] = mapped_column(conversation_ref(), index=True)
    tool: Mapped[str] = mapped_column(Text)
    input: Mapped[dict[str, Any] | None] = mapped_column()
    output: Mapped[str | None] = mapped_column(Text)
    is_error: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(default=now)


class FrameRow(Base):
    """Key frames a job picked (sampling) or added (heatmap)."""

    __tablename__ = "frames"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[str] = mapped_column(job_ref(), index=True)
    slot: Mapped[str] = mapped_column(String(32))
    video_id: Mapped[str] = mapped_column(String(32))
    t: Mapped[float] = mapped_column(Float)
    kind: Mapped[str] = mapped_column(String(16))


class SegmentRow(Base):
    """The parts the segments step found inside the sections."""

    __tablename__ = "segments"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[str] = mapped_column(job_ref(), index=True)
    video_id: Mapped[str] = mapped_column(String(32))
    start: Mapped[float] = mapped_column(Float)
    end: Mapped[float] = mapped_column(Float)
    kinds: Mapped[list[str]]
    burst_ends: Mapped[list[float]]


class DefaultFrameRow(Base):
    """The frames the analysis agent sees by default, each with the reasons it is in the set."""

    __tablename__ = "default_frames"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[str] = mapped_column(job_ref(), index=True)
    video_id: Mapped[str] = mapped_column(String(32))
    t: Mapped[float] = mapped_column(Float)
    reasons: Mapped[list[str]]


class SectionRow(Base):
    """First-pass sections and the agent's relabels; both are kept (`source` tells them apart)."""

    __tablename__ = "sections"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[str] = mapped_column(job_ref(), index=True)
    slot: Mapped[str] = mapped_column(String(32))
    video_id: Mapped[str] = mapped_column(String(32))
    start: Mapped[float] = mapped_column(Float)
    end: Mapped[float] = mapped_column(Float)
    type: Mapped[str] = mapped_column(String(16))
    source: Mapped[str] = mapped_column(String(16))
    reason: Mapped[str | None] = mapped_column(Text)


class FindingRow(Base):
    """A finding with its proof frame (proof_video_id, proof_t). The proof check's verdict and moved time sit in
    their own columns and never overwrite the proof."""

    __tablename__ = "findings"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[str] = mapped_column(job_ref(), index=True)
    index: Mapped[int] = mapped_column(Integer)
    role: Mapped[str] = mapped_column(String(32))
    item: Mapped[str] = mapped_column(String(64))
    summary: Mapped[str] = mapped_column(Text)
    t_start: Mapped[float] = mapped_column(Float)
    t_end: Mapped[float | None] = mapped_column(Float)
    level: Mapped[str | None] = mapped_column(Text)
    fields: Mapped[list[dict[str, Any]]] = mapped_column(default=list)
    evidence: Mapped[str] = mapped_column(String(16))
    confidence: Mapped[float] = mapped_column(Float)
    proof_video_id: Mapped[str] = mapped_column(String(32))
    proof_t: Mapped[float] = mapped_column(Float)
    proof_kind: Mapped[str] = mapped_column(String(16))
    note: Mapped[str | None] = mapped_column(Text)
    check_verdict: Mapped[str | None] = mapped_column(String(16))
    check_reason: Mapped[str | None] = mapped_column(Text)
    check_moved_t: Mapped[float | None] = mapped_column(Float)
    check_moved_kind: Mapped[str | None] = mapped_column(String(16))


class ReportRow(Base):
    __tablename__ = "reports"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[str] = mapped_column(job_ref(), index=True)
    role: Mapped[str] = mapped_column(String(32))
    text: Mapped[str] = mapped_column(Text)


class PluginRow(Base):
    """The plugins the workers can run, written by each worker when it starts. The API lists them from here, since
    the API and the worker meet only in the database."""

    __tablename__ = "plugins"
    slot: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(64), primary_key=True)
    seen_at: Mapped[datetime] = mapped_column(default=now)
