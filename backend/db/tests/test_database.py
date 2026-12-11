import pytest

from gameplay_core.models import (
    ChatMode,
    DefaultFrame,
    DefaultReason,
    FaultMode,
    Finding,
    FrameKind,
    FrameRef,
    JobSpec,
    JobStatus,
    ModelUsage,
    ProofCheck,
    Report,
    Section,
    SectionSource,
    Segment,
    StepProgress,
    StepStatus,
    ToolCall,
    Verdict,
    Video,
)
from gameplay_core.steps import (
    STUB,
    AnalysisOutput,
    DefaultSetOutput,
    FirstPassOutput,
    HeatmapOutput,
    IngestOutput,
    ProofCheckOutput,
    SamplingOutput,
    SegmentsOutput,
)
from gameplay_db import GameExists, JobNotReady, VideoBusy


def frame(t, kind=FrameKind.settled):
    return FrameRef(video_id="v1", t=t, kind=kind)


def finding(role, item, t):
    return Finding(
        role=role, item=item, summary=f"{item} at {t}", t_start=t, evidence="read", confidence=0.8, proof=frame(t)
    )


@pytest.fixture
def job(db):
    db.add_video(Video(id="v1", storage_key="videos/v1/source.mp4", filename="a.mp4"))
    return db.add_job(JobSpec(video_id="v1", plugins={"ingest": "pyav"}, fail_steps={"heatmap": FaultMode.once}))


def test_a_new_job_is_queued_with_its_spec(db, job):
    j = db.job(job)
    assert (j.status, j.video_id, j.plugins, j.fail_steps) == (
        JobStatus.queued,
        "v1",
        {"ingest": "pyav"},
        {"heatmap": FaultMode.once},
    )
    assert db.job_spec(job) == JobSpec(video_id="v1", plugins={"ingest": "pyav"}, fail_steps={"heatmap": "once"})
    assert [x.id for x in db.jobs()] == [job]


def test_jobs_are_listed_newest_first(db, job):
    second = db.add_job(JobSpec(video_id="v1"))
    assert [x.id for x in db.jobs()] == [second, job]


def test_jobs_created_back_to_back_keep_their_order(db, job):
    """Windows' clock moves in steps of about 0.5 ms: equal times would sort by the random job ids."""
    made = [job] + [db.add_job(JobSpec(video_id="v1")) for _ in range(30)]
    assert [x.id for x in db.jobs()] == made[::-1]
    assert db.recordings()[0].latest_run.id == made[-1]


def test_step_runs_record_attempts_errors_tokens_and_cost(db, job):
    first = db.step_started(job, "first_pass", "stub", "1", 1)
    db.step_failed(first, "InjectedFailure: boom")
    second = db.step_started(job, "first_pass", "stub", "1", 2)
    db.record_model_call(second, ModelUsage(model="m", input_tokens=100, output_tokens=10, cost_usd=0.25))
    assert db.job(job).steps[1].cost_usd == pytest.approx(0.25)  # the cost shows while the step runs
    db.record_model_call(second, ModelUsage(model="m", input_tokens=50, output_tokens=5, cost_usd=0.5))
    db.step_succeeded(second)
    assert db.attempts(job, "first_pass") == 2 and db.attempts(job, "ingest") == 0
    runs = db.job(job).steps
    assert [(r.attempt, r.status, r.error) for r in runs] == [
        (1, StepStatus.failed, "InjectedFailure: boom"),
        (2, StepStatus.succeeded, None),
    ]
    assert runs[1].cost_usd == pytest.approx(0.75) and runs[1].finished_at is not None
    assert [c.input_tokens for c in db.model_calls(second)] == [100, 50]


