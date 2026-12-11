import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, expect, test } from "vitest";
import { mockApi, renderWithQueries, sent } from "../test/helpers";
import { GamePage } from "./GamePage";

const pixel = { id: "g1", name: "Pixel Flow", icon_key: null, recordings: 4, analysed: 1 };
const run = (id: string, status: string, rest: object = {}) => ({ id, status, cost_usd: 0, ...rest });
const recording = (id: string, filename: string, latest_run: object | null) => ({
  id,
  storage_key: id,
  filename,
  game_id: "g1",
  duration: 600,
  latest_run,
});
const recordings = [
  recording("r4", "day 4.mp4", run("j4", "running")),
  recording("r3", "day 3.mp4", run("j3", "failed")),
  recording("r2", "day 2.mp4", run("j2", "succeeded", { finished_at: "2026-12-09T10:00:00Z", cost_usd: 0.5 })),
  recording("r1", "day 1.mp4", null),
];

const responses = {
  "GET /api/games": [pixel],
  "GET /api/videos?game_id=g1": recordings,
  "GET /api/videos": recordings,
  "GET /api/jobs": [
    { id: "j4", video_id: "r4", status: "running", steps: [{ slot: "first_pass", status: "running", attempt: 1 }] },
  ],
  "PUT /api/games/g1/icon": { ...pixel, icon_key: "games/g1/icon.png" },
};

let api: ReturnType<typeof mockApi>;
beforeEach(() => {
  api = mockApi(responses);
});

const row = (name: string) => screen.getByText(name).closest("tr")!;

test("each recording shows its state, and one with a run opens it", async () => {
  renderWithQueries(<GamePage gameId="g1" />);
  expect(await screen.findByRole("heading", { name: "Pixel Flow" })).toBeTruthy();
  await screen.findByText("day 4.mp4");

  expect(within(row("day 4.mp4")).getByText("Running")).toBeTruthy();
  expect(await within(row("day 4.mp4")).findByText("First pass")).toBeTruthy();
  expect(within(row("day 3.mp4")).getByText("Failed")).toBeTruthy();
  expect(within(row("day 2.mp4")).getByText("Analysed")).toBeTruthy();
  expect(within(row("day 2.mp4")).getByText(/\$0\.50/)).toBeTruthy();
  expect(within(row("day 1.mp4")).getByText("Not analysed")).toBeTruthy();

  expect(screen.getByRole("link", { name: /day 2\.mp4/ }).getAttribute("href")).toBe("#/runs/j2");
  expect(screen.getByRole("link", { name: /day 4\.mp4/ }).getAttribute("href")).toBe("#/runs/j4");
  expect(within(row("day 1.mp4")).getByRole("button", { name: "Analyse" })).toBeTruthy();
});

test("adding an icon sends the image to the game", async () => {
  renderWithQueries(<GamePage gameId="g1" />);
  const input = await screen.findByLabelText("Add an icon");
  const image = new File(["png"], "icon.png", { type: "image/png" });
  fireEvent.change(input, { target: { files: [image] } });
  await waitFor(() => expect(sent(api, "PUT", "/api/games/g1/icon")).toHaveLength(1));
  const request = sent(api, "PUT", "/api/games/g1/icon")[0];
  expect(request.headers.get("content-type")).toMatch(/^multipart\/form-data/);
  // jsdom's File loses its name on the way into Node's Request; its bytes arrive.
  expect(await ((await request.formData()).get("file") as Blob).text()).toBe("png");
});

test("a recording no run has read yet shows the length the browser reads from the file", async () => {
  mockApi({
    "GET /api/games": [pixel],
    "GET /api/videos?game_id=g1": [{ ...recording("r1", "day 1.mp4", null), duration: null }],
    "GET /api/videos": [],
    "GET /api/jobs": [],
  });
  renderWithQueries(<GamePage gameId="g1" />);
  await screen.findByText("day 1.mp4");
  const probe = row("day 1.mp4").querySelector("video")!;
  expect(probe.getAttribute("src")).toBe("/api/videos/r1/playback");
  Object.defineProperty(probe, "duration", { value: 1830 });
  fireEvent.loadedMetadata(probe);
  expect(within(row("day 1.mp4")).getByText("30:30")).toBeTruthy();
  expect(row("day 1.mp4").querySelector("video")).toBeNull();
});

