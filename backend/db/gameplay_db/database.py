"""Every read and write of the app tables. Implements `core`'s PipelineStore for the step wrapper, plus what the API
and the worker need. Returns `core` models only; SQLAlchemy rows never leave this module."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any
from uuid import uuid4

from pydantic import BaseModel
from sqlalchemy import Connection, Engine, delete, func, select, text, update
from sqlalchemy.orm import Session

from gameplay_core.models import (
    Activity,
    ChatMode,
    Conversation,
    CostSummary,
    DefaultFrame,
    FaultMode,
    FrameRef,
    Game,
    Job,
    JobSpec,
    JobStatus,
    KeyFrame,
    ModelCost,
    ModelUsage,
    ProofCheck,
    Recording,
    Report,
    RunCost,
    RunSummary,
    Section,
    SectionSource,
    Segment,
    StepProgress,
    StepRun,
    StepStatus,
    StoredFinding,
    ToolCall,
    Video,
)
from gameplay_core.steps import SLOTS, STAGES, STUB
from gameplay_db.tables import (
    Base,
    ConversationRow,
    DefaultFrameRow,
    FindingRow,
    FrameRow,
    GameRow,
    JobRow,
    ModelCallRow,
    PluginRow,
    ReportRow,
    SectionRow,
    SegmentRow,
    StepRunRow,
    ToolCallRow,
    VideoRow,
    now,
)

VIDEO_FIELDS = ("duration", "fps", "frame_count", "width", "height", "codec")  # what ingest fills in


class JobNotReady(ValueError):
    """A retry or rerun was asked for a job in a state that does not allow it."""


class VideoBusy(ValueError):
    """A recording was to be deleted while a run of it is queued or running."""


class GameExists(ValueError):
    """A game with that name exists already (names compare without case)."""


def _lock_key(job_id: str) -> Any:
    return func.hashtextextended(job_id, 0)  # Postgres: a 64-bit key for the job's advisory lock


class Database:
    def __init__(self, engine: Engine):
        self.engine = engine

    @contextmanager
    def _session(self, bind: Engine | Connection | None = None) -> Iterator[Session]:
        with Session(bind or self.engine, expire_on_commit=False) as s, s.begin():
            yield s

    # videos

    def add_video(self, video: Video) -> None:
        with self._session() as s:
            s.add(VideoRow(**video.model_dump()))

    def video(self, video_id: str) -> Video | None:
        with self._session() as s:
            row = s.get(VideoRow, video_id)
            return _video(row) if row else None

    def videos(self) -> list[Video]:
        with self._session() as s:
            return [_video(r) for r in s.scalars(select(VideoRow).order_by(VideoRow.created_at.desc()))]

    def set_video_game(self, video_id: str, game_id: str | None) -> None:
        with self._session() as s:
            s.get_one(VideoRow, video_id).game_id = game_id

    def rename_video(self, video_id: str, filename: str) -> None:
        """The name the UI shows; the stored file keeps its key."""
        with self._session() as s:
            s.get_one(VideoRow, video_id).filename = filename

    def delete_video(self, video_id: str) -> tuple[list[str], list[str]] | None:
        """Deletes a recording with its runs and everything they wrote (steps, model and tool calls, frames, sections,
        findings, reports, chats). Returns (run ids, chat ids), whose LangGraph threads and stored objects the caller
        removes, or None when there is no such recording. Raises VideoBusy while a run of it is queued or running;
        the runs are locked first, so the worker cannot claim one in between. Rows are deleted table by table rather
        than by the foreign keys' cascade, which SQLite (the unit tests) does not apply."""
        with self._session() as s:
            if s.get(VideoRow, video_id) is None:
                return None
            jobs = list(s.scalars(select(JobRow).where(JobRow.video_id == video_id).with_for_update()))
            if any(j.status in (JobStatus.queued, JobStatus.running) for j in jobs):
                raise VideoBusy(f"video {video_id} has a run queued or running")
            job_ids = [j.id for j in jobs]
            chat_ids = list(s.scalars(select(ConversationRow.id).where(ConversationRow.job_id.in_(job_ids))))
            run_ids = select(StepRunRow.id).where(StepRunRow.job_id.in_(job_ids))
            for calls in (ModelCallRow, ToolCallRow):
                s.execute(delete(calls).where(calls.step_run_id.in_(run_ids) | calls.conversation_id.in_(chat_ids)))
            for table in reversed(Base.metadata.sorted_tables):  # children before their parents
                if "job_id" in table.c and table.name != JobRow.__tablename__:
                    s.execute(delete(table).where(table.c.job_id.in_(job_ids)))
            s.execute(delete(JobRow).where(JobRow.id.in_(job_ids)))
            s.execute(delete(VideoRow).where(VideoRow.id == video_id))
            return job_ids, chat_ids

    def recordings(self, game_id: str | None = None) -> list[Recording]:
        """Videos, newest first, each with its latest run and that run's cost; only one game's when given."""
        with self._session() as s:
            q = select(VideoRow).order_by(VideoRow.created_at.desc())
            if game_id is not None:
                q = q.where(VideoRow.game_id == game_id)
            videos = list(s.scalars(q))
            latest: dict[str, JobRow] = {}
            jobs = select(JobRow).where(JobRow.video_id.in_([v.id for v in videos]))
            for j in s.scalars(jobs.order_by(JobRow.created_at, JobRow.id)):
                latest[j.video_id] = j  # ordered oldest first, so the last one wins
            costs = dict(
                s.execute(
                    select(StepRunRow.job_id, func.sum(StepRunRow.cost_usd))
                    .where(StepRunRow.job_id.in_([j.id for j in latest.values()]))
                    .group_by(StepRunRow.job_id)
                ).all()
            )
            runs = {vid: _run_summary(j, costs.get(j.id) or 0.0) for vid, j in latest.items()}
            return [Recording(**_video(v).model_dump(), latest_run=runs.get(v.id)) for v in videos]

    # games

    def add_game(self, name: str) -> Game:
        with self._session() as s:
            if s.scalar(select(GameRow.id).where(func.lower(GameRow.name) == name.lower())) is not None:
                raise GameExists(name)
            row = GameRow(id=uuid4().hex, name=name)
            s.add(row)
            return Game(id=row.id, name=row.name)

    def game(self, game_id: str) -> Game | None:
        return next((g for g in self._games(GameRow.id == game_id)), None)

    def games(self, q: str | None = None) -> list[Game]:
        """Games by name, with their recording counts; only those whose name contains `q` (any case) when given."""
        return self._games(func.lower(GameRow.name).contains(q.lower(), autoescape=True) if q else None)

    def _games(self, where: Any) -> list[Game]:
        with self._session() as s:
            analysed = select(JobRow.video_id).where(JobRow.status == JobStatus.succeeded).distinct().scalar_subquery()
            q = (
                select(
                    GameRow,
                    func.count(VideoRow.id),
                    func.count(VideoRow.id).filter(VideoRow.id.in_(analysed)),
                )
                .outerjoin(VideoRow, VideoRow.game_id == GameRow.id)
                .group_by(GameRow.id)
                .order_by(GameRow.name)
            )
            if where is not None:
                q = q.where(where)
            return [
                Game(id=g.id, name=g.name, icon_key=g.icon_key, recordings=n, analysed=a) for g, n, a in s.execute(q)
            ]

    def set_game_icon(self, game_id: str, icon_key: str) -> None:
        with self._session() as s:
            s.get_one(GameRow, game_id).icon_key = icon_key

    # jobs

    def add_job(self, spec: JobSpec, created_by: str = "analyst") -> str:
        job_id = uuid4().hex
        with self._session() as s:
            s.add(JobRow(id=job_id, status=JobStatus.queued, created_by=created_by, **spec.model_dump(mode="json")))
        return job_id

    def job(self, job_id: str) -> Job | None:
        with self._session() as s:
            row = s.get(JobRow, job_id)
            if row is None:
                return None
            steps = s.scalars(select(StepRunRow).where(StepRunRow.job_id == job_id).order_by(StepRunRow.id))
            return _job(row, [_step(r) for r in steps])

    def jobs(self) -> list[Job]:
        with self._session() as s:
            return [_job(r, []) for r in s.scalars(select(JobRow).order_by(JobRow.created_at.desc(), JobRow.id.desc()))]

    def request_retry(self, job_id: str, fail_steps: dict[str, FaultMode] | None = None) -> None:
        """Queues a stopped job again, whatever stopped it (an error or its budget); the worker resumes it from its last
        checkpoint, at the step that stopped, with a fresh budget. `fail_steps`, when given, replaces the job's fault
        injection first (an empty dict clears it)."""
        self._request(job_id, {JobStatus.failed, JobStatus.budget}, None, fail_steps)

    def request_rerun(self, job_id: str, stage: str) -> None:
        """Queues a finished job again; the worker runs `stage` and every later stage again."""
        if stage not in STAGES:
            raise JobNotReady(f"{stage!r} is not a stage; rerun one of {list(STAGES)}")
        self._request(job_id, {JobStatus.failed, JobStatus.succeeded, JobStatus.budget}, stage)

    def _request(
        self,
        job_id: str,
        allowed: set[JobStatus],
        rerun_from: str | None,
        fail_steps: dict[str, FaultMode] | None = None,
    ) -> None:
        with self._session() as s:
            row = s.get(JobRow, job_id)
            if row is None or row.status not in allowed:
                state = row.status if row else "missing"
                raise JobNotReady(f"job {job_id} is {state}; this needs one of {sorted(allowed)}")
            row.status, row.rerun_from, row.error, row.finished_at = JobStatus.queued, rerun_from, None, None
            if fail_steps is not None:
                row.fail_steps = {slot: FaultMode(mode).value for slot, mode in fail_steps.items()}

    # the queue (worker side)

    def claim(self, worker_id: str, conn: Connection | None = None) -> Job | None:
        """Takes the oldest queued job and marks it running. Given a Postgres connection, also takes the job's
        advisory lock on it in the same transaction; the lock lasts until that connection releases it or closes."""
        with self._session(conn) as s:
            row = s.scalars(
                select(JobRow)
                .where(JobRow.status == JobStatus.queued)
                .order_by(JobRow.created_at)
                .limit(1)
                .with_for_update(skip_locked=True)
            ).first()
            if row is None:
                return None
            if conn is not None:
                s.execute(select(func.pg_advisory_lock(_lock_key(row.id))))
            row.status, row.worker_id, row.started_at = JobStatus.running, worker_id, now()
            return _job(row, [])

    @staticmethod
    def release(conn: Connection, job_id: str) -> None:
        conn.execute(select(func.pg_advisory_unlock(_lock_key(job_id))))
        conn.commit()

    def requeue_orphans(self) -> list[str]:
        """Postgres only. Puts back to `queued` every running job whose worker no longer holds its advisory lock (the
        worker died); they resume from their last checkpoint."""
        requeued = []
        with self.engine.connect() as conn:
            running = conn.execute(select(JobRow.id).where(JobRow.status == JobStatus.running)).scalars().all()
            conn.commit()
            for job_id in running:
                if conn.execute(select(func.pg_try_advisory_lock(_lock_key(job_id)))).scalar():
                    conn.execute(
                        update(JobRow)
                        .where(JobRow.id == job_id, JobRow.status == JobStatus.running)
                        .values(status=JobStatus.queued, worker_id=None)
                    )
                    conn.execute(select(func.pg_advisory_unlock(_lock_key(job_id))))
                    requeued.append(job_id)
                conn.commit()
        return requeued

    def finish(self, job_id: str, status: JobStatus, error: str | None = None) -> None:
        with self._session() as s:
            s.execute(
                update(JobRow)
                .where(JobRow.id == job_id)
                .values(status=status, error=error, rerun_from=None, finished_at=now())
            )

    def register_plugins(self, plugins: dict[str, list[str]]) -> None:
        with self._session() as s:
            for slot, names in plugins.items():
                for name in names:
                    s.merge(PluginRow(slot=slot, name=name, seen_at=now()))

    def plugins(self) -> dict[str, list[str]]:
        with self._session() as s:
            rows = s.execute(select(PluginRow.slot, PluginRow.name).order_by(PluginRow.name)).all()
        return {slot: names for slot in SLOTS if (names := [n for sl, n in rows if sl == slot])}

    # PipelineStore: what the step wrapper writes

    def job_spec(self, job_id: str) -> JobSpec:
        with self._session() as s:
            row = s.get_one(JobRow, job_id)
            return JobSpec(video_id=row.video_id, plugins=row.plugins, fail_steps=row.fail_steps)

    def attempts(self, job_id: str, slot: str) -> int:
        with self._session() as s:
            q = select(func.count()).where(StepRunRow.job_id == job_id, StepRunRow.slot == slot)
            return s.scalar(q) or 0

    def last_status(self, job_id: str, slot: str) -> StepStatus | None:
        q = select(StepRunRow.status).where(StepRunRow.job_id == job_id, StepRunRow.slot == slot)
        with self._session() as s:
            status = s.scalar(q.order_by(StepRunRow.id.desc()).limit(1))
        return StepStatus(status) if status else None

    def checks(self, job_id: str) -> list[ProofCheck]:
        return [f.check for f in self.findings(job_id) if f.check]

    def step_started(self, job_id: str, slot: str, plugin: str, version: str, attempt: int) -> int:
        with self._session() as s:
            row = StepRunRow(
                job_id=job_id, slot=slot, plugin=plugin, version=version, attempt=attempt, status=StepStatus.running
            )
            s.add(row)
            s.flush()
            return row.id

    def step_succeeded(self, step_run_id: int) -> None:
        self._end_step(step_run_id, StepStatus.succeeded, None)

    def step_failed(self, step_run_id: int, error: str) -> None:
        self._end_step(step_run_id, StepStatus.failed, error)

    def _end_step(self, step_run_id: int, status: StepStatus, error: str | None) -> None:
        with self._session() as s:
            row = s.get_one(StepRunRow, step_run_id)
            row.status, row.error, row.finished_at = status, error, now()

    def record_model_call(self, step_run_id: int, usage: ModelUsage) -> None:
        """Stores a model call the moment it ends and adds it to its step run, so the cost shows while it runs."""
        with self._session() as s:
            s.add(ModelCallRow(step_run_id=step_run_id, **usage.model_dump()))
            row = s.get_one(StepRunRow, step_run_id)
            row.input_tokens += usage.input_tokens + usage.cache_creation_input_tokens + usage.cache_read_input_tokens
            row.output_tokens += usage.output_tokens
            row.cost_usd += usage.cost_usd

    def record_tool_call(self, step_run_id: int, call: ToolCall) -> None:
        with self._session() as s:
            s.add(ToolCallRow(step_run_id=step_run_id, **call.model_dump()))

    def set_progress(self, step_run_id: int, progress: StepProgress) -> None:
        with self._session() as s:
            s.get_one(StepRunRow, step_run_id).progress = progress.model_dump()

    def activity(self, job_id: str, after: int | None = None) -> list[Activity]:
        """The job's tool calls in the order they happened; only those after the tool call `after` when given."""
        with self._session() as s:
            q = (
                select(ToolCallRow, StepRunRow.slot)
                .join(StepRunRow, StepRunRow.id == ToolCallRow.step_run_id)
                .where(StepRunRow.job_id == job_id)
                .order_by(ToolCallRow.id)
            )
            if after is not None:
                q = q.where(ToolCallRow.id > after)
            return [
                Activity(
                    id=r.id,
                    step_run_id=r.step_run_id,
                    slot=slot,
                    tool=r.tool,
                    input=r.input or {},
                    output=r.output or "",
                    is_error=r.is_error,
                    created_at=r.created_at,
                )
                for r, slot in s.execute(q)
            ]

    def model_calls(self, step_run_id: int) -> list[ModelUsage]:
        with self._session() as s:
            rows = s.scalars(
                select(ModelCallRow).where(ModelCallRow.step_run_id == step_run_id).order_by(ModelCallRow.id)
            )
            return [ModelUsage.model_validate(r, from_attributes=True) for r in rows]

    def save_output(self, job_id: str, slot: str, output: BaseModel) -> None:
        """Writes a step's output to its tables, replacing what an earlier run of the same slot wrote."""
        with self._session() as s:
            SAVERS[slot](s, job_id, output)

    # results

    # chat conversations

    def add_conversation(self, job_id: str, mode: ChatMode, start: int) -> Conversation:
        with self._session() as s:
            row = ConversationRow(id=uuid4().hex, job_id=job_id, mode=mode, start=start)
            s.add(row)
        return self.conversation(row.id)  # type: ignore[return-value]

    def conversation(self, conversation_id: str) -> Conversation | None:
        return next(iter(self._conversations(ConversationRow.id == conversation_id)), None)

    def conversations(self, job_id: str) -> list[Conversation]:
        """A run's conversations, newest first, each with its cost."""
        return self._conversations(ConversationRow.job_id == job_id)

    def _conversations(self, where: Any) -> list[Conversation]:
        with self._session() as s:
            cost = (
                select(func.coalesce(func.sum(ModelCallRow.cost_usd), 0.0))
                .where(ModelCallRow.conversation_id == ConversationRow.id)
                .scalar_subquery()
            )
            q = select(ConversationRow, cost).where(where).order_by(ConversationRow.created_at.desc())
            return [
                Conversation(
                    id=r.id,
                    job_id=r.job_id,
                    mode=r.mode,
                    start=r.start,
                    title=r.title,
                    created_at=r.created_at,
                    cost_usd=c,
                )
                for r, c in s.execute(q)
            ]

    def set_conversation_title(self, conversation_id: str, title: str) -> None:
        """Names a conversation after its first question; later questions leave the name."""
        with self._session() as s:
            row = s.get_one(ConversationRow, conversation_id)
            if row.title is None:
                row.title = title

    def record_chat_model_call(self, conversation_id: str, usage: ModelUsage) -> None:
        with self._session() as s:
            s.add(ModelCallRow(conversation_id=conversation_id, **usage.model_dump()))

    def record_chat_tool_call(self, conversation_id: str, call: ToolCall) -> None:
        with self._session() as s:
            s.add(ToolCallRow(conversation_id=conversation_id, **call.model_dump()))

    def frames(self, job_id: str, slot: str | None = None) -> list[KeyFrame]:
        """The job's key frames in time order, each with the step that found it; one step's when `slot` is given."""
        with self._session() as s:
            q = select(FrameRow).where(FrameRow.job_id == job_id).order_by(FrameRow.t, FrameRow.id)
            if slot is not None:
                q = q.where(FrameRow.slot == slot)
            return [KeyFrame(video_id=r.video_id, t=r.t, kind=r.kind, slot=r.slot) for r in s.scalars(q)]

    def segments(self, job_id: str) -> list[Segment]:
        """The parts the segments step found, in time order."""
        with self._session() as s:
            q = select(SegmentRow).where(SegmentRow.job_id == job_id).order_by(SegmentRow.start, SegmentRow.id)
            return [Segment.model_validate(r, from_attributes=True) for r in s.scalars(q)]

    def default_frames(self, job_id: str) -> list[DefaultFrame]:
        """The frames the analysis reads first, in time order, each with its reasons."""
        with self._session() as s:
            q = select(DefaultFrameRow).where(DefaultFrameRow.job_id == job_id).order_by(DefaultFrameRow.t)
            return [DefaultFrame.model_validate(r, from_attributes=True) for r in s.scalars(q)]

    def cost_summary(self) -> CostSummary:
        with self._session() as s:
            runs = s.execute(
                select(JobRow, VideoRow, GameRow.name)
                .join(VideoRow, VideoRow.id == JobRow.video_id)
                .outerjoin(GameRow, GameRow.id == VideoRow.game_id)
                .order_by(JobRow.created_at.desc(), JobRow.id.desc())
            ).all()
            steps: dict[str, dict[str, float]] = {}
            for job_id, slot, cost in s.execute(
                select(StepRunRow.job_id, StepRunRow.slot, func.sum(StepRunRow.cost_usd)).group_by(
                    StepRunRow.job_id, StepRunRow.slot
                )
            ):
                steps.setdefault(job_id, {})[slot] = cost or 0.0
            models: dict[str, list[ModelCost]] = {}
            c = ModelCallRow
            for job_id, model, n, inp, outp, cw, cr, cost in s.execute(
                select(
                    StepRunRow.job_id,
                    c.model,
                    func.count(c.id),
                    func.sum(c.input_tokens),
                    func.sum(c.output_tokens),
                    func.sum(c.cache_creation_input_tokens),
                    func.sum(c.cache_read_input_tokens),
                    func.sum(c.cost_usd),
                )
                .join(StepRunRow, StepRunRow.id == c.step_run_id)
                .group_by(StepRunRow.job_id, c.model)
                .order_by(c.model)
            ):
                models.setdefault(job_id, []).append(
                    ModelCost(
                        model=model,
                        requests=n,
                        input_tokens=inp or 0,
                        output_tokens=outp or 0,
                        cache_creation_input_tokens=cw or 0,
                        cache_read_input_tokens=cr or 0,
                        cost_usd=cost or 0.0,
                    )
                )
            not_live = set(s.scalars(select(StepRunRow.job_id).where(StepRunRow.plugin == STUB).distinct()))
            chat = dict(
                s.execute(
                    select(ConversationRow.job_id, func.sum(ModelCallRow.cost_usd))
                    .join(ModelCallRow, ModelCallRow.conversation_id == ConversationRow.id)
                    .group_by(ConversationRow.job_id)
                ).all()
            )
        out = [_run_cost(j, v, game, steps.get(j.id, {}), models.get(j.id, [])) for j, v, game in runs]
        for r in out:
            r.chat_usd = chat.get(r.job_id) or 0.0
            r.live = r.job_id not in not_live
        counted = [r for r in out if r.status == JobStatus.succeeded and r.duration and r.live]
        hours = sum(r.duration or 0 for r in counted) / 3600
        per_step = {
            slot: sum(r.steps.get(slot, 0.0) for r in counted) / hours
            for slot in SLOTS
            if hours and any(slot in r.steps for r in counted)
        }
        return CostSummary(
            total_usd=sum(r.cost_usd for r in out),
            chat_usd=sum(r.chat_usd for r in out),
            hours=hours,
            cost_per_hour_usd=sum(r.cost_usd for r in counted) / hours if hours else None,
            counted_runs=len(counted),
            per_step=per_step,
            runs=out,
        )

    def sections(self, job_id: str) -> list[Section]:
        """The first pass in time order, then the agent's relabels in the order it made them (rows are saved in that
        order): laid over the first pass one after another, a later relabel wins where two overlap."""
        with self._session() as s:
            rows = s.scalars(select(SectionRow).where(SectionRow.job_id == job_id).order_by(SectionRow.id)).all()
            first = sorted((r for r in rows if r.source == SectionSource.first_pass), key=lambda r: r.start)
            relabels = [r for r in rows if r.source != SectionSource.first_pass]
            return [Section.model_validate(r, from_attributes=True) for r in [*first, *relabels]]

    def findings(self, job_id: str, role: str | None = None, item: str | None = None) -> list[StoredFinding]:
        q = select(FindingRow).where(FindingRow.job_id == job_id)
        if role:
            q = q.where(FindingRow.role == role)
        if item:
            q = q.where(FindingRow.item == item)
        with self._session() as s:
            return [_finding(r) for r in s.scalars(q.order_by(FindingRow.index))]

    def reports(self, job_id: str) -> list[Report]:
        with self._session() as s:
            rows = s.scalars(select(ReportRow).where(ReportRow.job_id == job_id).order_by(ReportRow.id))
            return [Report(role=r.role, text=r.text) for r in rows]

    def ping(self) -> None:
        with self.engine.connect() as conn:
            conn.execute(text("SELECT 1"))


