import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import { FakeUpload, mockApi, renderWithQueries, sent } from "../test/helpers";
import { GamesPage } from "./GamesPage";

const pixel = {
  id: "g1",
  name: "Pixel Flow",
  icon_key: "games/g1/icon.png",
  recordings: 2,
  analysed: 1,
};
const clash = {
  id: "g2",
  name: "Clash Test",
  icon_key: null,
  recordings: 1,
  analysed: 0,
};
const recording = (id: string, filename: string, rest: object) => ({
  id,
  storage_key: id,
  filename,
  ...rest,
});
const recordings = [
  recording("r3", "clash day 1.mp4", {
    game_id: "g2",
    duration: 600,
    latest_run: null,
  }),
  recording("r2", "pixel day 2.mp4", {
    game_id: "g1",
    duration: 1800,
    latest_run: {
      id: "j2",
      status: "failed",
      created_at: "2026-12-10T09:00:00Z",
      cost_usd: 0.1,
    },
  }),
  recording("r1", "pixel day 1.mp4", {
    game_id: "g1",
    duration: 3600,
    latest_run: {
      id: "j1",
      status: "succeeded",
      created_at: "2026-12-09T09:00:00Z",
      finished_at: "2026-12-09T10:00:00Z",
      cost_usd: 0.5,
    },
  }),
  recording("r0", "loose clip.mp4", {
    game_id: null,
    duration: 120,
    latest_run: null,
  }),
];
const responses = {
  "GET /api/games": [clash, pixel],
  "GET /api/videos": recordings,
  "GET /api/jobs": [
    {
      id: "j2",
      video_id: "r2",
      status: "failed",
      error: "Ingest failed: the file is broken",
      steps: [],
    },
  ],
  "GET /api/plugins": {
    slots: ["ingest", "analysis"],
    stages: { preprocessing: ["ingest"], analysis: ["analysis"] },
    plugins: {},
    defaults: { ingest: "pyav", analysis: "stub" },
    steps: {
      ingest: {
        title: "Reading the recording",
        description: "Reads the recording's length.",
        outputs: ["video"],
      },
      analysis: {
        title: "Analysing for each role",
        description: "An agent looks through it.",
        outputs: ["findings"],
      },
    },
  },
};

let api: ReturnType<typeof mockApi>;
beforeEach(() => {
  api = mockApi(responses);
});

test("each game shows its cover, its name and how many of its recordings are analysed", async () => {
  renderWithQueries(<GamesPage q="" />);
  const card = await screen.findByRole("link", { name: /Pixel Flow/ });
  expect(card.getAttribute("href")).toBe("#/games/g1");
  expect(within(card).getByText("2 recordings · 1 analysed")).toBeTruthy();
  expect(card.querySelector("img")?.getAttribute("src")).toBe("/api/games/g1/icon?v=games%2Fg1%2Ficon.png");
  // No icon: a frame from the middle of the game's first recording.
  const noIcon = screen.getByRole("link", { name: /Clash Test/ });
  expect(noIcon.querySelector("img")?.getAttribute("src")).toBe("/api/videos/r3/frame?t=300&size=full");
});

test("a game whose first recording has no length on file yet takes its cover from the middle once the browser reads it", async () => {
  api = mockApi({
    ...responses,
    "GET /api/videos": recordings.map((r) => (r.id === "r3" ? { ...r, duration: null } : r)),
  });
  renderWithQueries(<GamesPage q="" />);
  const card = await screen.findByRole("link", { name: /Clash Test/ });
  expect(card.querySelector("img")).toBeNull();
  const probe = card.querySelector("video")!;
  expect(probe.getAttribute("src")).toBe("/api/videos/r3/playback");
  Object.defineProperty(probe, "duration", { value: 600 });
  fireEvent.loadedMetadata(probe);
  expect(card.querySelector("img")?.getAttribute("src")).toBe("/api/videos/r3/frame?t=300&size=full");
  expect(card.querySelector("video")).toBeNull();
});

