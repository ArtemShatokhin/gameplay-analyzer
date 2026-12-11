import { expect, test } from "vitest";
import { asTheyStand } from "./sections";

const sec = (start: number, end: number, type: string, source: "first_pass" | "agent" = "first_pass") => ({
  video_id: "v1",
  start,
  end,
  type,
  source,
  reason: source === "agent" ? "A progress bar fills the screen" : null,
});
const spans = (list: ReturnType<typeof sec>[]) => asTheyStand(list).map((s) => [s.start, s.end, s.type]);

test("the agent's relabel replaces the first pass where it lies, as the API returns both", () => {
  expect(spans([sec(0, 15, "menu"), sec(0, 15, "loading", "agent"), sec(15, 30, "gameplay")])).toEqual([
    [0, 15, "loading"],
    [15, 30, "gameplay"],
  ]);
});

test("a relabel inside a section splits it, and a later relabel lies over an earlier one even when it starts first", () => {
  // The API lists relabels in the order the agent made them: here 15-25 menu, then 10-20 ad.
  expect(spans([sec(0, 30, "gameplay"), sec(15, 25, "menu", "agent"), sec(10, 20, "ad", "agent")])).toEqual([
    [0, 10, "gameplay"],
    [10, 20, "ad"],
    [20, 25, "menu"],
    [25, 30, "gameplay"],
  ]);
});
