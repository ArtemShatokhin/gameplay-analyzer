from types import SimpleNamespace

import pytest

from gameplay_core import stubs
from gameplay_core.stubs import paced
from gameplay_core.testing import fits_schema, watched


def test_a_stub_reports_each_piece_of_work_spread_over_the_stub_seconds(monkeypatch):
    slept = []
    monkeypatch.setattr(stubs.time, "sleep", slept.append)
    ctx, _, progress = watched(SimpleNamespace(stub_step_seconds=3.0))
    assert list(paced(ctx, ["a", "b", "c"])) == [0, 1, 2]
    assert [(p.message, p.done, p.total) for p in progress] == [("a", 0, 3), ("b", 1, 3), ("c", 2, 3)]
    assert sum(slept) == pytest.approx(3.0)


def test_stubs_are_instant_unless_the_setting_says_otherwise(monkeypatch):
    monkeypatch.setattr(stubs.time, "sleep", lambda s: pytest.fail("slept"))
    ctx, _, progress = watched()
    assert list(paced(ctx, ["a"])) == [0] and len(progress) == 1


def test_fits_schema_checks_required_fields_enums_and_nested_items():
    schema = {
        "type": "object",
        "properties": {
            "kind": {"type": "string", "enum": ["a", "b"]},
            "items": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {"n": {"type": "number"}},
                    "required": ["n"],
                    "additionalProperties": False,
                },
            },
        },
        "required": ["kind", "items"],
        "additionalProperties": False,
    }
    assert fits_schema(schema, {"kind": "a", "items": [{"n": 1}]})
    assert not fits_schema(schema, {"kind": "c", "items": []})
    assert not fits_schema(schema, {"kind": "a", "items": [{}]})
    assert not fits_schema(schema, {"kind": "a", "items": [], "extra": 1})
