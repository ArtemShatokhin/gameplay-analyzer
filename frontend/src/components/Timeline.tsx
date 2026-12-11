import { useEffect, useRef, useState, type KeyboardEvent, type PointerEvent, type ReactNode } from "react";
import { frameUrl, type Finding, type Schemas } from "../api/client";
import { clock, plural, words } from "../format";
import { useWidth } from "../hooks";
import { sectionAt, sectionClass, SECTION_TYPES } from "../sections";
import { Icon } from "./icons";

type Section = Schemas["Section"];
type Part = Schemas["Segment"];

/** Findings are counted per stretch of the recording: the shortest of these lengths (seconds) whose bar is at least
 *  MIN_BAR pixels wide, a 4 px bar and the 2 px gap between bars. */
const BIN_STEPS = [1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600];
const MIN_BAR = 6;
/** Axis label spacing candidates, in seconds; the first that leaves LABEL_ROOM pixels per label is used. */
const AXIS_STEPS = [5, 10, 15, 30, 60, 120, 300, 600, 900, 1200, 1800, 3600];
const LABEL_ROOM = 64;
/** A section's name shows inside its stretch of the band when the stretch is this many pixels wider than the name. */
const LABEL_PAD = 20;
/** The band label's font, for measuring whether a name fits (matches `.seg span`). */
const LABEL_FONT = "600 11px 'Geist Variable', 'Segoe UI', sans-serif";
/** How many findings a bar's tooltip lists before "and n more". */
const TIP_FINDINGS = 3;
/** A part's tick is at least this many pixels wide, as thin as a findings bar gets. */
const MIN_TICK = 2;
/** One zoom step (a button, the + or - key, a notch of the wheel) makes the window this many times narrower or wider. */
const ZOOM_STEP = 2;
/** The wheel's pixels per notch in Chrome and Edge (deltaMode 0); a trackpad pinch sends a few at a time. */
const WHEEL_NOTCH = 100;

type Props = {
  videoId: string;
  duration: number;
  /** The sections as they stand (relabels laid over the first pass). */
  sections: Section[];
  /** The parts inside the sections that a step named (a popup, a tutorial, a shop visit). */
  parts: Part[];
  findings: Finding[];
  /** The run's key frame times, sorted: hovering the band shows the key frame at that moment. */
  keyTimes: number[];
  t: number;
  selected?: number;
  onSeek: (t: number) => void;
  onSelect: (f: Finding) => void;
  /** Shown at the end of the key's row. */
  aside?: ReactNode;
};

/** A bar's stretch in words: "minute", "2 minutes", "10 seconds". */
function stretchWords(seconds: number): string {
  const [n, unit] =
    seconds % 3600 === 0
      ? [seconds / 3600, "hour"]
      : seconds % 60 === 0
        ? [seconds / 60, "minute"]
        : [seconds, "second"];
  return n === 1 ? unit : `${n} ${unit}s`;
}

let canvas: HTMLCanvasElement | undefined;
/** The rendered width of a band label; infinite where the browser can't measure, so no label claims to fit. */
function textWidth(text: string): number {
  canvas ??= document.createElement("canvas");
  let ctx: CanvasRenderingContext2D | null = null;
  try {
    ctx = canvas.getContext("2d");
  } catch {
    ctx = null;
  }
  if (!ctx) return Infinity;
  ctx.font = LABEL_FONT;
  return ctx.measureText(text).width;
}

/** A tooltip's centre at a share of the track, held half the tooltip's width (`--half`) from either end. */
const tipLeft = (percent: number) => `clamp(var(--half), ${percent}%, calc(100% - var(--half)))`;

type Stretch = { type: string; x0: number; x1: number };
export type Tick = { x0: number; x1: number; part: Part };
/** The stretch of the recording on screen, in seconds. */
export type Span = { from: number; to: number };

/** The window moved to start at `from`, kept inside the recording. */
export function panned(win: Span, from: number, duration: number): Span {
  const span = win.to - win.from;
  const start = Math.min(Math.max(from, 0), duration - span);
  return { from: start, to: start + span };
}

/** The window zoomed by `factor` (2 is twice as close) around `anchor`, which keeps its place on screen; no closer than
 *  `closest` seconds and kept inside the recording. Null once it would show the whole recording. */
