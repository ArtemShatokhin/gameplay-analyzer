import { Fragment, type ReactNode } from "react";
import { clock } from "../format";

/** Times as the analysis agent writes them: "13:29" or "1:02:03", proof times in seconds ("proof 809.62"), and
 *  finding numbers ("#7", the agent's own numbering: the stored finding's index plus one). */
const MENTIONS = /\b(\d{1,3}):([0-5]\d)(?::([0-5]\d))?\b|\bproof (\d+(?:\.\d+)?)\b|#(\d+)\b/g;

function seconds(match: RegExpExecArray): number {
  if (match[4] !== undefined) return Number(match[4]);
  const [a, b, c] = [match[1], match[2], match[3]].map(Number);
  return match[3] !== undefined ? a * 3600 + b * 60 + c : a * 60 + b;
}

type Props = {
  text: string;
  onSeek: (t: number) => void;
  /** Given, finding numbers become links too; called with the finding's number as written. */
  onFinding?: (n: number) => void;
};

/** Text with every time in it turned into a link that seeks the recording, and every finding number into a link that
 *  shows the finding. Proof times show as clock times. */
export function TimeText({ text, onSeek, onFinding }: Props) {
  const parts: ReactNode[] = [];
  let last = 0;
  for (const match of text.matchAll(MENTIONS)) {
    if (match[5] !== undefined && !onFinding) continue;
    parts.push(<Fragment key={`t${last}`}>{text.slice(last, match.index)}</Fragment>);
    if (match[5] !== undefined) {
      const n = Number(match[5]);
      parts.push(
        <button
          key={match.index}
          className="time-link"
          title={`Show finding ${match[0]}`}
          onClick={() => onFinding!(n)}
        >
          {match[0]}
        </button>,
      );
    } else {
      const t = seconds(match);
      parts.push(
        <button key={match.index} className="time-link" title={match[0]} onClick={() => onSeek(t)}>
          {match[4] !== undefined ? `proof ${clock(t)}` : match[0]}
        </button>,
      );
    }
    last = match.index + match[0].length;
  }
  parts.push(<Fragment key="end">{text.slice(last)}</Fragment>);
  return <>{parts}</>;
}
