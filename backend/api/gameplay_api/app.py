"""The HTTP API. Routes stay thin: they call the database layer and `core`/`media` services. Every route declares
its response model, since the OpenAPI schema is the frontend's contract. Retry and rerun only write a request to
the database; the worker does the work."""

import logging
import queue
import re
import shutil
import threading
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any
from uuid import uuid4

from fastapi import (
    APIRouter,
    Body,
    Depends,
    FastAPI,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
)
from fastapi import (
    Path as PathParam,
)
from fastapi.responses import JSONResponse, RedirectResponse, StreamingResponse
from pydantic import BaseModel, StringConstraints, TypeAdapter

from gameplay_api.access import HEADER
from gameplay_chat import ChatBusy, ChatEvent, ChatMessage, ErrorEvent
from gameplay_core.models import (
    Activity,
    Conversation,
    CostSummary,
    DefaultFrame,
    FaultMode,
    Game,
    Job,
    JobSpec,
    JobStatus,
    KeyFrame,
    Recording,
    Report,
    Section,
    Segment,
    StoredFinding,
    Video,
)
from gameplay_core.protocols import ObjectStore
from gameplay_core.roles import ROLES
from gameplay_core.steps import SLOTS, STAGES, STEP_INFO
from gameplay_db import Database, GameExists, JobNotReady, VideoBusy
from gameplay_media.frames import Size, cached_frame, copy_dir, local_copy
from gameplay_media.video import VideoError


@dataclass
class Services:
    db: Database
    objects: ObjectStore
    settings: Any  # gameplay_core.settings.Settings
    chat: Any = None  # gameplay_chat.Chat
    access: Any = None  # gameplay_api.access.AccessVerifier when Cloudflare Access is in front; None in Compose
    checkpointer: Any = None  # LangGraph's checkpointer: deleting a recording deletes its runs' and chats' threads


def _cache_dir(settings: Any) -> Path:
    return Path(settings.work_dir) / "api"


def video_files(objects: ObjectStore, settings: Any) -> Callable[[Video], Path]:
    """A local copy of a recording, for cutting frames in the API process (the frame route and the chat)."""
    return lambda video: local_copy(objects, video, _cache_dir(settings))


def services(request: Request) -> Services:
    return request.app.state.services


Svc = Annotated[Services, Depends(services)]


def current_user(request: Request, svc: Svc) -> str:
    """Every route depends on it. Behind Cloudflare Access: the reviewer's email from Access's token (401
    without a valid one). In Docker Compose: a fixed analyst."""
    if svc.access is None:
        return "analyst"
    return svc.access.verify(request.headers.get(HEADER))


class StepInfoOut(BaseModel):
    title: str
    description: str
    outputs: list[str]  # the kinds of output the UI shows for the step: video, frames, sections, findings, ...


class PluginsInfo(BaseModel):
    slots: list[str]
    stages: dict[str, list[str]]
    plugins: dict[str, list[str]]  # slot -> plugins the workers registered
    defaults: dict[str, str]  # slot -> the plugin a job gets when it names none
    steps: dict[str, StepInfoOut]  # slot -> its title, description and output kinds, so the UI hard-codes no step


class RoleInfo(BaseModel):
    title: str
    question: str
    items: list[str]


class NewGame(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class VideoChange(BaseModel):
    """Only the fields sent change: a rename keeps the recording in its game."""

    game_id: str | None = None  # null takes the recording out of its game
    filename: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)] | None = None  # the shown name


class UploadStart(BaseModel):
    filename: str


class Upload(BaseModel):
    id: str  # the video's id once the upload is complete
    upload_url: str  # a signed PUT link straight to the bucket


class UploadDone(BaseModel):
    filename: str  # the same name as at the start: the object's key comes from it
    game_id: str | None = None


# The icon types a game accepts, and the file extension each is stored under (no SVG: it can carry scripts).
ICON_TYPES = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp", "image/gif": "gif"}
UploadId = Annotated[str, PathParam(pattern=r"^[0-9a-f]{32}$")]


class RetryRequest(BaseModel):
    fail_steps: dict[str, FaultMode] | None = None  # replaces the job's fault injection; {} clears it


def _job_or_404(svc: Services, job_id: str) -> Job:
    job = svc.db.job(job_id)
    if job is None:
        raise HTTPException(404, f"no job {job_id}")
    return job


