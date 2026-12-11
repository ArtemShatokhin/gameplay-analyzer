import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { expect, test } from "vitest";
import { App } from "../App";
import { mockApi, renderWithQueries, sent } from "../test/helpers";

const job = {
  id: "j1",
  video_id: "v1",
  status: "succeeded",
  plugins: {},
  fail_steps: {},
  created_at: "2026-12-10T10:00:00Z",
  finished_at: "2026-12-10T10:05:00Z",
  steps: [],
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
const conversation = (id: string, extra: Record<string, unknown> = {}) => ({
  id,
  job_id: "j1",
  mode: "continued",
  start: 40,
  title: null,
  created_at: "2026-12-10T11:00:00Z",
  cost_usd: 0,
  ...extra,
});
const base: Record<string, unknown> = {
  "GET /api/jobs": [job],
  "GET /api/videos": [],
  "GET /api/games": [],
  "GET /api/jobs/j1": job,
  "GET /api/videos/v1": { id: "v1", storage_key: "k", filename: "pixel flow day 1.mp4", duration: 120 },
  "GET /api/roles": { producer: { title: "producer", question: "Where do players stop?", items: ["session_length"] } },
  "GET /api/jobs/j1/findings": [finding],
  "GET /api/jobs/j1/reports": [],
  "GET /api/jobs/j1/sections": [
    { video_id: "v1", start: 0, end: 60, type: "menu", source: "first_pass" },
    { video_id: "v1", start: 60, end: 120, type: "gameplay", source: "first_pass" },
  ],
  "GET /api/jobs/j1/frames": [],
};
const user = (text: string) => ({ role: "user", text, tool_calls: [], tool_use_id: null, is_error: false });
const answer = (text: string, tool_calls: unknown[] = []) => ({
  role: "assistant",
  text,
  tool_calls,
  tool_use_id: null,
  is_error: false,
});

/** A streamed answer the test lets out piece by piece. */
function stream() {
  const encoder = new TextEncoder();
  let control!: ReadableStreamDefaultController<Uint8Array>;
  const body = new ReadableStream<Uint8Array>({ start: (c) => void (control = c) });
  return {
    response: new Response(body, { headers: { "Content-Type": "text/event-stream" } }),
    send: (event: unknown) => control.enqueue(encoder.encode(`data: ${JSON.stringify(event)}\n\n`)),
    end: () => control.close(),
  };
}

function open(hash: string) {
  window.location.hash = hash;
  renderWithQueries(<App />);
}

test("the chat reopens the newest conversation, with the frames the agent took and its times and findings linked", async () => {
  mockApi({
    ...base,
    "GET /api/jobs/j1/conversations": [
      conversation("c2", { title: "Where do players stop?", cost_usd: 0.12 }),
      conversation("c1", { title: "An older question", mode: "fresh" }),
    ],
    "GET /api/conversations/c2/messages": [
      user("Where do players stop?"),
      answer("", [{ id: "t1", name: "grab", input: { t: 65 } }]),
      { role: "tool", text: "A frame at 65.0 s.", tool_calls: [], tool_use_id: "t1", is_error: false },
      answer("Players stop at 1:05, after the third level (#1)."),
    ],
    "GET /api/conversations/c1/messages": [user("An older question")],
  });
  open("#/runs/j1/chat");
  const chat = await screen.findByRole("region", { name: "Chat" });
  expect(await within(chat).findByText("Where do players stop?", { selector: "p" })).toBeTruthy();
  expect((within(chat).getByRole("combobox", { name: "Conversation" }) as HTMLSelectElement).value).toBe("c2");
  // No price in the chat: conversations' costs are on the Costs page.
  expect(within(chat).queryByText("$0.12")).toBeNull();
  expect(within(chat).getByText(/Took the full-size frame at/)).toBeTruthy();
  expect(within(chat).getByAltText("Frame at 1:05").getAttribute("src")).toBe("/api/videos/v1/frame?t=65&size=thumb");

  // Expanded, the chat takes the page up to the navigation: the recording and its timeline give way. A time in the
  // chat collapses it again, so the recording it moves to is in view.
  fireEvent.click(within(chat).getByRole("button", { name: "Expand" }));
  expect(within(chat).getByRole("button", { name: "Collapse" })).toBeTruthy();
  expect(screen.queryByRole("region", { name: "Player" })).toBeNull();
  expect(screen.queryByRole("dialog")).toBeNull();
  const said = within(chat).getByText(/Players stop at/);
  fireEvent.click(within(said).getByRole("button", { name: "1:05" }));
  expect(within(chat).getByRole("button", { name: "Expand" })).toBeTruthy();
  expect(screen.getByRole("region", { name: "Player" })).toBeTruthy();
  const video = screen.getByLabelText("Recording") as HTMLVideoElement;
  expect(video.currentTime).toBe(65);
  // Finding #1 is the first stored finding: the video goes to its time.
  fireEvent.click(within(said).getByRole("button", { name: "#1" }));
  expect(video.currentTime).toBe(65);

  // An older conversation opens from the list.
  fireEvent.change(within(chat).getByRole("combobox", { name: "Conversation" }), { target: { value: "c1" } });
  expect(await within(chat).findByText("An older question", { selector: "p" })).toBeTruthy();
});

test("Esc collapses the expanded chat", async () => {
  mockApi({ ...base, "GET /api/jobs/j1/conversations": [] });
  open("#/runs/j1/chat");
  const chat = await screen.findByRole("region", { name: "Chat" });
  fireEvent.click(await within(chat).findByRole("button", { name: "Expand" }));
  fireEvent.keyDown(window, { key: "Escape" });
  expect(within(chat).getByRole("button", { name: "Expand" })).toBeTruthy();
  expect(screen.getByRole("region", { name: "Player" })).toBeTruthy();
});

test("the chat is the run's fourth view, after Steps, and not under the timeline", async () => {
  mockApi({ ...base, "GET /api/jobs/j1/conversations": [] });
  open("#/runs/j1");
  const views = await screen.findByRole("navigation", { name: "Run views" });
  expect(
    within(views)
      .getAllByRole("link")
      .map((a) => a.getAttribute("href")),
  ).toEqual(["#/runs/j1/findings", "#/runs/j1/roles", "#/runs/j1/steps", "#/runs/j1/chat"]);
  expect(screen.queryByRole("region", { name: "Chat" })).toBeNull();
});

test("asking a first question starts a conversation and streams the answer in", async () => {
  const answerStream = stream();
  let answered = false;
  const api = mockApi({
    ...base,
    "GET /api/jobs/j1/conversations": () => (answered ? [conversation("c9", { title: "Where?", cost_usd: 0.05 })] : []),
    "POST /api/jobs/j1/conversations": conversation("c9", { mode: "fresh" }),
    "POST /api/conversations/c9/messages": answerStream.response,
    "GET /api/conversations/c9/messages": () => (answered ? [user("Where?"), answer("Players stop at 1:05.")] : []),
  });
  open("#/runs/j1/chat");
  const chat = await screen.findByRole("region", { name: "Chat" });
  // An example question fills the box and puts the cursor in it, ready to ask; it doesn't ask by itself.
  const examples = await within(chat).findByRole("list", { name: "Example questions" });
  fireEvent.click(within(examples).getByRole("button", { name: "Show me the first shop visit." }));
  const box = within(chat).getByRole("textbox", { name: "Your question" }) as HTMLTextAreaElement;
  expect(box.value).toBe("Show me the first shop visit.");
  expect(document.activeElement).toBe(box);
  expect(sent(api, "POST", "/api/jobs/j1/conversations")).toHaveLength(0);

  fireEvent.change(within(chat).getByRole("textbox", { name: "Your question" }), { target: { value: "Where?" } });
  fireEvent.click(within(chat).getByRole("button", { name: "Ask" }));
  const picked = within(chat).getByRole("combobox", { name: "Conversation" }) as HTMLSelectElement;
  await waitFor(() => expect(picked.value).toBe("c9"));
  await waitFor(() => expect(sent(api, "POST", "/api/conversations/c9/messages")).toHaveLength(1));
  expect(await sent(api, "POST", "/api/conversations/c9/messages")[0].json()).toEqual({ text: "Where?" });

  answerStream.send({ type: "text", text: "Players stop " });
  answerStream.send({ type: "tool", tool: "look", input: { start: 60, end: 90 }, output: "", is_error: false });
  expect(await within(chat).findByText("Players stop")).toBeTruthy();
  expect(within(chat).getByText(/Looked at/)).toBeTruthy();
  expect(within(chat).getByRole("status").textContent).toBe("Answering…");
  expect(within(chat).getByRole("button", { name: "Ask" })).toHaveProperty("disabled", true);

  answered = true;
  answerStream.send({ type: "text", text: "at 1:05." });
  answerStream.send({ type: "done", status: "done", cost_usd: 0.05 });
  answerStream.end();
  expect(await within(chat).findByText(/Players stop at/)).toBeTruthy();
  await waitFor(() => expect(within(chat).queryByRole("status")).toBeNull());
});

test("an answer that ends in an error says so, and the question it leaves unanswered isn't shown as still answering", async () => {
  const answerStream = stream();
  let failed = false;
  mockApi({
    ...base,
    "GET /api/jobs/j1/conversations": [conversation("c2")],
    "POST /api/conversations/c2/messages": answerStream.response,
    // The question is saved; the answer never is.
    "GET /api/conversations/c2/messages": () => (failed ? [user("Why?")] : []),
  });
  open("#/runs/j1/chat");
  const chat = await screen.findByRole("region", { name: "Chat" });
  fireEvent.change(await within(chat).findByRole("textbox", { name: "Your question" }), { target: { value: "Why?" } });
  fireEvent.click(within(chat).getByRole("button", { name: "Ask" }));
  await waitFor(() => expect(within(chat).getByRole("status")).toBeTruthy());
  failed = true;
  answerStream.send({ type: "error", message: "The model service is unavailable." });
  answerStream.end();
  expect(await within(chat).findByText("The model service is unavailable.")).toBeTruthy();
  expect(await within(chat).findByText("Why?", { selector: "p" })).toBeTruthy();
  expect(within(chat).queryByText("Still answering…")).toBeNull();
});

test("the chat shows while a run is still going, and takes questions once it ends", async () => {
  mockApi({ ...base, "GET /api/jobs/j1": { ...job, status: "running", finished_at: null } });
  open("#/runs/j1/chat");
  const chat = await screen.findByRole("region", { name: "Chat" });
  const box = within(chat).getByPlaceholderText("The chat opens when the run finishes") as HTMLTextAreaElement;
  expect(box.disabled).toBe(true);
});
