import io
import json
from types import SimpleNamespace

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from PIL import Image

from gameplay_agent_kit.testing import FakeClient, reply, text
from gameplay_chat import Chat
from gameplay_core.models import (
    ChatMode,
    DefaultFrame,
    DefaultReason,
    Finding,
    FrameKind,
    FrameRef,
    JobSpec,
    JobStatus,
    ModelUsage,
    Report,
    Segment,
    StepProgress,
    ToolCall,
    Video,
)
from gameplay_core.steps import (
    STEP_INFO,
    AnalysisOutput,
    DefaultSetOutput,
    HeatmapOutput,
    SamplingOutput,
    SegmentsOutput,
)
from gameplay_media.testing import make_clip


def upload(client, tmp_path, name="clip.mp4"):
    path = make_clip(tmp_path / "clip.mp4")
    with path.open("rb") as f:
        r = client.post("/videos", files={"file": (name, f, "video/mp4")})
    assert r.status_code == 201, r.text
    return r.json()


def test_an_upload_is_stored_under_a_safe_key_and_listed(client, services, tmp_path):
    v = upload(client, tmp_path, name="../../evil name.MP4")
    assert v["filename"] == "../../evil name.MP4" and v["storage_key"] == f"videos/{v['id']}/source.mp4"
    assert services.objects.exists(v["storage_key"]) and v["duration"] is None  # ingest probes it later
    assert [x["id"] for x in client.get("/videos").json()] == [v["id"]]


def test_a_video_is_shown_by_id(client, tmp_path):
    v = upload(client, tmp_path)
    r = client.get(f"/videos/{v['id']}")
    assert r.status_code == 200 and r.json() == v
    assert client.get("/videos/nope").status_code == 404


def test_playback_redirects_to_a_fresh_signed_link_each_time(client, services, tmp_path):
    """The video player's source is this route: each load gets a new link straight to the bucket, so the video
    never passes through the API and a player whose link expired can load the route again."""
    v = upload(client, tmp_path)
    r = client.get(f"/videos/{v['id']}/playback", follow_redirects=False)
    assert r.status_code == 307
    assert r.headers["location"] == services.objects.presigned_get(
        v["storage_key"], services.settings.playback_link_seconds
    )
    assert r.headers["cache-control"] == "no-store"
    assert client.get("/videos/nope/playback", follow_redirects=False).status_code == 404


def test_a_job_is_queued_with_its_plugins_and_faults(client, tmp_path):
    v = upload(client, tmp_path)
    body = {"video_id": v["id"], "plugins": {"ingest": "pyav"}, "fail_steps": {"heatmap": "once"}}
    r = client.post("/jobs", json=body)
    assert r.status_code == 201, r.text
    job = r.json()
    assert (job["status"], job["plugins"], job["fail_steps"], job["steps"]) == (
        "queued",
        {"ingest": "pyav"},
        {"heatmap": "once"},
        [],
    )
    assert [j["id"] for j in client.get("/jobs").json()] == [job["id"]]
    assert client.get(f"/jobs/{job['id']}").json()["video_id"] == v["id"]


def test_a_job_for_a_missing_video_or_plugin_is_refused(client, tmp_path):
    assert client.post("/jobs", json={"video_id": "nope"}).status_code == 404
    v = upload(client, tmp_path)
    r = client.post("/jobs", json={"video_id": v["id"], "plugins": {"ingest": "magic"}})
    assert r.status_code == 422 and "ingest.magic" in r.text
    assert client.post("/jobs", json={"video_id": v["id"], "plugins": {"nope": "stub"}}).status_code == 422
    assert client.get("/jobs/nope").status_code == 404


def test_retry_and_rerun_queue_the_job_again_when_its_state_allows(client, services, tmp_path):
    v = upload(client, tmp_path)
    job_id = client.post("/jobs", json={"video_id": v["id"], "fail_steps": {"analysis": "always"}}).json()["id"]
    assert client.post(f"/jobs/{job_id}/retry").status_code == 409  # still queued
    services.db.claim("w")
    services.db.finish(job_id, JobStatus.failed, "InjectedFailure: boom")
    r = client.post(f"/jobs/{job_id}/retry", json={"fail_steps": {}})
    assert r.status_code == 202 and (r.json()["status"], r.json()["fail_steps"]) == ("queued", {})
    services.db.claim("w")
    services.db.finish(job_id, JobStatus.succeeded)
    assert client.post(f"/jobs/{job_id}/rerun", params={"from": "first_pass"}).status_code == 409  # not a stage
    r = client.post(f"/jobs/{job_id}/rerun", params={"from": "analysis"})
    assert r.status_code == 202 and r.json()["rerun_from"] == "analysis"


