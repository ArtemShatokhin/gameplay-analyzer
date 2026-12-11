from gameplay_core.roles import FINDING_RULES, ROLES, SECTION_RULE, SECTION_TYPES, checklist_text, finding_schema


def test_five_roles_each_with_a_question_needs_and_an_other_item():
    assert list(ROLES) == ["game_designer", "level_designer", "economy_designer", "producer", "monetization"]
    for r in ROLES.values():
        assert r.title and r.question and r.needs
        assert "other" in r.items


def test_the_five_section_types_in_order():
    assert list(SECTION_TYPES) == ["gameplay", "menu", "loading", "ad", "system"]
    assert "underneath" in SECTION_RULE


def test_checklist_text_lists_every_item():
    text = checklist_text("producer")
    assert text.startswith("Question of the producer:")
    assert all(f"- {k}:" in text for k in ROLES["producer"].items)
    assert "proof_t" in FINDING_RULES


def test_every_occurrence_gets_its_own_finding_and_summaries_come_on_top():
    """The wording "one finding per occurrence" read as "exactly one finding per event"; the next wording forbade
    summaries. An event gets its own finding, may give several, and a summary is an extra finding."""
    assert "one finding per occurrence" not in FINDING_RULES
    assert "Give every occurrence its own finding" in FINDING_RULES
    assert "never in place of theirs" in FINDING_RULES
    assert "One occurrence can give several findings" in FINDING_RULES


def test_finding_schema_is_strict_and_has_every_field():
    s = finding_schema(["ad", "offer"])
    assert s["additionalProperties"] is False
    assert s["required"] == [
        "item",
        "summary",
        "t_start",
        "t_end",
        "level",
        "fields",
        "evidence",
        "confidence",
        "proof_t",
        "note",
    ]
    assert s["properties"]["item"]["enum"] == ["ad", "offer"]
    assert s["properties"]["t_end"] == {"anyOf": [{"type": "number"}, {"type": "null"}]}
    assert s["properties"]["note"] == {"anyOf": [{"type": "string"}, {"type": "null"}]}
