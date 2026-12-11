import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { useRunActions } from "../api/actions";
import type { Finding, FrameRef, Job } from "../api/client";
import { queries } from "../api/queries";
import { ChatPanel } from "../components/Chat";
import { FileName } from "../components/FileName";
import { FindingsPanel, NO_FILTERS, type Filters } from "../components/Findings";
import { FrameDialog } from "../components/FrameDialog";
import { Icon } from "../components/icons";
import { Player, type PlayerHandle } from "../components/Player";
import { RolesPanel } from "../components/Roles";
import { StepsPanel } from "../components/Steps";
import { Timeline } from "../components/Timeline";
import { clock, isActive, money, runCost, shortId, when, words } from "../format";
import { useMedia } from "../hooks";
import { href, type RunTab } from "../router";
import { STATUS_WORD } from "../runs";
import { asTheyStand, recordingLength } from "../sections";
import { useStepTitle } from "../steps";

/** With no tab named, the page shows the steps while the run is active and the findings once it's done. */
type Props = { jobId: string; tab?: RunTab; role?: string };

/** The width at which the run page becomes one column (run.css): the views then move from the head to under the
 *  timeline, next to the panel they switch. */
export const ONE_COLUMN = "(max-width: 1180px)";

/** A run: the recording and its timeline on the left; findings, role breakdowns, steps or the chat on the right. The
 *  chat can expand over the left column, up to the navigation. */
export function RunPage({ jobId, tab, role }: Props) {
  const job = useQuery(queries.job(jobId));
  const roles = useQuery(queries.roles());
  // The job only names its video; its file name and length come from the video route.
  const video = useQuery({
    ...queries.video(job.data?.video_id ?? "", job.data),
    enabled: !!job.data,
  });
  const games = useQuery(queries.games());
  const findings = useQuery(queries.findings(jobId, job.data));
  const reports = useQuery(queries.reports(jobId, job.data));
  const sections = useQuery(queries.sections(jobId, job.data));
  const parts = useQuery(queries.segments(jobId, job.data));
  const frames = useQuery(queries.frames(jobId, job.data));
  const actions = useRunActions(jobId);

  const player = useRef<PlayerHandle>(null);
  const playerBox = useRef<HTMLDivElement>(null);
  const [t, setT] = useState(0);
  const [selected, setSelected] = useState<number>();
  const [filters, setFilters] = useState<Filters>(NO_FILTERS);
  const [frame, setFrame] = useState<FrameRef | null>(null);
  const [wide, setWide] = useState(false);
  const oneColumn = useMedia(ONE_COLUMN);
  // Expanded is the chat's; another view, or the chat opened again later, starts collapsed.
  useEffect(() => {
    if (tab !== "chat") setWide(false);
  }, [tab]);

  if (job.isPending) return <RunSkeleton />;
  if (job.isError) return <p className="error-text">{job.error.message}</p>;

  const j = job.data;
  const found = findings.data ?? [];
  const secs = asTheyStand(sections.data ?? []);
  const keyTimes = [...new Set((frames.data ?? []).map((f) => f.t))].sort((a, b) => a - b);
  const duration = recordingLength(video.data, secs, [...keyTimes, ...found.map((f) => f.t_start)]);
  const cost = runCost(j.steps);
  const game = games.data?.find((g) => g.id === video.data?.game_id);
  const finished = ["succeeded", "failed", "budget"].includes(j.status);
  const view = tab ?? (isActive(j) ? "steps" : "findings");

  const seek = (time: number) => {
    setT(time);
    player.current?.seek(time);
  };
  /** A seek from away from the player (a finding, the chat, a report) brings the player into view when less than
   *  half of it shows. */
  const show = (time: number) => {
    const box = playerBox.current?.getBoundingClientRect();
    if (box && Math.min(box.bottom, window.innerHeight) - Math.max(box.top, 0) < box.height / 2)
      playerBox.current?.scrollIntoView?.({ behavior: "smooth", block: "start" });
    seek(time);
  };
  /** A finding's own time, not the start of its section. */
  const select = (f: Finding) => {
    setSelected(f.index);
    show(f.t_start);
  };
  /** Finding #n as the chat cites it: the agent numbers findings from one, the store from zero. */
  const showFinding = (n: number) => {
    const f = found.find((x) => x.index === n - 1);
    if (f) select(f);
  };

  const tabs: { id: RunTab; word: string; count?: number }[] = [
    { id: "findings", word: "Findings", count: found.length },
    { id: "roles", word: "Reports" },
    { id: "steps", word: "Steps" },
    { id: "chat", word: "Chat" },
  ];

  const views = (
    <nav className="segmented" aria-label="Run views">
      {tabs.map(({ id, word, count }) => (
        <a
          key={id}
          className="tab"
          data-text={word}
          href={href.run(jobId, id, id === "roles" ? role : undefined)}
          aria-current={view === id ? "page" : undefined}
        >
          <span>
            {word}
            {count !== undefined && <span className="count">{count}</span>}
          </span>
        </a>
      ))}
    </nav>
  );

  return (
    <div className="page">
      <header className="page-head">
        <div>
          {game && (
            <a className="crumb" href={href.game(game.id)}>
              <Icon.Back size={12} />
              <span>{game.name}</span>
            </a>
          )}
          <h1 className="page-title">
            <FileName name={video.data?.filename ?? "Recording"} />
          </h1>
          <p className="page-sub">
            <span className="mono">Run {shortId(j.id)}</span>
            <span className="sep">·</span>
            {when(j.created_at)}
            <span className="sep">·</span>
            <span className={`pill ${j.status}`}>
              <span>{STATUS_WORD[j.status]}</span>
            </span>
          </p>
        </div>
        {!oneColumn && views}
      </header>

      <div className={`run-grid${wide && view === "chat" ? " wide" : ""}`}>
        {/* Out of the way while the chat is expanded over it. */}
        <div className="run-main" inert={wide && view === "chat"} aria-hidden={(wide && view === "chat") || undefined}>
          <div ref={playerBox} className="player-box">
            <Player ref={player} videoId={j.video_id} t={t} onTime={setT} keyTimes={keyTimes} />
          </div>

          <section className="card track-card" aria-label="Timeline">
            <Timeline
              videoId={j.video_id}
              duration={duration}
              sections={secs}
              parts={parts.data ?? []}
              findings={found}
              keyTimes={keyTimes}
              t={t}
              selected={selected}
              onSeek={seek}
              onSelect={select}
              aside={
                <dl className="track-facts">
                  <div>
                    <dt>Run cost</dt>
                    <dd>{money(cost)}</dd>
                  </div>
                  <div>
                    <dt>Per hour of video</dt>
                    <dd>{money(cost / (duration / 3600))}</dd>
                  </div>
                </dl>
              }
            />
            {secs.length > 0 && (
              <details className="sections-list">
                <summary>Sections as a list</summary>
                <ol>
                  {secs.map((s) => (
                    <li key={`${s.start}-${s.type}`}>
                      <button className="time-link" onClick={() => seek(s.start)}>
                        {clock(s.start)}
                      </button>
                      <span className="mono muted">to {clock(s.end)}</span>
                      <span>
                        {words(s.type)}
                        {s.source === "agent" && <span className="muted"> (relabelled: {s.reason})</span>}
                      </span>
                    </li>
                  ))}
                </ol>
              </details>
            )}
            <Insight job={j} onSteps={view === "steps"} actions={actions} />
          </section>
        </div>

        <div className="run-side">
          {oneColumn && views}
          {view === "findings" && (
            <FindingsPanel
              findings={found}
              roles={roles.data ?? {}}
              filters={filters}
              onFilters={setFilters}
              selected={selected}
              onSelect={select}
              onOpenFrame={setFrame}
              emptyText={
                isActive(j)
                  ? "Findings appear when the analysis step finishes."
                  : j.status === "succeeded"
                    ? "The analysis recorded none for this recording."
                    : "The run stopped before the analysis finished."
              }
            />
          )}
          {view === "roles" && roles.data && (
            <RolesPanel
              jobId={jobId}
              role={role}
              roles={roles.data}
              reports={reports.data ?? []}
              findings={found}
              onSeek={show}
              onSelect={select}
            />
          )}
          {view === "chat" && (
            <ChatPanel
              job={j}
              onSeek={show}
              onFinding={showFinding}
              onOpenFrame={setFrame}
              wide={wide}
              onWide={setWide}
            />
          )}
          {view === "steps" && (
            <StepsPanel
              job={j}
              duration={duration}
              canRerun={finished}
              rerunPending={actions.pending}
              onRerun={(stage) => actions.rerun.mutate(stage)}
              onSeek={show}
              onOpenFrame={setFrame}
            />
          )}
        </div>
      </div>

      <FrameDialog frame={frame} onClose={() => setFrame(null)} onSeek={show} />
    </div>
  );
}

