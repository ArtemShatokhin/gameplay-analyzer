# Proof-frame check results (entry 98)

180 findings, 20 per role per option drawn with `ftue_eval.py sample` (seed 1); Option 2 has fewer than 20 in three roles, so it has 80.
Cards were shuffled, the option hidden, and judged by 4 reviewer agents against `proof_check_rubric.md`
(each reviewer saw both options). Joined with `ftue_eval.py tally 0`.

| | Option 1 (Haiku specialists, runs 6 + 10) | Option 2 (Sonnet agent, run 5) |
|---|---|---|
| Cards | 100 | 80 |
| Not checkable from one frame | 8 | 21 |
| Supported, of checkable | 64 / 92 (70%) | 50 / 59 (85%) |
| Partly (a detail wrong) | 26 (28%) | 3 (5%) |
| Wrong | 2 (2%) | 6 (10%) |

Supported / checkable per role:

| Role | Option 1 | Option 2 |
|---|---|---|
| Economy designer | 14/20 | 7/8 |
| Game designer | 14/19 | 13/15 |
| Level designer | 16/19 | 9/12 |
| Monetization | 11/20 | 18/19 |
| Producer | 9/14 | 3/5 |

What the errors are
- Option 1, partly: 9 of 26 are one misreading. The result screen's "80 x2" watch-an-ad button is called a chest, purple box,
  bundle or gem. A text search finds that reading in over 100 of Option 1's findings; Option 2 names it a rewarded-ad doubler (#2110, #2265).
  Four more say "loading bar" where only the word Loading shows. The rest are single wrong details (HUD level, lives icon, a logo's spelling).
- Option 1, wrong: 2, both false details (a store listing that is still the playable ad; the map behind an overlay that is the level screen).
- Option 2, wrong: 6. Two were checked by eye: true claims whose proof frame misses the moment (6 s after the "Five piggies" message;
  0.5 s before the notification prompt). One has a wrong time in the claim (privacy consent "0:28", it is 0:11.5). Three show
  a loading or black screen and were not followed up.
- Option 2, not checkable: 21 of 80, mostly summaries across many levels (pace, unlock schedule, level durations), which one frame cannot prove.

Spot-check: 4 verdicts checked on the frames (C003, C037, C174, C180); all 4 agree with the reviewers.

Reviewer strictness varies: reviewer 1 marked 13 of its 30 Option 1 cards partly, reviewer 3 marked 1 of 22.
Since every reviewer judged both options, the comparison holds, but the percentages are not precise.
