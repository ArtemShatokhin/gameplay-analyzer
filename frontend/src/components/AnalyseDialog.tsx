import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, body, type Recording } from "../api/client";
import { queries } from "../api/queries";
import { clock, money, words } from "../format";
import { href } from "../router";
import { useStepTitle } from "../steps";
import { FileName } from "./FileName";
import { Icon } from "./icons";
import { Modal } from "./Modal";

type Props = {
  recording: Recording | null;
  onClose: () => void;
};

/** "Analyse this recording?": the steps the run takes and what it should cost, from the costs route's cost per hour
 *  (finished live runs only). Every run is live: the backend's default plugin for each step runs. */
export function AnalyseDialog({ recording, onClose }: Props) {
  const queryClient = useQueryClient();
  const plugins = useQuery(queries.plugins());
  const costs = useQuery(queries.costs());
  const title = useStepTitle();

  const start = useMutation({
    mutationFn: (videoId: string) =>
      // No plugin choices and no failure demo: the backend's default plugin runs every step.
      body(api.POST("/jobs", { body: { video_id: videoId, plugins: {}, fail_steps: {} } })),
    onSuccess: (job) => {
      queryClient.invalidateQueries({ queryKey: ["jobs"] });
      queryClient.invalidateQueries({ queryKey: ["videos"] });
      close();
      window.location.hash = href.run(job.id);
    },
  });

  function close() {
    start.reset();
    onClose();
  }

  const info = plugins.data;
  const perHour = costs.data?.cost_per_hour_usd;
  const runs = costs.data?.counted_runs ?? 0;

  return (
    <Modal open={!!recording} onClose={close} label="Analyse this recording?" className="form-dialog">
      {recording && (
        <div className="form">
          <h2>Analyse this recording?</h2>
          <p className="dialog-file">
            <FileName name={recording.filename} />
            {recording.duration ? <span className="mono muted">{clock(recording.duration)}</span> : null}
          </p>

          {info ? (
            <>
              <section aria-labelledby="analyse-steps">
                <h3 id="analyse-steps" className="label">
                  The run goes through
                </h3>
                <ol className="stage-list">
                  {Object.entries(info.stages).map(([stage, slots]) => (
                    <li key={stage}>
                      <b>{words(stage)}</b>
                      <span className="muted">{slots.map(title).join(", ")}</span>
                    </li>
                  ))}
                </ol>
              </section>
              {costs.data && (
                <p className="muted">
                  {perHour != null ? (
                    <>
                      Earlier runs cost {money(perHour)} per hour of video ({runs === 1 ? "1 run" : `${runs} runs`})
                      {recording.duration
                        ? `, so this one should cost about ${money((perHour * recording.duration) / 3600)}`
                        : ""}
                      .
                    </>
                  ) : (
                    "No live run has finished yet to estimate the cost from."
                  )}
                </p>
              )}
            </>
          ) : plugins.isError ? (
            <p className="error-text">{plugins.error.message}</p>
          ) : (
            <div className="skeleton" style={{ height: 120 }} />
          )}

          {start.error && <p className="error-text">{start.error.message}</p>}
          <div className="head-actions">
            <button type="button" className="btn" onClick={close}>
              <span>Cancel</span>
            </button>
            <button
              className="btn primary"
              disabled={!info || start.isPending}
              onClick={() => start.mutate(recording.id)}
            >
              <Icon.Play size={12} />
              <span>Start the run</span>
            </button>
          </div>
        </div>
      )}
    </Modal>
  );
}