test("a row's menu renames the recording in place: the name before the extension is selected, Enter saves", async () => {
  api = mockApi({ ...responses, "PATCH /api/videos/r1": { ...recording("r1", "first day.mp4", null) } });
  renderWithQueries(<GamePage gameId="g1" />);
  await screen.findByText("day 1.mp4");
  fireEvent.click(within(row("day 1.mp4")).getByRole("button", { name: "More for day 1.mp4" }));
  const menu = screen.getByRole("menu", { name: "day 1.mp4" });
  expect(document.activeElement).toBe(within(menu).getByRole("menuitem", { name: "Rename" }));
  fireEvent.click(within(menu).getByRole("menuitem", { name: "Rename" }));
  const field = screen.getByRole("textbox", { name: "New name for day 1.mp4" }) as HTMLInputElement;
  expect(document.activeElement).toBe(field);
  expect([field.selectionStart, field.selectionEnd]).toEqual([0, "day 1".length]);
  fireEvent.change(field, { target: { value: "first day.mp4" } });
  fireEvent.submit(field.closest("form")!);
  await waitFor(() => expect(sent(api, "PATCH", "/api/videos/r1")).toHaveLength(1));
  expect(await sent(api, "PATCH", "/api/videos/r1")[0].json()).toEqual({ filename: "first day.mp4" });
  await waitFor(() => expect(screen.queryByRole("textbox", { name: /New name/ })).toBeNull());
});

test("Esc leaves the name as it was", async () => {
  renderWithQueries(<GamePage gameId="g1" />);
  await screen.findByText("day 1.mp4");
  fireEvent.click(within(row("day 1.mp4")).getByRole("button", { name: "More for day 1.mp4" }));
  fireEvent.click(screen.getByRole("menuitem", { name: "Rename" }));
  const field = screen.getByRole("textbox", { name: "New name for day 1.mp4" });
  fireEvent.change(field, { target: { value: "oops.mp4" } });
  fireEvent.keyDown(field, { key: "Escape" });
  expect(screen.queryByRole("textbox", { name: /New name/ })).toBeNull();
  expect(screen.getByText("day 1.mp4")).toBeTruthy();
  expect(sent(api, "PATCH", "/api/videos/r1")).toHaveLength(0);
});

test("Delete asks first, says the runs go too, and deletes", async () => {
  api = mockApi({
    ...responses,
    // Answers once the dialog shows the delete under way, as a real server's delay lets it.
    "DELETE /api/videos/r2": async () => {
      await screen.findByRole("button", { name: "Deleting" });
      return new Response(null, { status: 204 });
    },
  });
  renderWithQueries(<GamePage gameId="g1" />);
  await screen.findByText("day 2.mp4");
  fireEvent.click(within(row("day 2.mp4")).getByRole("button", { name: "More for day 2.mp4" }));
  fireEvent.click(screen.getByRole("menuitem", { name: "Delete" }));
  const dialog = screen.getByRole("dialog", { name: "Delete this recording?" });
  expect(within(dialog).getByText("Its runs, findings and chats go with it.")).toBeTruthy();
  fireEvent.click(within(dialog).getByRole("button", { name: "Delete" }));
  await waitFor(() => expect(sent(api, "DELETE", "/api/videos/r2")).toHaveLength(1));
  await waitFor(() => expect(screen.queryByRole("dialog", { name: "Delete this recording?" })).toBeNull());
});

test("a delete the API refuses says why, and the dialog stays", async () => {
  api = mockApi({
    ...responses,
    "DELETE /api/videos/r4": new Response(
      JSON.stringify({ detail: "This recording is being analysed. Delete it when the run has finished." }),
      {
        status: 409,
        headers: { "content-type": "application/json" },
      },
    ),
  });
  renderWithQueries(<GamePage gameId="g1" />);
  await screen.findByText("day 4.mp4");
  fireEvent.click(within(row("day 4.mp4")).getByRole("button", { name: "More for day 4.mp4" }));
  fireEvent.click(screen.getByRole("menuitem", { name: "Delete" }));
  const dialog = screen.getByRole("dialog", { name: "Delete this recording?" });
  fireEvent.click(within(dialog).getByRole("button", { name: "Delete" }));
  expect(
    await within(dialog).findByText("This recording is being analysed. Delete it when the run has finished."),
  ).toBeTruthy();
});

test("a game that isn't there says so", async () => {
  renderWithQueries(<GamePage gameId="nope" />);
  expect(await screen.findByText("This game isn’t here.")).toBeTruthy();
});