test("the search asks for the games whose name contains the words", async () => {
  api = mockApi({
    ...responses,
    "GET /api/games?q=pix": [pixel],
    "GET /api/games?q=zzz": [],
  });
  renderWithQueries(<GamesPage q="pix" />);
  expect(await screen.findByRole("link", { name: /Pixel Flow/ })).toBeTruthy();
  expect(screen.queryByRole("link", { name: /Clash Test/ })).toBeNull();
});

test("a search that matches nothing says so", async () => {
  api = mockApi({ ...responses, "GET /api/games?q=zzz": [] });
  renderWithQueries(<GamesPage q="zzz" />);
  expect(await screen.findByText("No game matches “zzz”.")).toBeTruthy();
});

test("with no games yet the page says so and offers the upload", async () => {
  api = mockApi({
    ...responses,
    "GET /api/games": [],
    "GET /api/videos": [],
    "GET /api/jobs": [],
  });
  renderWithQueries(<GamesPage q="" />);
  expect(await screen.findByText("No games yet.")).toBeTruthy();
  expect(screen.getAllByRole("button", { name: "Upload a recording" })).toHaveLength(2);
});

test("Add a game creates the game with its icon and opens its page", async () => {
  const added = { id: "g9", name: "Royal Match", icon_key: null, recordings: 0, analysed: 0 };
  api = mockApi({
    ...responses,
    "POST /api/games": added,
    "PUT /api/games/g9/icon": { ...added, icon_key: "games/g9/icon.png" },
  });
  renderWithQueries(<GamesPage q="" />);
  fireEvent.click(await screen.findByRole("button", { name: "Add a game" }));
  const dialog = screen.getByRole("dialog", { name: "Add a game" });
  fireEvent.change(within(dialog).getByLabelText("Name"), { target: { value: "  Royal Match " } });
  // The name field takes focus when the dialog opens.
  expect(document.activeElement).toBe(within(dialog).getByLabelText("Name"));
  fireEvent.change(within(dialog).getByLabelText("Add an icon"), {
    target: { files: [new File(["png"], "icon.png", { type: "image/png" })] },
  });
  expect(within(dialog).getByRole("button", { name: "Remove the icon" })).toBeTruthy();
  expect(within(dialog).getByLabelText("Change the icon")).toBeTruthy();
  fireEvent.click(within(dialog).getByRole("button", { name: "Add" }));
  await waitFor(() => expect(window.location.hash).toBe("#/games/g9"));
  expect(await sent(api, "POST", "/api/games")[0].json()).toEqual({ name: "Royal Match" });
  const icon = sent(api, "PUT", "/api/games/g9/icon")[0];
  expect(await ((await icon.formData()).get("file") as Blob).text()).toBe("png");
});

test("Add a game won't add a name that's already a game, and links to that game", async () => {
  renderWithQueries(<GamesPage q="" />);
  fireEvent.click(await screen.findByRole("button", { name: "Add a game" }));
  const dialog = screen.getByRole("dialog", { name: "Add a game" });
  fireEvent.change(within(dialog).getByLabelText("Name"), { target: { value: "pixel flow" } });
  expect(within(dialog).getByRole("link", { name: "Pixel Flow" }).getAttribute("href")).toBe("#/games/g1");
  expect(within(dialog).getByRole("button", { name: "Add" })).toHaveProperty("disabled", true);
});