def _video_or_404(svc: Services, video_id: str) -> Video:
    video = svc.db.video(video_id)
    if video is None:
        raise HTTPException(404, f"no video {video_id}")
    return video


def _game_or_404(svc: Services, game_id: str) -> Game:
    game = svc.db.game(game_id)
    if game is None:
        raise HTTPException(404, f"no game {game_id}")
    return game


def _storage_key(video_id: str, filename: str | None) -> str:
    suffix = Path(filename or "").suffix.lower()
    return f"videos/{video_id}/source{suffix if re.fullmatch(r'\.[a-z0-9]{1,5}', suffix) else '.bin'}"


router = APIRouter(dependencies=[Depends(current_user)])


@router.get("/health")
def health(svc: Svc) -> dict[str, bool]:
    svc.db.ping()
    return {"ok": True}


@router.post("/videos", status_code=201, response_model=Video)
def upload_video(svc: Svc, file: Annotated[UploadFile, File()], game_id: Annotated[str | None, Form()] = None) -> Video:
    """Stores the upload in S3, streamed in parts, for local runs and tests; the hosted UI uses the three-step upload
    (`/uploads`). The job's ingest step probes the file later, so a broken file fails visibly as a step."""
    if game_id is not None:
        _game_or_404(svc, game_id)
    video_id = uuid4().hex
    filename = file.filename or "video"
    video = Video(id=video_id, storage_key=_storage_key(video_id, filename), filename=filename, game_id=game_id)
    svc.objects.put_fileobj(video.storage_key, file.file)
    svc.db.add_video(video)
    return video


@router.get("/videos", response_model=list[Recording])
def list_videos(svc: Svc, game_id: str | None = None) -> list[Recording]:
    """Videos, newest first, each with its latest run and that run's cost; only one game's when `game_id` is given."""
    return svc.db.recordings(game_id)


@router.patch("/videos/{video_id}", response_model=Video)
def change_video(svc: Svc, video_id: str, change: VideoChange) -> Video:
    """Renames a video or puts it in a game (out of one, with null); only the fields sent change."""
    _video_or_404(svc, video_id)
    if "filename" in change.model_fields_set:
        if change.filename is None:
            raise HTTPException(422, "a recording needs a name")
        svc.db.rename_video(video_id, change.filename)
    if "game_id" in change.model_fields_set:
        if change.game_id is not None:
            _game_or_404(svc, change.game_id)
        svc.db.set_video_game(video_id, change.game_id)
    return _video_or_404(svc, video_id)


@router.delete("/videos/{video_id}", status_code=204)
def delete_video(svc: Svc, video_id: str) -> None:
    """Deletes a recording with its runs (steps, findings, reports, chats) and its stored objects (the file, frames,
    the runs' artifacts). Refused (409) while a run of it is queued or running."""
    try:
        deleted = svc.db.delete_video(video_id)
    except VideoBusy:
        raise HTTPException(409, "This recording is being analysed. Delete it when the run has finished.") from None
    if deleted is None:
        raise HTTPException(404, f"no video {video_id}")
    job_ids, chat_ids = deleted
    for prefix in [f"videos/{video_id}/", f"frames/{video_id}/", *(f"jobs/{j}/" for j in job_ids)]:
        svc.objects.delete_prefix(prefix)
    if svc.checkpointer is not None:
        for thread_id in [*job_ids, *chat_ids]:
            svc.checkpointer.delete_thread(thread_id)
    shutil.rmtree(copy_dir(_cache_dir(svc.settings), video_id), ignore_errors=True)  # the API's local copy


@router.post("/uploads", status_code=201, response_model=Upload)
def start_upload(svc: Svc, start: UploadStart) -> Upload:
    """Step 1 of 3: a signed link the browser uploads the file to, straight to the bucket (the files are too large
    to pass through the API, deploy/AGENTS.md). Nothing is stored yet."""
    video_id = uuid4().hex
    url = svc.objects.presigned_put(_storage_key(video_id, start.filename), svc.settings.upload_link_seconds)
    return Upload(id=video_id, upload_url=url)


