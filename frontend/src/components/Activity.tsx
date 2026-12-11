import type { Activity, RoleInfo } from "../api/client";
import { clock, plural, timeOfDay, words } from "../format";
import { VERDICT } from "./Findings";
import { TimeText } from "./TimeText";

const num = (v: unknown) => (typeof v === "number" ? v : undefined);
const str = (v: unknown) => (typeof v === "string" ? v : undefined);

/** One tool call in words, as a game-studio reader would say it ("Looked at 3:35 to 8:00"), and a second line when the
 *  call carried a reason or failed. The tools are the analysis agent's, the proof check's (backend/steps) and the
 *  chat's read-only ones (backend/chat). */
export function describe(
  call: Pick<Activity, "tool" | "input"> & { output?: string; is_error?: boolean },
  roles: Record<string, RoleInfo>,
): { text: string; detail?: string } {
  const i = call.input;
  const role = (r: unknown) => roles[str(r) ?? ""]?.title ?? words(str(r) ?? "role");
  const span = `${clock(num(i.start) ?? 0)} to ${clock(num(i.end) ?? 0)}`;
  const said = ((): { text: string; detail?: string } => {
    switch (call.tool) {
      case "timeline":
        return {
          text: "Read the sections as they stand, with their key frames",
        };
      case "look":
        return {
          text: `Looked at ${span}${num(i.resolution) ? ` at ${num(i.resolution)}% size` : ""}`,
        };
      case "grab":
        return { text: `Took the full-size frame at ${clock(num(i.t) ?? 0)}` };
      case "relabel_section":
        return {
          text: `Relabelled ${span} as ${str(i.type) ?? "another type"}`,
          detail: str(i.reason),
        };
      case "record_findings":
        return {
          text: `Recorded ${plural(Array.isArray(i.findings) ? i.findings.length : 0, "finding")} for the ${role(i.role)}`,
        };
      case "update_finding":
        return { text: `Updated finding ${num(i.number) ?? ""}`.trim() };
      case "findings":
        return { text: i.role === "all" ? "Read all the findings" : `Read the ${role(i.role)} findings` };
      case "reports":
        return { text: `Read the ${role(i.role)} report` };
      case "write_report":
        return { text: `Wrote the ${role(i.role)} report` };
      case "verdict": {
        const verdict = str(i.verdict) ?? "";
        const word = verdict in VERDICT ? VERDICT[verdict as keyof typeof VERDICT].word : words(verdict);
        const moved = num(i.moved_t);
        const said = `${word}${moved !== undefined ? `, proof moved to ${clock(moved)}` : ""}`;
        // The finding is in the row's output ("Saved the verdict on finding #3."); the input is the model's own.
        const finding = call.output?.match(/finding #(\d+)/)?.[1];
        return {
          text: finding ? `Finding #${finding}: ${said.charAt(0).toLowerCase()}${said.slice(1)}` : said,
          detail: str(i.reason),
        };
      }
      default:
        return { text: words(call.tool) };
    }
  })();
  return call.is_error ? { text: said.text, detail: call.output } : said;
}

type Props = {
  calls: Activity[];
  roles: Record<string, RoleInfo>;
  /** Open while the step runs, so the newest actions show as they come; folded once it's done. */
  live: boolean;
  onSeek: (t: number) => void;
};

/** A step's agent actions, newest first, with their times linked to the recording. */
export function ActivityFeed({ calls, roles, live, onSeek }: Props) {
  return (
    <details className="activity" open={live}>
      <summary>{plural(calls.length, "action")} by the agent</summary>
      <ol className="activity-list">
        {[...calls].reverse().map((call) => {
          const { text, detail } = describe(call, roles);
          return (
            <li key={call.id} className={call.is_error ? "failed" : undefined}>
              <span className="mono muted">{timeOfDay(call.created_at)}</span>
              <span className="said">
                <TimeText text={text} onSeek={onSeek} />
                {call.is_error && <span className="error-text"> (failed)</span>}
              </span>
              {detail && <span className="detail">{detail}</span>}
            </li>
          );
        })}
      </ol>
    </details>
  );
}
