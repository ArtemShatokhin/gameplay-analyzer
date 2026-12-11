"""Paid: scores `proof_check.claude` on the blind proof-frame cards against the reviewers' verdicts. The cards'
findings go through the plugin as one step over Pixel Flow Day 1 #1 with the prepared key frames in data/pf_day1_1.
It calls the Anthropic API, so it costs money; run it deliberately.

    uv run --package gameplay-evals python evals/scripts/proof_cards.py --model claude-haiku-5-5 --limit 10 --out <dir>

Writes <dir>/checks.json (card, option, reviewer verdict, the checker's verdict, reason, moved proof time) and prints
the score, the cost and the time per card.
"""

import argparse
import json
import time
from pathlib import Path

from common import setup

from gameplay_core.models import Verdict
from gameplay_core.steps import BudgetExceeded, ProofCheckInput, check_output
from gameplay_evals import pixel_flow
from gameplay_evals.proof_cards import load_cards, score, table
from gameplay_proof_check.claude import ClaudeProofCheck


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, help="the proof check's model, e.g. claude-haiku-5-5")
    ap.add_argument("--limit", type=int, default=None, help="only the first N cards, in card order")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    ctx, client = setup("proof-cards", proof_check_model=a.model)
    video = pixel_flow.video()
    cards = load_cards(video.id)[: a.limit]
    inputs = ProofCheckInput(video=video, frames=pixel_flow.frames(), findings=[c.finding for c in cards])
    start, status = time.time(), "done"
    try:
        out = ClaudeProofCheck(client).run(ctx, inputs)
    except BudgetExceeded as e:
        out, status = e.output, f"budget: {e}"
    check_output("proof_check", video, out)
    seconds = time.time() - start
    done = cards[: len(out.checks)]
    rows = [
        {
            "card": c.card,
            "option": c.option,
            "reviewer": c.reviewer.value,
            "checker": k.verdict.value,
            "reason": k.reason,
            "moved_t": k.moved_proof.t if k.moved_proof else None,
        }
        for c, k in zip(done, out.checks, strict=True)
    ]
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "checks.json").write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")
    print(table(score(done, [Verdict(r["checker"]) for r in rows])))
    total = sum(u.cost_usd for u in ctx.usage)
    n = max(len(done), 1)

    def tokens(kind: str) -> int:
        return sum(getattr(u, kind) for u in ctx.usage)

    print(
        f"\n{status}; {a.model}: ${total:.3f} for {len(done)} cards (${total / n:.4f} per card), "
        f"{seconds / n:.1f} s per card, {len(ctx.usage) / n:.1f} turns per card, "
        f"{sum(r['moved_t'] is not None for r in rows)} moved proofs; cache read {tokens('cache_read_input_tokens')}, "
        f"write {tokens('cache_creation_input_tokens')}, uncached {tokens('input_tokens')} input tokens; "
        f"{a.out / 'checks.json'}"
    )


if __name__ == "__main__":
    main()
