# docs

The two documents for Sensor Tower, in Russian, their figures and their PDF build.

## Files
- `design.md`: the design document (the brief's part 1). At most 6 A4 pages; due together with the code.
- `service.md`: the service walkthrough (part 2: how the parts connect in code, one run end to end, a failing step).
  It is walked through in a recording, so it follows the code in the order the recording shows it and names the files.
- `figures/make_figures.py`: draws the figures as SVG (`python docs/figures/make_figures.py`, no dependencies).
  Each figure is laid out by hand on a 900-unit-wide canvas; check a changed figure by eye in a browser.
- `build_pdf.py`: `uv run --no-project --with markdown python docs/build_pdf.py` writes `design.pdf` and
  `service.pdf` (A4, 10 pt Arial) with the figures inlined as vector graphics, through headless Chrome.

## The brief
- The brief is Sensor Tower's task document (Russian); it is not in this repo.
- The document covers what the brief asks for: the approach, the pipeline and models, how failures are handled,
  cost, and what is verified.

## Rules for the design document
- **Verified vs assumed:** mark each claim as measured (give the number and what it was measured on) or assumed.
  Most numbers come from one hour of one game; say so.
- **Sources:** every number comes from a recorded measurement. Recheck each against it before it goes in.
- **Writing:** plain words for a reader who has not seen the project. Explain each part at first mention, with no
  shorthand or internal names (no "step 3" without saying what it is).
- **Wording:** no em dashes, and never call this work a proof of concept.
- **FTUE:** use it only where the brief means a game's first hours, never as the name of the service.
- **Length:** 6 pages is a hard limit for `design.md`. Cut before adding; rebuild the PDF and count its pages.
- **Hosted:** the service is described as hosted (reviewers get a hosted version): no "when hosted", "planned" or
  "not deployed" wording about hosting, and no sign-in description.
- **Proof check:** described as an optional stage kept only for the demo; the analysis is complete without it.
  Costs are given with and without it.
