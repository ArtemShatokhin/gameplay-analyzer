import { useQuery } from "@tanstack/react-query";
import { useRef, type ReactNode } from "react";
import { frameUrl, type FrameRef, type Job } from "../api/client";
import { queries } from "../api/queries";
import { clock, plural, words } from "../format";
import { useWidth } from "../hooks";
import { href } from "../router";
import { sectionClass, SECTION_TYPES } from "../sections";
import { VERDICT } from "./Findings";

export type OutputProps = {
  job: Job;
  slot: string;
  title: string;
  /** The first step in run order that outputs sections; later ones show only what they changed. */
  firstSectionsSlot?: string;
  duration: number;
  onSeek: (t: number) => void;
  onOpenFrame: (frame: FrameRef) => void;
};

/** What a finished step produced, by the kind of output the plugins route says it writes, never by the step's name:
 *  a new step that outputs frames gets the frames view without frontend work. A kind without a view shows nothing. */
export function StepOutputs({ kinds, ...props }: OutputProps & { kinds: string[] }) {
  const views = kinds.filter((kind) => kind in VIEWS);
  if (views.length === 0) return null;
  return (
    <div className="outputs">
      {views.map((kind) => {
        const View = VIEWS[kind];
        return <View key={kind} {...props} />;
      })}
    </div>
  );
}

const VIEWS: Record<string, (props: OutputProps) => ReactNode> = {
  video: VideoOutput,
  frames: FramesOutput,
  sections: SectionsOutput,
  findings: FindingsOutput,
  reports: ReportsOutput,
  checks: ChecksOutput,
  segments: SegmentsOutput,
  default_frames: DefaultFramesOutput,
};

/** The recording as the step read it: length, size, frame rate and codec. */
function VideoOutput({ job }: OutputProps) {
  const { data: v } = useQuery(queries.video(job.video_id, job));
  if (!v?.duration) return null;
  const facts = [
    `${clock(v.duration)} long`,
    v.width && v.height ? `${v.width} × ${v.height}` : null,
    v.fps ? `${Number(v.fps.toFixed(2))} fps` : null,
    v.codec,
  ];
  return <p className="output-line">{facts.filter(Boolean).join(" · ")}</p>;
}

/** The step's key frames: how many. No pictures: a recording has hundreds to thousands, and a few of them say
 *  nothing. */
function FramesOutput({ job, slot }: OutputProps) {
  const frames = useQuery(queries.frames(job.id, job));
  const mine = (frames.data ?? []).filter((f) => f.slot === slot);
  return <p className="output-line">{plural(mine.length, "key frame")}</p>;
}

/** A strip tile's height (as `.frame-strip img` draws it) and the gap between tiles (as `.frame-strip` sets it). */
const TILE_HEIGHT = 72;
const TILE_GAP = 6;

/** `n` of the items, evenly spread from the first to the last; all of them when there are no more than `n`. */
export function spread<T>(items: T[], n: number): T[] {
  if (items.length <= n) return items;
  if (n <= 1) return items.slice(0, n);
  return Array.from({ length: n }, (_, i) => items[Math.round((i * (items.length - 1)) / (n - 1))]);
}

/** Key frames as one row of thumbnails, each with its time, that open at full size. A recording has hundreds to
 *  thousands of key frames, so the row shows as many as fit, spread from the first to the last. */
export function FrameStrip({
  frames,
  label,
  onOpenFrame,
}: {
  frames: FrameRef[];
  label: string;
  onOpenFrame: (frame: FrameRef) => void;
}) {
  const box = useRef<HTMLUListElement>(null);
  const width = useWidth(box);
  const { data: video } = useQuery({ ...queries.video(frames[0]?.video_id ?? ""), enabled: frames.length > 0 });
  const aspect = video?.width && video?.height ? video.width / video.height : 16 / 9;
  const tile = TILE_HEIGHT * aspect;
  // Before there's a layout to measure (tests), every frame.
  const fit = width > 0 ? Math.max(1, Math.floor((width + TILE_GAP) / (tile + TILE_GAP))) : frames.length;
  return (
    <ul className="frame-strip" aria-label={label} ref={box}>
      {spread(frames, fit).map((f) => (
        <li key={`${f.t}-${f.kind}`}>
          <button onClick={() => onOpenFrame(f)} aria-label={`Open the frame at ${clock(f.t)}`}>
            <img src={frameUrl(f.video_id, f.t)} alt="" loading="lazy" />
            <span className="mono">{clock(f.t)}</span>
          </button>
        </li>
      ))}
    </ul>
  );
}

/** The sections over the recording's length with a count per type; a later step that outputs sections lists the ones
 *  it relabelled instead. */
