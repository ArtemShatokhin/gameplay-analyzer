"""End-to-end check of the compose stack on stub plugins, through nginx's /api like the browser. Runs default to the
live plugins, so every job here names its plugins: no model is called.
Run from the repo root against the running stack: uv run --package gameplay-api python deploy/e2e.py"""

import sys
import tempfile
import time
from pathlib import Path

import httpx

from gameplay_core.steps import SLOTS
from gameplay_media.testing import make_clip

BASE = "http://127.0.0.1:8080/api"
# The real probe for ingest (it calls no model, and the ingest stub writes made-up metadata); stubs for the rest.
STUBS = {slot: "stub" for slot in SLOTS} | {"ingest": "pyav"}
c = httpx.Client(base_url=BASE, timeout=60)


def wait(job_id: str, limit: float = 120) -> dict:
    end = time.time() + limit
    while time.time() < end:
        job = c.get(f"/jobs/{job_id}").json()
        if job["status"] not in ("queued", "running"):
            return job
        time.sleep(0.5)
    sys.exit(f"job {job_id} still {job['status']} after {limit} s")


def attempts(job: dict) -> list[tuple[str, int, str]]:
    return [(s["slot"], s["attempt"], s["status"]) for s in job["steps"]]


def check(label: str, ok: bool, detail: object = "") -> None:
    print(("PASS " if ok else "FAIL ") + label + (f": {detail}" if detail and not ok else ""))
    if not ok:
        sys.exit(1)


check("health", c.get("/health").json() == {"ok": True})
print("plugins:", c.get("/plugins").json()["plugins"])
with tempfile.TemporaryDirectory() as d:
    clip = make_clip(Path(d) / "clip.mp4", fps=10, frames=300)  # 30 s synthetic clip
    with clip.open("rb") as f:
        video = c.post("/videos", files={"file": ("demo clip.mp4", f, "video/mp4")}).json()
check("upload stored", video["storage_key"].endswith("/source.mp4"), video)

t0 = time.time()
job = c.post("/jobs", json={"video_id": video["id"], "plugins": STUBS, "fail_steps": {"first_pass": "once"}}).json()
job = wait(job["id"])
check("fault once: job succeeds", job["status"] == "succeeded", job)
check(
    "fault once: first_pass failed then succeeded",
    [a for a in attempts(job) if a[0] == "first_pass"] == [("first_pass", 1, "failed"), ("first_pass", 2, "succeeded")],
    attempts(job),
)
print(f"  whole job took {time.time() - t0:.1f} s; step runs: {attempts(job)}")
check("ingest probed the upload", c.get("/videos").json()[0]["duration"] == 30.0, c.get("/videos").json()[0])

job = c.post("/jobs", json={"video_id": video["id"], "plugins": STUBS, "fail_steps": {"analysis": "always"}}).json()
job = wait(job["id"])
check("fault always: job fails at analysis", job["status"] == "failed" and "InjectedFailure" in job["error"], job)
check(
    "fault always: 3 attempts, review never ran",
    [a for a in attempts(job) if a[0] in ("analysis", "proof_check")] == [("analysis", i, "failed") for i in (1, 2, 3)],
    attempts(job),
)
check("retry accepted", c.post(f"/jobs/{job['id']}/retry", json={"fail_steps": {}}).status_code == 202)
job = wait(job["id"])
check("retry: job succeeds", job["status"] == "succeeded", job)
check(
    "retry: earlier steps were not run again",
    sum(a[0] == "ingest" for a in attempts(job)) == 1
    and attempts(job)[-2:] == [("analysis", 4, "succeeded"), ("proof_check", 1, "succeeded")],
    attempts(job),
)
check("rerun from review accepted", c.post(f"/jobs/{job['id']}/rerun", params={"from": "review"}).status_code == 202)
job = wait(job["id"])
check(
    "rerun: only proof_check ran again",
    job["status"] == "succeeded" and attempts(job)[-1] == ("proof_check", 2, "succeeded"),
    attempts(job),
)

findings = c.get(f"/jobs/{job['id']}/findings").json()
check("five findings, one per role, each checked", len(findings) == 5 and all(f["check"] for f in findings), findings)
p = findings[0]["proof"]
img = c.get(f"/videos/{p['video_id']}/frame", params={"t": p["t"], "size": "thumb"})
check("proof frame is a JPEG", img.status_code == 200 and img.headers["content-type"] == "image/jpeg", img.status_code)
sections = [s["source"] for s in c.get(f"/jobs/{job['id']}/sections").json()]
check(
    "sections (the first pass's two, then the agent's relabel) and reports",
    sections == ["first_pass", "first_pass", "agent"] and len(c.get(f"/jobs/{job['id']}/reports").json()) == 5,
    sections,
)
print("job for the UI:", job["id"])
