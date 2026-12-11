# Product

<!-- impeccable:product-schema 1 -->

Drawn from the repo's own docs (`../AGENTS.md`, `AGENTS.md`, `DESIGN.md`, `../deploy/AGENTS.md`,
`../backend/chat/AGENTS.md`). Lines marked *(inferred)* are not stated in those docs.

## Platform

web

## Users

- **Sensor Tower reviewers** judging this take-home. They sign in through Cloudflare Access with any
  `@sensortower.com` address. They take the place of analysts at a mobile game studio: pick one of the 12 pre-uploaded
  gameplay recordings or upload their own, start a run, follow it, then read the findings and ask the chat.
- **The five studio roles the findings are written for:** game designer, level designer, economy designer, producer,
  monetization and LiveOps manager. Each reads their own findings and report.

## Product Purpose

Gameplay Analyzer turns gameplay recordings of a mobile game into findings for the five roles. Each finding has a
proof frame (a video and a time), and each role gets one report. Success: a reviewer goes from a recording to findings
they can check against the exact frame each one came from, and sees what a run cost per hour of video (the figure the
brief asks for).

## Positioning

- Every finding points at the moment of the recording that proves it, and a separate review step checks that proof
  (supported, partly, wrong, not checkable).
- The analysis agent moves through the recording itself (timeline, look, grab). The chat is that same agent continuing
  its own conversation, so answers come from the analysis it did, not a fresh reading.

## Operating Context

- A desktop browser on a laptop or monitor, during a review session. Recordings are 350 MB to 1.4 GB, about 40 to 65
  minutes long.
- A run takes minutes (preprocessing, analysis, review). The reviewer follows it live or comes back to it.
- Hosting: the frontend on Cloudflare, calling `/api` on its own address; the backend on Railway. Frames are cut on
  demand by the API; playback and uploads go straight between the browser and the storage bucket.

## Capabilities and Constraints

- Screens (from `DESIGN.md`): games with search and upload, run page with video and findings, role breakdowns, chat,
  run progress, costs.
- The step list comes from the backend (titles and output kinds): preprocessing steps are still being added.
- A failed run can be retried; a finished run can be rerun from a stage. Fault injection exists as a demo of the
  failure path.
- Spending is limited on the API keys; the app has no spending cap of its own.
- The Clash of Clans recordings are AV1: Safari plays them only on devices with AV1 hardware decoding.
- Terms: run, recording, game, finding, proof frame, proof check, section (gameplay, menu, loading, ad, system and
  others), segment (planned), report, role, checklist item, read on screen or inferred, cost per hour of video.

## Brand Commitments

- Name: Gameplay Analyzer.
- Voice: plain words for a game-studio reader. No em dashes. Never call this work a proof of concept.
- Pinned visual references: a SaaS operations dashboard (style, layout and colouring, "for a
  different service") and a list of ten CSS typography rules. Recorded in the surface brief
  (`.impeccable/surfaces/src-app-tsx.md`).

## Evidence on Hand

- 12 demo recordings from the brief (6.3 GB), pre-uploaded to the bucket, none analysed in advance.
- Real model costs recorded per step and per model call; measured chat costs from an earlier run of a 1-hour recording.
- No testimonials, customers, benchmarks or accuracy figures exist. Never invent them in the UI.

## Product Principles

1. Every claim points at its frame: a finding, a report line or a chat answer links to a time in the recording.
2. The screen leads with what needs a decision (a failed run, a recording not analysed yet) and puts the action right
   there. *(inferred from the reference dashboard's own caption: "a dashboard isn't a report")*
3. The backend describes the pipeline; the UI never hard-codes steps.
4. Cost is shown wherever work is done: per run, per step, per hour of video, per conversation.
