"""Test helpers for every package: in-memory fakes of the storage protocols and a contract check for step plugins."""

from pathlib import Path
from types import SimpleNamespace
from typing import Any

from pydantic import BaseModel

from gameplay_core.models import JobSpec, ModelUsage, ProofCheck, StepProgress, StepRun, StepStatus, ToolCall
from gameplay_core.steps import CONTRACTS, StepContext, check_output


class FakeObjectStore:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    def put_file(self, key: str, path: Path) -> None:
        self.objects[key] = Path(path).read_bytes()

    def put_fileobj(self, key: str, fileobj: Any) -> None:
        self.objects[key] = fileobj.read()

    def put_bytes(self, key: str, data: bytes, content_type: str) -> None:
        self.objects[key] = data

    def get_file(self, key: str, path: Path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_bytes(self.objects[key])

    def get_bytes(self, key: str) -> bytes:
        return self.objects[key]

    def exists(self, key: str) -> bool:
        return key in self.objects

    def delete_prefix(self, prefix: str) -> None:
        for key in [k for k in self.objects if k.startswith(prefix)]:
            del self.objects[key]

    def presigned_get(self, key: str, seconds: int) -> str:
        return f"https://bucket.test/{key}?method=GET&expires={seconds}"

    def presigned_put(self, key: str, seconds: int) -> str:
        return f"https://bucket.test/{key}?method=PUT&expires={seconds}"


class FakePipelineStore:
    def __init__(self, specs: dict[str, JobSpec] | None = None) -> None:
        self.specs = specs or {}
        self.runs: list[StepRun] = []
        self.model_calls: dict[int, list[ModelUsage]] = {}
        self.tool_calls: dict[int, list[ToolCall]] = {}
        self.progress: dict[int, StepProgress] = {}
        self.outputs: dict[tuple[str, str], BaseModel] = {}

    def job_spec(self, job_id: str) -> JobSpec:
        return self.specs[job_id]

    def attempts(self, job_id: str, slot: str) -> int:
        return sum(r.job_id == job_id and r.slot == slot for r in self.runs)

    def last_status(self, job_id: str, slot: str) -> StepStatus | None:
        return next((r.status for r in reversed(self.runs) if r.job_id == job_id and r.slot == slot), None)

    def checks(self, job_id: str) -> list[ProofCheck]:
        out = self.outputs.get((job_id, "proof_check"))
        return list(getattr(out, "checks", []))

    def step_started(self, job_id: str, slot: str, plugin: str, version: str, attempt: int) -> int:
        self.runs.append(
            StepRun(
                id=len(self.runs),
                job_id=job_id,
                slot=slot,
                plugin=plugin,
                version=version,
                attempt=attempt,
                status=StepStatus.running,
            )
        )
        return len(self.runs) - 1

    def step_succeeded(self, step_run_id: int) -> None:
        self.runs[step_run_id].status = StepStatus.succeeded

    def step_failed(self, step_run_id: int, error: str) -> None:
        self.runs[step_run_id].status = StepStatus.failed
        self.runs[step_run_id].error = error

    def record_model_call(self, step_run_id: int, usage: ModelUsage) -> None:
        self.model_calls.setdefault(step_run_id, []).append(usage)
        self.runs[step_run_id].cost_usd += usage.cost_usd

    def record_tool_call(self, step_run_id: int, call: ToolCall) -> None:
        self.tool_calls.setdefault(step_run_id, []).append(call)

    def set_progress(self, step_run_id: int, progress: StepProgress) -> None:
        self.progress[step_run_id] = progress

    def save_output(self, job_id: str, slot: str, output: BaseModel) -> None:
        self.outputs[(job_id, slot)] = output


def context(video_path: Path | None = None, settings: object | None = None) -> StepContext:
    """A StepContext with an in-memory store; `video_path` is what the step gets as the local copy of any video."""
    return StepContext(
        job_id="job-test",
        settings=settings or SimpleNamespace(),
        store=FakeObjectStore(),
        video_path=lambda video: video_path or Path("missing.mp4"),
    )


def watched(
    settings: object | None = None, video_path: Path | None = None
) -> tuple[StepContext, list[ToolCall], list[StepProgress]]:
    """A test context that keeps the tool calls and progress a step reports, as the pipeline stores them."""
    ctx = context(video_path=video_path, settings=settings)
    calls: list[ToolCall] = []
    progress: list[StepProgress] = []
    ctx.on_tool_call, ctx.on_progress = calls.append, progress.append
    return ctx, calls, progress


JSON_TYPES: dict[str, tuple[type, ...]] = {
    "object": (dict,),
    "array": (list,),
    "string": (str,),
    "number": (int, float),
    "integer": (int,),
    "boolean": (bool,),
    "null": (type(None),),
}


def fits_schema(schema: dict, value: Any) -> bool:
    """Whether a value fits a tool's input schema: types, enums, required and extra properties, array items,
    anyOf. Enough for the strict tool schemas here; not a full JSON Schema validator."""
    if "anyOf" in schema:
        return any(fits_schema(s, value) for s in schema["anyOf"])
    if "type" in schema and not isinstance(value, JSON_TYPES[schema["type"]]):
        return False
    if "enum" in schema and value not in schema["enum"]:
        return False
    if isinstance(value, dict):
        props = schema.get("properties", {})
        if not set(schema.get("required", [])) <= set(value):
            return False
        if schema.get("additionalProperties") is False and not set(value) <= set(props):
            return False
        return all(fits_schema(props[k], v) for k, v in value.items() if k in props)
    if isinstance(value, list) and "items" in schema:
        return all(fits_schema(schema["items"], v) for v in value)
    return True


def run_contract(step: object, inputs: BaseModel, ctx: StepContext | None = None) -> BaseModel:
    """Runs a plugin the way the pipeline does and checks its slot's contract; returns the output. Every plugin's
    tests call this, which keeps plugins of one slot swappable."""
    slot = step.slot  # type: ignore[attr-defined]
    assert isinstance(inputs, CONTRACTS[slot][0]), f"{slot} takes {CONTRACTS[slot][0].__name__}"
    out = step.run(ctx or context(), inputs)  # type: ignore[attr-defined]
    check_output(slot, inputs.video, out)  # type: ignore[attr-defined]
    return out