def test_results_and_their_filters(client, services, tmp_path):
    v = upload(client, tmp_path)
    job_id = client.post("/jobs", json={"video_id": v["id"]}).json()["id"]
    proof = FrameRef(video_id=v["id"], t=0.7, kind=FrameKind.settled)
    findings = [
        Finding(role=r, item="other", summary="s", t_start=0.7, evidence="read", confidence=1, proof=proof)
        for r in ("producer", "game_designer")
    ]
    services.db.save_output(
        job_id, "analysis", AnalysisOutput(findings=findings, reports=[Report(role="producer", text="r")])
    )
    assert [f["role"] for f in client.get(f"/jobs/{job_id}/findings").json()] == ["producer", "game_designer"]
    got = client.get(f"/jobs/{job_id}/findings", params={"role": "producer", "item": "other"}).json()
    assert [(f["role"], f["proof"]["t"], f["check"]) for f in got] == [("producer", 0.7, None)]
    assert client.get(f"/jobs/{job_id}/reports").json() == [{"role": "producer", "text": "r"}]
    assert client.get(f"/jobs/{job_id}/sections").json() == []


def test_a_proof_frame_is_a_jpeg_cut_from_the_stored_video(client, tmp_path):
    v = upload(client, tmp_path)
    r = client.get(f"/videos/{v['id']}/frame", params={"t": 0.7, "size": "thumb"})
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
    from io import BytesIO

    assert Image.open(BytesIO(r.content)).size == (180, 360)
    assert client.get(f"/videos/{v['id']}/frame", params={"t": 99}).status_code == 422  # after the video ends
    assert client.get("/videos/nope/frame", params={"t": 1}).status_code == 404


def test_plugins_list_slots_stages_registered_plugins_and_defaults(client):
    p = client.get("/plugins").json()
    preprocessing = ["ingest", "sampling", "first_pass", "heatmap", "segments", "default_set"]
    assert p["slots"] == [*preprocessing, "analysis", "proof_check"]
    assert p["stages"]["preprocessing"] == preprocessing
    assert p["plugins"]["ingest"] == ["pyav", "stub"] and p["defaults"]["ingest"] == "stub"
    assert p["steps"]["sampling"] == {
        "title": "Picking key frames",
        "description": STEP_INFO["sampling"].description,
        "outputs": ["frames"],
    }
    assert p["steps"]["segments"]["outputs"] == ["segments"]
    assert p["steps"]["default_set"]["outputs"] == ["default_frames"]
    assert client.get("/roles").json()["producer"]["items"][-1] == "other"


def test_video_model_is_the_core_one(client, tmp_path):
    v = upload(client, tmp_path)
    Video.model_validate(v)


# games, recordings and the three-step upload


def new_game(client, name="Pixel Flow"):
    r = client.post("/games", json={"name": name})
    assert r.status_code == 201, r.text
    return r.json()


def png_bytes():
    buf = io.BytesIO()
    Image.new("RGB", (4, 4), "red").save(buf, format="PNG")
    return buf.getvalue()


def test_games_are_created_found_by_name_and_never_twice(client):
    pf = new_game(client, "Pixel Flow")
    new_game(client, "Clash of Clans")
    assert [g["name"] for g in client.get("/games").json()] == ["Clash of Clans", "Pixel Flow"]
    assert [g["id"] for g in client.get("/games", params={"q": "FLOW"}).json()] == [pf["id"]]
    assert client.post("/games", json={"name": "pixel flow"}).status_code == 409
    assert client.post("/games", json={"name": "   "}).status_code == 422


def test_a_game_icon_is_stored_and_served(client):
    g = new_game(client)
    assert client.get(f"/games/{g['id']}/icon").status_code == 404
    r = client.put(f"/games/{g['id']}/icon", files={"file": ("icon.png", png_bytes(), "image/png")})
    assert r.status_code == 200 and r.json()["icon_key"]
    icon = client.get(f"/games/{g['id']}/icon")
    assert (icon.status_code, icon.content, icon.headers["content-type"]) == (200, png_bytes(), "image/png")
    assert client.put(f"/games/{g['id']}/icon", files={"file": ("a.txt", b"hi", "text/plain")}).status_code == 422
    assert client.put("/games/nope/icon", files={"file": ("i.png", png_bytes(), "image/png")}).status_code == 404