export function zoomed(win: Span, anchor: number, factor: number, duration: number, closest: number): Span | null {
  const span = Math.max(closest, (win.to - win.from) / factor);
  if (span >= duration) return null;
  const from = anchor - ((anchor - win.from) / (win.to - win.from)) * span;
  return panned({ from, to: from + span }, from, duration);
}

/** The parts in the window as ticks on their lane, in time order: each from its start to its end, at least MIN_TICK
 *  pixels wide. A part is a couple of seconds long, under a pixel on a long recording. */
export function partTicks(parts: Part[], view: Span, width: number): Tick[] {
  if (width === 0) return [];
  const x = (time: number) => ((time - view.from) / (view.to - view.from)) * width;
  return [...parts]
    .filter((part) => part.end >= view.from && part.start <= view.to)
    .sort((a, b) => a.start - b.start)
    .map((part) => ({ x0: x(part.start), x1: Math.max(x(part.end), x(part.start) + MIN_TICK), part }));
}

/** The tick under a point on the lane, else the nearest one: a tick is too thin to aim at. */
export function nearestTick(ticks: Tick[], x: number): Tick | undefined {
  let best: Tick | undefined;
  let gap = Infinity;
  for (const tick of ticks) {
    const d = Math.max(tick.x0 - x, x - tick.x1, 0);
    if (d < gap) [best, gap] = [tick, d];
  }
  return best;
}

/** A part's kinds in words, each once: "Shop, Reward". */
const kindWords = (kinds: string[]) => [...new Set(kinds)].map(words).join(", ");

/** The band in the window as the screen can draw it: each pixel column takes the section type that covers most of its time, and
 *  neighbouring columns of one type join. A real recording has sections a second long, far under a pixel. */
export function bandStretches(sections: Section[], view: Span, width: number): Stretch[] {
  const span = view.to - view.from;
  const sorted = [...sections].sort((a, b) => a.start - b.start);
  const out: Stretch[] = [];
  let first = 0;
  for (let x = 0; x < width; x++) {
    const [a, b] = [view.from + (x / width) * span, view.from + ((x + 1) / width) * span];
    while (first < sorted.length && sorted[first].end <= a) first++;
    const cover = new Map<string, number>();
    for (let i = first; i < sorted.length && sorted[i].start < b; i++) {
      const s = sorted[i];
      cover.set(s.type, (cover.get(s.type) ?? 0) + Math.min(b, s.end) - Math.max(a, s.start));
    }
    let type: string | undefined;
    for (const [k, v] of cover) if (v > 0 && (type === undefined || v > cover.get(type)!)) type = k;
    if (type === undefined) continue;
    const last = out[out.length - 1];
    if (last && last.type === type && last.x1 === x) last.x1 = x + 1;
    else out.push({ type, x0: x, x1: x + 1 });
  }
  return out;
}

/** The recording's length as a chart: findings counted per stretch as bars, the sections as a coloured band under
 *  them, the named parts as ticks under the band, the playhead through all three, and the time axis. Clicking the band
 *  seeks; clicking a bar shows its first finding; clicking the parts lane seeks to the nearest part. It zooms in on a
 *  window of the recording, with an overview of the whole under it while zoomed. */
