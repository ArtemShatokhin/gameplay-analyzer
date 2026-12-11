import { expect, test } from "vitest";
import { bandStretches, nearestTick, panned, partTicks, zoomed } from "./Timeline";

const whole = { from: 0, to: 100 };

const section = (start: number, end: number, type: string) => ({
  video_id: "v1",
  start,
  end,
  type,
  source: "first_pass" as const,
});

test("each pixel of the band takes the section type that covers most of its time, and neighbours of one type join", () => {
  // 100 seconds over 10 pixels: 10 seconds a pixel. A 2-second ad inside a menu stretch is under a pixel and gives way
  // to the menu around it; the 14-second loading screen takes the pixels it mostly covers.
  const sections = [section(0, 33, "menu"), section(33, 35, "ad"), section(35, 49, "menu"), section(49, 63, "loading")];
  sections.push(section(63, 100, "gameplay"));
  expect(bandStretches(sections, whole, 10)).toEqual([
    { type: "menu", x0: 0, x1: 5 },
    { type: "loading", x0: 5, x1: 6 },
    { type: "gameplay", x0: 6, x1: 10 },
  ]);
});

test("a stretch with no section leaves the band empty there, and nothing is drawn before the width is known", () => {
  expect(bandStretches([section(0, 20, "menu"), section(60, 100, "gameplay")], whole, 10)).toEqual([
    { type: "menu", x0: 0, x1: 2 },
    { type: "gameplay", x0: 6, x1: 10 },
  ]);
  expect(bandStretches([section(0, 100, "menu")], whole, 0)).toEqual([]);
});

const part = (start: number, end: number, ...kinds: string[]) => ({
  video_id: "v1",
  start,
  end,
  kinds,
  burst_ends: [end],
});

test("each part is a tick from its start to its end, at least 2 pixels wide, in time order", () => {
  // 100 seconds over 100 pixels: a 10-second part is 10 pixels, a part under a second still gets 2.
  const ticks = partTicks([part(50, 50.5, "shop"), part(10, 20, "tutorial")], whole, 100);
  expect(ticks.map(({ x0, x1, part }) => [x0, x1, part.kinds[0]])).toEqual([
    [10, 20, "tutorial"],
    [50, 52, "shop"],
  ]);
  expect(partTicks([part(10, 20)], whole, 0)).toEqual([]);
});

test("the lane points at the tick under the pointer, else the nearest one", () => {
  const ticks = partTicks([part(10, 20, "tutorial"), part(50, 50.5, "shop")], whole, 100);
  expect(nearestTick(ticks, 15)?.part.kinds).toEqual(["tutorial"]);
  expect(nearestTick(ticks, 51)?.part.kinds).toEqual(["shop"]);
  // 15 pixels past the tutorial's end, 18 before the shop's start.
  expect(nearestTick(ticks, 35)?.part.kinds).toEqual(["tutorial"]);
  expect(nearestTick(ticks, 40)?.part.kinds).toEqual(["shop"]);
  expect(nearestTick([], 40)).toBeUndefined();
});

test("zoomed in, the band and the parts draw only the window, at its scale", () => {
  // 30 to 50 seconds over 10 pixels: 2 seconds a pixel, so the 2-second ad now takes its own pixel.
  const sections = [section(0, 32, "menu"), section(32, 34, "ad"), section(34, 100, "menu")];
  expect(bandStretches(sections, { from: 30, to: 50 }, 10)).toEqual([
    { type: "menu", x0: 0, x1: 1 },
    { type: "ad", x0: 1, x1: 2 },
    { type: "menu", x0: 2, x1: 10 },
  ]);
  // 40 to 60 seconds over 100 pixels: the part at 10 s is off screen, the one at 50 s is 5 pixels from the middle.
  const ticks = partTicks([part(10, 20, "tutorial"), part(50, 50.5, "shop")], { from: 40, to: 60 }, 100);
  expect(ticks.map(({ x0, x1, part }) => [x0, x1, part.kinds[0]])).toEqual([[50, 52.5, "shop"]]);
});

test("zooming keeps the moment under the pointer in place, stays inside the recording and stops at the closest", () => {
  expect(zoomed(whole, 50, 2, 100, 10)).toEqual({ from: 25, to: 75 });
  expect(zoomed(whole, 10, 2, 100, 10)).toEqual({ from: 5, to: 55 });
  // Zooming out near the end would run past it, so the window slides back.
  expect(zoomed({ from: 80, to: 100 }, 90, 0.5, 100, 10)).toEqual({ from: 60, to: 100 });
  // No closer than 10 seconds.
  expect(zoomed({ from: 0, to: 20 }, 10, 4, 100, 10)).toEqual({ from: 5, to: 15 });
  // Out to the whole recording or past it: no window.
  expect(zoomed({ from: 25, to: 75 }, 50, 0.5, 100, 10)).toBeNull();
  expect(zoomed({ from: 25, to: 75 }, 50, 0.25, 100, 10)).toBeNull();
});

test("panning moves the window and keeps it inside the recording", () => {
  expect(panned({ from: 20, to: 40 }, 50, 100)).toEqual({ from: 50, to: 70 });
  expect(panned({ from: 20, to: 40 }, 90, 100)).toEqual({ from: 80, to: 100 });
  expect(panned({ from: 20, to: 40 }, -5, 100)).toEqual({ from: 0, to: 20 });
});
