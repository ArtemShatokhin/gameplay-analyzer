"""The Gemini helpers the first pass and the segments step share, with a fake client: no test calls Google."""

import base64
from types import SimpleNamespace

import pytest

from gameplay_agent_kit.gemini import MODEL, ask, image_block, read_answer, text_block, usage
from gameplay_core.prices import cost


class FakeDecisions:
    def __init__(self, choice: str):
        self.choice, self.requests = choice, []

    def create(self, model, input, questions):
        self.requests.append((model, input, questions))
        (key,) = questions
        answers = {key: SimpleNamespace(choice=self.choice, confidence=0.8)}
        return SimpleNamespace(answers=answers, usage=SimpleNamespace(total_input_tokens=1234))


def test_an_image_block_is_the_jpeg_in_base64_at_a_resolution():
    block = image_block(b"jpeg-a", "ultra_high")
    assert block["type"] == "image" and block["mime_type"] == "image/jpeg" and block["resolution"] == "ultra_high"
    assert base64.b64decode(block["data"]) == b"jpeg-a"


def test_a_text_block_carries_its_text():
    assert text_block("hello") == {"type": "text", "text": "hello"}


def test_read_answer_returns_the_option_in_lower_case_and_its_confidence():
    assert read_answer(SimpleNamespace(choice="Menu", confidence=0.7), {"menu": "..."}) == ("menu", 0.7)


def test_read_answer_rejects_an_option_that_was_not_offered():
    with pytest.raises(ValueError):
        read_answer(SimpleNamespace(choice="tutorial", confidence=0.9), {"menu": "..."})


def test_ask_sends_one_question_and_returns_the_answer_and_the_input_tokens():
    client = SimpleNamespace(decisions=FakeDecisions("One"))
    question = {"type": "choice", "instructions": "?", "criteria": {"one": "a", "two": "b"}}
    blocks = [text_block("hi")]
    assert ask(client, blocks, question, key="pair") == (("one", 0.8), 1234)
    assert client.decisions.requests == [(MODEL, blocks, {"pair": question})]


def test_usage_prices_the_input_tokens_of_the_model():
    u = usage(1000)
    assert u.model == MODEL and u.input_tokens == 1000 and u.cost_usd == cost(MODEL, {"input_tokens": 1000})