# Writing each slot's output. Each saver first deletes what the same slot wrote for the job before.


def _save_ingest(s: Session, job_id: str, out: Any) -> None:
    row = s.get_one(VideoRow, out.video.id)
    for f in VIDEO_FIELDS:
        setattr(row, f, getattr(out.video, f))


def _save_frames(slot: str) -> Callable[[Session, str, Any], None]:
    def save(s: Session, job_id: str, out: Any) -> None:
        s.execute(delete(FrameRow).where(FrameRow.job_id == job_id, FrameRow.slot == slot))
        s.add_all(FrameRow(job_id=job_id, slot=slot, **f.model_dump()) for f in out.frames)

    return save


def _replace(table: type[SegmentRow] | type[DefaultFrameRow], field: str) -> Callable[[Session, str, Any], None]:
    """A saver that replaces the job's rows of a table with the output's list `field`."""

    def save(s: Session, job_id: str, out: Any) -> None:
        s.execute(delete(table).where(table.job_id == job_id))
        s.add_all(table(job_id=job_id, **x.model_dump(mode="json")) for x in getattr(out, field))

    return save


def _replace_sections(s: Session, job_id: str, slot: str, sections: list[Section]) -> None:
    s.execute(delete(SectionRow).where(SectionRow.job_id == job_id, SectionRow.slot == slot))
    s.add_all(SectionRow(job_id=job_id, slot=slot, **x.model_dump()) for x in sections)


