import { frameUrl, type Finding, type FrameRef, type Schemas } from "../api/client";
import { clock, plural, words } from "../format";
import { Icon } from "./icons";

export type Filters = { role: string | null; flagged: boolean; text: string };
export const NO_FILTERS: Filters = { role: null, flagged: false, text: "" };

/** A finding whose proof frame the check disputes or only partly supports. */
export const isFlagged = (f: Finding) => f.check?.verdict === "wrong" || f.check?.verdict === "partly";

type Roles = Record<string, Schemas["RoleInfo"]>;

type Props = {
  findings: Finding[];
  roles: Roles;
  filters: Filters;
  onFilters: (f: Filters) => void;
  selected?: number;
  onSelect: (f: Finding) => void;
  onOpenFrame: (frame: FrameRef) => void;
  emptyText: string;
};

/** Findings grouped by role, then checklist item, with filters for role, flags and text. */
export function FindingsPanel({
  findings,
  roles,
  filters,
  onFilters,
  selected,
  onSelect,
  onOpenFrame,
  emptyText,
}: Props) {
  const roleOrder = [...new Set([...Object.keys(roles), ...findings.map((f) => f.role)])];
  const needle = filters.text.trim().toLowerCase();
  const shown = findings.filter(
    (f) =>
      (!filters.role || f.role === filters.role) &&
      (!filters.flagged || isFlagged(f)) &&
      (!needle ||
        [f.summary, f.item, ...f.fields.map((x) => `${x.name} ${x.value}`)].join(" ").toLowerCase().includes(needle)),
  );
  const flagged = findings.filter(isFlagged).length;
  const set = (patch: Partial<Filters>) => onFilters({ ...filters, ...patch });

  return (
    <section className="card panel" aria-label="Findings">
      <div className="panel-tools">
        <div className="chip-row" role="group" aria-label="Role">
          <button className="chip" aria-pressed={!filters.role} onClick={() => set({ role: null })}>
            <span>All roles</span> <span className="n">{findings.length}</span>
          </button>
          {roleOrder.map((role) => {
            const n = findings.filter((f) => f.role === role).length;
            return (
              <button
                key={role}
                className="chip"
                aria-pressed={filters.role === role}
                disabled={n === 0}
                onClick={() => set({ role: filters.role === role ? null : role })}
              >
                <span>{words(roles[role]?.title ?? role)}</span> <span className="n">{n}</span>
              </button>
            );
          })}
        </div>
        {flagged > 0 && (
          <div className="chip-row">
            <button className="chip" aria-pressed={filters.flagged} onClick={() => set({ flagged: !filters.flagged })}>
              <Icon.Alert size={13} />
              <span>Flagged</span> <span className="n">{flagged}</span>
            </button>
          </div>
        )}
        <label className="field">
          <Icon.Search />
          <span className="visually-hidden">Search findings</span>
          <input
            type="search"
            placeholder="Search findings"
            value={filters.text}
            onChange={(e) => set({ text: e.target.value })}
          />
        </label>
      </div>

      <div className="panel-body prose">
        {findings.length === 0 ? (
          <div className="empty">
            <strong>No findings yet.</strong>
            <span>{emptyText}</span>
          </div>
        ) : shown.length === 0 ? (
          <div className="empty">
            <strong>No finding matches these filters.</strong>
            <button
              className="btn small ghost"
              style={{ alignSelf: "flex-start" }}
              onClick={() => onFilters(NO_FILTERS)}
            >
              <span>Clear filters</span>
            </button>
          </div>
        ) : (
          roleOrder
            .filter((role) => shown.some((f) => f.role === role))
            .map((role) => {
              const mine = shown.filter((f) => f.role === role);
              const items = [...new Set(mine.map((f) => f.item))];
              return (
                <section key={role} className="role-group">
                  <h3>
                    {words(roles[role]?.title ?? role)}
                    <span className="label">{plural(mine.length, "finding")}</span>
                  </h3>
                  {items.map((item) => (
                    <div key={item} className="item-group">
                      <h4 className="label">{words(item)}</h4>
                      {mine
                        .filter((f) => f.item === item)
                        .map((f) => (
                          <FindingCard
                            key={f.index}
                            finding={f}
                            selected={f.index === selected}
                            onSelect={() => onSelect(f)}
                            onOpenFrame={onOpenFrame}
                          />
                        ))}
                    </div>
                  ))}
                </section>
              );
            })
        )}
      </div>
    </section>
  );
}

/** The proof check's verdicts in words, each with its glyph. */
export const VERDICT = {
  supported: { word: "Proof confirmed", glyph: <Icon.Check size={13} /> },
  partly: { word: "Proof partly supports it", glyph: <Icon.Half size={13} /> },
  wrong: { word: "Proof disputed", glyph: <Icon.Alert size={13} /> },
  not_checkable: { word: "Proof could not be checked", glyph: <Icon.Question size={13} /> },
} as const;

type CardProps = {
  finding: Finding;
  selected: boolean;
  onSelect: () => void;
  onOpenFrame: (frame: FrameRef) => void;
};

/** What a flagged finding's card says about it. */
const FLAG = { wrong: "Disputed", partly: "Partly supported" } as const;

/** A finding: its proof frame (the better one when the check moved it), summary, number, time and fields; a disputed
 *  or partly supported one says why. Clicking anywhere on it shows its moment in the recording. */
export function FindingCard({ finding: f, selected, onSelect, onOpenFrame }: CardProps) {
  const proof = f.check?.moved_proof ?? f.proof;
  const at = clock(proof.t);
  const flag = f.check && (f.check.verdict === "wrong" || f.check.verdict === "partly") ? f.check : null;
  return (
    <article className="finding" aria-current={selected} onClick={onSelect}>
      <button
        className="thumb"
        aria-label={`Open the proof frame at ${at}`}
        onClick={(e) => {
          e.stopPropagation();
          onOpenFrame(proof);
        }}
      >
        <img src={frameUrl(proof.video_id, proof.t)} alt={`Proof frame at ${at}`} loading="lazy" />
      </button>
      <div className="finding-body">
        <p className="finding-summary">{f.summary}</p>
        <div className="meta">
          <span className="mono" title="The finding's number, as the chat cites it">
            #{f.index + 1}
          </span>
          <button
            className="time-link"
            aria-label={`Show ${clock(f.t_start)} in the recording`}
            onClick={(e) => {
              e.stopPropagation();
              onSelect();
            }}
          >
            {clock(f.t_start)}
            {f.t_end != null && ` to ${clock(f.t_end)}`}
          </button>
          <span className="mono">{Math.round(f.confidence * 100)}% sure</span>
          {f.level && <span>Level {f.level}</span>}
        </div>
        {f.fields.length > 0 && (
          <dl className="fields">
            {f.fields.map((x) => (
              <div key={x.name}>
                <dt>{words(x.name)}</dt>
                <dd>{x.value}</dd>
              </div>
            ))}
          </dl>
        )}
        {flag && (
          <p className={`flag ${flag.verdict}`}>
            <Icon.Alert size={13} />
            <span>
              <b>{FLAG[flag.verdict as keyof typeof FLAG]}</b>
              {flag.reason && `: ${flag.reason}`}
            </span>
          </p>
        )}
      </div>
    </article>
  );
}