@router.post("/uploads/{upload_id}/complete", status_code=201, response_model=Video)
def complete_upload(svc: Svc, upload_id: UploadId, done: UploadDone) -> Video:
    """Step 3 of 3, after the browser's upload: registers the video once its file is in the bucket."""
    if done.game_id is not None:
        _game_or_404(svc, done.game_id)
    if svc.db.video(upload_id) is not None:
        raise HTTPException(409, f"upload {upload_id} is registered already")
    video = Video(
        id=upload_id,
        storage_key=_storage_key(upload_id, done.filename),
        filename=done.filename,
        game_id=done.game_id,
    )
    if not svc.objects.exists(video.storage_key):
        raise HTTPException(409, f"no file uploaded for {upload_id} ({done.filename})")
    svc.db.add_video(video)
    return video


@router.get("/games", response_model=list[Game])
def list_games(svc: Svc, q: str | None = None) -> list[Game]:
    """Games by name with their recording counts; only those whose name contains `q` (any case) when given."""
    return svc.db.games(q)


@router.post("/games", status_code=201, response_model=Game)
def create_game(svc: Svc, game: NewGame) -> Game:
    try:
        return svc.db.add_game(game.name)
    except GameExists:
        raise HTTPException(409, f"a game named {game.name!r} exists already") from None


@router.put("/games/{game_id}/icon", response_model=Game)
def set_game_icon(svc: Svc, game_id: str, file: Annotated[UploadFile, File()]) -> Game:
    _game_or_404(svc, game_id)
    ext = ICON_TYPES.get(file.content_type or "")
    if ext is None:
        raise HTTPException(422, f"an icon must be one of {', '.join(ICON_TYPES)}")
    key = f"games/{game_id}/icon.{ext}"
    svc.objects.put_bytes(key, file.file.read(), file.content_type or "")
    svc.db.set_game_icon(game_id, key)
    return _game_or_404(svc, game_id)


@router.get("/games/{game_id}/icon", response_class=Response, responses={200: {"content": {"image/*": {}}}})
def game_icon(svc: Svc, game_id: str) -> Response:
    game = _game_or_404(svc, game_id)
    if game.icon_key is None:
        raise HTTPException(404, f"game {game_id} has no icon")
    media = next(t for t, ext in ICON_TYPES.items() if game.icon_key.endswith(f".{ext}"))
    return Response(svc.objects.get_bytes(game.icon_key), media_type=media)


@router.get("/videos/{video_id}", response_model=Video)
def get_video(svc: Svc, video_id: str) -> Video:
    return _video_or_404(svc, video_id)


@router.get("/videos/{video_id}/playback", response_class=RedirectResponse, status_code=307)
def playback(svc: Svc, video_id: str) -> RedirectResponse:
    """The video player's source: a signed link straight to the bucket, so the video never passes through the API.
    Chrome follows this redirect once and seeks on the bucket link itself, so when the link has expired the player
    loads this route again."""
    video = _video_or_404(svc, video_id)
    url = svc.objects.presigned_get(video.storage_key, svc.settings.playback_link_seconds)
    return RedirectResponse(url, status_code=307, headers={"Cache-Control": "no-store"})


@router.get("/videos/{video_id}/frame", response_class=Response, responses={200: {"content": {"image/jpeg": {}}}})
def frame(svc: Svc, video_id: str, t: Annotated[float, Query(ge=0)], size: Size = "thumb") -> Response:
    video = _video_or_404(svc, video_id)
    data = cached_frame(svc.objects, video, t, size, lambda: video_files(svc.objects, svc.settings)(video))
    return Response(data, media_type="image/jpeg", headers={"Cache-Control": "public, max-age=86400"})


@router.post("/jobs", status_code=201, response_model=Job)
def create_job(svc: Svc, spec: JobSpec, user: Annotated[str, Depends(current_user)]) -> Job:
    _video_or_404(svc, spec.video_id)
    registered = svc.db.plugins()
    for slot, name in {**spec.plugins, **{s: "" for s in spec.fail_steps}}.items():
        if slot not in SLOTS:
            raise HTTPException(422, f"{slot!r} is not a slot; slots are {list(SLOTS)}")
        if name and name not in registered.get(slot, []):
            raise HTTPException(422, f"no worker has registered the plugin {slot}.{name}")
    return _job_or_404(svc, svc.db.add_job(spec, created_by=user))


@router.get("/jobs", response_model=list[Job])
def list_jobs(svc: Svc) -> list[Job]:
    return svc.db.jobs()