def _save_analysis(s: Session, job_id: str, out: Any) -> None:
    for table in (FindingRow, ReportRow):
        s.execute(delete(table).where(table.job_id == job_id))
    _replace_sections(s, job_id, "analysis", out.sections)
    for i, f in enumerate(out.findings):
        d = f.model_dump(mode="json", exclude={"proof"})
        s.add(
            FindingRow(
                job_id=job_id, index=i, proof_video_id=f.proof.video_id, proof_t=f.proof.t, proof_kind=f.proof.kind, **d
            )
        )
    s.add_all(ReportRow(job_id=job_id, **r.model_dump()) for r in out.reports)


def _save_checks(s: Session, job_id: str, out: Any) -> None:
    s.execute(
        update(FindingRow)
        .where(FindingRow.job_id == job_id)
        .values(check_verdict=None, check_reason=None, check_moved_t=None, check_moved_kind=None)
    )
    for c in out.checks:
        moved = c.moved_proof
        s.execute(
            update(FindingRow)
            .where(FindingRow.job_id == job_id, FindingRow.index == c.finding)
            .values(
                check_verdict=c.verdict,
                check_reason=c.reason,
                check_moved_t=moved.t if moved else None,
                check_moved_kind=moved.kind if moved else None,
            )
        )


SAVERS: dict[str, Callable[[Session, str, Any], None]] = {
    "ingest": _save_ingest,
    "sampling": _save_frames("sampling"),
    "first_pass": lambda s, job_id, out: _replace_sections(s, job_id, "first_pass", out.sections),
    "heatmap": _save_frames("heatmap"),
    "segments": _replace(SegmentRow, "segments"),
    "default_set": _replace(DefaultFrameRow, "default_frames"),
    "analysis": _save_analysis,
    "proof_check": _save_checks,
}


