"""The classify and merge questions. The prompts never name the game."""

from gameplay_agent_kit.gemini import RECORDING
from gameplay_core.roles import SECTION_TYPES
from gameplay_segments.bursts import NOTHING_NEW, TOOLTIP, Burst

# Fine screen types without the six that describe a whole screen (gameplay, home, loading, ad, system, transition:
# offered, they compete with nothing_new), with tutorial and dialog told apart by their text (an age check right after a
# tutorial came back as tutorial), then a tooltip and nothing_new, in this order.
OPTIONS: dict[str, str] = {
    "tutorial": "a scripted lesson from the game: its text teaches how to play or tells the player which action to "
    "take next in the game, such as which button to tap, where to drag or what to build, usually with a guide "
    "character speaking, a pointing hand, an arrow or a highlighted spot; over any screen",
    "level_complete": "the result screen after winning a level or battle: stars, score, rewards",
    "level_failed": "the result screen after losing: out of moves or time, defeat, retry offer",
    "level_select": "a separate menu or list for choosing a level, mission, stage or opponent, opened from the hub",
    "shop": "the in-game store or a catalogue for buying items, currency, buildings or units",
    "offer": "a sales popup or offers panel for a priced pack or a limited-time deal",
    "reward": "a reward being granted or claimed: daily reward, gift, chest opening, prize collection",
    "unlock": "a card announcing that a new feature, booster, item, mode or area is now unlocked, often with a Claim "
    "button; the unlocked item's picture can be anything, even a pointing hand",
    "event": "a live or seasonal event, challenge, pass, quest list or news screen",
    "social": "friends, clan, chat, inbox, leaderboard or other players",
    "management": "a panel for upgrading or managing buildings, units, characters, an army or an inventory; also a "
    "building opened on the village or base, shown by its name and its row of buttons, such as Info and Upgrade, "
    "along the bottom",
    "profile": "the player's profile: name or avatar entry, achievements",
    "settings": "the settings or options menu",
    "dialog": "a popup whose text asks the player for information or a decision, or informs them, without teaching how "
    "to play: an age check, a confirmation such as 'Are you sure?', a notice, terms of service, a privacy, consent or "
    "permission request, an error or connection message; it has buttons or a field to answer. Popups for a sale, a "
    "reward, an unlock, the player's profile or the settings have their own options",
    "other": "none of the above",
    TOOLTIP: "a small hint or label pointing at a button or feature, such as 'Reach Level 18 to unlock Daily "
    "Rewards!', without a tutorial character",
    NOTHING_NEW: "nothing new appears: what the frames before the change showed simply goes on, such as ordinary play "
    "or an idle animation",
}
MERGE_OPTIONS = {
    "one": "parts of one segment: steps of the same tutorial, or the same popup, panel or tooltip changing",
    "two": "two separate segments, such as two independent tooltips or popups, or a tutorial and an unrelated popup",
}
SHEET = (
    "a contact sheet: a grid of frames in time order, from left to right and top to bottom, each with its time on a "
    "black strip above it"
)


def _clock(t: float) -> str:
    """Seconds as the sheet's time strips show them first (gameplay_media.images.label: '38.60s 0:38')."""
    return f"{t:.2f}s"


def classify_question() -> dict:
    """The system prompt, the same for every burst. The options and their descriptions travel in criteria, which the
    Decisions API gives the model with the question, so they are not listed here."""
    return {
        "type": "choice",
        "instructions": "You classify footage from screen recordings of people playing a mobile game for the first "
        f"time. An earlier pass already labelled every part of each recording with one of {len(SECTION_TYPES)} "
        f"high-level types: {', '.join(SECTION_TYPES)}. This is a second pass. A preprocessing step found segments "
        "inside those parts where a region of the screen that usually stays still changed; such a segment may hold "
        "new content within its part, such as a tutorial, a popup or a tooltip.\n\n"
        f"You receive {SHEET}. It shows a few frames just before the segment in question, every frame of the "
        f"segment, and a few frames just after it. Classify the segment as one of the {len(OPTIONS)} options.\n\n"
        "Tutorial and dialog both put text over the game, so read the text on the screen to tell them apart: a "
        "tutorial's text teaches how to play or points to the next action in the game; a dialog's text asks for "
        "information or a decision, or informs. A guided step is a tutorial on whatever screen it appears: when a "
        "guide character, a pointing hand or an arrow tells the player what to do in the shop, on an upgrade panel "
        "or on a building's buttons, answer tutorial rather than that screen's own type.\n\n"
        "Name the segment by what its own frames show, from its start time to its end time. The frames before and "
        "after it are only context, for what was already on screen and whether the change goes on: a guide character "
        "in the frames before, or a new screen that opens in the frames after, does not decide the segment's type.\n\n"
        "Important: the preprocessing step is plain code and has false positives: segments triggered by motion that "
        "carries no information, such as ordinary play or an idle animation. If the segment is a clear continuation "
        f"of what comes before it and contains no extra information, answer {NOTHING_NEW}. A guide character, a "
        "speech bubble or a popup that appears in the segment's own frames, absent from the frames before it, is "
        f"extra information: never answer {NOTHING_NEW} for such a segment.",
        "criteria": OPTIONS,
    }


def classify_text(burst: Burst) -> str:
    """The user prompt, sent before the sheet."""
    a, b = burst.frames[0], burst.frames[-1]
    when = f"is the frame at {_clock(a)}" if a == b else f"starts at {_clock(a)} and ends at {_clock(b)}"
    return (
        f"Here is the sheet for {RECORDING}. The earlier pass labelled this part of the recording "
        f"{burst.section_type}. The segment in question {when}. Classify it as one of the {len(OPTIONS)} options "
        "from your instructions."
    )


def merge_question(a: Burst, b: Burst) -> dict:
    return {
        "type": "choice",
        "instructions": f"The image is {SHEET}, from {RECORDING}. Two changes were found close together: the first "
        f"from {_clock(a.frames[0])} to {_clock(a.frames[-1])}, classified as {a.kind}; the second from "
        f"{_clock(b.frames[0])} to {_clock(b.frames[-1])}, classified as {b.kind}. The other frames show the screen "
        "just before and just after each. Are they one segment or two?",
        "criteria": MERGE_OPTIONS,
    }
