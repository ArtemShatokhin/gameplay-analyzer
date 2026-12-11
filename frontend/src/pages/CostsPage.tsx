import { useQuery } from "@tanstack/react-query";
import { Fragment, useState } from "react";
import type { RunCost } from "../api/client";
import { queries } from "../api/queries";
import { FileName } from "../components/FileName";
import { Icon } from "../components/icons";
import { clock, money, plural, when } from "../format";
import { href } from "../router";
import { STATUS_WORD } from "../runs";
import { useStepTitle } from "../steps";

/** Hours of video in words: "45 minutes", "1 hour", "3.2 hours". */
function videoLength(hours: number) {
  const minutes = Math.round(hours * 60);
  return minutes < 60 ? plural(minutes, "minute") : plural(Number(hours.toFixed(1)), "hour");
}

const count = (n: number) => n.toLocaleString();

/** The slots of a cost table in run order, as the plugins route lists the steps; a slot it no longer lists comes
 *  after them. */
const inRunOrder = (slots: string[], order: string[]) => [
  ...order.filter((s) => slots.includes(s)),
  ...slots.filter((s) => !order.includes(s)),
];

/** The runs table's column names: its header, and on a phone, where the rows stack and the header is hidden, each
 *  value's label. */
const COL = { game: "Game", length: "Length", date: "Date", cost: "Cost", hour: "Per hour", chat: "Chat" };

/** Costs: the cost per hour of video the brief asks for, the money spent, the average per step, and every run by step
 *  and model. Model calls only: hosting and storage are not counted. */