# rows to core models


def _video(r: VideoRow) -> Video:
    return Video.model_validate(r, from_attributes=True)


def _run_cost(j: JobRow, v: VideoRow, game: str | None, steps: dict[str, float], models: list[ModelCost]) -> RunCost:
    cost = sum(steps.values())
    return RunCost(
        job_id=j.id,
        status=j.status,
        created_at=j.created_at,
        video_id=v.id,
        filename=v.filename,
        duration=v.duration,
        game_id=v.game_id,
        game_name=game,
        cost_usd=cost,
        cost_per_hour_usd=cost / (v.duration / 3600) if v.duration else None,
        steps=steps,
        models=models,
    )


def _run_summary(r: JobRow, cost: float) -> RunSummary:
    return RunSummary(id=r.id, status=r.status, created_at=r.created_at, finished_at=r.finished_at, cost_usd=cost)


def _step(r: StepRunRow) -> StepRun:
    return StepRun.model_validate(r, from_attributes=True)


def _job(r: JobRow, steps: list[StepRun]) -> Job:
    return Job.model_validate({**{c: getattr(r, c) for c in JobRow.__table__.columns.keys()}, "steps": steps})


def _finding(r: FindingRow) -> StoredFinding:
    check = None
    if r.check_verdict:
        moved = (
            FrameRef(video_id=r.proof_video_id, t=r.check_moved_t, kind=r.check_moved_kind)
            if r.check_moved_t is not None
            else None
        )
        check = ProofCheck(finding=r.index, verdict=r.check_verdict, reason=r.check_reason or "", moved_proof=moved)
    return StoredFinding(
        index=r.index,
        role=r.role,
        item=r.item,
        summary=r.summary,
        t_start=r.t_start,
        t_end=r.t_end,
        level=r.level,
        fields=r.fields,
        evidence=r.evidence,
        confidence=r.confidence,
        proof=FrameRef(video_id=r.proof_video_id, t=r.proof_t, kind=r.proof_kind),
        note=r.note,
        check=check,
    )