test("Add a game takes only the image types the API keeps as icons, and the icon can be taken off", async () => {
  renderWithQueries(<GamesPage q="" />);
  fireEvent.click(await screen.findByRole("button", { name: "Add a game" }));
  const dialog = screen.getByRole("dialog", { name: "Add a game" });
  fireEvent.change(within(dialog).getByLabelText("Add an icon"), {
    target: { files: [new File(["<svg/>"], "icon.svg", { type: "image/svg+xml" })] },
  });
  expect(within(dialog).getByText("An icon must be a PNG, JPEG, WebP or GIF image.")).toBeTruthy();
  expect(within(dialog).queryByRole("button", { name: "Remove the icon" })).toBeNull();
  fireEvent.drop(within(dialog).getByText("Add an icon"), {
    dataTransfer: { files: [new File(["png"], "icon.png", { type: "image/png" })] },
  });
  expect(within(dialog).queryByText("An icon must be a PNG, JPEG, WebP or GIF image.")).toBeNull();
  fireEvent.click(within(dialog).getByRole("button", { name: "Remove the icon" }));
  expect(within(dialog).getByLabelText("Add an icon")).toBeTruthy();
});

test("the recording picker shows the picked file, takes a dropped video and turns away a file that isn't one", async () => {
  renderWithQueries(<GamesPage q="" />);
  await screen.findByRole("link", { name: /Pixel Flow/ });
  fireEvent.click(screen.getByRole("button", { name: "Upload a recording" }));
  const dialog = screen.getByRole("dialog", { name: "Upload a recording" });
  fireEvent.drop(within(dialog).getByText("Choose a recording"), {
    dataTransfer: { files: [new File(["notes"], "notes.pdf", { type: "application/pdf" })] },
  });
  expect(within(dialog).getByText("That file isn’t a video.")).toBeTruthy();
  fireEvent.drop(within(dialog).getByText("Choose a recording"), {
    dataTransfer: { files: [new File([new Uint8Array(2_400_000)], "day 1.mp4", { type: "video/mp4" })] },
  });
  expect(within(dialog).queryByText("That file isn’t a video.")).toBeNull();
  expect(within(dialog).getByTitle("day 1.mp4")).toBeTruthy();
  expect(within(dialog).getByText("2.4 MB")).toBeTruthy();
  expect(within(dialog).getByLabelText("Change the recording")).toBeTruthy();
});

test("the game field lists the games that hold what's typed, to pick by mouse or keyboard", async () => {
  renderWithQueries(<GamesPage q="" />);
  await screen.findByRole("link", { name: /Pixel Flow/ });
  fireEvent.click(screen.getByRole("button", { name: "Upload a recording" }));
  const dialog = screen.getByRole("dialog", { name: "Upload a recording" });
  const field = within(dialog).getByRole("combobox", { name: "Game" });
  fireEvent.focus(field);
  expect(within(dialog).getAllByRole("option")).toHaveLength(2);
  fireEvent.change(field, { target: { value: "pix" } });
  const [only] = within(dialog).getAllByRole("option");
  expect(only.textContent).toMatch(/^Pixel Flow/);
  fireEvent.click(only);
  expect((field as HTMLInputElement).value).toBe("Pixel Flow");
  // The one match is what's typed: nothing left to pick.
  expect(within(dialog).queryByRole("listbox")).toBeNull();

  fireEvent.change(field, { target: { value: "c" } });
  fireEvent.keyDown(field, { key: "ArrowDown" });
  fireEvent.keyDown(field, { key: "Enter" });
  expect((field as HTMLInputElement).value).toBe("Clash Test");

  // A name that's no game: no list.
  fireEvent.change(field, { target: { value: "Royal Match" } });
  expect(within(dialog).queryByRole("listbox")).toBeNull();
});

async function startUpload(gameName: string) {
  vi.stubGlobal("XMLHttpRequest", FakeUpload);
  renderWithQueries(<GamesPage q="" />);
  await screen.findByRole("link", { name: /Pixel Flow/ });
  fireEvent.click(screen.getByRole("button", { name: "Upload a recording" }));
  const dialog = screen.getByRole("dialog", { name: "Upload a recording" });
  const file = new File(["frames"], "day1.mp4", { type: "video/mp4" });
  fireEvent.change(within(dialog).getByLabelText("Choose a recording"), {
    target: { files: [file] },
  });
  fireEvent.change(within(dialog).getByLabelText("Game"), {
    target: { value: gameName },
  });
  return { dialog, file };
}

