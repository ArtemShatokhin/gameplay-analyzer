"""What the Gemini steps share (first_pass.gemini, segments.gemini): Gemini Decision 1 on Google's Decisions API. It
scores a fixed list of options in one pass and returns the top option with calibrated probabilities; it writes no
text, so output tokens are always 0. The SDK retries a request that hits the rate limit."""

import base64
from typing import Any

from gameplay_core.models import ModelUsage
from gameplay_core.prices import cost

MODEL = "gemini-decision-1"
RECORDING = "a screen recording of a person playing a mobile game for the first time"  # never the game's name


def gemini_client() -> Any:
    """The real client; the SDK reads GEMINI_API_KEY. Imported here so tests never build one."""
    from google import genai

    return genai.Client(http_options={"api_version": "v1beta"})


def image_block(jpeg: bytes, resolution: str) -> dict:
    data = base64.standard_b64encode(jpeg).decode("ascii")
    return {"type": "image", "data": data, "mime_type": "image/jpeg", "resolution": resolution}


def text_block(text: str) -> dict:
    return {"type": "text", "text": text}


def read_answer(answer: Any, options: dict[str, str]) -> tuple[str, float]:
    """(option, confidence) from a choice answer; an option that was not offered is an error."""
    label = answer.choice.lower()
    if label not in options:
        raise ValueError(f"unknown option {answer.choice!r}")
    return label, answer.confidence


def ask(client: Any, blocks: list[dict], question: dict, key: str = "answer") -> tuple[tuple[str, float], int]:
    """One request with one choice question: ((option, confidence), input tokens)."""
    result = client.decisions.create(model=MODEL, input=blocks, questions={key: question})
    return read_answer(result.answers[key], question["criteria"]), result.usage.total_input_tokens


def usage(input_tokens: int) -> ModelUsage:
    return ModelUsage(model=MODEL, input_tokens=input_tokens, cost_usd=cost(MODEL, {"input_tokens": input_tokens}))
