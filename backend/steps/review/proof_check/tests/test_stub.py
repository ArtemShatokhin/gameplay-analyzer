from gameplay_core.models import Finding, FrameKind, FrameRef, Verdict, Video
from gameplay_core.steps import ProofCheckInput
from gameplay_core.testing import fits_schema, run_contract, watched
from gameplay_proof_check.claude import VERDICT_TOOL
from gameplay_proof_check.stub import StubProofCheck

VIDEO = Video(id="v1", storage_key="k", filename="a.mp4", duration=90.0)
PROOF = FrameRef(video_id="v1", t=5.0, kind=FrameKind.settled)
FINDING = Finding(role="producer", item="other", summary="s", t_start=5, evidence="inferred", confidence=0, proof=PROOF)


def test_stub_marks_every_finding_not_checkable_and_moves_nothing():
    out = run_contract(StubProofCheck(), ProofCheckInput(video=VIDEO, frames=[PROOF], findings=[FINDING, FINDING]))
    assert [(c.finding, c.verdict, c.moved_proof) for c in out.checks] == [
        (i, Verdict.not_checkable, None) for i in (0, 1)
    ]


def test_stub_writes_a_grab_and_a_verdict_per_finding_as_the_real_tools_take_them():
    ctx, calls, progress = watched()
    run_contract(StubProofCheck(), ProofCheckInput(video=VIDEO, frames=[PROOF], findings=[FINDING, FINDING]), ctx)
    assert [c.tool for c in calls] == ["grab", "verdict"] * 2
    assert calls[0].input == {"t": 5.0} and all(fits_schema(VERDICT_TOOL["input_schema"], c.input) for c in calls[1::2])
    assert [(p.done, p.total) for p in progress] == [(0, 2), (1, 2)]
    assert [c.output for c in calls[1::2]] == [f"Saved the verdict on finding #{n}." for n in (1, 2)]