@router.get("/jobs/{job_id}", response_model=Job)
def get_job(svc: Svc, job_id: str) -> Job:
    return _job_or_404(svc, job_id)


@router.post("/jobs/{job_id}/retry", status_code=202, response_model=Job)
def retry_job(svc: Svc, job_id: str, body: Annotated[RetryRequest | None, Body()] = None) -> Job:
    """Queues a stopped job again, failed or over its budget; the worker resumes it at the step that stopped."""
    _job_or_404(svc, job_id)
    svc.db.request_retry(job_id, body.fail_steps if body else None)
    return _job_or_404(svc, job_id)


@router.post("/jobs/{job_id}/rerun", status_code=202, response_model=Job)
def rerun_job(svc: Svc, job_id: str, stage: Annotated[str, Query(alias="from")]) -> Job:
    """Queues a finished job again from a stage (preprocessing, analysis or review): that stage and every later
    one run again, from the checkpoint taken before it."""
    _job_or_404(svc, job_id)
    svc.db.request_rerun(job_id, stage)
    return _job_or_404(svc, job_id)


@router.get("/jobs/{job_id}/findings", response_model=list[StoredFinding])
def findings(svc: Svc, job_id: str, role: str | None = None, item: str | None = None) -> list[StoredFinding]:
    _job_or_404(svc, job_id)
    return svc.db.findings(job_id, role=role, item=item)


@router.get("/jobs/{job_id}/reports", response_model=list[Report])
def reports(svc: Svc, job_id: str) -> list[Report]:
    _job_or_404(svc, job_id)
    return svc.db.reports(job_id)


@router.get("/jobs/{job_id}/sections", response_model=list[Section])
def sections(svc: Svc, job_id: str) -> list[Section]:
    _job_or_404(svc, job_id)
    return svc.db.sections(job_id)


@router.get("/jobs/{job_id}/frames", response_model=list[KeyFrame])
def frames(svc: Svc, job_id: str, slot: str | None = None) -> list[KeyFrame]:
    """The run's key frames in time order, each with the step that found it; one step's when `slot` is given."""
    _job_or_404(svc, job_id)
    return svc.db.frames(job_id, slot)


@router.get("/jobs/{job_id}/segments", response_model=list[Segment])
def segments(svc: Svc, job_id: str) -> list[Segment]:
    """The parts the segments step found inside the sections (a tutorial, a popup), in time order."""
    _job_or_404(svc, job_id)
    return svc.db.segments(job_id)


@router.get("/jobs/{job_id}/default-frames", response_model=list[DefaultFrame])
def default_frames(svc: Svc, job_id: str) -> list[DefaultFrame]:
    """The frames the analysis reads first, in time order, each with the reasons it was chosen."""
    _job_or_404(svc, job_id)
    return svc.db.default_frames(job_id)


@router.get("/jobs/{job_id}/activity", response_model=list[Activity])
def activity(svc: Svc, job_id: str, after: int | None = None) -> list[Activity]:
    """The agents' tool calls as they happen, oldest first; poll with `after` set to the last id seen."""
    _job_or_404(svc, job_id)
    return svc.db.activity(job_id, after)


@router.get("/costs", response_model=CostSummary)
def costs(svc: Svc) -> CostSummary:
    """Every run's cost with its steps and models, the total, and the cost per hour of video (succeeded runs)."""
    return svc.db.cost_summary()


# chat


log = logging.getLogger(__name__)