export function Timeline({
  videoId,
  duration,
  sections,
  parts,
  findings,
  keyTimes,
  t,
  selected,
  onSeek,
  onSelect,
  aside,
}: Props) {
  const box = useRef<HTMLDivElement>(null);
  const plot = useRef<HTMLDivElement>(null);
  const width = useWidth(box);
  const [hover, setHover] = useState<{ t: number; on: "band" | "bars" | "parts" } | null>(null);
  // The stretch of the recording on screen; null shows all of it.
  const [win, setWin] = useState<Span | null>(null);
  const view = win ?? { from: 0, to: duration };
  const span = view.to - view.from;
  // Zooming in stops where the axis marks every AXIS_STEPS[0] seconds, its finest step.
  const closest = (AXIS_STEPS[0] * width) / LABEL_ROOM;

  /** A time's place across the track in percent; a length in seconds as pixels; a time's place in pixels. */
  const pct = (time: number) => ((time - view.from) / span) * 100;
  const size = (seconds: number) => (seconds / span) * width;
  const x = (time: number) => (pct(time) / 100) * width;
  const bin = BIN_STEPS.find((s) => size(s) >= MIN_BAR) ?? BIN_STEPS[BIN_STEPS.length - 1];
  const bins = new Map<number, Finding[]>();
  for (const f of [...findings].sort((a, b) => a.t_start - b.t_start)) {
    const i = Math.floor(Math.min(f.t_start, duration - 0.001) / bin);
    bins.set(i, [...(bins.get(i) ?? []), f]);
  }
  // Only the bars on screen, as tall as the tallest of them allows.
  const shown = [...bins].filter(([i]) => (i + 1) * bin > view.from && i * bin < view.to);
  const most = Math.max(1, ...shown.map(([, list]) => list.length));
  const step = AXIS_STEPS.find((s) => size(s) >= LABEL_ROOM) ?? AXIS_STEPS[AXIS_STEPS.length - 1];
  const firstMark = Math.ceil(view.from / step);
  const marks = Array.from(
    { length: Math.max(0, Math.floor(view.to / step) - firstMark + 1) },
    (_, i) => (firstMark + i) * step,
  );

  const timeAt = (clientX: number) => {
    const rect = box.current?.getBoundingClientRect();
    if (!rect || rect.width === 0) return view.from;
    return Math.min(view.to, Math.max(view.from, view.from + ((clientX - rect.left) / rect.width) * span));
  };
  const hoverOn = (on: "band" | "bars" | "parts") => (e: PointerEvent) => setHover({ t: timeAt(e.clientX), on });
  /** Zoom by `factor` around the time `at` gives for the window as React applies it (wheel events come faster than
   *  renders). */
  const zoom = (factor: number, at: (w: Span) => number) =>
    setWin((w) => {
      const current = w ?? { from: 0, to: duration };
      return zoomed(current, at(current), factor, duration, closest);
    });

  // The playhead stays on screen: when it leaves the window (the video playing on, or a seek from a finding), the
  // window centres on it. Panning away while paused is left alone.
  useEffect(() => {
    setWin((w) => (w && (t < w.from || t > w.to) ? panned(w, t - (w.to - w.from) / 2, duration) : w));
  }, [t, duration]);

  // Ctrl or Cmd with the wheel, and a trackpad pinch, zoom around the pointer; a sideways scroll, or Shift with the
  // wheel, pans. The plain wheel still scrolls the page. Not React's onWheel: it can't stop the browser's own zoom.
  useEffect(() => {
    const el = plot.current;
    if (!el) return;
    const onWheel = (e: WheelEvent) => {
      const rect = el.getBoundingClientRect();
      if (rect.width === 0) return;
      if (e.ctrlKey || e.metaKey) {
        e.preventDefault();
        const ratio = (e.clientX - rect.left) / rect.width;
        const notches = e.deltaMode === WheelEvent.DOM_DELTA_PIXEL ? e.deltaY / WHEEL_NOTCH : Math.sign(e.deltaY);
        zoom(ZOOM_STEP ** -notches, (w) => w.from + ratio * (w.to - w.from));
        return;
      }
      const sideways = Math.abs(e.deltaX) > Math.abs(e.deltaY) ? e.deltaX : e.shiftKey ? e.deltaY : 0;
      if (!sideways || !win) return;
      e.preventDefault();
      setWin((w) => w && panned(w, w.from + (sideways / rect.width) * (w.to - w.from), duration));
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  });

  // The arrow keys move to the previous or next time marked on the axis; + and - zoom around the playhead.
  const onKey = (e: KeyboardEvent) => {
    const factor = ({ "+": ZOOM_STEP, "=": ZOOM_STEP, "-": 1 / ZOOM_STEP } as Record<string, number>)[e.key];
    if (factor) {
      e.preventDefault();
      zoom(factor, () => t);
      return;
    }
    const jump = {
      ArrowLeft: (Math.ceil(t / step - 0.001) - 1) * step,
      ArrowRight: (Math.floor(t / step + 0.001) + 1) * step,
      Home: 0,
      End: duration,
    }[e.key];
    if (jump === undefined) return;
    e.preventDefault();
    onSeek(Math.min(duration, Math.max(0, jump)));
  };

  const hoverBin = hover?.on === "bars" ? Math.floor(Math.min(hover.t, duration - 0.001) / bin) : undefined;
  const tipFindings = hoverBin === undefined ? undefined : bins.get(hoverBin);
  const keyFrame =
    hover?.on === "band" ? ([...keyTimes].reverse().find((k) => k <= hover.t) ?? keyTimes[0]) : undefined;
  const ticks = partTicks(parts, view, width);
  const hoverTick = hover?.on === "parts" ? nearestTick(ticks, x(hover.t)) : undefined;
  const hoverAt = hoverTick ? hoverTick.part.start : hover?.t;
  const selectedBin = [...bins].find(([, list]) => list.some((f) => f.index === selected))?.[0];
  // The section types on the band, in the usual order, then any other.
  const types = [...new Set([...SECTION_TYPES, ...sections.map((s) => s.type)])].filter((type) =>
    sections.some((s) => s.type === type),
  );

  return (
    <div className="track">
      <div className="track-head">
        <ul className="legend" aria-label="Timeline key">
          <li>
            <span className="swatch tally" />
            Findings per {stretchWords(bin)}
          </li>
          {types.map((type) => (
            <li key={type} className={sectionClass(type)}>
              <span className="swatch" />
              {words(type)}
            </li>
          ))}
          {parts.length > 0 && (
            <li>
              <span className="swatch ticks" />
              Parts
            </li>
          )}
        </ul>
        <div className="track-tools">
          <div className="zoom" role="group" aria-label="Zoom">
            <button
              type="button"
              className="btn small icon bare"
              aria-label="Zoom out"
              disabled={!win}
              onClick={() => zoom(1 / ZOOM_STEP, () => t)}
            >
              <Icon.ZoomOut size={15} />
            </button>
            <button
              type="button"
              className="btn small icon bare"
              aria-label="Zoom in"
              disabled={span <= closest}
              onClick={() => zoom(ZOOM_STEP, () => t)}
            >
              <Icon.ZoomIn size={15} />
            </button>
            {/* After the zoom buttons, so they don't move when it appears. */}
            {win && (
              <button type="button" className="btn small bare" onClick={() => setWin(null)}>
                <span>Show all</span>
              </button>
            )}
          </div>
          {aside}
        </div>
      </div>
      <div ref={box} className="track-inner">
        <div ref={plot} className="plot">
          <div
            className={`bars${tipFindings ? " live" : ""}`}
            aria-hidden="true"
            onPointerMove={hoverOn("bars")}
            onPointerLeave={() => setHover(null)}
            onClick={() => tipFindings && onSelect(tipFindings[0])}
          >
            {shown.map(([i, list]) => (
              <span
                key={i}
                className={`bar${i === selectedBin ? " on" : ""}${i === hoverBin ? " hover" : ""}`}
                style={{
                  left: `calc(${pct(i * bin)}% + 1px)`,
                  width: `max(2px, calc(${(bin / span) * 100}% - 2px))`,
                  height: `${(list.length / most) * 100}%`,
                }}
              />
            ))}
          </div>
          <div
            className="band"
            role="slider"
            tabIndex={0}
            aria-label="Recording timeline"
            aria-valuemin={0}
            aria-valuemax={Math.round(duration)}
            aria-valuenow={Math.round(t)}
            aria-valuetext={clock(t)}
            onPointerMove={hoverOn("band")}
            onPointerLeave={() => setHover(null)}
            onClick={(e) => onSeek(timeAt(e.clientX))}
            onKeyDown={onKey}
          >
            {bandStretches(sections, view, width).map(({ type, x0, x1 }) => {
              const name = words(type);
              return (
                <span
                  key={x0}
                  className={`seg ${sectionClass(type)}`}
                  style={{ left: `${(x0 / width) * 100}%`, width: `${((x1 - x0) / width) * 100}%` }}
                >
                  {x1 - x0 >= textWidth(name) + LABEL_PAD && <span>{name}</span>}
                </span>
              );
            })}
          </div>
          {parts.length > 0 && (
            <div
              className="parts"
              aria-hidden="true"
              onPointerMove={hoverOn("parts")}
              onPointerLeave={() => setHover(null)}
              onClick={(e) => {
                const tick = nearestTick(ticks, x(timeAt(e.clientX)));
                if (tick) onSeek(tick.part.start);
              }}
            >
              {ticks.map((tick) => (
                <span
                  key={tick.part.start}
                  className={`tick${tick === hoverTick ? " hover" : ""}`}
                  style={{ left: `${(tick.x0 / width) * 100}%`, width: `${((tick.x1 - tick.x0) / width) * 100}%` }}
                />
              ))}
            </div>
          )}
          {t >= view.from && t <= view.to && (
            <span className="playhead" style={{ left: `${pct(t)}%` }} aria-hidden="true" />
          )}
          {hoverAt !== undefined && (
            <span className="hover-line" style={{ left: `${pct(hoverAt)}%` }} aria-hidden="true" />
          )}
        </div>

        <div className="axis" aria-hidden="true">
          {marks.map((m) => (
            <span
              key={m}
              style={{ left: `${pct(m)}%` }}
              className={x(m) < LABEL_ROOM / 2 ? "start" : x(m) > width - LABEL_ROOM / 2 ? "end" : undefined}
            >
              {clock(m)}
            </span>
          ))}
        </div>

        {hover?.on === "band" && (
          <div className="tl-tip" style={{ left: tipLeft(pct(hover.t)) }} aria-hidden="true">
            {keyFrame !== undefined && <img src={frameUrl(videoId, keyFrame)} alt="" />}
            <div className="row">
              <span className="mono">{clock(hover.t)}</span>
              <span className="muted">{words(sectionAt(sections, hover.t)?.type ?? "")}</span>
            </div>
          </div>
        )}
        {hoverTick && (
          <div className="tl-tip" style={{ left: tipLeft(pct(hoverTick.part.start)) }} aria-hidden="true">
            <img src={frameUrl(videoId, hoverTick.part.start)} alt="" />
            <div className="row">
              <span>{kindWords(hoverTick.part.kinds)}</span>
              <span className="mono muted">
                {clock(hoverTick.part.start)} to {clock(hoverTick.part.end)}
              </span>
            </div>
          </div>
        )}
        {tipFindings && hoverBin !== undefined && (
          <div className="tl-tip" style={{ left: tipLeft(pct((hoverBin + 0.5) * bin)) }} aria-hidden="true">
            <div className="row">
              <span>{plural(tipFindings.length, "finding")}</span>
              <span className="mono muted">
                {clock(hoverBin * bin)} to {clock(Math.min(duration, (hoverBin + 1) * bin))}
              </span>
            </div>
            <ul className="tip-findings">
              {tipFindings.slice(0, TIP_FINDINGS).map((f) => (
                <li key={f.index}>
                  <span className="mono">#{f.index + 1}</span> {f.summary}
                </li>
              ))}
            </ul>
            {tipFindings.length > TIP_FINDINGS && (
              <span className="muted">and {tipFindings.length - TIP_FINDINGS} more</span>
            )}
          </div>
        )}
      </div>
      {win && (
        <Overview
          sections={sections}
          duration={duration}
          view={view}
          t={t}
          width={width}
          onPan={(from) => setWin((w) => w && panned(w, from, duration))}
        />
      )}
    </div>
  );
}

type OverviewProps = {
  sections: Section[];
  duration: number;
  view: Span;
  t: number;
  width: number;
  onPan: (from: number) => void;
};

/** While zoomed in, the whole recording as a thin band with the window on it: dragging the window pans, pressing
 *  elsewhere moves the window there. */
function Overview({ sections, duration, view, t, width, onPan }: OverviewProps) {
  const ref = useRef<HTMLDivElement>(null);
  // Where in the window the pointer took hold, in seconds from its start, while dragging.
  const grip = useRef<number | null>(null);
  const span = view.to - view.from;
  const pct = (time: number) => (time / duration) * 100;
  const timeAt = (clientX: number) => {
    const rect = ref.current!.getBoundingClientRect();
    return ((clientX - rect.left) / rect.width) * duration;
  };
  const down = (e: PointerEvent<HTMLDivElement>) => {
    const at = timeAt(e.clientX);
    grip.current = at >= view.from && at <= view.to ? at - view.from : span / 2;
    e.currentTarget.setPointerCapture(e.pointerId);
    onPan(at - grip.current);
  };
  const move = (e: PointerEvent) => {
    if (grip.current !== null) onPan(timeAt(e.clientX) - grip.current);
  };
  const up = () => {
    grip.current = null;
  };
  return (
    <div
      ref={ref}
      className="overview"
      aria-hidden="true"
      onPointerDown={down}
      onPointerMove={move}
      onPointerUp={up}
      onPointerCancel={up}
    >
      {bandStretches(sections, { from: 0, to: duration }, width).map(({ type, x0, x1 }) => (
        <span
          key={x0}
          className={`seg ${sectionClass(type)}`}
          style={{ left: `${(x0 / width) * 100}%`, width: `${((x1 - x0) / width) * 100}%` }}
        />
      ))}
      <span className="overview-window" style={{ left: `${pct(view.from)}%`, width: `${pct(span)}%` }} />
      <span className="overview-playhead" style={{ left: `${pct(t)}%` }} />
    </div>
  );
}
