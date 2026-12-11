# Frontend design

The feature list, turned into screens, flows and the data each one needs.
The visual style follows two references (a SaaS operations dashboard for look, layout and colour; ten CSS typography
rules). They and the direction taken from them are in the surface brief
`.impeccable/surfaces/src-app-tsx.md`; the product facts the design rests on are in `PRODUCT.md`. This file covers
structure and behaviour; the visual system is added here as its own section once it is built.
Routes marked **new** do not exist yet; their final shape is settled in `backend/api/AGENTS.md` before the build.

## Navigation
- A left sidebar, as in the reference dashboard (it replaces the top bar planned here before): the brand (Sensor Tower's
  icon from its logo, no wordmark, black with no tile behind it, beside the app's name), a game search,
  **Games** and **Costs** with counts, a **Live** group (running, queued and failed runs, each opening its run page),
  then the list of games.
- No "Needs you" queue on the Games screen. Failed runs are in the sidebar's Live group; recordings not analysed are
  on their game's page.
- Hash routes (the app already routes by the URL hash): `#/games`, `#/games/<game id>`, `#/runs/<job id>` (a run:
  its progress while it runs, its results when done), `#/costs`.
- The current screens (jobs list, new job, job page) fold into these: the job page becomes the run page, and the
  new-job form becomes the "Analyse this recording?" dialog.

## 1. Games
- A grid of large game cards: cover image, name, number of recordings and how many are
  analysed.
- A search box above the grid filters games by name as you type.
- **Upload a recording:** choose a file, then pick an existing game or type a new game name. The file picker is a
  drop target (no browser file button): empty, "Choose a recording" with "or drop it here";
  picked, the file's row (name truncated in the middle, size, a Change pill), and while it uploads its progress takes
  the size's place. A dropped file that isn't a video is turned away; one the browser can't type goes through, and the
  run's first step says if it isn't a video. The upload goes straight to storage (see `deploy/AGENTS.md`, hosting).
  The game field lists the games whose names hold what's typed (the typed part in bold, each with its recording
  count) in a styled list under the field, picked by mouse or by the arrow keys and Enter; Escape closes the list only.
  No browser datalist, and no note under the field saying which game the recording goes to, since that over-explains.
  The recording then shows under its game as not analysed.
- **Add a game**, beside Upload a recording: the icon as a square tile beside the name field, the
  way the game will show. The tile takes a click or a dropped image (PNG, JPEG, WebP or GIF; anything else is refused
  on the spot, since the API would refuse it after the game is made), shows the picked icon, and has a small button to
  take it off. No browser file button. The name field takes focus when the dialog opens. A name that's already a game
  can't be added again; the dialog links to that game instead. The new game's page opens.
- Clicking a card opens the game's recordings: label (the file name), length, and a status badge per recording:
  **Not analysed**, **Running** (with the current step), **Analysed** (date and cost), **Failed**.
  - The name takes the free width; length, state and the row's buttons sit together on the right, since spread-out
    columns looked untidy. A length no run has read yet is read by the browser from the
    file's metadata, as the game covers do.
  - Each row has a "⋯" menu: **Rename** turns the name into a field in place (the name before the extension starts
    selected; Enter or leaving the field saves, Esc cancels); **Delete** asks first, naming the file, and says its
    runs, findings and chats go with it when it has any. The API's refusal (a run still going) shows in that dialog.
  - Analysed: opens its latest finished run.
  - Not analysed: a dialog "Analyse this recording?" with the steps it will run and what earlier runs cost per hour
    of video (the costs route's figure, finished live runs only; before one has finished it says there's no estimate
    yet). Nothing else: every run is live, so there is no plugin
    choice and no failure demo; the backend's default plugin runs each step.
  - Running or failed: opens the run page (progress, or the error with Retry, which resumes at the failed step).
- Empty state: no games yet, with the upload button.
- Cover image: an uploaded icon if the game has one, else the full-size frame from the middle of its first recording
  (the start is usually a splash or loading screen). Either fills the cover. A recording no run
  has read yet has no length on file, so the browser reads it from the video first.