test("uploading to a new game creates it, sends the file straight to storage, then registers it under the game", async () => {
  api = mockApi({
    ...responses,
    "POST /api/games": {
      id: "g3",
      name: "New Game",
      recordings: 0,
      analysed: 0,
    },
    "POST /api/uploads": {
      id: "u1",
      upload_url: "https://bucket.test/put?sig=1",
    },
    "POST /api/uploads/u1/complete": recording("r9", "day1.mp4", {
      game_id: "g3",
    }),
  });
  const { dialog, file } = await startUpload("New Game");
  fireEvent.click(within(dialog).getByRole("button", { name: "Upload" }));

  await waitFor(() => expect(FakeUpload.last).toBeTruthy());
  expect(await sent(api, "POST", "/api/games")[0].json()).toEqual({
    name: "New Game",
  });
  expect(await sent(api, "POST", "/api/uploads")[0].json()).toEqual({
    filename: "day1.mp4",
  });
  expect(FakeUpload.last!.method).toBe("PUT");
  expect(FakeUpload.last!.url).toBe("https://bucket.test/put?sig=1");
  expect(FakeUpload.last!.body).toBe(file);

  FakeUpload.last!.progress(0.5);
  expect(await within(dialog).findByText("50%")).toBeTruthy();
  FakeUpload.last!.finish(200);

  await waitFor(() => expect(sent(api, "POST", "/api/uploads/u1/complete")).toHaveLength(1));
  expect(await sent(api, "POST", "/api/uploads/u1/complete")[0].json()).toEqual({
    filename: "day1.mp4",
    game_id: "g3",
  });
  await waitFor(() => expect(window.location.hash).toBe("#/games/g3"));
});

test("a game typed in another case is the existing game, not a new one", async () => {
  api = mockApi({
    ...responses,
    "POST /api/uploads": {
      id: "u1",
      upload_url: "https://bucket.test/put?sig=1",
    },
    "POST /api/uploads/u1/complete": recording("r9", "day1.mp4", {
      game_id: "g1",
    }),
  });
  const { dialog } = await startUpload("pixel flow");
  fireEvent.click(within(dialog).getByRole("button", { name: "Upload" }));
  await waitFor(() => expect(FakeUpload.last).toBeTruthy());
  FakeUpload.last!.finish(200);
  await waitFor(() => expect(sent(api, "POST", "/api/uploads/u1/complete")).toHaveLength(1));
  expect(sent(api, "POST", "/api/games")).toHaveLength(0);
  expect(await sent(api, "POST", "/api/uploads/u1/complete")[0].json()).toEqual({
    filename: "day1.mp4",
    game_id: "g1",
  });
});

test("storage refusing the file shows why and keeps the dialog open", async () => {
  api = mockApi({
    ...responses,
    "POST /api/uploads": {
      id: "u1",
      upload_url: "https://bucket.test/put?sig=1",
    },
  });
  const { dialog } = await startUpload("Pixel Flow");
  fireEvent.click(within(dialog).getByRole("button", { name: "Upload" }));
  await waitFor(() => expect(FakeUpload.last).toBeTruthy());
  FakeUpload.last!.finish(403);
  expect(await within(dialog).findByText("Storage refused the file (HTTP 403).")).toBeTruthy();
  expect(sent(api, "POST", "/api/uploads/u1/complete")).toHaveLength(0);
});

/** The costs route's summary: per hour of video over the finished live runs it counts. */
const costs = (perHour: number | null, counted: number) => ({
  total_usd: 1,
  chat_usd: 0,
  hours: counted,
  cost_per_hour_usd: perHour,
  counted_runs: counted,
  per_step: {},
  runs: [],
});

