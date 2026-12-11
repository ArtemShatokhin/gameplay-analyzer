import { useQuery } from "@tanstack/react-query";
import type { Activity, FrameRef, Job, Schemas, StepRun } from "../api/client";
import { queries } from "../api/queries";
import { isActive, money, plural, seconds, words } from "../format";
import { ActivityFeed } from "./Activity";
import { Icon } from "./icons";
import { StepOutputs } from "./StepOutputs";

type Props = {
  job: Job;
  duration: number;
  canRerun: boolean;
  rerunPending: boolean;
  onRerun: (stage: string) => void;
  onSeek: (t: number) => void;
  onOpenFrame: (frame: FrameRef) => void;
};

/** The run's steps by stage, as the plugins route lists them: each with its latest attempt, what it's doing while it
 *  runs, what it produced once done and its agent's actions, and "rerun from here" per stage once the run has ended. */
export function StepsPanel({ job, duration, canRerun, rerunPending, onRerun, onSeek, onOpenFrame }: Props) {
  const plugins = useQuery(queries.plugins());
  const roles = useQuery(queries.roles());
  const activity = useQuery(queries.activity(job.id, job));

  if (plugins.isError) return <p className="error-text">{plugins.error.message}</p>;
  if (!plugins.data) return <div className="card skeleton" style={{ height: 320 }} />;

  const { stages, steps: info } = plugins.data;
  const order = Object.values(stages).flat();
  const firstSectionsSlot = order.find((slot) => info[slot]?.outputs.includes("sections"));
  const calls = activity.data ?? [];
  const runs = thisPass(job, order);

  return (
    <section className="card panel" aria-label="Steps">
      <div className="panel-body">
        {Object.entries(stages).map(([stage, slots]) => {
          const ran = job.steps.some((s) => slots.includes(s.slot));
          return (
            <section key={stage} className="stage" aria-labelledby={`stage-${stage}`}>
              <div className="stage-head">
                <h3 id={`stage-${stage}`} className="label">
                  {words(stage)}
                </h3>
                {canRerun && ran && (
                  <button className="btn small ghost" disabled={rerunPending} onClick={() => onRerun(stage)}>
                    <Icon.Retry size={13} />
                    <span>Rerun from here</span>
                  </button>
                )}
              </div>
              <ol className="step-list">
                {slots.map((slot) => (
                  <Step
                    key={slot}
                    slot={slot}
                    info={info[slot]}
                    runs={runs[slot]}
                    // The latest attempt's actions; earlier attempts, a rerun's first pass included, had their own.
                    calls={calls.filter((c) => c.step_run_id === runs[slot].at(-1)?.id)}
                    leftOver={runs[slot].length === 0 && job.steps.some((s) => s.slot === slot)}
                    roles={roles.data ?? {}}
                    job={job}
                    firstSectionsSlot={firstSectionsSlot}
                    duration={duration}
                    onSeek={onSeek}
                    onOpenFrame={onOpenFrame}
                  />
                ))}
              </ol>
            </section>
          );
        })}
      </div>
    </section>
  );
}

/** Each step's attempts, or none when its latest attempt is left from an earlier pass. The steps run one after another
 *  in this order (backend/pipeline graph.py), so a step whose latest attempt started before the step ahead of it last
 *  started belongs to an earlier pass: one a rerun hasn't reached yet, or didn't reach before it stopped. */
function thisPass(job: Job, order: string[]): Record<string, StepRun[]> {
  const out: Record<string, StepRun[]> = {};
  let ahead = 0;
  for (const slot of order) {
    const runs = job.steps.filter((s) => s.slot === slot);
    const started = Date.parse(runs.at(-1)?.started_at ?? "");
    out[slot] = started < ahead ? [] : runs;
    if (started >= ahead) ahead = started;
  }
  return out;
}

type StepProps = {
  slot: string;
  /** Its latest attempt is from an earlier pass, so it shows as not run in this one. */
  leftOver: boolean;
  info?: Schemas["StepInfoOut"];
  runs: StepRun[];
  calls: Activity[];
  roles: Record<string, Schemas["RoleInfo"]>;
  job: Job;
  firstSectionsSlot?: string;
  duration: number;
  onSeek: (t: number) => void;
  onOpenFrame: (frame: FrameRef) => void;
};

function Step({ slot, info, runs, calls, roles, leftOver, ...output }: StepProps) {
  const title = info?.title ?? words(slot);
  const id = `step-${slot}`;
  const latest = runs[runs.length - 1];
  if (!latest)
    return (
      <li className="step pending" aria-labelledby={id}>
        <span className="dot queued" />
        <span className="name" id={id}>
          {title}
        </span>
        <span className="label">{isActive(output.job) ? "Waiting" : leftOver ? "Not run again" : "Not run"}</span>
        {info && <p className="step-desc">{info.description}</p>}
      </li>
    );

  const running = latest.status === "running";
  const earlierFailures = runs.slice(0, -1).filter((s) => s.status === "failed").length;
  const cost = runs.reduce((sum, s) => sum + s.cost_usd, 0);
  const progress = running ? latest.progress : null;
  const known = progress?.total != null && progress.total > 0 && progress.done != null;
  return (
    <li className="step" aria-labelledby={id}>
      <span className={`dot ${latest.status}`} />
      <span className="name" id={id}>
        {title}
      </span>
      <span className={`pill ${latest.status}`}>
        <span>{latest.status === "succeeded" ? "Done" : words(latest.status)}</span>
      </span>
      {running && info && <p className="step-desc">{info.description}</p>}
      <div className="facts">
        <span>{latest.plugin}</span>
        {latest.finished_at && <span>{seconds(latest.started_at, latest.finished_at)}</span>}
        <span>{money(cost)}</span>
        {earlierFailures > 0 && <span>{plural(earlierFailures, "earlier attempt")} failed</span>}
      </div>
      {progress && (
        <div className="step-progress">
          <p>{progress.message}</p>
          {known && (
            <div className="progress-row">
              <progress value={progress.done!} max={progress.total!} aria-label={`${title} progress`} />
              <span className="mono">
                {progress.done} of {progress.total}
              </span>
            </div>
          )}
        </div>
      )}
      {latest.error && <p className="step-error">{latest.error}</p>}
      {latest.status === "succeeded" && info && (
        <StepOutputs kinds={info.outputs} slot={slot} title={title} {...output} />
      )}
      {calls.length > 0 && <ActivityFeed calls={calls} roles={roles} live={running} onSeek={output.onSeek} />}
    </li>
  );
}
