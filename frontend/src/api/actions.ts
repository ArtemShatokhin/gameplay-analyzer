import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api, body, type Job } from "./client";

/** Retry a stopped run from the step that stopped, or rerun a finished one from a stage. Retry clears the run's
 * injected faults (the failure demo), so a step set to fail always runs for real: Retry always retries. */
export function useRunActions(jobId: string) {
  const queryClient = useQueryClient();
  const path = { params: { path: { job_id: jobId } } };
  const update = (job: Job) => {
    queryClient.setQueryData(["job", jobId], job);
    queryClient.invalidateQueries({ queryKey: ["jobs"] });
    // A recording's latest run and its game's analysed count change with the run.
    queryClient.invalidateQueries({ queryKey: ["videos"] });
    queryClient.invalidateQueries({ queryKey: ["games"] });
  };
  const retry = useMutation({
    mutationFn: () => body(api.POST("/jobs/{job_id}/retry", { ...path, body: { fail_steps: {} } })),
    onSuccess: update,
  });
  const rerun = useMutation({
    mutationFn: (stage: string) =>
      body(api.POST("/jobs/{job_id}/rerun", { params: { path: { job_id: jobId }, query: { from: stage } } })),
    onSuccess: update,
  });
  return { retry, rerun, error: retry.error ?? rerun.error, pending: retry.isPending || rerun.isPending };
}