function SectionsOutput({ job, slot, firstSectionsSlot, duration, onSeek }: OutputProps) {
  const sections = useQuery(queries.sections(job.id, job));
  if (slot !== firstSectionsSlot) {
    const changed = (sections.data ?? []).filter((s) => s.source === "agent");
    return (
      <div className="output">
        <p className="output-line">
          {changed.length ? `Relabelled ${plural(changed.length, "section")}` : "Relabelled no sections"}
        </p>
        {changed.length > 0 && (
          <ul className="output-list">
            {changed.map((s) => (
              <li key={`${s.start}-${s.type}`}>
                <button className="time-link" onClick={() => onSeek(s.start)}>
                  {clock(s.start)}
                </button>
                <span>
                  {words(s.type)}
                  {s.reason && <span className="muted">: {s.reason}</span>}
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>
    );
  }
  // The first pass's own sections; relabels show under the step that made them.
  const all = (sections.data ?? []).filter((s) => s.source !== "agent");
  const types = [
    ...SECTION_TYPES,
    ...new Set(all.map((s) => s.type).filter((t) => !SECTION_TYPES.includes(t as never))),
  ];
  const count = (type: string) => all.filter((s) => s.type === type).length;
  return (
    <div className="output">
      <p className="output-line">{plural(all.length, "section")}</p>
      {all.length > 0 && (
        <>
          <div className="section-bar" aria-hidden="true">
            {all.map((s) => (
              <span
                key={`${s.start}-${s.type}`}
                className={sectionClass(s.type)}
                style={{
                  left: `${(s.start / duration) * 100}%`,
                  width: `${((s.end - s.start) / duration) * 100}%`,
                }}
              />
            ))}
          </div>
          <ul className="legend label" aria-label="Sections by type">
            {types
              .filter((type) => count(type) > 0)
              .map((type) => (
                <li key={type} className={sectionClass(type)}>
                  <span className={`swatch${type === "loading" ? " ring" : ""}`} />
                  {type} <span className="num">{count(type)}</span>
                </li>
              ))}
          </ul>
        </>
      )}
    </div>
  );
}

/** How many parts the step named, and how many of each kind, most first. A part joined from several bursts counts
 *  once per kind it holds. */
function SegmentsOutput({ job }: OutputProps) {
  const { data: parts = [] } = useQuery(queries.segments(job.id, job));
  const counts = new Map<string, number>();
  for (const part of parts) for (const kind of new Set(part.kinds)) counts.set(kind, (counts.get(kind) ?? 0) + 1);
  return (
    <div className="output">
      <p className="output-line">{plural(parts.length, "part")}</p>
      {counts.size > 0 && (
        <ul className="output-counts" aria-label="Parts by kind">
          {[...counts]
            .sort((a, b) => b[1] - a[1])
            .map(([kind, n]) => (
              <li key={kind}>
                {words(kind)} <span className="num">{n}</span>
              </li>
            ))}
        </ul>
      )}
    </div>
  );
}

/** How many frames the analysis reads first. No pictures, as with the key frames. */
function DefaultFramesOutput({ job }: OutputProps) {
  const { data: frames = [] } = useQuery(queries.defaultFrames(job.id, job));
  return <p className="output-line">{plural(frames.length, "frame")}</p>;
}

/** How many findings, and how many for each role, each linked to the role's breakdown. */
function FindingsOutput({ job }: OutputProps) {
  const findings = useQuery(queries.findings(job.id, job));
  const roles = useQuery(queries.roles());
  const list = findings.data ?? [];
  return (
    <div className="output">
      <p className="output-line">{plural(list.length, "finding")}</p>
      <ul className="output-counts" aria-label="Findings by role">
        {Object.entries(roles.data ?? {}).map(([role, info]) => (
          <li key={role}>
            <a href={href.run(job.id, "roles", role)}>{info.title}</a>
            <span className="num">{list.filter((f) => f.role === role).length}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** The roles whose reports are written. */
function ReportsOutput({ job }: OutputProps) {
  const reports = useQuery(queries.reports(job.id, job));
  const roles = useQuery(queries.roles());
  const written = (reports.data ?? []).map((r) => r.role);
  const title = (role: string) => roles.data?.[role]?.title ?? words(role);
  return (
    <p className="output-line">
      {written.length === 0 ? "No reports written" : `Reports written for ${written.map(title).join(", ")}`}
    </p>
  );
}

/** The proof check's verdicts, counted. */
function ChecksOutput({ job }: OutputProps) {
  const findings = useQuery(queries.findings(job.id, job));
  const checked = (findings.data ?? []).filter((f) => f.check);
  return (
    <div className="output">
      <p className="output-line">{plural(checked.length, "proof frame")} checked</p>
      {checked.length > 0 && (
        <ul className="output-counts" aria-label="Proof checks by verdict">
          {Object.entries(VERDICT).map(([verdict, { word, glyph }]) => (
            <li key={verdict}>
              <span className="verdict-word">
                {glyph}
                {word}
              </span>
              <span className="num">{checked.filter((f) => f.check?.verdict === verdict).length}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
