from collections import Counter

from gameplay_core.models import Evidence, Finding, FrameKind, FrameRef, Verdict
from gameplay_evals import pixel_flow
from gameplay_evals.proof_cards import Card, load_cards, score, table


def test_the_blind_cards_join_their_option_and_the_reviewers_verdict():
    cards = load_cards("pf_day1_1")
    assert len(cards) == 180 and cards[0].card == "C001" and cards[-1].card == "C180"
    assert Counter(c.option for c in cards) == {"option1": 100, "option2": 80}
    assert Counter(c.reviewer for c in cards) == {"supported": 114, "partly": 29, "not_checkable": 29, "wrong": 8}
    first = cards[0].finding
    assert (first.role, first.item, first.proof.t, first.summary[:11]) == (
        "economy_designer",
        "balance_reading",
        69.51,
        "Start state",
    )


def test_the_reviewers_own_option2_result_is_the_one_entry_98_reports():
    option2 = [c for c in load_cards("pf_day1_1") if c.option == "option2"]
    counts = Counter(c.reviewer for c in option2)
    assert (counts["supported"], len(option2) - counts["not_checkable"]) == (50, 59)
    assert (counts["partly"], counts["wrong"]) == (3, 6)


def card(name, option, reviewer):
    f = Finding(
        role="producer",
        item="other",
        summary="s",
        t_start=1.0,
        evidence=Evidence.read,
        confidence=1,
        proof=FrameRef(video_id="v", t=1.0, kind=FrameKind.grab),
    )
    return Card(card=name, option=option, finding=f, reviewer=Verdict(reviewer))


def test_score_counts_agreement_and_supported_of_checkable_per_option_and_overall():
    cards = [
        card("C1", "option1", "supported"),
        card("C2", "option1", "partly"),
        card("C3", "option2", "wrong"),
        card("C4", "option2", "not_checkable"),
    ]
    s = score(cards, [Verdict.supported, Verdict.supported, Verdict.wrong, Verdict.supported])
    assert s["all"]["agree"] == 2 and s["all"]["n"] == 4
    assert s["option1"]["confusion"] == {"supported": {"supported": 1}, "partly": {"supported": 1}}
    assert s["option2"]["checker_supported_of_checkable"] == (1, 2)
    assert s["option2"]["reviewer_supported_of_checkable"] == (0, 1)
    assert "| option2 | 2 | 1 of 2 |" in table(s)


def test_the_pixel_flow_inputs_have_the_prepared_frames_and_sections():
    frames = pixel_flow.frames()
    assert Counter(f.kind for f in pixel_flow.frames(180)) == {"heatmap": 83, "settled": 36, "first": 33}
    assert frames == sorted(frames, key=lambda f: f.t) and len(frames) > 1000
    sections = pixel_flow.sections(180)
    assert len(sections) == 11 and sections[0].start == 0 and sections[-1].end == 180
    assert (sections[1].start, sections[1].type) == (20.5, "menu")
