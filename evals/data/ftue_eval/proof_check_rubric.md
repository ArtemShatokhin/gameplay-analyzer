# Proof-frame check: rubric (entry 98)

Each card is one finding from an analysis of a screen recording of the mobile game Pixel Flow (first hour of
play). Left: the proof frame, the moment of the recording the finding cites as its proof (cut from the video at
the time printed on the card). Right: the finding, written for one of five readers (game designer, level
designer, economy designer, producer, monetization manager):

- role / item: the reader and the checklist item
- time: when it happens (m:ss, minutes run past 60); level: the game level, if any
- evidence: `read` (read off the screen) or `inferred`; confidence: the writer's own, 0-1
- the summary, then fields (name: value)

The full text of every card is in `blind_cards.json`, in case a card's text is cut off at the bottom.

## Verdict (one per card), judged only on what the proof frame shows

- **supported**: the frame shows what the finding cites it for, and everything the finding states that this frame
  can show (names, numbers, levels, prices, counters, buttons, states) matches the frame.
- **partly**: the frame shows the cited thing, but at least one stated detail that the frame does show is wrong
  (a number, level, price, label, icon or state), or the finding states something about this moment that the
  frame shows differently.
- **wrong**: the frame does not show what the finding cites it for (a different screen or moment), or contradicts
  the finding's main claim.
- **not_checkable**: the main claim is of a kind one frame cannot show (a duration, a sequence, a count over the
  hour, a pattern, a comparison with other moments), and the frame shows the related screen without
  contradicting it. If the frame shows an unrelated screen, the verdict is **wrong**, not not_checkable.

Parts of a finding about other moments (what happened before or after) are neither confirmed nor counted
against it. Judge the part this frame can show.

When small text, a number or an icon is not legible on the card, look closer before deciding:
`python cut_frame.py <seconds> <out.jpg>` writes the full-size frame (592x1280), and
`python cut_frame.py <seconds> <out.jpg> x0,y0,x1,y1` writes a 2x zoom of that region (full-size pixels).
Run it from the scratchpad folder with the base Python (`python`, not the project's .venv).
