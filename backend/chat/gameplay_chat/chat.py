"""The chat about one finished run: the analysis agent's own conversation, continued on a LangGraph thread per
conversation with the Postgres checkpointer (backend/chat/AGENTS.md).

- **Continued:** the saved analysis conversation is the thread's start, with its `system` blocks, `tools`, model and
  effort exactly as sent (Sonnet 5.5 binds thinking to them). The reviewer's first question is followed by the chat's
  rules as a `system` message (mid-conversation system messages: Sonnet 5.5, no beta header). The recording tools stay
  in `tools` and are refused when called.
- **Fresh:** when there is nothing to continue (no saved conversation, or one stopped at its budget with tool calls
  unanswered), the analysis's system prompt with read-only tools over the run's findings and reports, plus timeline,
  look and grab. The recording's details go in the rules message, so the first user message is the question.
- Images live in the object store by reference, the analysis's and each conversation's own.
"""

import math
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from importlib.resources import files
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from gameplay_agent_kit.calls import anthropic_client
from gameplay_agent_kit.frames import metadata
from gameplay_agent_kit.loop import Agent, AgentConfig
from gameplay_agent_kit.saved import SavedConversation, StoredImages, copy_conversation, load_conversation
from gameplay_analysis.sonnet import AnalysisTools, _object, _strict, conversation_prefix, system_prompt
from gameplay_core.models import ChatMode, Conversation, SectionSource, StoredFinding, ToolCall, Video
from gameplay_core.protocols import ObjectStore
from gameplay_core.roles import ROLES
from gameplay_media.images import clock

RECORDING_TOOLS = ("record_findings", "update_finding", "relabel_section", "write_report")
READING_TOOLS = ("timeline", "look", "grab")
FINDINGS_TOOL = _strict(
    {
        "name": "findings",
        "description": "The analysis's findings, numbered #1 on as the analysis numbered them, each with its proof "
        "frame and the proof check's verdict. role 'all' gives every role's.",
        "input_schema": _object({"role": {"type": "string", "enum": [*ROLES, "all"]}}, ["role"]),
    }
)
REPORTS_TOOL = _strict(
    {
        "name": "reports",
        "description": "The report the analysis wrote for one role.",
        "input_schema": _object({"role": {"type": "string", "enum": list(ROLES)}}, ["role"]),
    }
)


# Every field of an event is sent, defaults included, so the schema marks them all required.
EVENT = ConfigDict(json_schema_serialization_defaults_required=True)


class TextEvent(BaseModel):
    """A piece of the answer's text, as the model writes it."""

    model_config = EVENT
    type: Literal["text"] = "text"
    text: str


class ToolEvent(ToolCall):
    """A tool call, once its result is in."""

    model_config = EVENT
    type: Literal["tool"] = "tool"


class DoneEvent(BaseModel):
    """The answer is complete; `status` is "done", or "budget" when the chat's spending limit stopped it."""

    model_config = EVENT
    type: Literal["done"] = "done"
    status: str
    cost_usd: float  # the conversation's cost so far


class ErrorEvent(BaseModel):
    model_config = EVENT
    type: Literal["error"] = "error"
    message: str


ChatEvent = Annotated[TextEvent | ToolEvent | DoneEvent | ErrorEvent, Field(discriminator="type")]


class ChatBusy(Exception):
    """The conversation is answering a question: both turns would start from the same checkpoint, and the later
    one's save would drop the other question."""


class ChatToolUse(BaseModel):
    id: str
    name: str
    input: dict[str, Any]


class ChatMessage(BaseModel):
    """A message as the UI shows it: the reviewer's question, the agent's text and tool calls, or a tool's text
    result (images left out: the tool call's input says which frames)."""

    role: Literal["user", "assistant", "tool"]
    text: str = ""
    tool_calls: list[ChatToolUse] = []
    tool_use_id: str | None = None
    is_error: bool = False


def _prompt(name: str) -> str:
    return files("gameplay_chat").joinpath(f"prompts/{name}.md").read_text(encoding="utf-8").strip()


def continuable(saved: SavedConversation | None) -> bool:
    """A saved conversation can be continued when it ended on the model's answer, not on tool calls left
    unanswered (an analysis stopped at its budget)."""
    if saved is None or not saved.messages or saved.messages[-1]["role"] != "assistant":
        return False
    return not any(b.get("type") == "tool_use" for b in saved.messages[-1]["content"])


