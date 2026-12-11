"""analysis.sonnet: one Claude Sonnet 5.5 agent reads the prepared recording and writes findings and a report for each
of the five roles, on the shared loop in `gameplay-agent-kit`.

The prompt never names the game; the first message gives the video's metadata instead (file name, length, size, frame
rate, codec). The system prompt is the same for every video, so its cache serves every job.
"""

from collections.abc import Callable, Sequence
from importlib.resources import files
from pathlib import Path
from typing import Any

from gameplay_agent_kit.calls import anthropic_client
from gameplay_agent_kit.frames import GRAB_TOOL, FrameTools, look_tool, metadata
from gameplay_agent_kit.loop import BUDGET, Agent, AgentConfig
from gameplay_agent_kit.saved import save_conversation
from gameplay_core.models import Finding, FrameRef, Report, Section, SectionSource, Video
from gameplay_core.protocols import ObjectStore
from gameplay_core.roles import FINDING_RULES, ROLES, SECTION_TYPES, checklist_text, finding_schema
from gameplay_core.steps import AnalysisInput, AnalysisOutput, BudgetExceeded, StepContext
from gameplay_media.images import clock

ALL_ITEMS = list(dict.fromkeys(k for r in ROLES.values() for k in r.items))


def _strict(tool: dict) -> dict:
    return {**tool, "strict": True}


def _object(props: dict, required: list[str]) -> dict:
    return {"type": "object", "properties": props, "required": required, "additionalProperties": False}


NUM, STR = {"type": "number"}, {"type": "string"}
ROLE = {"type": "string", "enum": list(ROLES)}
# relabel_section's type is an enum of the section types, because a Section of any other type is refused.
TOOLS = [
    _strict(
        {
            "name": "timeline",
            "description": "The sections as they stand now (the first pass with your changes), with the number of key "
            "frames in each.",
            "input_schema": _object({}, []),
        }
    ),
    look_tool(70),  # replaced in AnalysisTools by the settings' floor; listed here for the tool order
    GRAB_TOOL,
    _strict(
        {
            "name": "relabel_section",
            "description": "Give the time range start-end (seconds) a new section type, with your reason. The first "
            "pass's sections are kept in the database beside yours.",
            "input_schema": _object(
                {"start": NUM, "end": NUM, "type": {"type": "string", "enum": list(SECTION_TYPES)}, "reason": STR},
                ["start", "end", "type", "reason"],
            ),
        }
    ),
    _strict(
        {
            "name": "record_findings",
            "description": "Save findings for one role, as soon as you have seen what they are about. The same fact "
            "can be saved for several roles.",
            "input_schema": _object(
                {"role": ROLE, "findings": {"type": "array", "items": finding_schema(ALL_ITEMS)}}, ["role", "findings"]
            ),
        }
    ),
    _strict(
        {
            "name": "update_finding",
            "description": "Replace finding #number (as numbered in record_findings' result) with a corrected "
            "version, when later footage shows it was wrong or incomplete. Its role stays the same.",
            "input_schema": _object(
                {"number": {"type": "integer"}, "finding": finding_schema(ALL_ITEMS)}, ["number", "finding"]
            ),
        }
    ),
    _strict(
        {
            "name": "write_report",
            "description": "Save the finished report for one role (Markdown).",
            "input_schema": _object({"role": ROLE, "text": STR}, ["role", "text"]),
        }
    ),
]


def conversation_prefix(job_id: str) -> str:
    """Where a job's analysis conversation and its images are saved, for the chat to continue it."""
    return f"jobs/{job_id}/analysis"


# What look shows, without and with a default set.
KEY_FRAMES = (
    "- Key frames: the first and the settled frame of each scene, plus frames where something small changed (a "
    "tooltip, a popup, a counter). look(start, end) shows the key frames of a time range as sheets of small images; "
    "grab(t) shows any moment of the video at full size, for small text, prices and counters, or for a moment between "
    "key frames."
)
DEFAULT_KEY_FRAMES = (
    "- Key frames: the first and last frame of each section; the first and last frame of each short visit away from a "
    "screen and back (a popup, a shop visit, a panel) and the screen the player comes back to between two such "
    "visits; the first and last frame of each part found inside a section (a tutorial, a popup, a tooltip) and the "
    "frame just after each of its changes settles; and the first frame of every other scene. look(start, end) shows "
    "the key frames of a time range as sheets of small images. Every scene also has its first and settled frame, and "
    "every small change (a tooltip, a popup, a counter) its own frame: look(start, end, all_frames=true) adds those "
    "for a closer look at a time range. grab(t) shows any moment of the video at full size, for small text, prices "
    "and counters, or for a moment between key frames."
)
TIMELINE_ALL_FRAMES = (
    "The sections as they stand now (the first pass with your changes), with the number of key frames in each and how "
    "many more look(all_frames=true) would add."
)


