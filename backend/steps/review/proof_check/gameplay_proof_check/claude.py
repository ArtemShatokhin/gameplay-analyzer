"""proof_check.claude: one short Claude conversation per finding checks whether the finding's proof frame shows what it
claims, and points to a frame that does when the claim is true but the frame misses the moment. The verdict rubric is
the one in evals/data/ftue_eval/proof_check_rubric.md, so verdicts compare with the reviewers' on the blind cards.

The model comes from settings (`proof_check_model`): Haiku 5.5 and Sonnet 5.5 are scored on the blind cards before one
is picked."""

from collections.abc import Callable
from importlib.resources import files
from pathlib import Path
from typing import Any

from gameplay_agent_kit.calls import anthropic_client
from gameplay_agent_kit.frames import GRAB_TOOL, FrameTools, look_tool, metadata
from gameplay_agent_kit.loop import BUDGET, Agent, AgentConfig
from gameplay_core.models import Finding, FrameRef, ProofCheck, Verdict, Video
from gameplay_core.protocols import ObjectStore
from gameplay_core.roles import ROLES
from gameplay_core.steps import BudgetExceeded, ProofCheckInput, ProofCheckOutput, StepContext
from gameplay_media.images import clock

VERDICT_TOOL = {
    "name": "verdict",
    "description": "Your verdict on the finding's proof frame. It ends the check.",
    "input_schema": {
        "type": "object",
        "properties": {
            "verdict": {"type": "string", "enum": [v.value for v in Verdict]},
            "reason": {"type": "string", "description": "What the proof frame shows, and why that gives this verdict."},
            "moved_t": {
                "anyOf": [{"type": "number"}, {"type": "null"}],
                "description": "Only when the claim is true but the proof frame misses the moment: the time (seconds) "
                "of a frame you have looked at that shows it. Otherwise null.",
            },
        },
        "required": ["verdict", "reason", "moved_t"],
        "additionalProperties": False,
    },
    "strict": True,
}


def system_prompt(resolution: int) -> str:
    template = files("gameplay_proof_check").joinpath("prompts/system.md").read_text(encoding="utf-8").strip()
    return template.format(resolution=resolution)


class CheckTools(FrameTools):
    """look and grab from the kit, and the verdict on finding number `index`."""

    def __init__(
        self,
        objects: ObjectStore,
        video: Video,
        video_path: Callable[[], Path],
        frames: list[FrameRef],
        floor: int,
        index: int,
    ):
        super().__init__(objects, video, video_path, frames, floor)
        self.tools = [look_tool(floor), GRAB_TOOL, VERDICT_TOOL]
        self.index = index
        self.check: ProofCheck | None = None

    def run(self, name: str, args: dict) -> str | list[dict]:
        if name not in {t["name"] for t in self.tools}:
            raise ValueError(f"no tool {name!r}")
        return getattr(self, name)(**args)

    def unfinished(self) -> str | None:
        return None if self.check else "Give your verdict with the verdict tool."

    def verdict(self, verdict: str, reason: str, moved_t: float | None) -> str:
        # The moved frame becomes the finding's proof in the UI, so it must be one the checker saw, not a guess.
        if moved_t is not None and round(moved_t, 2) not in self.shown:
            raise ValueError(f"moved_t {moved_t} is not a frame you have looked at; grab it first")
        moved = self.ref(moved_t) if moved_t is not None else None
        self.check = ProofCheck(finding=self.index, verdict=Verdict(verdict), reason=reason, moved_proof=moved)
        return saved_verdict(self.index)


def saved_verdict(index: int) -> str:
    """The verdict's reply. The check ends at the verdict, so the model never reads it; it names the finding for the
    run page's activity feed, where nothing else says which finding a verdict is on."""
    return f"Saved the verdict on finding #{index + 1}."


def describe(finding: Finding) -> str:
    """The finding as the blind cards showed it to the reviewers, with the checklist's words for its item."""
    role = ROLES[finding.role]
    when = clock(finding.t_start) + (f" to {clock(finding.t_end)}" if finding.t_end is not None else "")
    fields = "".join(f"\n  - {f.name}: {f.value}" for f in finding.fields)
    return (
        f"The finding, for the {role.title}:\n"
        f"- role / item: {finding.role} / {finding.item} ({role.items[finding.item]})\n"
        f"- time: {finding.t_start} to {finding.t_end} s ({when}); level: {finding.level}\n"
        f"- evidence: {finding.evidence}; confidence: {finding.confidence}\n"
        f"- summary: {finding.summary}\n"
        f"- fields:{fields or ' none'}\n"
        f"- proof frame: {finding.proof.t} s"
    )


class ClaudeProofCheck:
    slot, name, version = "proof_check", "claude", "1"

    def __init__(self, client: Any = None):
        self.client = client  # a fake in tests; the real client is built on first use (reads ANTHROPIC_API_KEY)

    def run(self, ctx: StepContext, inputs: ProofCheckInput) -> ProofCheckOutput:
        s, video = ctx.settings, inputs.video
        client = self.client or anthropic_client()
        system = system_prompt(s.look_resolution)
        checks: list[ProofCheck] = list(inputs.done)  # verdicts an earlier attempt saved before it failed
        checked = {c.finding for c in checks}
        spent = 0.0
        for i, finding in enumerate(inputs.findings):
            if i in checked:
                continue
            tools = CheckTools(
                ctx.store, video, lambda: ctx.video_path(video), inputs.frames, s.look_resolution, index=i
            )
            # The step's budget is shared by all its findings: each check gets what is left.
            config = AgentConfig(s.proof_check_model, s.proof_check_effort, s.proof_check_budget_usd - spent)
            agent = Agent(
                client, config, system, tools, ctx.record_usage, stop_when_done=True, on_tool_call=ctx.record_tool_call
            )
            first = [
                {"type": "text", "text": f"{metadata(video)}\n\n{describe(finding)}"},
                *tools.grab(finding.proof.t),
            ]
            status = agent.run(first)
            spent += agent.spent
            if status == BUDGET or tools.check is None:
                raise BudgetExceeded(
                    f"spent ${spent:.2f} of ${s.proof_check_budget_usd:.2f}; checked {len(checks)} of "
                    f"{len(inputs.findings)} findings",
                    output=ProofCheckOutput(checks=checks),
                )
            checks.append(tools.check)
            ctx.save_partial(ProofCheckOutput(checks=list(checks)))  # a later failure keeps this verdict
        return ProofCheckOutput(checks=checks)
