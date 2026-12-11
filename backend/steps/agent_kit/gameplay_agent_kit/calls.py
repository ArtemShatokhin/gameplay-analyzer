"""One Claude request: streamed, its usage priced and recorded."""

import base64
from collections.abc import Callable
from typing import Any

from anthropic.types import Message

from gameplay_core.models import ModelUsage
from gameplay_core.prices import USAGE, cost

MAX_TOKENS = 128_000  # the output limit of Sonnet 5.5 and Haiku 5.5. A request this long can pass the SDK's time-out
#                      unless it streams, so every request streams.
THINKING = {"type": "adaptive", "display": "summarized"}


def anthropic_client() -> Any:
    """The real client; the SDK reads ANTHROPIC_API_KEY. Imported here so tests never build one."""
    import anthropic

    return anthropic.Anthropic()


def call(
    client: Any,
    model: str,
    messages: list[dict],
    record: Callable[[ModelUsage], None],
    on_text: Callable[[str], None] | None = None,
    **request: Any,
) -> tuple[Message, ModelUsage]:
    """Streams one request and takes the final message; records its usage priced from core's table. `on_text` gets
    the reply's text as it arrives (the chat streams it to the UI)."""
    with client.messages.stream(model=model, messages=messages, max_tokens=MAX_TOKENS, **request) as stream:
        if on_text is not None:
            for delta in stream.text_stream:
                on_text(delta)
        msg = stream.get_final_message()
    counts = {k: getattr(msg.usage, k, 0) or 0 for k in USAGE}
    usage = ModelUsage(model=model, **counts, cost_usd=cost(model, counts))
    record(usage)
    return msg, usage


def dump_block(block: Any) -> dict:
    """A reply's content block as the SDK itself sends it back in a request (`openapi_model_dump` in
    anthropic/_utils/_json.py), so the conversation's bytes, thinking signatures included, stay what the prompt cache
    holds."""
    return block.model_dump(
        exclude_unset=True, mode="json", by_alias=True, exclude=getattr(block, "__api_exclude__", None)
    )


def image_block(jpeg: bytes) -> dict:
    return {
        "type": "image",
        "source": {"type": "base64", "media_type": "image/jpeg", "data": base64.standard_b64encode(jpeg).decode()},
    }