Data: **new** games list with search and counts, create a game, a game's recordings with each one's latest run;
**new** three-step upload; `POST /jobs`, `GET /plugins` (exist).

- On a phone (720 px and under) each recording is a stacked row: the name on a line of its own, then the length,
  the state and the buttons. A tap anywhere on the row opens its run, as the wide name cell does on a desktop.

## 2. Run page: video and findings
- **Video player** with normal controls (play, pause, seek, speed), and buttons to step to the previous or next key
  frame. No sentence explaining them: obvious controls get no written explanation.
- The player box has a fixed height; any recording, portrait phone captures included, is letterboxed inside it,
  never cropped.
- The views (Findings, Reports, Steps, Chat) sit in the head beside the title. When the page is one column (1180 px
  and under) they move under the timeline, at the head of the panel they switch; on a phone they span the width.
- **Timeline** under the player (redone: the earlier dot matrix with key-frame columns was unreadable): a key
  ("Findings per minute", the section types present, and "Parts" when the run has named parts), then up to three rows
  on one time axis.
  - Findings counted per stretch of the recording as bars. A real hour has 100 to 400 findings, many seconds apart, so
    numbered markers would pile up; the stretch is the shortest of 1 s to 1 h whose bar stays at least 6 px wide.
    Hovering a bar lists its findings; clicking it shows the first. The bar holding the chosen finding is marked.
  - The sections as one coloured band, named inside where the name fits. A real hour has about 150 sections, most
    under a second wide on screen, so each pixel takes the type that covers most of its time. Hovering shows the time,
    the type and the key frame there; clicking seeks; the arrow keys step along the axis.
  - The named parts (the segments step: a tutorial, a dialog, a shop visit) as ticks on a lane under the band, at
    least 2 px wide: a part is a couple of seconds, under a pixel on an hour. One ink for every kind, since a run
    names a dozen kinds or more; hovering the lane points at the nearest part and shows its kinds, its start and
    end, and its first frame; clicking seeks to its start. The parts must show on the timeline.
  - The playhead runs through all the rows. The run's cost sits on the key's row.
  - Zoom: the zoom out and zoom in buttons on the key's row (Show all appears after them once
    zoomed, so they don't move), the + and - keys on the band, and Ctrl or Cmd with the wheel or a trackpad pinch
    around the pointer. Each step is 2 times; one wheel notch is one step. It stops where the axis marks every 5
    seconds, its finest step (about 47 seconds on screen at 600 px). Zoomed in, every row draws only the window: the
    findings stretch, the axis step and the bar heights follow the window. A thin overview of the whole recording
    (its sections, the window outlined, the rest faded, the playhead) appears under the axis: dragging the window pans,
    pressing elsewhere moves it there; a sideways scroll or Shift with the wheel pans too. When the playhead leaves
    the window (playing on, or a click on a finding), the window centres on it; panning away while paused stays.
- **Findings panel** beside the video, held in view while the page scrolls: grouped by role, then checklist item,
  with filters for role, flagged findings and a text search. Each finding shows its proof thumbnail (the check's
  better frame when it moved it), summary, number, time, confidence and level. The "read or inferred" filter and
  label are gone, and so is the proof-check box: only a disputed or partly supported finding
  says so, with the check's reason.
- **Clicking a finding** anywhere on its card seeks the video to the finding's own time (not the start
  of the finding's section) and highlights the finding and its bar. When less than half the
  player is on screen, the page scrolls up to it. The proof thumbnail opens the full-size proof frame.
- Optional: a "follow the video" toggle that highlights the findings at the current play time.

Data: `GET /jobs/{id}`, `/findings`, `/sections`, `/reports`, `/roles`, the frame route (exist); **new** a playback
URL for the recording.

Playback notes (read from the files, not tried in a browser):
- All 12 recordings keep their MP4 index at the end of the file (boxes ftyp, free, mdat, moov). Browsers that use
  range requests fetch the end first, so playback starts a little later; moving the index to the front at upload
  (a copy, no re-encoding) would make starting and seeking faster.
- The Clash of Clans recordings are AV1. Current Chrome, Edge and Firefox decode it; Safari only on devices with AV1
  hardware decoding.