def test_outputs_land_in_their_tables(db, job):
    db.save_output(
        job, "ingest", IngestOutput(video=Video(id="v1", storage_key="k", filename="a.mp4", duration=90, fps=30))
    )
    db.save_output(job, "sampling", SamplingOutput(frames=[frame(5), frame(40)]))
    db.save_output(
        job,
        "first_pass",
        FirstPassOutput(
            sections=[
                Section(video_id="v1", start=0, end=45, type="menu", source=SectionSource.first_pass),
                Section(video_id="v1", start=45, end=90, type="gameplay", source=SectionSource.first_pass),
            ]
        ),
    )
    db.save_output(job, "heatmap", HeatmapOutput(frames=[frame(20, FrameKind.heatmap)]))
    db.save_output(
        job,
        "analysis",
        AnalysisOutput(
            findings=[finding("producer", "other", 5), finding("game_designer", "unlock", 40)],
            reports=[Report(role="producer", text="r")],
            sections=[Section(video_id="v1", start=40, end=45, type="ad", source=SectionSource.agent, reason="why")],
        ),
    )
    assert db.video("v1").duration == 90 and db.video("v1").storage_key == "videos/v1/source.mp4"
    assert [(f.t, f.kind) for f in db.frames(job)] == [(5, "settled"), (20, "heatmap"), (40, "settled")]
    assert [(s.type, s.source) for s in db.sections(job)] == [
        ("menu", "first_pass"),
        ("gameplay", "first_pass"),
        ("ad", "agent"),
    ]
    assert [f.item for f in db.findings(job)] == ["other", "unlock"]
    assert [f.item for f in db.findings(job, role="game_designer")] == ["unlock"]
    assert db.findings(job, role="producer", item="unlock") == []
    assert [r.text for r in db.reports(job)] == ["r"]


def test_a_proof_check_is_added_next_to_the_finding_and_keeps_its_proof(db, job):
    db.save_output(
        job,
        "analysis",
        AnalysisOutput(findings=[finding("producer", "other", 5), finding("producer", "other", 9)], reports=[]),
    )
    db.save_output(
        job,
        "proof_check",
        ProofCheckOutput(
            checks=[
                ProofCheck(finding=1, verdict=Verdict.partly, reason="later", moved_proof=frame(11, FrameKind.grab))
            ]
        ),
    )
    first, second = db.findings(job)
    assert first.check is None
    assert (second.proof.t, second.check.verdict, second.check.moved_proof.t) == (9, "partly", 11)


def test_the_checks_saved_so_far_and_a_slot_s_last_status_are_read_back(db, job):
    assert db.last_status(job, "proof_check") is None and db.checks(job) == []
    db.save_output(
        job, "analysis", AnalysisOutput(findings=[finding("producer", "other", t) for t in (5, 9)], reports=[])
    )
    db.save_output(
        job,
        "proof_check",
        ProofCheckOutput(checks=[ProofCheck(finding=1, verdict=Verdict.wrong, reason="no", moved_proof=frame(11))]),
    )
    db.step_failed(db.step_started(job, "proof_check", "claude", "1", 1), "BadRequestError: credit")
    assert db.last_status(job, "proof_check") == StepStatus.failed
    assert db.checks(job) == [ProofCheck(finding=1, verdict=Verdict.wrong, reason="no", moved_proof=frame(11))]
    db.step_succeeded(db.step_started(job, "proof_check", "claude", "1", 2))
    assert db.last_status(job, "proof_check") == StepStatus.succeeded


def test_a_findings_note_is_stored(db, job):
    noted = finding("producer", "other", 5).model_copy(update={"note": "timer partly hidden"})
    db.save_output(job, "analysis", AnalysisOutput(findings=[noted, finding("producer", "other", 9)], reports=[]))
    assert [f.note for f in db.findings(job)] == ["timer partly hidden", None]


def test_saving_a_slot_again_replaces_that_slots_earlier_output(db, job):
    db.save_output(job, "analysis", AnalysisOutput(findings=[finding("producer", "other", 5)], reports=[]))
    db.save_output(job, "analysis", AnalysisOutput(findings=[finding("producer", "other", 7)], reports=[]))
    assert [f.proof.t for f in db.findings(job)] == [7]


def test_retry_and_rerun_only_write_a_request(db, job):
    with pytest.raises(JobNotReady):
        db.request_retry(job)  # still queued
    db.claim("w1")
    db.finish(job, JobStatus.failed, "InjectedFailure: boom")
    assert db.job(job).error == "InjectedFailure: boom"
    db.request_retry(job)
    j = db.job(job)
    assert (j.status, j.rerun_from, j.error, j.fail_steps) == (JobStatus.queued, None, None, {"heatmap": "once"})
    db.claim("w1")
    db.finish(job, JobStatus.succeeded)
    with pytest.raises(JobNotReady):
        db.request_retry(job)  # nothing failed
    db.request_rerun(job, "analysis")
    assert (db.job(job).status, db.job(job).rerun_from) == (JobStatus.queued, "analysis")


