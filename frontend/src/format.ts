import type { Job, StepRun } from "./api/client";

/** How often a page that shows a queued or running job asks the API for its state, in milliseconds. */
export const POLL_MS = 2000;

export const isActive = (job?: Pick<Job, "status">) => job?.status === "queued" || job?.status === "running";

/** 75.25 -> "1:15". Minutes run past 60 ("62:02"), the way the analysis agent writes times in its reports. */
export function clock(t: number): string {
  const s = Math.max(0, Math.floor(t));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

/** Elapsed time between two timestamps: "4.1 s", "2 min 13 s". */
export function seconds(start?: string | null, end?: string | null): string {
  if (!start || !end) return "";
  const s = (Date.parse(end) - Date.parse(start)) / 1000;
  return s < 60 ? `${s.toFixed(1)} s` : `${Math.floor(s / 60)} min ${Math.round(s % 60)} s`;
}

export function when(iso?: string | null): string {
  return iso
    ? new Date(iso).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })
    : "";
}

/** The time of day an event happened, to the second: "14:02:11". */
export const timeOfDay = (iso?: string | null) =>
  iso ? new Date(iso).toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit", second: "2-digit" }) : "";

/** Dollars, with more places for the fractions of a cent stub and cheap steps cost. */
export function money(usd: number): string {
  return usd > 0 && usd < 0.01 ? `$${usd.toFixed(4)}` : `$${usd.toFixed(2)}`;
}

export const shortId = (id: string) => id.slice(0, 8);

/** "first_pass" -> "First pass": slot, item and type names as words. */
export function words(name: string): string {
  const s = name.replaceAll("_", " ").trim();
  return s.charAt(0).toUpperCase() + s.slice(1);
}

export const runCost = (steps: StepRun[]) => steps.reduce((sum, s) => sum + s.cost_usd, 0);

/** "245 MB", "1.2 GB": a file's size as a file browser shows it. */
export function fileSize(bytes: number): string {
  const units = ["kilobyte", "megabyte", "gigabyte", "terabyte"];
  let n = bytes / 1000;
  let i = 0;
  while (n >= 1000 && i < units.length - 1) {
    n /= 1000;
    i++;
  }
  const digits = n < 10 ? 1 : 0;
  return new Intl.NumberFormat("en-US", { style: "unit", unit: units[i], maximumFractionDigits: digits }).format(n);
}

/** "1 finding", "2,140 key frames". */
export const plural = (n: number, one: string, many = `${one}s`) =>
  `${n.toLocaleString("en-US")} ${n === 1 ? one : many}`;
