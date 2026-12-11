import type { Schemas } from "./api/client";

type Section = Schemas["Section"];

/** The first pass's screen types (backend/core roles.py SECTION_TYPES), in the timeline legend's fixed order. */
export const SECTION_TYPES = ["gameplay", "menu", "loading", "ad", "system"] as const;

/** A colour class per type; a type the agent invents gets the neutral "other". */
export const sectionClass = (type?: string) =>
  type && (SECTION_TYPES as readonly string[]).includes(type) ? `sec-${type}` : "sec-other";

/** The sections as they stand: the first pass with the agent's relabels laid over it, a later relabel over an earlier
 *  one, as the analysis agent sees them (backend/steps/analysis sonnet.py `sections`). The API keeps both: the first
 *  pass by start, then the relabels in the order the agent made them, which is the order they are laid in here. */
export function asTheyStand(sections: Section[]): Section[] {
  let out = sections.filter((s) => s.source !== "agent");
  for (const r of sections.filter((s) => s.source === "agent")) {
    const kept = out.flatMap((s) =>
      s.end <= r.start || s.start >= r.end
        ? [s]
        : [...(s.start < r.start ? [{ ...s, end: r.start }] : []), ...(s.end > r.end ? [{ ...s, start: r.end }] : [])],
    );
    out = [...kept, r].sort((a, b) => a.start - b.start);
  }
  return out;
}

export const sectionAt = (sections: Section[], t: number) => sections.find((s) => t >= s.start && t < s.end);

/** The recording's length: the ingest step's probe, else the end of what the run saw. */
export function recordingLength(video: { duration?: number | null } | undefined, sections: Section[], times: number[]) {
  if (video?.duration) return video.duration;
  return Math.max(1, ...sections.map((s) => s.end), ...times);
}