def test_a_run_stopped_by_its_budget_can_be_retried_like_a_failed_one(db, job):
    db.claim("w1")
    db.finish(job, JobStatus.budget, "BudgetExceeded: spent $20.10 of $20.00")
    db.request_retry(job)  # the Retry button always retries, whatever stopped the run
    j = db.job(job)
    assert (j.status, j.rerun_from, j.error) == (JobStatus.queued, None, None)


def test_claim_takes_the_oldest_queued_job_and_marks_it_running(db, job):
    later = db.add_job(JobSpec(video_id="v1"))
    claimed = db.claim("worker-a")
    assert claimed.id == job and claimed.status == JobStatus.running and claimed.worker_id == "worker-a"
    assert db.claim("worker-b").id == later
    assert db.claim("worker-c") is None


def test_plugins_are_what_the_workers_registered(db):
    db.register_plugins({"ingest": ["pyav", "stub"], "sampling": ["stub"]})
    db.register_plugins({"ingest": ["stub"]})
    assert db.plugins() == {"ingest": ["pyav", "stub"], "sampling": ["stub"]}


def test_a_retry_can_replace_the_fault_injection(db, job):
    db.claim("w1")
    db.finish(job, JobStatus.failed, "InjectedFailure: boom")
    db.request_retry(job, fail_steps={})
    assert db.job_spec(job).fail_steps == {}


# games and recordings


def test_games_are_created_listed_by_name_and_found_by_part_of_their_name(db):
    pf, coc = db.add_game("Pixel Flow"), db.add_game("Clash of Clans")
    assert [g.name for g in db.games()] == ["Clash of Clans", "Pixel Flow"]
    assert [g.id for g in db.games("flow")] == [pf.id]
    assert db.game(coc.id).name == "Clash of Clans" and db.game("nope") is None


def test_a_game_name_is_taken_whatever_its_case(db):
    db.add_game("Pixel Flow")
    with pytest.raises(GameExists):
        db.add_game("pixel flow")


def test_a_game_counts_its_recordings_and_those_with_a_finished_analysis(db):
    g = db.add_game("Pixel Flow")
    for vid in ("v1", "v2", "v3"):
        db.add_video(Video(id=vid, storage_key=f"videos/{vid}/source.mp4", filename=f"{vid}.mp4", game_id=g.id))
    db.add_video(Video(id="other", storage_key="videos/other/source.mp4", filename="other.mp4"))
    done, failed = db.add_job(JobSpec(video_id="v1")), db.add_job(JobSpec(video_id="v2"))
    db.finish(done, JobStatus.succeeded)
    db.finish(failed, JobStatus.failed)
    assert (db.games()[0].recordings, db.games()[0].analysed) == (3, 1)


def test_a_recording_shows_its_latest_run_with_the_run_s_cost(db):
    g = db.add_game("Pixel Flow")
    db.add_video(Video(id="v1", storage_key="videos/v1/source.mp4", filename="a.mp4", game_id=g.id))
    db.add_video(Video(id="v2", storage_key="videos/v2/source.mp4", filename="b.mp4", game_id=g.id))
    db.add_video(Video(id="v3", storage_key="videos/v3/source.mp4", filename="c.mp4"))
    db.add_job(JobSpec(video_id="v1"))
    latest = db.add_job(JobSpec(video_id="v1"))
    run = db.step_started(latest, "analysis", "sonnet", "1", 1)
    db.record_model_call(run, ModelUsage(model="m", cost_usd=1.25))
    db.record_model_call(run, ModelUsage(model="m", cost_usd=0.25))
    db.step_succeeded(run)
    recs = {r.id: r for r in db.recordings(game_id=g.id)}
    assert set(recs) == {"v1", "v2"}
    assert (recs["v1"].latest_run.id, recs["v1"].latest_run.cost_usd) == (latest, 1.5)
    assert recs["v2"].latest_run is None
    assert {r.id for r in db.recordings()} == {"v1", "v2", "v3"}


def test_a_video_can_be_given_a_game_and_a_game_an_icon(db, job):
    g = db.add_game("Pixel Flow")
    db.set_video_game("v1", g.id)
    db.set_game_icon(g.id, "games/x/icon.png")
    assert db.video("v1").game_id == g.id and db.game(g.id).icon_key == "games/x/icon.png"