def test_a_game_s_recordings_carry_their_latest_run_and_the_game_its_counts(client, tmp_path):
    g = new_game(client)
    path = make_clip(tmp_path / "clip.mp4")
    with path.open("rb") as f:
        v = client.post("/videos", files={"file": ("a.mp4", f, "video/mp4")}, data={"game_id": g["id"]}).json()
    upload(client, tmp_path, name="other.mp4")
    job = client.post("/jobs", json={"video_id": v["id"]}).json()
    recs = client.get("/videos", params={"game_id": g["id"]}).json()
    assert [r["id"] for r in recs] == [v["id"]]
    assert (recs[0]["latest_run"]["id"], recs[0]["latest_run"]["status"]) == (job["id"], "queued")
    assert len(client.get("/videos").json()) == 2
    assert [(x["recordings"], x["analysed"]) for x in client.get("/games").json()] == [(1, 0)]


def test_a_video_is_moved_to_a_game(client, tmp_path):
    v, g = upload(client, tmp_path), new_game(client)
    r = client.patch(f"/videos/{v['id']}", json={"game_id": g["id"]})
    assert r.status_code == 200 and r.json()["game_id"] == g["id"]
    assert client.patch(f"/videos/{v['id']}", json={"game_id": "nope"}).status_code == 404
    assert client.patch("/videos/nope", json={"game_id": g["id"]}).status_code == 404


def test_a_video_is_renamed_and_only_the_fields_sent_change(client, tmp_path):
    v, g = upload(client, tmp_path), new_game(client)
    client.patch(f"/videos/{v['id']}", json={"game_id": g["id"]})
    r = client.patch(f"/videos/{v['id']}", json={"filename": "  Day 1, first try.mp4 "})
    assert r.status_code == 200, r.text
    assert (r.json()["filename"], r.json()["game_id"]) == ("Day 1, first try.mp4", g["id"])
    assert r.json()["storage_key"] == v["storage_key"]  # the stored file keeps its key
    assert client.patch(f"/videos/{v['id']}", json={"filename": "  "}).status_code == 422
    assert client.patch(f"/videos/{v['id']}", json={"filename": None}).status_code == 422
    assert client.patch(f"/videos/{v['id']}", json={"game_id": None}).json()["game_id"] is None


class FakeCheckpointer:
    def __init__(self):
        self.deleted = []

    def delete_thread(self, thread_id):
        self.deleted.append(thread_id)


def test_deleting_a_video_removes_its_runs_files_frames_and_checkpoints(client, services, tmp_path):
    services.checkpointer = FakeCheckpointer()
    v, other = upload(client, tmp_path), upload(client, tmp_path, name="other.mp4")
    job = client.post("/jobs", json={"video_id": v["id"]}).json()
    services.db.finish(job["id"], JobStatus.failed, "boom")
    chat = services.db.add_conversation(job["id"], ChatMode.continued, 0)
    objects = services.objects
    objects.put_bytes(f"frames/{v['id']}/1.000_thumb.jpg", b"jpeg", "image/jpeg")
    objects.put_bytes(f"jobs/{job['id']}/change_maps/maps.npy", b"npy", "application/octet-stream")

    assert client.delete(f"/videos/{v['id']}").status_code == 204

    assert client.get(f"/videos/{v['id']}").status_code == 404 and client.get(f"/jobs/{job['id']}").status_code == 404
    assert not [k for k in objects.objects if v["id"] in k or job["id"] in k]
    assert objects.exists(other["storage_key"])  # another recording keeps its file
    assert services.checkpointer.deleted == [job["id"], chat.id]
    assert client.delete(f"/videos/{v['id']}").status_code == 404


def test_a_video_with_a_queued_or_running_run_is_not_deleted(client, tmp_path):
    v = upload(client, tmp_path)
    client.post("/jobs", json={"video_id": v["id"]})
    r = client.delete(f"/videos/{v['id']}")
    assert r.status_code == 409 and "analysed" in r.json()["detail"]
    assert client.get(f"/videos/{v['id']}").status_code == 200