type InsightProps = {
  job: Job;
  /** The steps are already on screen, so the active run needs no link to them. */
  onSteps: boolean;
  actions: ReturnType<typeof useRunActions>;
};

/** One sentence on a run that is going or stopped, with the action that answers it. */
function Insight({ job, onSteps, actions }: InsightProps) {
  const title = useStepTitle();
  const failedStep = [...job.steps].reverse().find((s) => s.status === "failed");
  const runningStep = [...job.steps].reverse().find((s) => s.status === "running");

  if (job.status === "failed" || job.status === "budget")
    return (
      <div className="insight bad" role="status">
        <span className="glyph">
          <Icon.Alert size={14} />
        </span>
        <p>
          Stopped at {failedStep ? <b>{title(failedStep.slot)}</b> : "an error"}: {job.error}
        </p>
        <div className="actions">
          <button className="btn primary" disabled={actions.pending} onClick={() => actions.retry.mutate()}>
            <Icon.Retry size={14} />
            <span>Retry</span>
          </button>
        </div>
        {actions.error && <p className="error-text">{actions.error.message}</p>}
      </div>
    );
  if (isActive(job))
    return (
      <div className="insight" role="status">
        <span className="glyph">
          <Icon.Play size={12} />
        </span>
        <p>
          {runningStep ? (
            <>
              Running <b>{title(runningStep.slot)}</b>
              {runningStep.progress ? `: ${runningStep.progress.message}` : ""}
              {runningStep.attempt > 1 ? ` (attempt ${runningStep.attempt})` : ""}.
            </>
          ) : (
            "Waiting for a worker to pick this run up."
          )}
        </p>
        {!onSteps && (
          <div className="actions">
            <a className="btn" href={href.run(job.id, "steps")}>
              <span>Follow the steps</span>
              <Icon.Arrow size={14} />
            </a>
          </div>
        )}
      </div>
    );
  return null;
}

function RunSkeleton() {
  return (
    <div className="page" aria-busy="true">
      <div className="skeleton" style={{ height: 44, width: "40%" }} />
      <div className="run-grid">
        <div className="skeleton" style={{ height: 520, borderRadius: 16 }} />
        <div className="skeleton" style={{ height: 520, borderRadius: 16 }} />
      </div>
    </div>
  );
}