# a run while it runs, and its costs


def test_a_step_s_progress_shows_on_its_run(db, job):
    run = db.step_started(job, "sampling", "pyav", "1", 1)
    db.set_progress(run, StepProgress(message="Decoding", done=30, total=60))
    db.set_progress(run, StepProgress(message="Decoding", done=45, total=60))
    assert db.job(job).steps[0].progress == StepProgress(message="Decoding", done=45, total=60)


def test_tool_calls_are_the_run_s_activity_in_order_and_after_a_given_one(db, job):
    analysis = db.step_started(job, "analysis", "sonnet", "1", 1)
    db.record_tool_call(analysis, ToolCall(tool="look", input={"start": 0.0, "end": 9.5}, output="12 frames"))
    db.record_tool_call(analysis, ToolCall(tool="grab", input={"t": 99.0}, output="Error: past the end", is_error=True))
    check = db.step_started(job, "proof_check", "claude", "1", 1)
    db.record_tool_call(check, ToolCall(tool="verdict", input={"verdict": "supported"}, output="ok"))
    acts = db.activity(job)
    assert [(a.slot, a.tool, a.is_error) for a in acts] == [
        ("analysis", "look", False),
        ("analysis", "grab", True),
        ("proof_check", "verdict", False),
    ]
    assert acts[0].input == {"start": 0.0, "end": 9.5} and acts[0].step_run_id == analysis
    assert [a.tool for a in db.activity(job, after=acts[1].id)] == ["verdict"]


def test_frames_carry_the_step_that_found_them_and_filter_by_it(db, job):
    db.save_output(job, "sampling", SamplingOutput(frames=[frame(5), frame(40)]))
    db.save_output(job, "heatmap", HeatmapOutput(frames=[frame(20, FrameKind.heatmap)]))
    assert [(f.t, f.slot) for f in db.frames(job)] == [(5, "sampling"), (20, "heatmap"), (40, "sampling")]
    assert [f.t for f in db.frames(job, slot="heatmap")] == [20]


def test_segments_and_default_frames_are_kept_per_run_and_replaced_on_a_rerun(db, job):
    seg = Segment(video_id="v1", start=2.0, end=5.0, kinds=["tutorial", "dialog"], burst_ends=[2.5, 5.3])
    db.save_output(job, "segments", SegmentsOutput(segments=[seg]))
    db.save_output(job, "segments", SegmentsOutput(segments=[seg, seg.model_copy(update={"start": 9.0, "end": 9.5})]))
    assert [(s.start, s.end, s.kinds, s.burst_ends) for s in db.segments(job)] == [
        (2.0, 5.0, ["tutorial", "dialog"], [2.5, 5.3]),
        (9.0, 9.5, ["tutorial", "dialog"], [2.5, 5.3]),
    ]
    reasons = [DefaultReason.section_edge, DefaultReason.return_trip]
    frames = [DefaultFrame(video_id="v1", t=t, reasons=reasons) for t in (7.0, 1.0)]
    db.save_output(job, "default_set", DefaultSetOutput(default_frames=frames))
    assert [(f.t, f.reasons) for f in db.default_frames(job)] == [(1.0, reasons), (7.0, reasons)]