def _own(conversation_id: str) -> str:
    """Where a conversation keeps its copy of the analysis conversation and its own images."""
    return f"conversations/{conversation_id}"


def _number(f: StoredFinding) -> str:
    return f"#{f.index + 1}"


def verdicts(findings: list[StoredFinding]) -> str:
    lines = [
        f"{_number(f)}: {f.check.verdict} ({f.check.reason})"
        + (f"; a better proof frame is at {clock(f.check.moved_proof.t)}" if f.check.moved_proof else "")
        for f in findings
        if f.check is not None
    ]
    return "\n".join(lines) or "No finding was checked."


class ChatTools:
    """The analysis agent's toolbox in a continued conversation: timeline, look and grab work; the recording tools
    are refused, so the run's findings, sections and reports never change."""

    def __init__(self, inner: AnalysisTools, tools: list[dict]):
        self.inner, self.tools = inner, tools

    def run(self, name: str, args: dict) -> str | list[dict]:
        if name in RECORDING_TOOLS:
            raise ValueError(
                f"{name} is off in this conversation: the analysis is finished, and its findings, sections and "
                "reports stay as they are."
            )
        return self.inner.run(name, args)

    def unfinished(self) -> str | None:
        return None


class FreshTools:
    """Read-only tools for a fresh conversation: the run's findings and reports, plus timeline, look and grab."""

    def __init__(self, inner: AnalysisTools, findings: list[StoredFinding], reports: dict[str, str]):
        self.inner, self.findings_, self.reports_ = inner, findings, reports
        self.tools = [t for t in inner.tools if t["name"] in READING_TOOLS] + [FINDINGS_TOOL, REPORTS_TOOL]

    def run(self, name: str, args: dict) -> str | list[dict]:
        if name == "findings":
            chosen = [f for f in self.findings_ if args["role"] in ("all", f.role)]
            return "\n".join(f"{_number(f)} {f.model_dump_json(exclude={'index'})}" for f in chosen) or "None."
        if name == "reports":
            return self.reports_.get(args["role"], f"The analysis wrote no report for {args['role']}.")
        if name in READING_TOOLS:
            return self.inner.run(name, args)
        raise ValueError(f"no tool {name!r}")

    def unfinished(self) -> str | None:
        return None


