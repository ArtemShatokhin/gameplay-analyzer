import type { Job, Video } from "./api/client";

/** Newest first. */
export const byNewest = (a: Job, b: Job) => Date.parse(b.created_at ?? "") - Date.parse(a.created_at ?? "");

export const videoName = (videos: Video[] | undefined, id: string) =>
  videos?.find((v) => v.id === id)?.filename ?? "Recording";

export const STATUS_WORD: Record<Job["status"], string> = {
  queued: "Queued",
  running: "Running",
  succeeded: "Analysed",
  failed: "Failed",
  budget: "Stopped at budget",
};
