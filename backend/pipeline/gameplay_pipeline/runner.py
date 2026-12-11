"""Starting, resuming and rerunning a job on its thread (thread id = job id)."""

from typing import Any

from gameplay_core.models import Video
from gameplay_core.steps import STAGES
from gameplay_pipeline.graph import Deps, JobState, build_job_graph


class Runner:
    def __init__(self, deps: Deps, checkpointer: Any):
        self.graph = build_job_graph(deps, checkpointer)

    @staticmethod
    def config(job_id: str, checkpoint_id: str | None = None) -> dict:
        c: dict = {"thread_id": job_id}
        if checkpoint_id:
            c["checkpoint_id"] = checkpoint_id
        return {"configurable": c}

    def run(self, job_id: str, video: Video, rerun_from: str | None = None) -> JobState:
        """What the worker calls: a rerun when one was requested, otherwise continue the job from its last checkpoint,
        or start it when it has none."""
        if rerun_from:
            return self.rerun(job_id, rerun_from)
        if self.graph.get_state(self.config(job_id)).values:
            return self.resume(job_id)
        return self.start(job_id, video)

    def start(self, job_id: str, video: Video) -> JobState:
        return self.graph.invoke({"job_id": job_id, "video": video.model_dump(mode="json")}, self.config(job_id))

    def resume(self, job_id: str) -> JobState:
        """Continues a failed or interrupted job from its last checkpoint: only the step that failed runs again."""
        return self.graph.invoke(None, self.config(job_id))

    def rerun(self, job_id: str, stage: str) -> JobState:
        """Runs `stage` and every later stage again, from the checkpoint taken just before `stage` (a fork of the
        thread). Reruns work per stage: LangGraph cannot fork from inside a stage subgraph."""
        if stage not in STAGES:
            raise ValueError(f"{stage!r} is not a stage; rerun one of {list(STAGES)}")
        for snap in self.graph.get_state_history(self.config(job_id)):  # newest first
            if snap.next == (stage,):
                return self.graph.invoke(None, snap.config)
        raise ValueError(f"job {job_id} has no checkpoint before {stage}; it never reached that stage")

    def pending(self, job_id: str) -> tuple[str, ...]:
        """The step names still to run (empty when the job finished), looking inside the current stage."""
        snap = self.graph.get_state(self.config(job_id), subgraphs=True)
        if not snap.next:
            return ()
        sub = next((t.state for t in snap.tasks if t.state is not None), None)
        return tuple(sub.next) if sub is not None and sub.next else tuple(snap.next)
