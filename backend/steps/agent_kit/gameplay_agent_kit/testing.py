"""A fake Anthropic client for unit tests: it replays scripted replies and keeps every request. No test touches the
network (backend/steps/AGENTS.md)."""

import copy
from collections.abc import Iterator
from contextlib import contextmanager
from types import SimpleNamespace
from typing import Any

from anthropic.types import Message


def text(s: str) -> dict:
    return {"type": "text", "text": s}


def tool_use(name: str, args: dict, id: str) -> dict:
    return {"type": "tool_use", "id": id, "name": name, "input": args}


def reply(*blocks: dict, stop: str = "end_turn", input_tokens: int = 1000, output_tokens: int = 100) -> Message:
    """One model reply, as the SDK returns it."""
    return Message.model_validate(
        {
            "id": "msg_test",
            "type": "message",
            "role": "assistant",
            "model": "claude-sonnet-5-5",
            "content": list(blocks),
            "stop_reason": stop,
            "stop_sequence": None,
            "usage": {
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "cache_creation_input_tokens": 0,
                "cache_read_input_tokens": 0,
            },
        }
    )


class FakeClient:
    """Stands in for anthropic.Anthropic: `client.messages.stream(**request)` yields the next scripted reply."""

    def __init__(self, replies: list[Message]):
        self.replies = list(replies)
        self.requests: list[dict[str, Any]] = []
        self.messages = self

    @contextmanager
    def stream(self, **request: Any) -> Iterator[SimpleNamespace]:
        self.requests.append(copy.deepcopy(request))
        msg = self.replies.pop(0)
        texts = [b.text for b in msg.content if b.type == "text"]  # each text block arrives as one piece
        yield SimpleNamespace(get_final_message=lambda: msg, text_stream=iter(texts))
