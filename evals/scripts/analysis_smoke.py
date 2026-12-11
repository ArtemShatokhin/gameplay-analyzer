"""Paid smoke run of `analysis.sonnet` on the first SECONDS of Pixel Flow Day 1 #1, from the prepared inputs in
data/pf_day1_1 (gameplay_evals.pixel_flow). It calls the Anthropic API, so it costs money; run it deliberately.

    uv run --package gameplay-evals python evals/scripts/analysis_smoke.py --until 180 --out <folder>

Prints each turn's tool calls, cache use and cost, and writes the step's output to <folder>/analysis.json.
"""

import argparse
import json
import time
from pathlib import Path

from common import setup

from gameplay_analysis.sonnet import SonnetAnalysis
from gameplay_core.steps import AnalysisInput, BudgetExceeded, check_output
from gameplay_evals import pixel_flow


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--until", type=float, required=True, help="use only the first SECONDS of the video")
    ap.add_argument("--out", type=Path, required=True, help="folder for analysis.json")
    a = ap.parse_args()
    ctx, client = setup("analysis-smoke")
    video = pixel_flow.video(until=a.until)
    inputs = AnalysisInput(video=video, frames=pixel_flow.frames(a.until), sections=pixel_flow.sections(a.until))
    print(f"{len(inputs.frames)} key frames, {len(inputs.sections)} sections, model {ctx.settings.analysis_model}")
    start, status = time.time(), "done"
    try:
        out = SonnetAnalysis(client).run(ctx, inputs)
    except BudgetExceeded as e:
        out, status = e.output, f"budget: {e}"
    check_output("analysis", video, out)
    minutes = (time.time() - start) / 60
    for i, (msg, u) in enumerate(zip(client.turns, ctx.usage, strict=True), 1):
        calls = ", ".join(f"{b.name}({json.dumps(b.input)[:60]})" for b in msg.content if b.type == "tool_use")
        print(
            f"{i:3}. in {u.input_tokens:6} write {u.cache_creation_input_tokens:6} read {u.cache_read_input_tokens:7} "
            f"out {u.output_tokens:6} ${u.cost_usd:.4f} {msg.stop_reason}: {calls}"
        )
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "analysis.json").write_text(out.model_dump_json(indent=2), encoding="utf-8")
    total = sum(u.cost_usd for u in ctx.usage)
    print(
        f"{status}; ${total:.3f}, {minutes:.1f} min, {len(ctx.usage)} turns; {len(out.findings)} findings, "
        f"{len(out.reports)} reports, {len(out.sections)} relabels; {a.out / 'analysis.json'}"
    )


if __name__ == "__main__":
    main()
