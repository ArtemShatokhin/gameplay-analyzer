"""The classify and merge questions; the game is never named."""

from gameplay_core.roles import SECTION_TYPES
from gameplay_segments.bursts import NOTHING_NEW, TOOLTIP, Burst
from gameplay_segments.prompts import OPTIONS, classify_question, classify_text, merge_question


def _burst(frames, section_type="menu", kind=""):
    return Burst(frames=frames, start=frames[0], end=frames[-1], section=0, section_type=section_type, kind=kind)


def test_the_classify_question_offers_the_screen_types_a_tooltip_and_nothing_new():
    q = classify_question()
    assert q["type"] == "choice" and q["criteria"] == OPTIONS
    assert {"tutorial", "dialog", "offer", TOOLTIP, NOTHING_NEW} <= set(OPTIONS)


def test_whole_screen_types_are_not_offered_for_a_burst():
    # they describe the big segment itself, not something that appears inside it
    assert not {"gameplay", "home", "loading", "ad", "system", "transition"} & set(OPTIONS)
    assert list(OPTIONS) == [
        "tutorial", "level_complete", "level_failed", "level_select", "shop", "offer", "reward", "unlock", "event",
        "social", "management", "profile", "settings", "dialog", "other", TOOLTIP, NOTHING_NEW,
    ]  # fmt: skip


def test_the_classify_instructions_explain_the_second_pass_and_its_false_positives():
    # the system prompt: the 5 first-pass types, a second pass, code that can trigger on motion with nothing new, the
    # number of options; the options' descriptions travel in criteria, so they are not repeated
    text = classify_question()["instructions"]
    assert all(t in text for t in SECTION_TYPES)
    assert "second pass" in text and "false positives" in text and NOTHING_NEW in text and "17" in text
    assert "a scripted lesson" not in text


def test_tutorial_and_dialog_are_told_apart_by_their_text():
    # an age check right after a tutorial came back as tutorial: each definition says what its text does, and the model
    # is told to read the text
    text = classify_question()["instructions"]
    assert "teaches" in OPTIONS["tutorial"] and "age" in OPTIONS["dialog"]
    assert "read the text" in text.lower() and "frames before" in text


def test_a_guided_step_is_a_tutorial_on_whatever_screen_it_appears():
    # 4:23.4: the guide's arrow at the Town Hall leading into the upgrade panel came back management
    text = classify_question()["instructions"]
    assert "whatever screen" in text and "upgrade panel" in text


def test_a_segment_is_named_by_its_own_frames_not_the_screen_after_it():
    # 6:45: the village panning came back offer, the Offers panel opening in the frames after it
    text = classify_question()["instructions"]
    assert "own frames" in text and "frames after" in text


def test_content_that_appears_in_the_segment_is_never_nothing_new():
    # 0:18.6: the guide appears and says "Welcome Chief!" in the burst's own frames, came back nothing_new
    text = classify_question()["instructions"]
    assert "speech bubble" in text and "absent from the frames before" in text
    assert "never answer nothing_new" in text


def test_the_burst_text_names_the_first_pass_label_and_the_times_but_not_the_game():
    text = classify_text(_burst([70.31, 73.03]))
    assert text == (
        "Here is the sheet for a screen recording of a person playing a mobile game for the first time. The earlier "
        "pass labelled this part of the recording menu. The segment in question starts at 70.31s and ends at 73.03s. "
        "Classify it as one of the 17 options from your instructions."
    )


def test_a_one_frame_burst_is_named_by_its_one_time():
    text = classify_text(_burst([38.0], section_type="gameplay"))
    assert "is the frame at 38.00s" in text and "ends at" not in text and "gameplay" in text


def test_the_merge_question_names_both_bursts_and_their_types():
    q = merge_question(_burst([38.0, 38.6], kind="tutorial"), _burst([40.0, 41.1], kind="dialog"))
    assert set(q["criteria"]) == {"one", "two"}
    text = q["instructions"]
    assert text.startswith("The image is a contact sheet") and "mobile game for the first time" in text
    assert (
        "from 38.00s to 38.60s, classified as tutorial" in text
        and "from 40.00s to 41.10s, classified as dialog" in text
    )