export function CostsPage() {
  const costs = useQuery(queries.costs());
  const plugins = useQuery(queries.plugins());
  const title = useStepTitle();
  const [open, setOpen] = useState<string>();

  const head = (
    <header className="page-head">
      <div>
        <h1 className="page-title">Costs</h1>
        <p className="page-sub">What the runs spent on model calls, and what an hour of video costs to analyse.</p>
      </div>
    </header>
  );
  if (costs.isPending)
    return (
      <div className="page" aria-busy="true">
        {head}
        <div className="card skeleton" style={{ height: 160 }} />
      </div>
    );
  if (costs.isError)
    return (
      <div className="page">
        {head}
        <p className="error-text">{costs.error.message}</p>
      </div>
    );

  const c = costs.data;
  const order = Object.values(plugins.data?.stages ?? {}).flat();
  const slots = inRunOrder(Object.keys(c.per_step), order);
  const top = Math.max(0, ...slots.map((s) => c.per_step[s]));

  return (
    <div className="page">
      {head}

      <section className="card totals" aria-label="Totals">
        <div className="figure-row">
          <div className="figure">
            <span className="figure-value num">
              {c.cost_per_hour_usd != null ? money(c.cost_per_hour_usd) : "None yet"}
            </span>
            <span className="figure-caption">
              <span>
                per hour of video
                {c.hours > 0 ? `, from ${videoLength(c.hours)} of finished live runs` : ", once a live run finishes"}
              </span>
            </span>
          </div>
          <dl className="stats">
            <div>
              <dt>Spent on runs</dt>
              <dd>{money(c.total_usd)}</dd>
            </div>
            <div>
              <dt>Spent on chat</dt>
              <dd>{money(c.chat_usd)}</dd>
            </div>
            <div>
              <dt>Runs</dt>
              <dd>{c.runs.length}</dd>
            </div>
            <div>
              <dt>Video analysed</dt>
              <dd>{videoLength(c.hours)}</dd>
            </div>
          </dl>
        </div>
        <p className="muted cost-note">
          The money spent on runs counts every run, failed ones too; the cost per hour counts finished live runs only.
          Chat is counted apart: it isn’t part of a run’s cost or the cost per hour. Hosting and storage aren’t counted.
        </p>
      </section>

      {slots.length > 0 && (
        <section className="card" aria-labelledby="per-step">
          <div className="card-head">
            <h2 id="per-step" className="card-title">
              Per step
            </h2>
            <span className="muted">Average cost per hour of video, finished live runs</span>
          </div>
          <table className="table per-step" aria-labelledby="per-step">
            <thead>
              <tr>
                <th>Step</th>
                <th className="right">Per hour of video</th>
                <th className="visually-hidden">Share of the most expensive step</th>
              </tr>
            </thead>
            <tbody>
              {slots.map((slot) => (
                <tr key={slot}>
                  <td>{title(slot)}</td>
                  <td className="right num">{money(c.per_step[slot])}</td>
                  <td className="bar-cell" aria-hidden="true">
                    <span
                      className="value-bar"
                      style={{
                        width: top ? `${(c.per_step[slot] / top) * 100}%` : 0,
                      }}
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}

      <section className="card" aria-labelledby="runs-head">
        <div className="card-head">
          <h2 id="runs-head" className="card-title">
            Runs
          </h2>
          <span className="muted">Newest first</span>
        </div>
        {c.runs.length === 0 ? (
          <div className="empty">
            <strong>No runs yet.</strong>
            <span>A run’s cost shows here as it is spent.</span>
          </div>
        ) : (
          <div className="scroll-x">
            <table className="table stack costs-table" aria-labelledby="runs-head">
              <thead>
                <tr>
                  <th>Recording</th>
                  <th>{COL.game}</th>
                  <th className="right">{COL.length}</th>
                  <th>{COL.date}</th>
                  <th className="right">{COL.cost}</th>
                  <th className="right">{COL.hour}</th>
                  <th className="right">{COL.chat}</th>
                  <th className="visually-hidden">Details</th>
                </tr>
              </thead>
              <tbody>
                {c.runs.map((run) => {
                  const expanded = open === run.job_id;
                  return (
                    <Fragment key={run.job_id}>
                      <tr>
                        <td className="name-cell">
                          <a className="row-link" href={href.run(run.job_id)}>
                            <FileName name={run.filename} />
                            {run.status !== "succeeded" && (
                              <span className={`pill ${run.status}`}>
                                <span>{STATUS_WORD[run.status]}</span>
                              </span>
                            )}
                          </a>
                        </td>
                        <td data-label={COL.game}>
                          {run.game_id ? (
                            <a href={href.game(run.game_id)}>{run.game_name}</a>
                          ) : (
                            <span className="muted">No game</span>
                          )}
                        </td>
                        <td className="right mono" data-label={COL.length}>
                          {run.duration ? clock(run.duration) : ""}
                        </td>
                        <td className="mono muted" data-label={COL.date}>
                          {when(run.created_at)}
                        </td>
                        <td className="right num" data-label={COL.cost}>
                          {money(run.cost_usd)}
                        </td>
                        <td className="right num" data-label={COL.hour}>
                          {run.cost_per_hour_usd != null ? (
                            money(run.cost_per_hour_usd)
                          ) : (
                            <span className="muted">Not counted</span>
                          )}
                        </td>
                        <td className="right num" data-label={COL.chat}>
                          {money(run.chat_usd)}
                        </td>
                        <td className="right more-cell">
                          <button
                            className="btn small ghost"
                            aria-expanded={expanded}
                            aria-controls={`cost-${run.job_id}`}
                            aria-label={`${expanded ? "Hide" : "Show"} the steps and models for ${run.filename}`}
                            onClick={() => setOpen(expanded ? undefined : run.job_id)}
                          >
                            <span>{expanded ? "Hide" : "Details"}</span>
                          </button>
                        </td>
                      </tr>
                      {expanded && (
                        <tr className="cost-detail" id={`cost-${run.job_id}`}>
                          <td colSpan={8}>
                            <RunBreakdown run={run} title={title} order={order} />
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}

/** One run's cost by step, and by model with its requests and tokens. */
function RunBreakdown({ run, title, order }: { run: RunCost; title: (slot: string) => string; order: string[] }) {
  const steps = inRunOrder(Object.keys(run.steps), order).map((slot) => [slot, run.steps[slot]] as const);
  return (
    <div className="cost-breakdown">
      <section aria-label={`Steps of ${run.filename}`}>
        <h3 className="label">By step</h3>
        {steps.length === 0 ? (
          <p className="muted">No step has run yet.</p>
        ) : (
          <dl className="cost-steps">
            {steps.map(([slot, cost]) => (
              <div key={slot}>
                <dt>{title(slot)}</dt>
                <dd className="num">{money(cost)}</dd>
              </div>
            ))}
          </dl>
        )}
      </section>
      <section aria-label={`Models of ${run.filename}`}>
        <h3 className="label">By model</h3>
        {run.models.length === 0 ? (
          <p className="muted">No model calls: this run’s steps didn’t call a model.</p>
        ) : (
          <div className="scroll-x">
            <table className="table models">
              <thead>
                <tr>
                  <th>Model</th>
                  <th className="right">Requests</th>
                  <th className="right">Input tokens</th>
                  <th className="right">Output tokens</th>
                  <th className="right">Cache writes</th>
                  <th className="right">Cache reads</th>
                  <th className="right">Cost</th>
                </tr>
              </thead>
              <tbody>
                {run.models.map((m) => (
                  <tr key={m.model}>
                    <td className="mono">{m.model}</td>
                    <td className="right num">{count(m.requests)}</td>
                    <td className="right num">{count(m.input_tokens)}</td>
                    <td className="right num">{count(m.output_tokens)}</td>
                    <td className="right num">{count(m.cache_creation_input_tokens)}</td>
                    <td className="right num">{count(m.cache_read_input_tokens)}</td>
                    <td className="right num">{money(m.cost_usd)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
      <a className="btn small" href={href.run(run.job_id, "steps")}>
        <span>Open the run’s steps</span>
        <Icon.Arrow size={13} />
      </a>
    </div>
  );
}
