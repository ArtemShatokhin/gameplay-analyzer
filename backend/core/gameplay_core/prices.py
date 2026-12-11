"""$ per million tokens: the Claude prices from Anthropic's models and prompt-caching docs, plus Gemini
Decision 1 (Google's pricing page: $0.10 per million input tokens, and it writes no text, so output is free; it has no
caching). Haiku 5.5 has two tiers by the size of one request's prompt; cache writes cost 1.25x the input price
(5-minute cache); cache reads 0.1x the input price on Haiku and $0.10 on Sonnet 5.5.
Changing this table is "ask first"."""

import math

PRICES: dict[str, dict] = {
    "claude-haiku-5-5": dict(tiers=[(100_000, 0.10, 0.50), (math.inf, 0.50, 2.50)], read=lambda p: 0.1 * p),
    "claude-sonnet-5-5": dict(tiers=[(math.inf, 2.00, 10.00)], read=lambda p: 0.10),
    "gemini-decision-1": dict(tiers=[(math.inf, 0.10, 0.00)], read=lambda p: 0.0),
}
CACHE_WRITE = 1.25  # x the input price, 5-minute cache
USAGE = ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")


def cost(model: str, usage: dict[str, int]) -> float:
    """$ for one request's usage (input, output, cache write, cache read tokens; a missing count is 0)."""
    p = PRICES[model]
    u = {k: usage.get(k, 0) for k in USAGE}
    prompt = u["input_tokens"] + u["cache_creation_input_tokens"] + u["cache_read_input_tokens"]
    _, inp, out = next(tier for tier in p["tiers"] if prompt <= tier[0])
    return 1e-6 * (
        u["input_tokens"] * inp
        + u["output_tokens"] * out
        + u["cache_creation_input_tokens"] * CACHE_WRITE * inp
        + u["cache_read_input_tokens"] * p["read"](inp)
    )