## 3. Role breakdowns
- The run page's tab for them reads **Reports**. Inside it, one chip per role (game designer,
  level designer, economy designer, producer, monetization).
- The report (Markdown) and the checklist only; the role's question is not shown. Every time
  cited in the report (such as 12:34) is a link that seeks the video.
- Beside the report: the role's findings by checklist item. Items with no findings show "nothing found", so gaps are
  visible at a glance.

Data: all exists (`/reports`, `/findings?role=`, `/roles`).

## 4. Chat
- The run page's fourth view, after Steps, in the panel on the right (under the timeline it was too
  small). Its expand button grows the panel leftwards to the navigation, over the recording and its timeline,
  never as a pop-up; the conversation keeps a reading width. Esc, clicking a time or finding in it, or another view
  collapses it. On one column it just comes up to the top. Before the run ends it shows, with the question box off.
  Answers stream in.
- Beside the recording and expanded alike, the panel reaches the window's foot from wherever it starts, with the
  question box at the bottom; on one column, under the recording, it keeps 85% of the
  window's height.
- An empty conversation shows three example questions as whole-width rows with an arrow, right above the question
  box (pills at the top were far from the box). One fills the box and puts the cursor in
  it, so Enter asks it; it never asks by itself.
- Times and finding numbers in answers are links (seek the video, highlight the finding); frames the agent shows
  render as images from the frame route.
- Conversations are kept per run and can be reopened; a "new conversation" button. No price in the chat; what
  chat costs is on the Costs page.

- The analysis agent itself answers, continuing its own conversation. Runs it cannot continue get a fresh
  conversation with the same set-up. No explanatory lines in the panel.
- The first question can take longer: the agent's whole analysis (about 225,000 tokens for an hour) is read again.

Data: **new** conversations and messages routes, answers as server-sent events (`backend/chat/AGENTS.md`).

## 5. Run progress
While a run is queued or running, the run page shows the run itself:
- **The step list comes from the backend**, never hard-coded: preprocessing steps are still being added. Steps are grouped
  by stage (preprocessing, analysis, review); each shows its plain title (such as "Picking key frames",
  "Sorting the recording into sections"), status, the plugin that ran it, duration, cost so far, how many earlier
  attempts failed (when any), progress (a message, and x of y when known) and its error with Retry or "rerun from
  here". No plugin version and no "attempt 1": they say nothing to a reader.
- **What each finished step produced**, shown by the kind of output, not by step name, so a new step that outputs
  frames gets the frames view without frontend work:
  - frames: the count only. No pictures: a recording has hundreds to thousands of key frames, and a few of them say
    nothing;
  - sections: a coloured bar over the recording's length with counts per type;
  - segments: how many parts, and how many of each kind, most first (a part joined from several bursts counts once
    per kind); the parts themselves are on the timeline;
  - default frames: the count only, like the key frames;
  - findings and reports (analysis): a live feed of the agent's actions ("Looked at 3:35 to 8:00", "Recorded 4
    findings for the producer") and the roles whose reports are done;
  - proof checks: counts by verdict.
- When the run finishes, the page switches to the results (sections 2 to 4).

Data: `GET /jobs/{id}` polled while the run is active (exists); **new** step titles and output kinds, progress per
step, cost written as it is spent, the analysis agent's actions, frames by step.

## 6. Costs
- Totals for all runs and for chat.
- **Cost per hour of video**, the figure the brief asks for.
- A table of runs: game, recording, length, date, cost, cost per hour. Expanding a run shows each step and each
  model (requests, tokens, cost).
- On a phone (720 px and under) each run is a stacked row: the name and Details, then Game, Length and Date, then
  Cost, Per hour and Chat, each value with its label. A run's table by model scrolls sideways in its own box; nothing
  widens the page.
- Per step across runs: the average cost per hour of video.
- A note on what is not counted: hosting and storage.

Data: **new** cost summary route. Model calls are priced already (Claude and Gemini, `backend/core/prices.py`).

## Rules carried over from AGENTS.md
Frames load from the frame route, never as base64 in state; server state through TanStack Query only; plain words
for a game-studio reader, no em dashes, never "proof of concept"; tests check what the analyst sees.