def system_prompt(resolution: int, default_set: bool = False) -> str:
    template = files("gameplay_analysis").joinpath("prompts/system.md").read_text(encoding="utf-8").strip()
    return template.format(
        key_frames=DEFAULT_KEY_FRAMES if default_set else KEY_FRAMES,
        resolution=resolution,
        roles="\n\n".join(checklist_text(r) for r in ROLES),
        finding_rules=FINDING_RULES,
        types="\n".join(f"- {k}: {v}" for k, v in SECTION_TYPES.items()),
    )


class AnalysisTools(FrameTools):
    """The agent's tools over one video: look and grab from the kit, plus the timeline and what the agent records."""

    def __init__(
        self,
        objects: ObjectStore,
        video: Video,
        video_path: Callable[[], Path],
        frames: list[FrameRef],
        first_pass: list[Section],
        floor: int,
        default: Sequence[float] = (),
    ):
        super().__init__(objects, video, video_path, frames, floor, default)
        self.tools = [self._tool(t) for t in TOOLS]
        self.first_pass = sorted(first_pass, key=lambda s: s.start)
        self.relabels: list[Section] = []
        self.findings: list[Finding] = []
        self.reports: dict[str, Report] = {}

    def _tool(self, tool: dict) -> dict:
        """TOOLS with the settings' look floor, and all_frames when there is a default set."""
        if tool["name"] == "look":
            return look_tool(self.floor, all_frames=bool(self.default_frames))
        if tool["name"] == "timeline" and self.default_frames:
            return {**tool, "description": TIMELINE_ALL_FRAMES}
        return tool

    def intro(self) -> str:
        """The first message's line about the frames."""
        if not self.default_frames:
            return f"The recording runs {clock(self.end)} and has {len(self.frames)} key frames."
        return (
            f"The recording runs {clock(self.end)} and has {len(self.default_frames)} key frames, "
            f"{len(self.other_frames)} more with look(all_frames=true)."
        )

    def run(self, name: str, args: dict) -> str | list[dict]:
        if name not in {t["name"] for t in self.tools}:
            raise ValueError(f"no tool {name!r}")
        return getattr(self, name)(**args)

    def unfinished(self) -> str | None:
        missing = [r for r in ROLES if r not in self.reports]
        return f"Reports still missing for: {', '.join(missing)}." if missing else None

    def sections(self) -> list[tuple[float, float, str]]:
        """The first pass with the agent's relabels laid over it, in the order they were made."""
        segs = [(s.start, s.end, s.type) for s in self.first_pass]
        for r in self.relabels:
            new = []
            for a, b, kind in segs:
                if b <= r.start or a >= r.end:
                    new.append((a, b, kind))
                    continue
                if a < r.start:
                    new.append((a, r.start, kind))
                if b > r.end:
                    new.append((r.end, b, kind))
            segs = sorted([*new, (r.start, r.end, r.type)])
        return segs

    def timeline(self) -> str:
        lines = []
        for i, (s, e, kind) in enumerate(self.sections(), 1):
            if s >= self.end:
                break
            shown = self.default_frames or self.frames
            n = sum(s <= f.t < e for f in shown)
            more = sum(s <= f.t < e for f in self.other_frames) if self.default_frames else None
            extra = f", {more} more with all_frames" if more is not None else ""
            lines.append(f"{i}. {clock(s)}-{clock(min(e, self.end))} {kind}, {n} key frames{extra}")
        return "\n".join(lines)

    def relabel_section(self, start: float, end: float, type: str, reason: str) -> str:
        was = sorted({kind for s, e, kind in self.sections() if s < end and e > start})
        section = Section(
            video_id=self.video.id, start=start, end=end, type=type, source=SectionSource.agent, reason=reason
        )
        self.relabels.append(section)
        return f"{clock(start)}-{clock(end)} is now {type} (was {', '.join(was)})."

    def _build(self, role: str, findings: list[dict]) -> list[Finding]:
        """Findings as the model wrote them, checked (items on the role's checklist, proof times inside the video)
        and given their proof frames."""
        bad = [f["item"] for f in findings if f["item"] not in ROLES[role].items]
        if bad:
            raise ValueError(f"items {bad} are not on the {role} checklist: {list(ROLES[role].items)}")
        out_of_range = [f["proof_t"] for f in findings if not 0 <= f["proof_t"] <= self.end]
        if out_of_range:
            raise ValueError(f"proof_t {out_of_range} must be between 0 and {self.end:.1f} s")
        return [
            Finding(role=role, **{k: v for k, v in f.items() if k != "proof_t"}, proof=self.ref(f["proof_t"]))
            for f in findings
        ]

    def _seen(self, finding: dict) -> bool:
        """Whether the proof time is a frame shown to the agent in this run, by look or grab."""
        return round(finding["proof_t"], 2) in self.shown

    def record_findings(self, role: str, findings: list[dict]) -> str:
        """Findings whose proof frame the agent has never been shown are not saved: it is sent to look at that moment
        first (in one full-hour run a warning that saved them anyway was ignored)."""
        built = self._build(role, findings)
        saved = [b for b, f in zip(built, findings, strict=True) if self._seen(f)]
        first = len(self.findings) + 1
        self.findings += saved
        numbers = ": " + ", ".join(f"#{n}" for n in range(first, first + len(saved))) if saved else ""
        out = f"Saved {len(saved)} findings for {role}{numbers}."
        held = [f'{f["proof_t"]} ("{f["summary"]}")' for f in findings if not self._seen(f)]
        if held:
            out += (
                f" Not saved, because you have not looked at their proof times: {', '.join(held)}. Look at the "
                "recording around those times first, then record them with a proof frame you have seen."
            )
        return out

    def update_finding(self, number: int, finding: dict) -> str:
        if not 1 <= number <= len(self.findings):
            raise ValueError(f"there is no finding #{number}; {len(self.findings)} have been recorded")
        built = self._build(self.findings[number - 1].role, [finding])[0]
        if not self._seen(finding):
            return (
                f"Finding #{number} is not updated, because you have not looked at its proof time "
                f"{finding['proof_t']}. Look at the recording around it first, then update it with a proof frame you "
                "have seen."
            )
        self.findings[number - 1] = built
        return f"Updated finding #{number}."

    def write_report(self, role: str, text: str) -> str:
        self.reports[role] = Report(role=role, text=text)
        return f"Saved the {role} report."

    def output(self) -> AnalysisOutput:
        reports = [self.reports[r] for r in ROLES if r in self.reports]
        return AnalysisOutput(findings=self.findings, reports=reports, sections=self.relabels)


