"""proof_check.stub: marks every finding not checkable and moves nothing. No model. It reports a sample grab and
verdict per finding, as the real check's tools take them, for the run page's activity feed."""

from gameplay_core.models import ProofCheck, ToolCall, Verdict
from gameplay_core.steps import ProofCheckInput, ProofCheckOutput, StepContext
from gameplay_core.stubs import paced
from gameplay_media.images import label
from gameplay_proof_check.claude import saved_verdict

REASON = "stub: no model was called"


class StubProofCheck:
    slot, name, version = "proof_check", "stub", "1"

    def run(self, ctx: StepContext, inputs: ProofCheckInput) -> ProofCheckOutput:
        findings = inputs.findings
        for i in paced(ctx, [f"Checking finding #{i + 1} (stub)" for i in range(len(findings))]):
            t = findings[i].proof.t
            ctx.record_tool_call(
                ToolCall(tool="grab", input={"t": t}, output=f"{label(t)} at full size (stub: no image)")
            )
            verdict = {"verdict": Verdict.not_checkable.value, "reason": REASON, "moved_t": None}
            ctx.record_tool_call(ToolCall(tool="verdict", input=verdict, output=saved_verdict(i)))
        return ProofCheckOutput(
            checks=[ProofCheck(finding=i, verdict=Verdict.not_checkable, reason=REASON) for i in range(len(findings))]
        )
