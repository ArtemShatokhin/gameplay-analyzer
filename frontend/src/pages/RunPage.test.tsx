import { cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import type { RunTab } from "../router";
import { mockApi, renderWithQueries, sent } from "../test/helpers";
import { ONE_COLUMN, RunPage } from "./RunPage";

const failedJob = {
  id: "j1",
  video_id: "v1",
  status: "failed",
  plugins: {},
  fail_steps: { analysis: "always" },
  error: "InjectedFailure: fault injected into analysis",
  created_at: "2026-12-10T10:00:00Z",
  steps: [
    {
      id: 1,
      job_id: "j1",
      slot: "ingest",
      plugin: "stub",
      version: "1",
      attempt: 1,
      status: "succeeded",
      cost_usd: 0,
    },
    {
      id: 2,
      job_id: "j1",
      slot: "analysis",
      plugin: "stub",
      version: "1",
      attempt: 1,
      status: "failed",
      cost_usd: 0,
      error: "InjectedFailure: fault injected into analysis (always, attempt 1)",
    },
  ],
};
const finding = {
  index: 0,
  role: "producer",
  item: "session_length",
  summary: "Sessions end after the third level",
  t_start: 65,
  evidence: "read",
  confidence: 0.5,
  proof: { video_id: "v1", t: 65, kind: "settled" },
  fields: [],
  check: null,
};
const responses: Record<string, unknown> = {
  "GET /api/jobs/j1": failedJob,
  "GET /api/videos/v1": {
    id: "v1",
    storage_key: "k",
    filename: "pixel flow day 1.mp4",
    duration: 120,
    width: 1080,
    height: 1920,
    fps: 30,
    codec: "h264",
  },
  "GET /api/plugins": {
    slots: ["ingest", "sampling", "first_pass", "analysis", "proof_check"],
    stages: {
      preprocessing: ["ingest", "sampling", "first_pass"],
      analysis: ["analysis"],
      review: ["proof_check"],
    },
    plugins: {},
    defaults: {},
    steps: {
      ingest: {
        title: "Reading the recording",
        description: "Reads the recording's length.",
        outputs: ["video"],
      },
      sampling: {
        title: "Picking key frames",
        description: "Keeps a frame per scene.",
        outputs: ["frames"],
      },
      first_pass: {
        title: "Sorting the recording into sections",
        description: "Labels each stretch.",
        outputs: ["sections"],
      },
      analysis: {
        title: "Analysing for each role",
        description: "An agent looks through the recording.",
        outputs: ["findings", "reports", "sections"],
      },
      proof_check: {
        title: "Checking the proof frames",
        description: "Checks each proof frame.",
        outputs: ["checks"],
      },
    },
  },
  "GET /api/roles": {
    producer: {
      title: "Producer",
      question: "Where do players stop?",
      items: ["session_length", "pacing"],
    },
  },
  "GET /api/jobs/j1/findings": [finding],
  "GET /api/jobs/j1/reports": [
    {
      role: "producer",
      text: `## Where players stop
- **Level 3 (1:05):** players stop after a long level.

| # | Time |
|---|---|
| 1 | 0:30 |
`,
    },
  ],
  "GET /api/jobs/j1/sections": [
    { video_id: "v1", start: 0, end: 60, type: "menu", source: "first_pass" },
    {
      video_id: "v1",
      start: 60,
      end: 120,
      type: "gameplay",
      source: "first_pass",
    },
  ],
  "GET /api/jobs/j1/frames": [{ video_id: "v1", t: 65, kind: "settled" }],
  "POST /api/jobs/j1/retry": {
    ...failedJob,
    status: "queued",
    error: null,
    fail_steps: {},
  },
};

let fetchMock: ReturnType<typeof mockApi>;
beforeEach(() => {
  fetchMock = mockApi(responses);
});

function show(tab: RunTab = "findings", role?: string) {
  renderWithQueries(<RunPage jobId="j1" tab={tab} role={role} />);
}

test("a failed run says where it stopped and shows each finding next to its proof frame", async () => {
  show();
  expect(await screen.findByText(/Stopped at .*InjectedFailure: fault injected into analysis/)).toBeTruthy();
  const img = (await screen.findByAltText("Proof frame at 1:05")) as HTMLImageElement;
  expect(img.getAttribute("src")).toBe("/api/videos/v1/frame?t=65&size=thumb");
  expect(screen.getByRole("button", { name: /Producer/ })).toBeTruthy();
});

test("the steps view shows the failing attempt's error", async () => {
  show("steps");
  expect(await screen.findByText("InjectedFailure: fault injected into analysis (always, attempt 1)")).toBeTruthy();
  // The plugin's version and a first attempt say nothing.
  expect(screen.queryByText(/^attempt \d/)).toBeNull();
  expect(screen.queryByText("stub v1")).toBeNull();
});

test("retrying a failed run asks the API to resume it without the injected faults", async () => {
  show();
  fireEvent.click(await screen.findByRole("button", { name: "Retry" }));
  await waitFor(() => expect(sent(fetchMock, "POST", "/api/jobs/j1/retry")).toHaveLength(1));
  // A step set to fail always would fail again: Retry always retries.
  expect(await sent(fetchMock, "POST", "/api/jobs/j1/retry")[0].json()).toEqual({ fail_steps: {} });
  expect(await screen.findByText("Queued")).toBeTruthy();
  expect(screen.queryByText(/failure demo/)).toBeNull();
});

test("the run's views sit in the head beside the title, and under the timeline when the page is one column", async () => {
  const follows = (a: Node, b: Node) => !!(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING);
  show();
  let views = await screen.findByRole("navigation", { name: "Run views" });
  expect(follows(views, screen.getByRole("region", { name: "Player" }))).toBe(true);
  cleanup();

  // One column (a phone or a narrow window): the views come after the recording and its timeline, by the panel.
  vi.stubGlobal("matchMedia", (media: string) => ({
    media,
    matches: media === ONE_COLUMN,
    addEventListener: () => {},
    removeEventListener: () => {},
  }));
  try {
    show();
    views = await screen.findByRole("navigation", { name: "Run views" });
    expect(follows(screen.getByRole("region", { name: "Timeline" }), views)).toBe(true);
    expect(screen.getAllByRole("navigation", { name: "Run views" })).toHaveLength(1);
  } finally {
    vi.unstubAllGlobals();
  }
});

test("the timeline zooms in and out with its buttons and the + and - keys", async () => {
  show();
  const zoomIn = await screen.findByRole("button", { name: "Zoom in" });
  const zoomOut = screen.getByRole("button", { name: "Zoom out" }) as HTMLButtonElement;
  // The whole recording shows: nothing to zoom out of.
  expect(zoomOut.disabled).toBe(true);
  expect(screen.queryByRole("button", { name: "Show all" })).toBeNull();
  fireEvent.click(zoomIn);
  expect(zoomOut.disabled).toBe(false);
  fireEvent.click(screen.getByRole("button", { name: "Show all" }));
  expect(zoomOut.disabled).toBe(true);
  expect(screen.queryByRole("button", { name: "Show all" })).toBeNull();

  const slider = screen.getByRole("slider", { name: "Recording timeline" });
  fireEvent.keyDown(slider, { key: "+" });
  expect(screen.getByRole("button", { name: "Show all" })).toBeTruthy();
  fireEvent.keyDown(slider, { key: "-" });
  expect(screen.queryByRole("button", { name: "Show all" })).toBeNull();
});

test("the named parts show on the timeline and, with the frames the analysis reads first, in the steps view", async () => {
  const done = (id: number, slot: string) => ({ ...failedJob.steps[0], id, slot });
  const plugins = responses["GET /api/plugins"] as { stages: Record<string, string[]>; steps: object };
  fetchMock = mockApi({
    ...responses,
    "GET /api/jobs/j1": { ...failedJob, steps: [...failedJob.steps, done(3, "segments"), done(4, "default_set")] },
    "GET /api/plugins": {
      ...plugins,
      stages: { ...plugins.stages, preprocessing: ["ingest", "segments", "default_set"] },
      steps: {
        ...plugins.steps,
        segments: {
          title: "Naming the parts inside each section",
          description: "Names bursts.",
          outputs: ["segments"],
        },
        default_set: { title: "Choosing the frames", description: "Picks frames.", outputs: ["default_frames"] },
      },
    },
    "GET /api/jobs/j1/segments": [
      { video_id: "v1", start: 10, end: 12, kinds: ["tutorial"], burst_ends: [12] },
      { video_id: "v1", start: 30, end: 34, kinds: ["shop", "shop"], burst_ends: [32, 34] },
      { video_id: "v1", start: 70, end: 71, kinds: ["shop", "reward"], burst_ends: [70.5, 71] },
    ],
    "GET /api/jobs/j1/default-frames": [
      { video_id: "v1", t: 10, reasons: ["section_edge"] },
      { video_id: "v1", t: 65, reasons: ["after_burst"] },
    ],
  });
  show("steps");
  expect(await screen.findByText("3 parts")).toBeTruthy();
  const kinds = screen.getByRole("list", { name: "Parts by kind" });
  // A part made of two shop bursts counts once.
  expect(
    within(kinds)
      .getAllByRole("listitem")
      .map((li) => li.textContent),
  ).toEqual(["Shop 2", "Tutorial 1", "Reward 1"]);
  expect(screen.getByText("2 frames")).toBeTruthy();
  expect(within(screen.getByRole("list", { name: "Timeline key" })).getByText("Parts")).toBeTruthy();
});

test("the player plays the recording from the playback route and shows frames when the browser can't play it", async () => {
  show();
  const video = (await screen.findByLabelText("Recording")) as HTMLVideoElement;
  expect(video.getAttribute("src")).toBe("/api/videos/v1/playback");
  fireEvent.error(video);
  expect(await screen.findByAltText("Recording at 0:00")).toBeTruthy();
});

test("clicking anywhere on a finding moves the recording to the finding's time and marks the finding", async () => {
  show();
  fireEvent.click(await screen.findByText("Sessions end after the third level"));
  const video = screen.getByLabelText("Recording") as HTMLVideoElement;
  expect(video.currentTime).toBe(65);
  expect(screen.getByRole("slider", { name: "Recording timeline" }).getAttribute("aria-valuetext")).toBe("1:05");
  expect(screen.getByRole("article").getAttribute("aria-current")).toBe("true");
});

test("a disputed finding says why, shows the check's better frame, and the Flagged filter keeps only such findings", async () => {
  mockApi({
    ...responses,
    "GET /api/jobs/j1/findings": [
      finding,
      {
        ...finding,
        index: 1,
        summary: "The shop opens before the tutorial ends",
        check: {
          finding: 1,
          verdict: "wrong",
          reason: "The frame shows the battle, not the shop.",
          moved_proof: { video_id: "v1", t: 90, kind: "grab" },
        },
      },
    ],
  });
  show();
  expect(await screen.findByText(": The frame shows the battle, not the shop.")).toBeTruthy();
  expect(screen.getByText("Disputed")).toBeTruthy();
  expect(screen.getByAltText("Proof frame at 1:30").getAttribute("src")).toBe("/api/videos/v1/frame?t=90&size=thumb");
  expect(screen.getAllByRole("article")).toHaveLength(2);
  fireEvent.click(screen.getByRole("button", { name: /Flagged/ }));
  expect(screen.getAllByRole("article")).toHaveLength(1);
  expect(screen.queryByText("Sessions end after the third level")).toBeNull();
});

test("a role's breakdown shows its Markdown report with linked times and the checklist items nothing was found for", async () => {
  show("roles", "producer");
  expect(await screen.findByText("Nothing found")).toBeTruthy();
  expect(screen.getByRole("link", { name: "Reports" }).getAttribute("aria-current")).toBe("page");
  expect(screen.queryByText("Where do players stop?")).toBeNull();
  expect(screen.getByRole("heading", { name: "Where players stop" })).toBeTruthy();
  expect(within(screen.getByRole("table")).getByRole("button", { name: "0:30" })).toBeTruthy();
  fireEvent.click(within(screen.getByText(/Level 3/)).getByRole("button", { name: "1:05" }));
  expect((screen.getByLabelText("Recording") as HTMLVideoElement).currentTime).toBe(65);
});

const step = (id: number, slot: string, extra: Record<string, unknown> = {}) => ({
  id,
  job_id: "j2",
  slot,
  plugin: "stub",
  version: "1",
  attempt: 1,
  status: "succeeded",
  cost_usd: 0,
  started_at: "2026-12-10T10:00:00Z",
  finished_at: "2026-12-10T10:00:04Z",
  ...extra,
});
const runningJob = {
  id: "j2",
  video_id: "v1",
  status: "running",
  plugins: {},
  fail_steps: {},
  created_at: "2026-12-10T10:00:00Z",
  steps: [
    step(11, "ingest"),
    step(12, "sampling"),
    step(15, "first_pass"),
    step(13, "analysis", {
      status: "running",
      finished_at: null,
      cost_usd: 0.42,
      progress: { message: "Looking through the recording", done: 3, total: 8 },
    }),
  ],
};
const calls = [
  {
    id: 1,
    step_run_id: 13,
    slot: "analysis",
    tool: "look",
    input: { start: 215, end: 480 },
    output: "",
    is_error: false,
  },
  {
    id: 2,
    step_run_id: 13,
    slot: "analysis",
    tool: "record_findings",
    output: "Recorded.",
    is_error: false,
    input: { role: "producer", findings: [{}, {}, {}, {}] },
  },
  {
    id: 3,
    step_run_id: 13,
    slot: "analysis",
    tool: "grab",
    input: { t: 700 },
    output: "700.0 s is outside source.mp4",
    is_error: true,
  },
];
const running: Record<string, unknown> = {
  ...responses,
  "GET /api/jobs/j2": runningJob,
  "GET /api/jobs/j2/activity": calls,
  "GET /api/jobs/j2/activity?after=3": [],
  "GET /api/jobs/j2/findings": [],
  "GET /api/jobs/j2/reports": [],
  "GET /api/jobs/j2/sections": [],
  "GET /api/jobs/j2/frames": [
    { video_id: "v1", t: 0, kind: "first", slot: "sampling" },
    { video_id: "v1", t: 65, kind: "settled", slot: "sampling" },
  ],
};

test("a running run opens on its steps, with each step's title, progress, output and the agent's actions", async () => {
  mockApi(running);
  renderWithQueries(<RunPage jobId="j2" />);
  const analysis = await screen.findByRole("listitem", {
    name: "Analysing for each role",
  });
  expect(screen.getByRole("link", { name: "Steps" }).getAttribute("aria-current")).toBe("page");
  expect(within(analysis).getByText("Looking through the recording")).toBeTruthy();
  const bar = within(analysis).getByRole("progressbar", {
    name: "Analysing for each role progress",
  });
  expect([bar.getAttribute("value"), bar.getAttribute("max")]).toEqual(["3", "8"]);
  expect(within(analysis).getByText("3 of 8")).toBeTruthy();
  expect(within(analysis).getByText("$0.42")).toBeTruthy();

  expect(await within(analysis).findByText("3 actions by the agent")).toBeTruthy();
  expect(within(analysis).getByText(/Recorded 4 findings for the Producer/)).toBeTruthy();
  expect(within(analysis).getByText("700.0 s is outside source.mp4")).toBeTruthy();
  fireEvent.click(within(analysis).getByRole("button", { name: "3:35" }));
  expect((screen.getByLabelText("Recording") as HTMLVideoElement).currentTime).toBe(215);

  const ingest = screen.getByRole("listitem", {
    name: "Reading the recording",
  });
  expect(await within(ingest).findByText("2:00 long · 1080 × 1920 · 30 fps · h264")).toBeTruthy();
  const sampling = screen.getByRole("listitem", { name: "Picking key frames" });
  expect(await within(sampling).findByText("2 key frames")).toBeTruthy();
  // The count only: a recording has hundreds to thousands of key frames, and a few of them say nothing.
  expect(within(sampling).queryByRole("button", { name: /Open the frame/ })).toBeNull();
});

// A rerun from preprocessing: the second pass has reached the key frames; analysis and the proof check still hold the
// first pass's attempts.
const later = (id: number, slot: string, at: string, extra: Record<string, unknown> = {}) =>
  step(id, slot, {
    attempt: 2,
    started_at: `2026-12-10T11:00:${at}Z`,
    finished_at: `2026-12-10T11:00:${at}Z`,
    ...extra,
  });
const firstPass = [
  step(11, "ingest"),
  step(12, "sampling"),
  step(15, "first_pass"),
  step(13, "analysis"),
  step(14, "proof_check"),
];
const oldCall = { ...calls[0], id: 1, step_run_id: 13 };
const newCall = { ...calls[2], id: 2, step_run_id: 23, input: { t: 30 }, is_error: false, output: "" };

test("a rerun shows the steps it hasn't reached yet as waiting, not with the earlier pass's results", async () => {
  const fetched = mockApi({
    ...running,
    "GET /api/jobs/j2": {
      ...runningJob,
      steps: [
        ...firstPass,
        later(21, "ingest", "00"),
        later(22, "sampling", "05", { status: "running", finished_at: null }),
      ],
    },
    "GET /api/jobs/j2/activity": [oldCall],
    "GET /api/jobs/j2/activity?after=1": [],
  });
  renderWithQueries(<RunPage jobId="j2" tab="steps" />);
  const analysis = await screen.findByRole("listitem", { name: "Analysing for each role" });
  expect(within(analysis).getByText("Waiting")).toBeTruthy();
  expect(within(screen.getByRole("listitem", { name: "Checking the proof frames" })).getByText("Waiting")).toBeTruthy();
  expect(within(screen.getByRole("listitem", { name: "Reading the recording" })).getByText("Done")).toBeTruthy();
  await waitFor(() => expect(sent(fetched, "GET", "/api/jobs/j2/activity")).not.toHaveLength(0));
  expect(within(analysis).queryByText(/actions? by the agent/)).toBeNull();
});

test("a step's actions are its latest attempt's, and a rerun that stopped says which steps it didn't run again", async () => {
  mockApi({
    ...running,
    "GET /api/jobs/j2": {
      ...runningJob,
      status: "failed",
      finished_at: "2026-12-10T11:01:00Z",
      steps: [
        ...firstPass,
        later(21, "ingest", "00"),
        later(22, "sampling", "05"),
        later(25, "first_pass", "10"),
        later(23, "analysis", "15", { status: "failed", error: "The model service is unavailable." }),
      ],
    },
    "GET /api/jobs/j2/activity": [oldCall, newCall],
  });
  renderWithQueries(<RunPage jobId="j2" tab="steps" />);
  const analysis = await screen.findByRole("listitem", { name: "Analysing for each role" });
  expect(await within(analysis).findByText("1 action by the agent")).toBeTruthy();
  expect(within(analysis).getByText(/Took the full-size frame at/)).toBeTruthy();
  expect(within(analysis).queryByText(/Looked at/)).toBeNull();
  expect(
    within(screen.getByRole("listitem", { name: "Checking the proof frames" })).getByText("Not run again"),
  ).toBeTruthy();
});

test("a run followed on its steps switches to its findings when it finishes", async () => {
  let done = false;
  mockApi({
    ...running,
    "GET /api/jobs/j2": () =>
      done
        ? {
            ...runningJob,
            status: "succeeded",
            finished_at: "2026-12-10T10:01:00Z",
            steps: runningJob.steps.map((s) => ({ ...s, status: "succeeded" })),
          }
        : runningJob,
    "GET /api/jobs/j2/findings": () => (done ? [{ ...finding, index: 0 }] : []),
  });
  renderWithQueries(<RunPage jobId="j2" />);
  expect(await screen.findByRole("listitem", { name: "Analysing for each role" })).toBeTruthy();
  done = true;
  await waitFor(
    () => expect(screen.getByRole("link", { name: /Findings/ }).getAttribute("aria-current")).toBe("page"),
    {
      timeout: 4000,
    },
  );
  expect(await screen.findByText("Sessions end after the third level")).toBeTruthy();
});

test("a finished run's steps show what each one produced: findings by role, reports, relabels and proof checks", async () => {
  const checked = (index: number, verdict: string) => ({
    ...finding,
    index,
    check: { finding: index, verdict, reason: "" },
  });
  mockApi({
    ...running,
    "GET /api/jobs/j2": {
      ...runningJob,
      status: "succeeded",
      finished_at: "2026-12-10T10:01:00Z",
      steps: [
        step(11, "ingest"),
        step(12, "sampling"),
        step(15, "first_pass"),
        step(13, "analysis"),
        step(14, "proof_check"),
      ],
    },
    "GET /api/jobs/j2/activity": [],
    "GET /api/jobs/j2/findings": [checked(0, "supported"), checked(1, "wrong")],
    "GET /api/jobs/j2/reports": [{ role: "producer", text: "" }],
    "GET /api/jobs/j2/sections": [
      { video_id: "v1", start: 0, end: 60, type: "menu", source: "first_pass" },
      {
        video_id: "v1",
        start: 60,
        end: 90,
        type: "ad",
        source: "agent",
        reason: "A store page fills the screen",
      },
    ],
  });
  renderWithQueries(<RunPage jobId="j2" tab="steps" />);
  const firstPass = await screen.findByRole("listitem", {
    name: "Sorting the recording into sections",
  });
  expect(await within(firstPass).findByText("1 section")).toBeTruthy();
  // The first pass's own sections; the agent's relabel shows under the analysis step.
  expect(within(firstPass).getByRole("list", { name: "Sections by type" }).textContent).toBe("menu 1");
  const analysis = await screen.findByRole("listitem", {
    name: "Analysing for each role",
  });
  expect(await within(analysis).findByText("2 findings")).toBeTruthy();
  expect(within(within(analysis).getByRole("list", { name: "Findings by role" })).getByText("2")).toBeTruthy();
  expect(within(analysis).getByText("Reports written for Producer")).toBeTruthy();
  expect(within(analysis).getByText("Relabelled 1 section")).toBeTruthy();
  expect(within(analysis).getByText(": A store page fills the screen")).toBeTruthy();

  const check = screen.getByRole("listitem", {
    name: "Checking the proof frames",
  });
  expect(await within(check).findByText("2 proof frames checked")).toBeTruthy();
  const verdicts = within(check).getByRole("list", {
    name: "Proof checks by verdict",
  });
  expect(within(verdicts).getByText("Proof confirmed").parentElement?.textContent).toBe("Proof confirmed1");
  expect(within(verdicts).getByText("Proof disputed").parentElement?.textContent).toBe("Proof disputed1");
});