def test_the_three_step_upload_registers_the_video_once_its_file_is_in_the_bucket(client, services):
    """The browser uploads straight to the bucket with the signed link; the API never carries the file."""
    g = new_game(client)
    r = client.post("/uploads", json={"filename": "Day 1.MP4"})
    assert r.status_code == 201, r.text
    up = r.json()
    key = f"videos/{up['id']}/source.mp4"
    assert up["upload_url"] == services.objects.presigned_put(key, services.settings.upload_link_seconds)
    body = {"filename": "Day 1.MP4", "game_id": g["id"]}
    assert client.post(f"/uploads/{up['id']}/complete", json=body).status_code == 409  # nothing uploaded yet
    services.objects.put_bytes(key, b"video", "video/mp4")
    r = client.post(f"/uploads/{up['id']}/complete", json=body)
    assert r.status_code == 201, r.text
    v = r.json()
    assert (v["id"], v["filename"], v["game_id"], v["storage_key"]) == (up["id"], "Day 1.MP4", g["id"], key)
    assert client.post(f"/uploads/{up['id']}/complete", json=body).status_code == 409  # registered once
    assert client.post("/uploads/not-an-id/complete", json=body).status_code == 422


# a run while it runs, and costs


def test_a_running_step_shows_its_progress_and_cost_so_far(client, services, tmp_path):
    job_id = client.post("/jobs", json={"video_id": upload(client, tmp_path)["id"]}).json()["id"]
    run = services.db.step_started(job_id, "analysis", "sonnet", "1", 1)
    services.db.set_progress(run, StepProgress(message="Looking", done=2, total=5))
    services.db.record_model_call(run, ModelUsage(model="m", cost_usd=0.5))
    [step] = client.get(f"/jobs/{job_id}").json()["steps"]
    assert (step["progress"], step["cost_usd"]) == ({"message": "Looking", "done": 2, "total": 5}, 0.5)


def test_the_activity_feed_gives_the_agents_tool_calls_after_the_last_one_seen(client, services, tmp_path):
    job_id = client.post("/jobs", json={"video_id": upload(client, tmp_path)["id"]}).json()["id"]
    run = services.db.step_started(job_id, "analysis", "sonnet", "1", 1)
    for t in (1.0, 2.0):
        services.db.record_tool_call(run, ToolCall(tool="grab", input={"t": t}, output="ok"))
    feed = client.get(f"/jobs/{job_id}/activity").json()
    assert [(a["slot"], a["tool"], a["input"]) for a in feed] == [
        ("analysis", "grab", {"t": 1.0}),
        ("analysis", "grab", {"t": 2.0}),
    ]
    assert [
        a["input"]["t"] for a in client.get(f"/jobs/{job_id}/activity", params={"after": feed[0]["id"]}).json()
    ] == [2.0]
    assert client.get("/jobs/nope/activity").status_code == 404


def test_a_run_s_frames_name_their_step_and_filter_by_it(client, services, tmp_path):
    v = upload(client, tmp_path)
    job_id = client.post("/jobs", json={"video_id": v["id"]}).json()["id"]
    services.db.save_output(
        job_id, "sampling", SamplingOutput(frames=[FrameRef(video_id=v["id"], t=0.2, kind="settled")])
    )
    services.db.save_output(
        job_id, "heatmap", HeatmapOutput(frames=[FrameRef(video_id=v["id"], t=0.6, kind="heatmap")])
    )
    assert [(f["t"], f["slot"]) for f in client.get(f"/jobs/{job_id}/frames").json()] == [
        (0.2, "sampling"),
        (0.6, "heatmap"),
    ]
    assert [f["t"] for f in client.get(f"/jobs/{job_id}/frames", params={"slot": "heatmap"}).json()] == [0.6]


def test_a_run_s_segments_and_default_frames_are_listed_in_time_order(client, services, tmp_path):
    v = upload(client, tmp_path)
    job_id = client.post("/jobs", json={"video_id": v["id"]}).json()["id"]
    seg = Segment(video_id=v["id"], start=2.0, end=5.0, kinds=["tutorial"], burst_ends=[5.3])
    services.db.save_output(job_id, "segments", SegmentsOutput(segments=[seg]))
    frames = [DefaultFrame(video_id=v["id"], t=t, reasons=[DefaultReason.segment_edge]) for t in (5.0, 2.0)]
    services.db.save_output(job_id, "default_set", DefaultSetOutput(default_frames=frames))
    assert client.get(f"/jobs/{job_id}/segments").json() == [
        {"video_id": v["id"], "start": 2.0, "end": 5.0, "kinds": ["tutorial"], "burst_ends": [5.3]}
    ]
    got = client.get(f"/jobs/{job_id}/default-frames").json()
    assert [(f["t"], f["reasons"]) for f in got] == [(2.0, ["segment_edge"]), (5.0, ["segment_edge"])]
    assert client.get("/jobs/nope/segments").status_code == 404


