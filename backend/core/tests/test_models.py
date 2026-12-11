import pytest
from pydantic import ValidationError

from gameplay_core.models import Finding, FrameKind, FrameRef, Section, SectionSource


def frame(t=12.5):
    return FrameRef(video_id="v1", t=t, kind=FrameKind.settled)


def finding(**kw):
    base = dict(
        role="level_designer",
        item="level_attempt",
        summary="Level 3 won with 4 moves left",
        t_start=10.0,
        t_end=None,
        level="3",
        fields=[{"name": "result", "value": "win"}],
        evidence="read",
        confidence=0.9,
        proof=frame(),
    )
    return Finding(**base | kw)


def test_a_frame_is_a_video_and_a_time_and_survives_json():
    f = frame()
    assert FrameRef.model_validate_json(f.model_dump_json()) == f
    with pytest.raises(ValidationError):
        FrameRef(video_id="v1", t=-1, kind=FrameKind.first)


def test_a_section_needs_a_known_type_and_must_end_after_it_starts():
    Section(video_id="v1", start=0, end=5, type="menu", source=SectionSource.first_pass)
    with pytest.raises(ValidationError):
        Section(video_id="v1", start=0, end=5, type="lobby", source=SectionSource.first_pass)
    with pytest.raises(ValidationError):
        Section(video_id="v1", start=5, end=5, type="menu", source=SectionSource.first_pass)


def test_a_finding_item_must_be_on_its_roles_checklist():
    assert finding().item == "level_attempt"
    with pytest.raises(ValidationError, match="checklist"):
        finding(item="offer")
    with pytest.raises(ValidationError):
        finding(role="artist")


def test_a_finding_can_carry_a_free_text_note():
    assert finding().note is None
    assert finding(note="the counter is half hidden by the hand").note == "the counter is half hidden by the hand"


def test_finding_confidence_is_between_0_and_1():
    with pytest.raises(ValidationError):
        finding(confidence=1.5)
