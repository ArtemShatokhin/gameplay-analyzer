"""For the stub plugins: they report their work as progress, spread over `stub_step_seconds` (0 by default, so tests
and the e2e check stay instant). A local run with a few seconds per step shows the run page's live views (progress,
the activity feed) without a model."""

import time
from collections.abc import Iterator

from gameplay_core.steps import StepContext


def paced(ctx: StepContext, messages: list[str]) -> Iterator[int]:
    """Reports each message as progress (i of n), waits its share of the stub seconds, and yields i."""
    seconds = getattr(ctx.settings, "stub_step_seconds", 0.0)
    for i, message in enumerate(messages):
        ctx.progress(message, i, len(messages))
        if seconds:
            time.sleep(seconds / len(messages))
        yield i
