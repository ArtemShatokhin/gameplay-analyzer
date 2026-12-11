"""The 180 blind proof-frame cards and the reviewers' verdicts on them (data/ftue_eval), and the scoring of a proof
check's verdicts against the reviewers'. Scoring is code; the verdicts come from the plugin under test.

Reviewer strictness varied (one marked 13 of its 30 specialist cards partly, another 1 of 22), so compare rates, not
single cards (evals/AGENTS.md)."""

import csv
import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from gameplay_core.models import Finding, FrameKind, FrameRef, Verdict

DATA = Path(__file__).resolve().parents[1] / "data" / "ftue_eval"
OPTIONS = ("option1", "option2")  # option1: the five Haiku specialists; option2: the single Sonnet agent


@dataclass(frozen=True)
class Card:
    card: str
    option: str
    finding: Finding
    reviewer: Verdict


def load_cards(video_id: str) -> list[Card]:
    """The cards in card order, each as the Finding it shows (proof at the card's proof time)."""
    with open(DATA / "blind_key.csv", encoding="utf-8") as f:
        option = {r["card"]: r["option"] for r in csv.DictReader(f)}
    reviewer: dict[str, str] = {}
    for part in sorted(DATA.glob("verdicts_part*.csv")):
        with open(part, encoding="utf-8") as f:
            reviewer |= {r["card"]: r["verdict"] for r in csv.DictReader(f)}
    cards = []
    for c in json.loads((DATA / "blind_cards.json").read_text(encoding="utf-8")):
        fields = {k: v for k, v in c.items() if k not in ("card", "proof_t")}
        proof = FrameRef(video_id=video_id, t=c["proof_t"], kind=FrameKind.grab)
        cards.append(Card(c["card"], option[c["card"]], Finding(**fields, proof=proof), Verdict(reviewer[c["card"]])))
    return sorted(cards, key=lambda c: c.card)


def _supported_of_checkable(verdicts: list[Verdict]) -> tuple[int, int]:
    return sum(v == Verdict.supported for v in verdicts), sum(v != Verdict.not_checkable for v in verdicts)


def score(cards: list[Card], verdicts: list[Verdict]) -> dict[str, dict]:
    """Per option and overall: cards, agreement with the reviewer, a confusion table (reviewer -> checker), and
    supported of checkable by each."""
    assert len(cards) == len(verdicts), "one verdict per card"
    out = {}
    for group in (*OPTIONS, "all"):
        pairs = [(c.reviewer, v) for c, v in zip(cards, verdicts, strict=True) if group in ("all", c.option)]
        confusion: dict[str, dict[str, int]] = {}
        for (r, v), n in Counter(pairs).items():
            confusion.setdefault(r.value, {})[v.value] = n
        out[group] = {
            "n": len(pairs),
            "agree": sum(r == v for r, v in pairs),
            "confusion": confusion,
            "reviewer_supported_of_checkable": _supported_of_checkable([r for r, _ in pairs]),
            "checker_supported_of_checkable": _supported_of_checkable([v for _, v in pairs]),
        }
    return out


def table(s: dict[str, dict]) -> str:
    """The score as a Markdown table, then each group's confusion table."""
    lines = [
        "| Cards | n | Same verdict as the reviewer | Supported of checkable: reviewers | checker |",
        "|---|---|---|---|---|",
    ]
    for group, g in s.items():
        rs, rc = g["reviewer_supported_of_checkable"]
        cs, cc = g["checker_supported_of_checkable"]
        lines.append(f"| {group} | {g['n']} | {g['agree']} of {g['n']} | {rs} of {rc} | {cs} of {cc} |")
    names = [v.value for v in Verdict]
    for group, g in s.items():
        lines += [
            "",
            f"{group}: reviewer (rows) against checker (columns)",
            "| | " + " | ".join(names) + " |",
            "|---" * (len(names) + 1) + "|",
        ]
        lines += [
            f"| {r} | " + " | ".join(str(g["confusion"].get(r, {}).get(c, 0)) for c in names) + " |" for r in names
        ]
    return "\n".join(lines)
