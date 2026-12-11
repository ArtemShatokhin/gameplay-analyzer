import { useEffect, useState } from "react";

export type RunTab = "findings" | "roles" | "steps" | "chat";
export const RUN_TABS: RunTab[] = ["findings", "roles", "steps", "chat"];

export type Route =
  | { page: "games"; q: string }
  | { page: "game"; gameId: string }
  | { page: "run"; jobId: string; tab?: RunTab; role?: string }
  | { page: "costs" };

/** Hash routes: #/games[?q=], #/games/<id>, #/runs/<id>[/findings|/roles[/<role>]|/steps|/chat], #/costs.
 *  A run with no view named shows its steps while it runs and its findings once it's done.
 *  Old #/jobs/<id> links still open their run; the old #/new page is now a dialog on the Games screen. */
export function parseHash(hash: string): Route {
  const [path, query = ""] = hash.replace(/^#/, "").split("?");
  const params = new URLSearchParams(query);
  const parts = path.split("/").filter(Boolean);
  if ((parts[0] === "runs" || parts[0] === "jobs") && parts[1]) {
    const tab = RUN_TABS.find((t) => t === parts[2]);
    return { page: "run", jobId: parts[1], tab, role: tab === "roles" ? parts[3] : undefined };
  }
  if (parts[0] === "games" && parts[1]) return { page: "game", gameId: parts[1] };
  if (parts[0] === "costs") return { page: "costs" };
  return { page: "games", q: params.get("q") ?? "" };
}

export const href = {
  games: (q = "") => (q ? `#/games?q=${encodeURIComponent(q)}` : "#/games"),
  game: (gameId: string) => `#/games/${gameId}`,
  /** `role` is the role shown in the roles view. */
  run: (jobId: string, tab?: RunTab, role?: string) =>
    `#/runs/${jobId}${tab ? `/${tab}` : ""}${tab === "roles" && role ? `/${role}` : ""}`,
  costs: () => "#/costs",
};

export function useRoute(): Route {
  const [hash, setHash] = useState(window.location.hash);
  useEffect(() => {
    const onChange = () => setHash(window.location.hash);
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return parseHash(hash);
}

/** Changes the hash without adding a history entry (typing in a search box). */
export function replaceHash(next: string) {
  if (window.location.hash === next) return;
  history.replaceState(null, "", next);
  window.dispatchEvent(new HashChangeEvent("hashchange"));
}