class ChatQuestion(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


def _conversation_or_404(svc: Services, conversation_id: str) -> Conversation:
    conv = svc.db.conversation(conversation_id)
    if conv is None:
        raise HTTPException(404, f"no conversation {conversation_id}")
    return conv


@router.post("/jobs/{job_id}/conversations", response_model=Conversation, status_code=201)
def start_conversation(job_id: str, svc: Svc) -> Conversation:
    """A new chat about a finished run: it continues the run's analysis conversation when there is one to continue
    (mode "continued"), else starts from the analysis set-up with read-only tools (mode "fresh")."""
    job = _job_or_404(svc, job_id)
    if job.status in (JobStatus.queued, JobStatus.running):
        raise HTTPException(409, f"job {job_id} is {job.status}: a chat starts once the run has finished")
    return svc.chat.start(job_id)


@router.get("/jobs/{job_id}/conversations", response_model=list[Conversation])
def conversations(job_id: str, svc: Svc) -> list[Conversation]:
    """A run's conversations, newest first, each with its title (the first question) and cost."""
    _job_or_404(svc, job_id)
    return svc.db.conversations(job_id)


@router.get("/conversations/{conversation_id}", response_model=Conversation)
def conversation(conversation_id: str, svc: Svc) -> Conversation:
    return _conversation_or_404(svc, conversation_id)


@router.get("/conversations/{conversation_id}/messages", response_model=list[ChatMessage])
def conversation_messages(conversation_id: str, svc: Svc) -> list[ChatMessage]:
    """The reviewer's questions, the agent's answers and tool calls, and the tools' text results, in order."""
    _conversation_or_404(svc, conversation_id)
    return svc.chat.messages(conversation_id)


@router.post(
    "/conversations/{conversation_id}/messages",
    response_class=StreamingResponse,
    responses={
        200: {
            "description": "Server-sent events, one ChatEvent as JSON per `data:` line: text pieces and tool calls "
            "as they happen, then done (or error).",
            "content": {"text/event-stream": {"schema": {"$ref": "#/components/schemas/ChatEvent"}}},
        }
    },
)
def ask(conversation_id: str, question: ChatQuestion, svc: Svc) -> StreamingResponse:
    """Asks a question. The answer is worked out in a thread of its own, so it finishes and is kept in the
    conversation even if the browser goes away."""
    _conversation_or_404(svc, conversation_id)
    if conversation_id in svc.chat.busy:
        raise HTTPException(409, "this conversation is answering a question")
    events: queue.Queue[ChatEvent | None] = queue.Queue()

    def answer() -> None:
        try:
            svc.chat.ask(conversation_id, question.text, events.put)
        except ChatBusy:
            events.put(ErrorEvent(message="this conversation is answering a question"))
        except Exception as e:
            log.exception("the chat failed on conversation %s", conversation_id)
            events.put(ErrorEvent(message=str(e) or type(e).__name__))
        finally:
            events.put(None)

    threading.Thread(target=answer, daemon=True).start()

    def stream() -> Iterator[str]:
        while (event := events.get()) is not None:
            yield f"data: {event.model_dump_json()}\n\n"

    # X-Accel-Buffering: nginx (the frontend container) passes each event on instead of buffering the response
    return StreamingResponse(
        stream(), media_type="text/event-stream", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"}
    )


@router.get("/plugins", response_model=PluginsInfo)
def plugins(svc: Svc) -> PluginsInfo:
    return PluginsInfo(
        slots=list(SLOTS),
        stages={k: list(v) for k, v in STAGES.items()},
        plugins=svc.db.plugins(),
        defaults={slot: svc.settings.plugin_for(slot) for slot in SLOTS},
        steps={slot: StepInfoOut(**vars(STEP_INFO[slot])) for slot in SLOTS},
    )


@router.get("/roles", response_model=dict[str, RoleInfo])
def roles() -> dict[str, RoleInfo]:
    return {k: RoleInfo(title=r.title, question=r.question, items=list(r.items)) for k, r in ROLES.items()}


def create_app(svc: Services) -> FastAPI:
    app = FastAPI(title="Gameplay Analyzer API", version="0.1.0")
    app.state.services = svc
    app.include_router(router)
    schema = app.openapi

    def openapi() -> dict[str, Any]:
        """Adds the chat's event types, which a streamed response does not bring in by itself."""
        if app.openapi_schema is None:
            out = schema()
            events = TypeAdapter(ChatEvent).json_schema(
                ref_template="#/components/schemas/{model}", mode="serialization"
            )
            out["components"]["schemas"].update(events.pop("$defs"))
            out["components"]["schemas"]["ChatEvent"] = events
        return app.openapi_schema  # type: ignore[return-value]

    app.openapi = openapi  # type: ignore[method-assign]

    @app.exception_handler(JobNotReady)
    def not_ready(request: Request, e: JobNotReady) -> JSONResponse:
        return JSONResponse({"detail": str(e)}, status_code=409)

    @app.exception_handler(VideoError)
    def bad_video(request: Request, e: VideoError) -> JSONResponse:
        return JSONResponse({"detail": str(e)}, status_code=422)

    return app