test("analysing a recording shows the steps and the expected cost, and starting it opens the run", async () => {
  api = mockApi({
    ...responses,
    // The costs route's figure, not one summed from the recordings' latest runs (stub runs among them).
    "GET /api/costs": costs(0.5, 1),
    "POST /api/jobs": { id: "j9", video_id: "r0", status: "queued", steps: [] },
  });
  renderWithQueries(<GamesPage q="" />);
  const loose = await screen.findByRole("region", { name: "Not in a game" });
  fireEvent.click(await within(loose).findByRole("button", { name: "Analyse" }));

  const dialog = screen.getByRole("dialog", {
    name: "Analyse this recording?",
  });
  expect(await within(dialog).findByText("Preprocessing")).toBeTruthy();
  expect(within(dialog).getByText("Preprocessing").parentElement?.textContent).toBe(
    "PreprocessingReading the recording",
  );
  expect(
    within(dialog).getByText("Earlier runs cost $0.50 per hour of video (1 run), so this one should cost about $0.02."),
  ).toBeTruthy();
  fireEvent.click(within(dialog).getByRole("button", { name: "Start the run" }));
  await waitFor(() => expect(window.location.hash).toBe("#/runs/j9"));
  // Every run is live: the backend's default plugins run, and nothing fails on purpose.
  expect(await sent(api, "POST", "/api/jobs")[0].json()).toEqual({ video_id: "r0", plugins: {}, fail_steps: {} });
  expect(within(dialog).queryByText(/Advanced|Failure demo/)).toBeNull();
});

test("before a live run has finished, the dialog gives no cost estimate", async () => {
  api = mockApi({ ...responses, "GET /api/costs": costs(null, 0) });
  renderWithQueries(<GamesPage q="" />);
  const loose = await screen.findByRole("region", { name: "Not in a game" });
  fireEvent.click(await within(loose).findByRole("button", { name: "Analyse" }));
  const dialog = screen.getByRole("dialog", { name: "Analyse this recording?" });
  expect(await within(dialog).findByText("No live run has finished yet to estimate the cost from.")).toBeTruthy();
  expect(within(dialog).queryByText(/per hour of video/)).toBeNull();
});

test("a recording outside any game can be added to one", async () => {
  api = mockApi({
    ...responses,
    "PATCH /api/videos/r0": recording("r0", "loose clip.mp4", {
      game_id: "g1",
    }),
  });
  renderWithQueries(<GamesPage q="" />);
  const loose = await screen.findByRole("region", { name: "Not in a game" });
  fireEvent.change(within(loose).getByLabelText("Add loose clip.mp4 to a game"), { target: { value: "g1" } });
  await waitFor(() => expect(sent(api, "PATCH", "/api/videos/r0")).toHaveLength(1));
  expect(await sent(api, "PATCH", "/api/videos/r0")[0].json()).toEqual({
    game_id: "g1",
  });
});

test("a recording outside any game can start a new game", async () => {
  api = mockApi({
    ...responses,
    "POST /api/games": {
      id: "g3",
      name: "Demo clips",
      recordings: 0,
      analysed: 0,
    },
    "PATCH /api/videos/r0": recording("r0", "loose clip.mp4", {
      game_id: "g3",
    }),
  });
  renderWithQueries(<GamesPage q="" />);
  const loose = await screen.findByRole("region", { name: "Not in a game" });
  fireEvent.change(within(loose).getByLabelText("Add loose clip.mp4 to a game"), { target: { value: "" } });
  fireEvent.change(within(loose).getByLabelText("Name of the new game for loose clip.mp4"), {
    target: { value: "Demo clips" },
  });
  fireEvent.click(within(loose).getByRole("button", { name: "Add" }));
  await waitFor(() => expect(sent(api, "PATCH", "/api/videos/r0")).toHaveLength(1));
  expect(await sent(api, "POST", "/api/games")[0].json()).toEqual({
    name: "Demo clips",
  });
  expect(await sent(api, "PATCH", "/api/videos/r0")[0].json()).toEqual({
    game_id: "g3",
  });
});
