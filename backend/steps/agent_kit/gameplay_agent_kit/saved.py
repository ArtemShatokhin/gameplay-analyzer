"""An agent's conversation saved when its step ends, so the chat can continue it (backend/chat/AGENTS.md). Sonnet 5.5
binds each thinking block to everything before it, so the `system` blocks, the `tools` and every message come back
exactly as they were sent. Images stay out of the conversation: it holds `image_ref`s, and each image block is kept
as its own object under `<prefix>/images/<ref>`, never cut again (a new cut could differ by a byte)."""

import json
from collections.abc import Iterator, MutableMapping
from dataclasses import dataclass
from typing import Any

from gameplay_core.protocols import ObjectStore

JSON = "application/json"


@dataclass(frozen=True)
class SavedConversation:
    model: str
    effort: str
    system: list[dict]  # the system blocks as sent, cache_control included
    tools: list[dict]
    messages: list[dict]  # with image references


def save_conversation(objects: ObjectStore, prefix: str, agent: Any) -> None:
    """Saves a kit `Agent`'s conversation and its images under `prefix`."""
    for ref, block in agent.images.items():
        objects.put_bytes(f"{prefix}/images/{ref}", json.dumps(block).encode(), JSON)
    body = {
        "model": agent.config.model,
        "effort": agent.config.effort,
        "system": agent.system,
        "tools": agent.toolbox.tools,
        "messages": agent.messages,
    }
    objects.put_bytes(f"{prefix}/conversation.json", json.dumps(body).encode(), JSON)


def load_conversation(objects: ObjectStore, prefix: str) -> SavedConversation | None:
    key = f"{prefix}/conversation.json"
    if not objects.exists(key):
        return None
    return SavedConversation(**json.loads(objects.get_bytes(key)))


def copy_conversation(objects: ObjectStore, source: str, target: str) -> None:
    """Copies a saved conversation (not its images: their references are unique, and nothing deletes them)."""
    key = "conversation.json"
    objects.put_bytes(f"{target}/{key}", objects.get_bytes(f"{source}/{key}"), JSON)


class StoredImages(MutableMapping[str, dict]):
    """Image blocks by reference, kept in the object store: read from the first of `read` that has the image (a
    chat's own images, then the analysis's), written under `write`. Kept in memory once read."""

    def __init__(self, objects: ObjectStore, read: list[str], write: str | None = None):
        self.objects, self.read, self.write = objects, read, write
        self.cache: dict[str, dict] = {}

    def __getitem__(self, ref: str) -> dict:
        if ref not in self.cache:
            key = next((k for p in self.read if self.objects.exists(k := f"{p}/images/{ref}")), None)
            if key is None:
                raise KeyError(ref)
            self.cache[ref] = json.loads(self.objects.get_bytes(key))
        return self.cache[ref]

    def __setitem__(self, ref: str, block: dict) -> None:
        if self.write is None:
            raise TypeError("these images are read-only")
        self.objects.put_bytes(f"{self.write}/images/{ref}", json.dumps(block).encode(), JSON)
        self.cache[ref] = block

    def __delitem__(self, ref: str) -> None:
        raise TypeError("stored images are never deleted: the conversation refers to them")

    def __iter__(self) -> Iterator[str]:
        return iter(self.cache)

    def __len__(self) -> int:
        return len(self.cache)
