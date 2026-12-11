import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { queries } from "../api/queries";
import { href, replaceHash, type Route } from "../router";
import { byNewest, videoName } from "../runs";
import { FileName } from "./FileName";
import { Icon } from "./icons";

const LIVE = [
  { status: "running", word: "Running" },
  { status: "queued", word: "Queued" },
  { status: "failed", word: "Failed" },
] as const;

export function Sidebar({ route }: { route: Route }) {
  const jobs = useQuery(queries.jobs());
  const videos = useQuery(queries.videos());
  const search = useRef<HTMLInputElement>(null);
  const games = useQuery(queries.games());
  const openRun = route.page === "run" ? route.jobId : undefined;

  // "/" jumps to the search box from anywhere outside a text field.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const typing =
        e.target instanceof HTMLElement &&
        e.target.closest("input, textarea, select, [contenteditable]");
      if (e.key === "/" && !typing && !e.metaKey && !e.ctrlKey) {
        e.preventDefault();
        search.current?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  function onSearch(value: string) {
    if (route.page === "games") replaceHash(href.games(value));
    else window.location.hash = href.games(value);
  }

  return (
    <aside className="sidebar">
      <a className="brand" href={href.games()}>
        <span className="brand-mark">
          <Icon.Mark />
        </span>
        <span className="brand-name">
          Gameplay Analyzer
          <span className="brand-sub">Findings from gameplay recordings</span>
        </span>
      </a>

      <label className="field search">
        <Icon.Search />
        <span className="visually-hidden">Search games</span>
        <input
          ref={search}
          type="search"
          placeholder="Search games"
          value={route.page === "games" ? route.q : ""}
          onChange={(e) => onSearch(e.target.value)}
        />
        <kbd className="kbd">/</kbd>
      </label>

      <nav className="nav-group main" aria-label="Main">
        <a
          className="nav-item"
          href={href.games()}
          aria-current={route.page === "games" ? "page" : undefined}
        >
          <Icon.Games />
          <span className="text">Games</span>
          {games.data && <span className="count">{games.data.length}</span>}
        </a>
        <a
          className="nav-item"
          href={href.costs()}
          aria-current={route.page === "costs" ? "page" : undefined}
        >
          <Icon.Costs />
          <span className="text">Costs</span>
        </a>
      </nav>

      <section className="nav-group live" aria-labelledby="live-label">
        <h2 id="live-label" className="label">
          Live
        </h2>
        {LIVE.map(({ status, word }) => {
          const runs = (jobs.data ?? [])
            .filter((j) => j.status === status)
            .sort(byNewest);
          return (
            <div key={status}>
              <div className="nav-item" aria-label={`${word}: ${runs.length}`}>
                <span className={`dot ${status}`} />
                <span className="text">{word}</span>
                <span className="count">{runs.length}</span>
              </div>
              {runs.length > 0 && (
                <ul className="nav-sub">
                  {runs.map((j) => (
                    <li key={j.id}>
                      <a
                        className="nav-item"
                        href={href.run(j.id)}
                        aria-current={openRun === j.id ? "page" : undefined}
                      >
                        <span className="text">
                          <FileName name={videoName(videos.data, j.video_id)} />
                        </span>
                      </a>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          );
        })}
      </section>

      {games.data?.length !== 0 && (
        <section className="nav-group recordings" aria-labelledby="games-label">
          <h2 id="games-label" className="label">
            Games
          </h2>
          {games.isPending && (
            <div className="skeleton" style={{ height: 96 }} />
          )}
          {games.data?.map((g) => (
            <a
              key={g.id}
              className="nav-item"
              href={href.game(g.id)}
              aria-current={
                route.page === "game" && route.gameId === g.id
                  ? "page"
                  : undefined
              }
            >
              <span className="text">{g.name}</span>
              <span className="count">{g.recordings}</span>
            </a>
          ))}
        </section>
      )}
    </aside>
  );
}
