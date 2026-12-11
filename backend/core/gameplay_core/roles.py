"""The five readers, their checklists, the finding format and the section types. The roles come from the brief's
table of who the analysis is for."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Role:
    title: str
    question: str
    needs: str
    items: dict[str, str] = field(default_factory=dict)


ROLES: dict[str, Role] = {
    "game_designer": Role(
        title="game designer",
        question="How does the game teach the player, and in what order does it open features?",
        needs="a timeline of tutorials and unlocks; the level and minute each feature appears",
        items={
            "tutorial_step": "one guided step or tutorial message: what it teaches, and whether it forces the tap "
            "(a hand, arrow or blocked screen) or only suggests",
            "unlock": "a feature, mode, building, booster or screen opening to the player (an unlock screen, a new "
            "button, a 'reach level N to unlock' notice, with the level it names)",
            "feature_first_use": "the first time the player uses a feature or system that had no unlock screen",
            "core_and_meta": "the core action the player repeats and the long-term goal on top of it",
            "other": "anything else a game designer would want from the first hours",
        },
    ),
    "level_designer": Role(
        title="level designer",
        question="Where is the first wall, and how does difficulty grow?",
        needs="the difficulty curve; attempts and fails per level; new mechanics and blockers; a frame of each level",
        items={
            "level_attempt": "one per attempt at a level: level number, result (win, fail or quit), goal and limits "
            "(moves, time) if shown, blockers and boosters seen, difficulty label if shown; proof = "
            "the level's board or its result screen",
            "new_mechanic": "the first appearance of a mechanic, obstacle (blocker) or booster",
            "difficulty_label": "a level marked as harder (Hard, Super Hard and the like)",
            "first_wall": "where progress first slows sharply: repeated fails on one level, or a shortage that "
            "stops play",
            "other": "anything else a level designer would want from the first hours",
        },
    ),
    "economy_designer": Role(
        title="economy designer",
        question="How much does the player earn and spend, and when do resources stop being enough?",
        needs="currency balance over time; sources and sinks; the first shortage of lives, energy or another gating "
        "resource",
        items={
            "balance_reading": "a visible amount of a currency or resource (coins, gems, lives, energy, dice and so "
            "on) at a moment",
            "source": "the player gains a resource: which, how much, from what (level reward, chest, daily reward, "
            "event, ad, purchase)",
            "sink": "the player spends a resource: which, how much, on what (booster, extra moves, building, continue)",
            "gating_resource": "a resource without which play stops (lives, energy, dice): its maximum and refill time "
            "if shown",
            "shortage": "the player runs out of, or lacks enough of, a resource",
            "other": "anything else an economy designer would want from the first hours",
        },
    ),
    "producer": Role(
        title="producer",
        question="What is the pace of the first hours, and what holds the player back?",
        needs="progression pace; gating points and timers; key findings on one page",
        items={
            "progress_point": "the progression unit reached at a moment (for example level 10 at 12:30), whenever it "
            "is visible",
            "gating_point": "the player has to wait, collect something or pay to continue",
            "timer": "any countdown or waiting time shown: what it is for and how long",
            "session_break": "the player leaves the game, the app restarts, or the recording jumps",
            "key_finding": "something a producer should read first",
            "other": "anything else a producer would want from the first hours",
        },
    ),
    "monetization": Role(
        title="monetization and LiveOps manager",
        question="When and how does the game start selling?",
        needs="the first offer and the first ad; the price ladder; bundle contents; offers the game shows vs offers "
        "the player opens; the first events",
        items={
            "ad": "an ad: interstitial (the game shows it on its own) or rewarded (the player chooses to watch it for "
            "a reward; name the reward), what triggered it, how long it ran",
            "offer": "an offer to buy something for real money: title, price, contents, timer, and whether the game "
            "showed it on its own (forced) or the player opened it",
            "shop_visit": "the player opens the shop: what is on sale and at what prices",
            "price_point": "one real-money price seen, with what it buys",
            "liveops_event": "a time-limited event, tournament, competition or milestone reward: name, reward, "
            "duration",
            "other": "anything else a monetization or LiveOps manager would want from the first hours",
        },
    ),
}

FINDING_RULES = (
    "Each image has a black strip above it with its time in the recording, in seconds and as minutes:seconds; "
    'for example "75.25s 1:15" is 75.25 seconds in. A finding gives:\n'
    "- item: what kind of finding it is, from the checklist;\n"
    "- summary: one line saying what happened, with the numbers you can read;\n"
    "- t_start and t_end: seconds into the recording, from the strips (t_end null for a moment);\n"
    "- level: the player's progression unit at that moment (such as the level number) if known, else null;\n"
    "- fields: name and value pairs with every detail you can read or work out (price, contents, result, amount, "
    "currency, reward, duration...);\n"
    '- evidence: "read" when the fact is visible in the proof frame, "inferred" when you concluded it from '
    "several frames or from context;\n"
    "- confidence: from 0 to 1;\n"
    "- proof_t: the seconds of the one image that best shows it, exactly as written in its strip;\n"
    "- note: anything else about it the reader would want to know, in your own words, else null.\n"
    "Give every occurrence its own finding, with its own time and proof (every level attempt, every ad, every offer, "
    "every shop visit). A summary across several occurrences (a pattern, a count, a trend) is welcome as an extra "
    "finding, but never in place of theirs. One occurrence can give several findings: for different roles, or for "
    "different checklist items (a result screen can hold a level attempt, a reward and a coin balance)."
)

AD_DEFINITION = (
    "an advertisement for an app or game other than the one being played: its video, gameplay or playable demo, end "
    "card, close or feedback screen, and the app-store or browser pages it opens; it usually shows that app's own "
    "name or icon with an Install, Get or Play button"
)

SECTION_TYPES: dict[str, str] = {
    "gameplay": "the game being played: a level, puzzle board, battle or turn in progress, whatever is shown over it, "
    "such as a tutorial guide, an instruction, a card or a popup",
    "menu": "the game's own screens between play: the hub, level map, village or base, level select, shop, the "
    "result screen after a level or battle, and every panel, popup or guide shown over them",
    "loading": "a loading or start-up screen (logo or title art, loading bar, spinner or waiting message), or a moment "
    "between two screens in which neither can be recognised: a blank, black or white frame, full-screen "
    "clouds, a fade or a slide",
    "ad": AD_DEFINITION,
    "system": "the phone's own screens or the screen recorder's, filling the screen instead of the game: home or lock "
    "screen, the recorder's start screen",
}
# Section types the heatmap and the default set leave out: an ad shows another app
SKIPPED_SECTIONS = ("ad",)
SECTION_RULE = (
    "A popup, panel, card, prompt, keyboard, tutorial guide or instruction shown over a screen does not "
    "change its type: name the screen underneath. A screen that can still be recognised under a fade, "
    "slide or clouds gets that screen's type."
)


def checklist_text(role: str) -> str:
    r = ROLES[role]
    return f"Question of the {r.title}: {r.question}\nWhat they need to see: {r.needs}.\nChecklist:\n" + "\n".join(
        f"- {k}: {v}" for k, v in r.items.items()
    )


def finding_schema(items: list[str]) -> dict:
    """JSON schema of one finding as a model writes it (strict tool input)."""

    def nullable(t: str) -> dict:
        return {"anyOf": [{"type": t}, {"type": "null"}]}

    props = {
        "item": {"type": "string", "enum": list(items)},
        "summary": {"type": "string"},
        "t_start": {"type": "number"},
        "t_end": nullable("number"),
        "level": nullable("string"),
        "fields": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"name": {"type": "string"}, "value": {"type": "string"}},
                "required": ["name", "value"],
                "additionalProperties": False,
            },
        },
        "evidence": {"type": "string", "enum": ["read", "inferred"]},
        "confidence": {"type": "number"},
        "proof_t": {"type": "number"},
        "note": nullable("string"),
    }
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}