def test_the_cost_summary_gives_totals_cost_per_hour_of_video_and_each_run_s_steps_and_models(db):
    g = db.add_game("Pixel Flow")
    db.add_video(Video(id="v1", storage_key="videos/v1/source.mp4", filename="a.mp4", duration=1800, game_id=g.id))
    done = db.add_job(JobSpec(video_id="v1"))
    run = db.step_started(done, "first_pass", "gemini", "1", 1)
    db.record_model_call(run, ModelUsage(model="gemini-x", input_tokens=10, cost_usd=0.25))
    db.step_succeeded(run)
    run = db.step_started(done, "analysis", "sonnet", "1", 1)
    db.record_model_call(run, ModelUsage(model="claude-sonnet-5-5", input_tokens=100, output_tokens=7, cost_usd=1.0))
    db.record_model_call(run, ModelUsage(model="claude-sonnet-5-5", cache_read_input_tokens=50, cost_usd=0.5))
    db.step_succeeded(run)
    db.finish(done, JobStatus.succeeded)
    failed = db.add_job(JobSpec(video_id="v1"))
    run = db.step_started(failed, "analysis", "sonnet", "1", 1)
    db.record_model_call(run, ModelUsage(model="claude-sonnet-5-5", cost_usd=0.4))
    db.step_failed(run, "boom")
    db.finish(failed, JobStatus.failed)

    c = db.cost_summary()
    assert c.total_usd == pytest.approx(2.15)  # failed runs cost money too
    assert (c.hours, c.cost_per_hour_usd) == (0.5, pytest.approx(3.5))  # from succeeded runs only
    assert c.per_step == {"first_pass": pytest.approx(0.5), "analysis": pytest.approx(3.0)}
    assert [r.job_id for r in c.runs] == [failed, done]  # newest first
    r = c.runs[1]
    assert (r.game_name, r.filename, r.duration, r.status) == ("Pixel Flow", "a.mp4", 1800, JobStatus.succeeded)
    assert (r.cost_usd, r.cost_per_hour_usd) == (pytest.approx(1.75), pytest.approx(3.5))
    assert r.steps == {"first_pass": pytest.approx(0.25), "analysis": pytest.approx(1.5)}
    sonnet = next(m for m in r.models if m.model == "claude-sonnet-5-5")
    assert (sonnet.requests, sonnet.input_tokens, sonnet.output_tokens, sonnet.cache_read_input_tokens) == (
        2,
        100,
        7,
        50,
    )
    assert sonnet.cost_usd == pytest.approx(1.5)
    assert c.counted_runs == 1 and all(r.live for r in c.runs)


def test_a_run_with_any_stub_step_is_not_live_and_stays_out_of_the_cost_per_hour(db):
    """Every run is a live run; earlier stub runs would make the cost per hour read $0.00."""
    db.add_video(Video(id="v1", storage_key="videos/v1/source.mp4", filename="a.mp4", duration=3600))
    live = db.add_job(JobSpec(video_id="v1"))
    run = db.step_started(live, "analysis", "sonnet", "1", 1)
    db.record_model_call(run, ModelUsage(model="claude-sonnet-5-5", cost_usd=2.0))
    db.step_succeeded(run)
    db.finish(live, JobStatus.succeeded)
    stub = db.add_job(JobSpec(video_id="v1"))
    run = db.step_started(stub, "first_pass", "gemini", "1", 1)
    db.record_model_call(run, ModelUsage(model="gemini-x", cost_usd=0.1))
    db.step_succeeded(run)
    db.step_succeeded(db.step_started(stub, "analysis", STUB, "1", 1))
    db.finish(stub, JobStatus.succeeded)

    c = db.cost_summary()
    assert [(r.job_id, r.live) for r in c.runs] == [(stub, False), (live, True)]
    assert c.total_usd == pytest.approx(2.1)  # what was spent counts every run
    assert (c.hours, c.cost_per_hour_usd, c.counted_runs) == (1.0, pytest.approx(2.0), 1)
    assert c.per_step == {"analysis": pytest.approx(2.0)}


# chat conversations


def test_a_run_s_conversations_keep_their_mode_title_start_and_cost(db, job):
    first = db.add_conversation(job, ChatMode.continued, start=42)
    second = db.add_conversation(job, ChatMode.fresh, start=0)
    db.set_conversation_title(first.id, "What did the economy designer get?")
    db.set_conversation_title(first.id, "a later question does not rename it")
    db.record_chat_model_call(first.id, ModelUsage(model="claude-sonnet-5-5", cost_usd=0.56))
    db.record_chat_model_call(first.id, ModelUsage(model="claude-sonnet-5-5", cost_usd=0.04))
    db.record_chat_tool_call(first.id, ToolCall(tool="grab", input={"t": 5.0}, output="ok"))
    got = db.conversation(first.id)
    assert (got.job_id, got.mode, got.start, got.title) == (job, "continued", 42, "What did the economy designer get?")
    assert got.cost_usd == pytest.approx(0.60)
    assert [c.id for c in db.conversations(job)] == [second.id, first.id]  # newest first
    assert db.activity(job) == []  # the run's feed is the run's steps only
    assert db.conversation("nope") is None


