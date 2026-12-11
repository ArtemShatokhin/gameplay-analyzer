"""What the paid scripts share: a run context without a database, and a client wrapper that keeps each reply."""

from contextlib import contextmanager
from types import SimpleNamespace
from typing import Any

from gameplay_agent_kit.calls import anthropic_client
from gameplay_core.settings import Settings
from gameplay_core.steps import StepContext
from gameplay_core.testing import FakeObjectStore
from gameplay_evals.pixel_flow import VIDEO_PATH, load_key


class Recorder:
    """Passes requests to the real client and keeps each final message, for the per-turn table."""

    def __init__(self, client: Any):
        self.client, self.messages, self.turns = client, self, []

    @contextmanager
    def stream(self, **request):
        with self.client.messages.stream(**request) as s:
            msg = s.get_final_message()
        self.turns.append(msg)
        yield SimpleNamespace(get_final_message=lambda: msg)


def setup(job_id: str, **settings: Any) -> tuple[StepContext, Recorder]:
    """A step context with an in-memory frame cache and the real Anthropic client (key from the task's .env)."""
    load_key()
    s = Settings(database_url="unused: the eval scripts have no database", **settings)
    ctx = StepContext(job_id=job_id, settings=s, store=FakeObjectStore(), video_path=lambda v: VIDEO_PATH)
    return ctx, Recorder(anthropic_client())
