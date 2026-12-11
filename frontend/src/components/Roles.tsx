import type { Finding, Schemas } from "../api/client";
import { clock, plural, words } from "../format";
import { href } from "../router";
import { Report } from "./Report";

type Props = {
  jobId: string;
  role?: string;
  roles: Record<string, Schemas["RoleInfo"]>;
  reports: Schemas["Report"][];
  findings: Finding[];
  onSeek: (t: number) => void;
  onSelect: (f: Finding) => void;
};

/** One role at a time: its report, and its checklist with gaps shown as gaps. */
export function RolesPanel({ jobId, role, roles, reports, findings, onSeek, onSelect }: Props) {
  const order = Object.keys(roles);
  const current = role && order.includes(role) ? role : order[0];
  if (!current) return null;
  const info = roles[current];
  const report = reports.find((r) => r.role === current);
  const mine = findings.filter((f) => f.role === current);
  const extra = [...new Set(mine.map((f) => f.item))].filter((item) => !info.items.includes(item));

  return (
    <section className="card panel" aria-label="Reports">
      <div className="panel-tools">
        <nav className="chip-row" aria-label="Roles">
          {order.map((r) => (
            <a
              key={r}
              className="chip"
              href={href.run(jobId, "roles", r)}
              aria-current={r === current ? "page" : undefined}
            >
              <span>{words(roles[r].title)}</span>
            </a>
          ))}
        </nav>
      </div>
      <div className="panel-body prose">
        <section aria-labelledby="report-title" className="role-group">
          <h3 id="report-title">Report</h3>
          {report ? (
            <Report text={report.text} onSeek={onSeek} />
          ) : (
            <p className="muted">No report for this role yet.</p>
          )}
        </section>

        <section aria-labelledby="checklist-title" className="role-group">
          <h3 id="checklist-title">
            Checklist
            <span className="label">{plural(mine.length, "finding")}</span>
          </h3>
          <ul className="coverage">
            {[...info.items, ...extra].map((item) => {
              const hits = mine.filter((f) => f.item === item);
              return (
                <li key={item}>
                  <div className="item-head">
                    <span>{words(item)}</span>
                    {hits.length === 0 ? (
                      <span className="gap">Nothing found</span>
                    ) : (
                      <span className="label">{hits.length}</span>
                    )}
                  </div>
                  {hits.map((f) => (
                    <div key={f.index} className="line">
                      <button className="time-link" onClick={() => onSelect(f)}>
                        {clock(f.t_start)}
                      </button>
                      <span className="clamp-2">{f.summary}</span>
                    </div>
                  ))}
                </li>
              );
            })}
          </ul>
        </section>
      </div>
    </section>
  );
}