@dataclass
class Chat:
    db: Any  # gameplay_db.Database
    objects: ObjectStore
    settings: Any  # gameplay_core.settings.Settings
    checkpointer: Any  # LangGraph's Postgres checkpointer in the API; one thread per conversation
    video_path: Callable[[Video], Path]  # a local copy of the recording, for look and grab
    client: Any = None  # a fake in tests; the real client is built on first use (reads ANTHROPIC_API_KEY)
    busy: set[str] = field(default_factory=set)  # conversations answering a question (one API process)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def start(self, job_id: str) -> Conversation:
        """A continued conversation keeps its own copy of the saved analysis conversation: a rerun of the analysis
        saves over it, and the conversation must go on with the prefix it started from."""
        source = conversation_prefix(job_id)
        saved = load_conversation(self.objects, source)
        if not continuable(saved):
            return self.db.add_conversation(job_id, ChatMode.fresh, start=0)
        conv = self.db.add_conversation(job_id, ChatMode.continued, start=len(saved.messages))  # type: ignore[union-attr]
        copy_conversation(self.objects, source, _own(conv.id))
        return conv

    def ask(self, conversation_id: str, question: str, on_event: Callable[[ChatEvent], None]) -> None:
        """Answers one question, sending events as they happen: text (the answer as it streams), tool (each tool
        call as it ends), then done."""
        conv = self._conversation(conversation_id)
        with self._lock:
            if conv.id in self.busy:
                raise ChatBusy(conv.id)
            self.busy.add(conv.id)
        try:
            self._ask(conv, question, on_event)
        finally:
            self.busy.discard(conv.id)

    def _ask(self, conv: Conversation, question: str, on_event: Callable[[ChatEvent], None]) -> None:
        self.db.set_conversation_title(conv.id, question)

        def tool_call(call: ToolCall) -> None:
            self.db.record_chat_tool_call(conv.id, call)
            on_event(ToolEvent(**call.model_dump()))

        agent, seed, rules = self._agent(conv, on_text=lambda t: on_event(TextEvent(text=t)), on_tool=tool_call)
        new: list[dict] = [{"role": "user", "content": question}]
        if not agent.history(conv.id):
            new.append({"role": "system", "content": rules})  # the chat's rules, once, after the first question
        status = agent.turn(conv.id, new, seed=seed)
        on_event(DoneEvent(status=status, cost_usd=self._conversation(conv.id).cost_usd))

    def messages(self, conversation_id: str) -> list[ChatMessage]:
        """The conversation's own messages from its thread, from its start on, without the rules."""
        conv = self._conversation(conversation_id)
        agent, _, _ = self._agent(conv)
        out: list[ChatMessage] = []
        for m in agent.history(conv.id)[conv.start :]:
            if m["role"] == "system":
                continue
            if isinstance(m["content"], str):
                out.append(ChatMessage(role=m["role"], text=m["content"]))
                continue
            blocks = m["content"]
            if m["role"] == "assistant":
                out.append(
                    ChatMessage(
                        role="assistant",
                        text="".join(b["text"] for b in blocks if b["type"] == "text"),
                        tool_calls=[
                            ChatToolUse(**{k: b[k] for k in ("id", "name", "input")})
                            for b in blocks
                            if b["type"] == "tool_use"
                        ],
                    )
                )
                continue
            for b in blocks:
                if b["type"] == "tool_result":
                    text = "\n".join(c["text"] for c in b["content"] if c.get("type") == "text")
                    out.append(
                        ChatMessage(role="tool", text=text, tool_use_id=b["tool_use_id"], is_error=b["is_error"])
                    )
        return out

    def _conversation(self, conversation_id: str) -> Conversation:
        conv = self.db.conversation(conversation_id)
        if conv is None:
            raise KeyError(conversation_id)
        return conv

    def _agent(
        self,
        conv: Conversation,
        on_text: Callable[[str], None] | None = None,
        on_tool: Callable[[ToolCall], None] | None = None,
    ) -> tuple[Agent, list[dict], str]:
        """The conversation's agent, the messages its thread starts from, and its rules message."""
        s, job = self.settings, self.db.job(conv.job_id)
        video = self.db.video(job.video_id)
        sections = self.db.sections(conv.job_id)
        inner = AnalysisTools(
            self.objects,
            video,
            lambda: self.video_path(video),
            self.db.frames(conv.job_id),
            [x for x in sections if x.source == SectionSource.first_pass],
            s.look_resolution,
            default=[f.t for f in self.db.default_frames(conv.job_id)],
        )
        inner.relabels = [x for x in sections if x.source == SectionSource.agent]
        findings = self.db.findings(conv.job_id)
        common: dict[str, Any] = dict(
            images=StoredImages(
                self.objects,
                read=[_own(conv.id), conversation_prefix(conv.job_id)],
                write=_own(conv.id),
            ),
            checkpointer=self.checkpointer,
            on_text=on_text,
        )
        budget = s.chat_budget_usd if s.chat_budget_usd is not None else math.inf
        record = lambda u: self.db.record_chat_model_call(conv.id, u)  # noqa: E731
        if conv.mode == ChatMode.continued:
            saved = load_conversation(self.objects, _own(conv.id))
            if saved is None:
                raise RuntimeError(f"conversation {conv.id} has lost its copy of the analysis conversation")
            config = AgentConfig(saved.model, saved.effort, budget)
            agent = Agent(
                self.client or anthropic_client(),
                config,
                "",
                ChatTools(inner, saved.tools),
                record,
                on_tool_call=on_tool,
                system_blocks=saved.system,
                **common,
            )
            return agent, saved.messages, _prompt("continued").format(verdicts=verdicts(findings))
        reports = {r.role: r.text for r in self.db.reports(conv.job_id)}
        config = AgentConfig(s.analysis_model, s.analysis_effort, budget)
        agent = Agent(
            self.client or anthropic_client(),
            config,
            system_prompt(s.look_resolution, default_set=bool(inner.default_frames)),
            FreshTools(inner, findings, reports),
            record,
            on_tool_call=on_tool,
            **common,
        )
        recording = f"{metadata(video)}\n\n{inner.intro()} Sections:\n{inner.timeline()}"
        return agent, [], f"{_prompt('fresh')}\n\n{recording}\n\nProof checks:\n{verdicts(findings)}"