def test_chat_costs_count_apart_from_the_runs(db):
    db.add_video(Video(id="v1", storage_key="videos/v1/source.mp4", filename="a.mp4", duration=3600))
    job = db.add_job(JobSpec(video_id="v1"))
    run = db.step_started(job, "analysis", "sonnet", "1", 1)
    db.record_model_call(run, ModelUsage(model="claude-sonnet-5-5", cost_usd=3.0))
    db.step_succeeded(run)
    db.finish(job, JobStatus.succeeded)
    conv = db.add_conversation(job, ChatMode.continued, start=10)
    db.record_chat_model_call(conv.id, ModelUsage(model="claude-sonnet-5-5", cost_usd=0.5))
    c = db.cost_summary()
    assert (c.total_usd, c.chat_usd, c.cost_per_hour_usd) == (3.0, 0.5, 3.0)  # chat is not part of a run's cost
    assert (c.runs[0].cost_usd, c.runs[0].chat_usd) == (3.0, 0.5)


def test_relabels_come_after_the_first_pass_in_the_order_the_agent_made_them(db):
    """The agent's view lays each relabel over the ones before it, so where two overlap the later one wins; the UI
    and the chat rebuild that view from this list."""
    db.add_video(Video(id="v1", storage_key="videos/v1/source.mp4", filename="a.mp4", duration=90))
    job = db.add_job(JobSpec(video_id="v1"))
    first = [Section(video_id="v1", start=0, end=90, type="gameplay", source=SectionSource.first_pass)]
    db.save_output(job, "first_pass", FirstPassOutput(sections=first))
    made = [
        Section(video_id="v1", start=30, end=60, type="ad", source=SectionSource.agent, reason="first"),
        Section(video_id="v1", start=10, end=40, type="menu", source=SectionSource.agent, reason="later"),
    ]
    db.save_output(job, "analysis", AnalysisOutput(findings=[], reports=[], sections=made))
    assert [(s.source, s.reason) for s in db.sections(job)] == [
        ("first_pass", None),
        ("agent", "first"),
        ("agent", "later"),
    ]


def test_a_video_is_deleted_with_its_runs_and_everything_they_wrote(db, job):
    db.add_video(Video(id="v2", storage_key="videos/v2/source.mp4", filename="b.mp4"))
    other = db.add_job(JobSpec(video_id="v2"))
    db.finish(job, JobStatus.failed, "boom")
    run = db.step_started(job, "first_pass", "stub", "1", 1)
    db.record_model_call(run, ModelUsage(model="m", input_tokens=5))
    db.record_tool_call(run, ToolCall(tool="look", input={}, output="ok"))
    db.save_output(job, "sampling", SamplingOutput(frames=[frame(5)]))
    db.save_output(
        job,
        "first_pass",
        FirstPassOutput(sections=[Section(video_id="v1", start=0, end=9, type="menu", source="first_pass")]),
    )
    db.save_output(
        job,
        "analysis",
        AnalysisOutput(findings=[finding("producer", "other", 5)], reports=[Report(role="producer", text="r")]),
    )
    chat = db.add_conversation(job, ChatMode.continued, 0)
    db.record_chat_model_call(chat.id, ModelUsage(model="m", input_tokens=7))
    db.record_chat_tool_call(chat.id, ToolCall(tool="look", input={}, output="ok"))

    assert db.delete_video("v1") == ([job], [chat.id])  # the runs and chats whose checkpoints go too

    assert db.video("v1") is None and db.job(job) is None and db.conversation(chat.id) is None
    assert db.frames(job) == db.sections(job) == db.findings(job) == db.reports(job) == []
    assert db.video("v2") is not None and db.job(other) is not None  # another recording keeps its run
    assert db.delete_video("v1") is None  # nothing to delete


def test_a_video_is_not_deleted_while_a_run_of_it_is_queued_or_running(db, job):
    with pytest.raises(VideoBusy):
        db.delete_video("v1")
    assert db.video("v1") is not None and db.job(job) is not None


def test_a_video_is_renamed_without_leaving_its_game(db, job):
    game = db.add_game("Pixel Flow")
    db.set_video_game("v1", game.id)
    db.rename_video("v1", "Day 1.mp4")
    assert (db.video("v1").filename, db.video("v1").game_id) == ("Day 1.mp4", game.id)
