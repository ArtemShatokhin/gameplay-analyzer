import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { Player } from "./Player";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function show() {
  const onTime = vi.fn();
  render(<Player videoId="v1" t={0} onTime={onTime} keyTimes={[]} />);
  const video = screen.getByLabelText("Recording") as HTMLVideoElement;
  fireEvent.loadedMetadata(video);
  return { video, onTime };
}

/** What the browser reports when it can't get or can't decode the recording. */
function fail(video: HTMLVideoElement, code: number) {
  Object.defineProperty(video, "error", { configurable: true, value: { code } });
  fireEvent.error(video);
  Object.defineProperty(video, "error", { configurable: true, value: null });
}

test("a seek that fails after the bucket link expired reloads the recording and resumes where the reviewer was", async () => {
  const play = vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue();
  const { video, onTime } = show();
  fireEvent.play(video);
  video.currentTime = 1800;
  fireEvent.timeUpdate(video);

  fail(video, 2);
  expect(video.getAttribute("src")).toMatch(/^\/api\/videos\/v1\/playback\?r=\d+$/);

  // The new source starts at 0:00 before its metadata arrives; the playhead stays where it was.
  video.currentTime = 0;
  fireEvent.timeUpdate(video);
  expect(onTime).toHaveBeenLastCalledWith(1800);

  fireEvent.loadedMetadata(video);
  expect(video.currentTime).toBe(1800);
  expect(play).toHaveBeenCalledOnce();
});

test("a recording paused before the failure stays paused after the reload", () => {
  const play = vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue();
  const { video } = show();
  fireEvent.play(video);
  fireEvent.pause(video);
  fail(video, 2);
  fireEvent.loadedMetadata(video);
  expect(play).not.toHaveBeenCalled();
});

test("a recording that fails again before it loads shows frames instead of reloading forever", async () => {
  const { video } = show();
  fail(video, 2);
  fail(video, 2);
  expect(await screen.findByAltText("Recording at 0:00")).toBeTruthy();
});

test("a recording the browser can't decode shows frames", async () => {
  const { video } = show();
  fail(video, 4);
  expect(await screen.findByAltText("Recording at 0:00")).toBeTruthy();
});