def test_costs_sum_every_run_and_give_cost_per_hour_of_video(client, services, tmp_path):
    v = upload(client, tmp_path)
    services.db.add_video(Video(id="long", storage_key="videos/long/source.mp4", filename="l.mp4", duration=3600))
    job_id = client.post("/jobs", json={"video_id": "long"}).json()["id"]
    run = services.db.step_started(job_id, "analysis", "sonnet", "1", 1)
    services.db.record_model_call(run, ModelUsage(model="claude-sonnet-5-5", cost_usd=2.0))
    services.db.finish(job_id, JobStatus.succeeded)
    c = client.get("/costs").json()
    assert (c["total_usd"], c["hours"], c["cost_per_hour_usd"], c["per_step"]) == (2.0, 1.0, 2.0, {"analysis": 2.0})
    assert [(r["job_id"], r["filename"], r["models"][0]["requests"]) for r in c["runs"]] == [(job_id, "l.mp4", 1)]
    assert v  # an unanalysed upload adds nothing


# chat


@pytest.fixture
def chat_for(services, tmp_path):
    """Gives the API a chat whose model replies are scripted; returns a finished job of a 3 s clip."""
    clip = make_clip(tmp_path / "chat.mp4")
    services.db.add_video(  # as ingest leaves it
        Video(
            id="cv",
            storage_key="videos/cv/source.mp4",
            filename="chat.mp4",
            duration=3.0,
            fps=10,
            width=320,
            height=240,
            codec="h264",
        )
    )
    job = services.db.add_job(JobSpec(video_id="cv"))
    services.db.finish(job, JobStatus.succeeded)
    settings = SimpleNamespace(
        look_resolution=70, analysis_model="claude-sonnet-5-5", analysis_effort="high", chat_budget_usd=None
    )

    def make(replies):
        services.chat = Chat(
            services.db, services.objects, settings, InMemorySaver(), lambda v: clip, FakeClient(replies)
        )
        return job

    return make


def events(body: str) -> list[dict]:
    return [json.loads(line[len("data: ") :]) for line in body.splitlines() if line.startswith("data: ")]


def test_a_chat_answer_streams_and_its_messages_and_cost_are_kept(client, chat_for):
    job = chat_for([reply(text("Hello."))])
    r = client.post(f"/jobs/{job}/conversations")
    assert r.status_code == 201 and r.json()["mode"] == "fresh"  # no saved analysis conversation in this run
    conv = r.json()["id"]
    r = client.post(f"/conversations/{conv}/messages", json={"text": "Hi?"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    got = events(r.text)
    assert [e["type"] for e in got] == ["text", "done"] and got[0]["text"] == "Hello." and got[1]["cost_usd"] > 0
    msgs = client.get(f"/conversations/{conv}/messages").json()
    assert [(m["role"], m["text"]) for m in msgs] == [("user", "Hi?"), ("assistant", "Hello.")]
    [listed] = client.get(f"/jobs/{job}/conversations").json()
    assert (listed["id"], listed["title"]) == (conv, "Hi?") and listed["cost_usd"] == got[1]["cost_usd"]
    assert client.get(f"/conversations/{conv}").json()["id"] == conv
    assert client.get("/costs").json()["chat_usd"] == got[1]["cost_usd"]


def test_a_model_error_ends_the_stream_with_an_error_event(client, chat_for):
    job = chat_for([])  # no scripted reply: the model call fails
    conv = client.post(f"/jobs/{job}/conversations").json()["id"]
    got = events(client.post(f"/conversations/{conv}/messages", json={"text": "Hi?"}).text)
    assert got[-1]["type"] == "error" and got[-1]["message"]


def test_a_chat_needs_a_finished_run_and_an_existing_conversation(client, chat_for, tmp_path):
    chat_for([])
    queued = client.post("/jobs", json={"video_id": upload(client, tmp_path)["id"]}).json()["id"]
    assert client.post(f"/jobs/{queued}/conversations").status_code == 409
    assert client.post("/jobs/nope/conversations").status_code == 404
    assert client.get("/conversations/nope/messages").status_code == 404
    assert client.post("/conversations/nope/messages", json={"text": "Hi?"}).status_code == 404


def test_the_chat_events_are_described_in_the_openapi_schema(client):
    spec = client.get("/openapi.json").json()
    content = spec["paths"]["/conversations/{conversation_id}/messages"]["post"]["responses"]["200"]["content"]
    assert content["text/event-stream"]["schema"]["$ref"] == "#/components/schemas/ChatEvent"
    for name in ("TextEvent", "ToolEvent", "DoneEvent", "ErrorEvent"):  # always sent, so the types can tell them apart
        assert "type" in spec["components"]["schemas"][name]["required"]
