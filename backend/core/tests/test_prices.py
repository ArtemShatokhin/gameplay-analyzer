import pytest

from gameplay_core.prices import cost


def test_haiku_cost_uses_the_tier_of_each_request():
    usage = dict(input_tokens=1_000_000, output_tokens=0, cache_creation_input_tokens=0, cache_read_input_tokens=0)
    assert cost("claude-haiku-5-5", usage) == pytest.approx(0.50)  # over 100K tokens in one request: higher tier
    small = dict(
        input_tokens=50_000, output_tokens=10_000, cache_creation_input_tokens=1_000, cache_read_input_tokens=20_000
    )
    assert cost("claude-haiku-5-5", small) == pytest.approx(
        1e-6 * (50_000 * 0.10 + 10_000 * 0.50 + 1_000 * 0.125 + 20_000 * 0.01)
    )


def test_sonnet_cache_reads_cost_ten_cents_per_million():
    usage = dict(input_tokens=0, output_tokens=0, cache_creation_input_tokens=0, cache_read_input_tokens=1_000_000)
    assert cost("claude-sonnet-5-5", usage) == pytest.approx(0.10)


def test_unknown_model_is_an_error():
    with pytest.raises(KeyError):
        cost("gpt-9", dict(input_tokens=1, output_tokens=1, cache_creation_input_tokens=0, cache_read_input_tokens=0))


def test_gemini_decision_costs_ten_cents_per_million_input_tokens_and_needs_no_cache_fields():
    assert cost("gemini-decision-1", dict(input_tokens=1_000_000)) == pytest.approx(0.10)