class SonnetAnalysis:
    slot, name, version = "analysis", "sonnet", "1"

    def __init__(self, client: Any = None):
        self.client = client  # a fake in tests; the real client is built on first use (reads ANTHROPIC_API_KEY)

    def run(self, ctx: StepContext, inputs: AnalysisInput) -> AnalysisOutput:
        s, video = ctx.settings, inputs.video
        tools = AnalysisTools(
            ctx.store,
            video,
            lambda: ctx.video_path(video),
            inputs.frames,
            inputs.sections,
            s.look_resolution,
            default=[f.t for f in inputs.default_frames],
        )
        config = AgentConfig(model=s.analysis_model, effort=s.analysis_effort, budget_usd=s.analysis_budget_usd)
        agent = Agent(
            self.client or anthropic_client(),
            config,
            system_prompt(s.look_resolution, default_set=bool(tools.default_frames)),
            tools,
            ctx.record_usage,
            on_tool_call=ctx.record_tool_call,
        )
        first = f"{metadata(video)}\n\n{tools.intro()} Sections now:\n{tools.timeline()}\n\nBegin."
        status = agent.run(first)
        save_conversation(ctx.store, conversation_prefix(ctx.job_id), agent)  # the chat continues it
        if status == BUDGET:
            raise BudgetExceeded(
                f"spent ${agent.spent:.2f} of ${config.budget_usd:.2f}; kept {len(tools.findings)} findings and "
                f"{len(tools.reports)} reports",
                output=tools.output(),
            )
        return tools.output()
