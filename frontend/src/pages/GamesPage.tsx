import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import type { Game, Recording } from "../api/client";
import { queries } from "../api/queries";
import { AddGameDialog } from "../components/AddGameDialog";
import { AnalyseDialog } from "../components/AnalyseDialog";
import { GameCover } from "../components/GameCover";
import { Icon } from "../components/icons";
import { RecordingsTable } from "../components/Recordings";
import { UploadDialog } from "../components/UploadDialog";
import { plural } from "../format";
import { href } from "../router";

/** Games: the game cards, and recordings not yet in a game. */
export function GamesPage({ q }: { q: string }) {
  const games = useQuery(queries.games(q.trim()));
  const allGames = useQuery(queries.games());
  const recordings = useQuery(queries.videos());
  const jobs = useQuery(queries.jobs());
  const [uploading, setUploading] = useState(false);
  const [adding, setAdding] = useState(false);
  const [analysing, setAnalysing] = useState<Recording | null>(null);

  if (games.isError) return <p className="error-text">{games.error.message}</p>;
  if (recordings.isError) return <p className="error-text">{recordings.error.message}</p>;

  const all = recordings.data ?? [];
  // The newest-first list ends with each game's first recording.
  const firstOf = (game: Game) => [...all].reverse().find((r) => r.game_id === game.id);
  const loose = all.filter((r) => !r.game_id);
  const searching = q.trim() !== "";

  return (
    <div className="page">
      <header className="page-head">
        <div>
          <h1 className="page-title">Games</h1>
          <p className="page-sub">
            {allGames.data ? plural(allGames.data.length, "game") : "Loading games"}
            <span className="sep">·</span>
            {recordings.data ? plural(all.length, "recording") : ""}
          </p>
        </div>
        <div className="head-actions">
          <button className="btn" onClick={() => setAdding(true)}>
            <Icon.Games />
            <span>Add a game</span>
          </button>
          <button className="btn primary" onClick={() => setUploading(true)}>
            <Icon.Upload />
            <span>Upload a recording</span>
          </button>
        </div>
      </header>

      <div className="games-main">
        {games.isPending ? (
          <div className="game-cards">
            {[0, 1, 2].map((i) => (
              <div key={i} className="skeleton game-card-skeleton" />
            ))}
          </div>
        ) : games.data.length === 0 ? (
          <section className="card">
            <div className="empty">
              <strong>{searching ? `No game matches “${q.trim()}”.` : "No games yet."}</strong>
              <span>
                {searching
                  ? "Try part of the name."
                  : "Upload a gameplay recording and name its game; the game appears here."}
              </span>
              {!searching && (
                <div>
                  <button className="btn primary" onClick={() => setUploading(true)}>
                    <Icon.Upload />
                    <span>Upload a recording</span>
                  </button>
                </div>
              )}
            </div>
          </section>
        ) : (
          <ul className="game-cards" aria-label="Games">
            {games.data.map((g) => (
              <li key={g.id}>
                <a className="game-card" href={href.game(g.id)}>
                  <GameCover game={g} recording={firstOf(g)} />
                  <span className="game-card-body">
                    <span className="game-name clamp-2">{g.name}</span>
                    <span className="game-counts mono">
                      {plural(g.recordings, "recording")} · {g.analysed} analysed
                    </span>
                  </span>
                </a>
              </li>
            ))}
          </ul>
        )}

        {!searching && loose.length > 0 && (
          <section className="card" aria-labelledby="loose-title">
            <div className="card-head">
              <h2 id="loose-title" className="card-title">
                Not in a game
              </h2>
            </div>
            <RecordingsTable recordings={loose} jobs={jobs.data} games={allGames.data ?? []} onAnalyse={setAnalysing} />
          </section>
        )}
      </div>

      <UploadDialog open={uploading} onClose={() => setUploading(false)} games={allGames.data ?? []} />
      <AddGameDialog open={adding} onClose={() => setAdding(false)} games={allGames.data ?? []} />
      <AnalyseDialog recording={analysing} onClose={() => setAnalysing(null)} />
    </div>
  );
}
