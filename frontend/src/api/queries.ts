import { queryOptions } from "@tanstack/react-query";
import { isActive, POLL_MS } from "../format";
import { api, body, type Activity, type Job } from "./client";

const path = (jobId: string) => ({ params: { path: { job_id: jobId } } });

/** Results are fetched again whenever the job's state changes or one of its steps finishes, so a running run fills in
 *  step by step and a finished run shows its findings. */
const version = (job?: Job) => [job?.status, job?.finished_at, job?.steps.filter((s) => s.finished_at).length];

/** Every query the screens share, so a key and its fetch are written once. */
export const queries = {
  jobs: () =>
    queryOptions({
      queryKey: ["jobs"],
      queryFn: () => body(api.GET("/jobs")),
      refetchInterval: (q) => (q.state.data?.some(isActive) ? POLL_MS : false),
    }),
  /** Recordings newest first with their latest run; one game's when given. Refreshes while any of them runs. */
  videos: (gameId?: string) =>
    queryOptions({
      queryKey: ["videos", gameId ?? "all"],
      queryFn: () => body(api.GET("/videos", { params: { query: { game_id: gameId } } })),
      refetchInterval: (q) => (q.state.data?.some((v) => isActive(v.latest_run ?? undefined)) ? POLL_MS : false),
    }),
  /** Games by name with their recording counts; `q` keeps those whose name contains it. */
  games: (q = "") =>
    queryOptions({
      queryKey: ["games", q],
      queryFn: () => body(api.GET("/games", { params: { query: q ? { q } : {} } })),
    }),
  /** A recording's details; with its run, fetched again as the run's steps finish (the first one reads its length). */
  video: (videoId: string, job?: Job) =>
    queryOptions({
      queryKey: ["video", videoId, ...version(job)],
      queryFn: () =>
        body(
          api.GET("/videos/{video_id}", {
            params: { path: { video_id: videoId } },
          }),
        ),
    }),
  plugins: () =>
    queryOptions({
      queryKey: ["plugins"],
      queryFn: () => body(api.GET("/plugins")),
    }),
  roles: () =>
    queryOptions({
      queryKey: ["roles"],
      queryFn: () => body(api.GET("/roles")),
    }),
  job: (jobId: string) =>
    queryOptions({
      queryKey: ["job", jobId],
      queryFn: () => body(api.GET("/jobs/{job_id}", path(jobId))),
      refetchInterval: (q) => (isActive(q.state.data) ? POLL_MS : false),
    }),
  findings: (jobId: string, job?: Job) =>
    queryOptions({
      queryKey: ["findings", jobId, ...version(job)],
      queryFn: () => body(api.GET("/jobs/{job_id}/findings", path(jobId))),
    }),
  reports: (jobId: string, job?: Job) =>
    queryOptions({
      queryKey: ["reports", jobId, ...version(job)],
      queryFn: () => body(api.GET("/jobs/{job_id}/reports", path(jobId))),
    }),
  sections: (jobId: string, job?: Job) =>
    queryOptions({
      queryKey: ["sections", jobId, ...version(job)],
      queryFn: () => body(api.GET("/jobs/{job_id}/sections", path(jobId))),
    }),
  /** The parts inside the sections that the segments step named, in time order. */
  segments: (jobId: string, job?: Job) =>
    queryOptions({
      queryKey: ["segments", jobId, ...version(job)],
      queryFn: () => body(api.GET("/jobs/{job_id}/segments", path(jobId))),
    }),
  /** The frames the analysis reads first, in time order. */
  defaultFrames: (jobId: string, job?: Job) =>
    queryOptions({
      queryKey: ["default-frames", jobId, ...version(job)],
      queryFn: () => body(api.GET("/jobs/{job_id}/default-frames", path(jobId))),
    }),
  /** The agents' tool calls, oldest first. While the run is active it asks only for the calls after the last one it
   *  has and adds them; when the run ends, the new key fetches the list once more in full. */
  activity: (jobId: string, job?: Job) =>
    queryOptions({
      queryKey: ["activity", jobId, job?.finished_at ?? "live"],
      queryFn: async ({ client, queryKey }) => {
        const have = client.getQueryData<Activity[]>(queryKey) ?? [];
        const after = have[have.length - 1]?.id;
        const fresh = await body(
          api.GET("/jobs/{job_id}/activity", {
            params: {
              path: { job_id: jobId },
              query: after === undefined ? {} : { after },
            },
          }),
        );
        return fresh.length ? [...have, ...fresh] : have;
      },
      placeholderData: (previous) => previous,
      enabled: !!job,
      refetchInterval: isActive(job) ? POLL_MS : false,
    }),
  /** A run's chat conversations, newest first. */
  conversations: (jobId: string) =>
    queryOptions({
      queryKey: ["conversations", jobId],
      queryFn: () => body(api.GET("/jobs/{job_id}/conversations", path(jobId))),
    }),
  /** A conversation's messages. While its last message is a question, the answer is still being written on the
   *  server (a page that left mid-answer, or another tab), so it asks again until the answer is in. */
  messages: (conversationId: string, streaming: boolean) =>
    queryOptions({
      queryKey: ["messages", conversationId],
      queryFn: () =>
        body(
          api.GET("/conversations/{conversation_id}/messages", {
            params: { path: { conversation_id: conversationId } },
          }),
        ),
      refetchInterval: (q) => (!streaming && q.state.data?.at(-1)?.role === "user" ? POLL_MS : false),
    }),
  /** What every run cost, newest first, with the totals. Refreshes while a run is active: costs are written as spent. */
  costs: () =>
    queryOptions({
      queryKey: ["costs"],
      queryFn: () => body(api.GET("/costs")),
      refetchInterval: (q) => (q.state.data?.runs.some(isActive) ? POLL_MS : false),
    }),
  frames: (jobId: string, job?: Job) =>
    queryOptions({
      queryKey: ["frames", jobId, ...version(job)],
      queryFn: () => body(api.GET("/jobs/{job_id}/frames", path(jobId))),
    }),
};
