"""analysis.stub: one placeholder finding per role, proved by a key frame, and one placeholder report per role. No
model is called; the text says so, so a stub result is never mistaken for an analysis. For the run page's activity
feed it reports one sample call of each analysis tool, with inputs as the real tools take them (one of them an
error, as when the agent asks for a finding that does not exist), built from this run's frames and sections; its
relabel is stored, as the agent's are."""

from gameplay_core.models import Evidence, Finding, Report, Section, SectionSource, ToolCall
from gameplay_core.roles import ROLES
from gameplay_core.steps import AnalysisInput, AnalysisOutput, StepContext
from gameplay_core.stubs import paced
from gameplay_media.images import clock, label

STUB = "(stub: no model was called)"


class StubAnalysis:
    slot, name, version = "analysis", "stub", "1"

    def run(self, ctx: StepContext, inputs: AnalysisInput) -> AnalysisOutput:
        frames = sorted(inputs.frames, key=lambda f: f.t)
        if not frames:
            raise ValueError("no key frames to prove findings with; sampling returned none")
        findings, reports = [], []
        for i, (key, role) in enumerate(ROLES.items()):
            proof = frames[i * len(frames) // len(ROLES)]
            findings.append(
                Finding(
                    role=key,
                    item="other",
                    summary=f"Stub finding for the {role.title}: no model was called.",
                    t_start=proof.t,
                    evidence=Evidence.inferred,
                    confidence=0,
                    proof=proof,
                )
            )
            reports.append(
                Report(
                    role=key, text=f"Stub report for the {role.title}. No model was called; the real report goes here."
                )
            )
        calls, relabel = _sample_calls(inputs, findings[0], reports[0])
        for i in paced(ctx, [f"{c.tool} {STUB}" for c in calls]):
            ctx.record_tool_call(calls[i])
        return AnalysisOutput(findings=findings, reports=reports, sections=[relabel])


def _sample_calls(inputs: AnalysisInput, finding: Finding, report: Report) -> tuple[list[ToolCall], Section]:
    """The sample calls, and the relabel the relabel_section call makes (stored like the agent's, so the feed and
    the sections agree)."""
    duration = inputs.video.duration or max(f.t for f in inputs.frames)
    spans = [(s.start, s.end, s.type) for s in inputs.sections] or [(0.0, duration, "gameplay")]
    start, end, kind = spans[0]
    shown = [f for f in inputs.frames if start <= f.t <= end]
    t = finding.proof.t
    as_recorded = {
        "item": finding.item,
        "summary": finding.summary,
        "t_start": finding.t_start,
        "t_end": None,
        "level": None,
        "fields": [],
        "evidence": finding.evidence.value,
        "confidence": finding.confidence,
        "proof_t": t,
        "note": None,
    }
    timeline = "\n".join(
        f"{i}. {clock(s)}-{clock(e)} {k}, {sum(s <= f.t < e for f in inputs.frames)} key frames"
        for i, (s, e, k) in enumerate(spans, 1)
    )
    relabel = Section(
        video_id=inputs.video.id,
        start=start,
        end=end,
        type="loading" if kind != "loading" else "menu",
        source=SectionSource.agent,
        reason=f"A progress bar fills the screen. {STUB}",
    )
    return [
        ToolCall(tool="timeline", input={}, output=timeline),
        ToolCall(
            tool="look",
            input={"start": start, "end": end},
            output=f"{len(shown)} key frames from {clock(start)} to {clock(end)}, read left to right, top to bottom. "
            f"{STUB}",
        ),
        ToolCall(tool="grab", input={"t": t}, output=f"{label(t)} at full size {STUB}"),
        ToolCall(
            tool="relabel_section",
            input={"start": start, "end": end, "type": relabel.type, "reason": relabel.reason},
            output=f"{clock(start)}-{clock(end)} is now {relabel.type} (was {kind}).",
        ),
        ToolCall(
            tool="record_findings",
            input={"role": finding.role, "findings": [as_recorded]},
            output=f"Saved 1 findings for {finding.role}: #1.",
        ),
        ToolCall(
            tool="update_finding",
            input={"number": 9, "finding": as_recorded},
            output="Error: there is no finding #9; 1 have been recorded",
            is_error=True,
        ),
        ToolCall(
            tool="write_report",
            input={"role": report.role, "text": report.text},
            output=f"Saved the {report.role} report.",
        ),
    ], relabel
