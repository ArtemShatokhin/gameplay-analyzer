import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { ICON_TYPES, setGameIcon, type Recording } from "../api/client";
import { queries } from "../api/queries";
import { AnalyseDialog } from "../components/AnalyseDialog";
import { GameCover } from "../components/GameCover";
import { Icon } from "../components/icons";
import { RecordingsTable } from "../components/Recordings";
import { UploadDialog } from "../components/UploadDialog";
import { plural } from "../format";
import { href } from "../router";

/** A game's recordings, each with its state; a recording with a run opens it, one without offers to analyse it. */
export function GamePage({ gameId }: { gameId: string }) {
  const queryClient = useQueryClient();
  const games = useQuery(queries.games());
  const recordings = useQuery(queries.videos(gameId));
  const jobs = useQuery(queries.jobs());
  const [uploading, setUploading] = useState(false);
  const [analysing, setAnalysing] = useState<Recording | null>(null);
  const icon = useMutation({
    mutationFn: (file: File) => setGameIcon(gameId, file),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["games"] }),
  });

  if (games.isPending)
    return (
      <div className="page">
        <div className="skeleton" style={{ height: 320 }} />
      </div>
    );
  if (games.isError) return <p className="error-text">{games.error.message}</p>;
  if (recordings.isError) return <p className="error-text">{recordings.error.message}</p>;
  const game = games.data.find((g) => g.id === gameId);
  if (!game)
    return (
      <div className="page">
        <section className="card empty">
          <strong>This game isn’t here.</strong>
          <a href={href.games()}>Back to the games</a>
        </section>
      </div>
    );

  const list = recordings.data ?? [];
  return (
    <div className="page">
      <header className="page-head">
        <div className="game-head">
          <GameCover game={game} recording={list.at(-1)} className="small" size="thumb" />
          <div>
            <a className="crumb" href={href.games()}>
              <Icon.Back size={12} />
              <span>Games</span>
            </a>
            <h1 className="page-title">{game.name}</h1>
            <p className="page-sub">
              {plural(game.recordings, "recording")}
              <span className="sep">·</span>
              {game.analysed} analysed
            </p>
          </div>
        </div>
        <div className="head-actions">
          <label className="btn">
            <input
              className="visually-hidden"
              type="file"
              accept={ICON_TYPES.join(",")}
              disabled={icon.isPending}
              onChange={(e) => e.target.files?.[0] && icon.mutate(e.target.files[0])}
            />
            <span>{game.icon_key ? "Change the icon" : "Add an icon"}</span>
          </label>
          <button className="btn primary" onClick={() => setUploading(true)}>
            <Icon.Upload />
            <span>Upload a recording</span>
          </button>
        </div>
      </header>
      {icon.error && <p className="error-text">{icon.error.message}</p>}

      <section className="card" aria-labelledby="game-recordings">
        <div className="card-head">
          <h2 id="game-recordings" className="card-title">
            Recordings
          </h2>
        </div>
        {recordings.isPending ? (
          <div style={{ padding: 18 }}>
            <div className="skeleton" style={{ height: 160 }} />
          </div>
        ) : list.length === 0 ? (
          <div className="empty">
            <strong>No recordings in this game yet.</strong>
            <span>Upload one; it shows here as not analysed.</span>
          </div>
        ) : (
          <RecordingsTable recordings={list} jobs={jobs.data} onAnalyse={setAnalysing} />
        )}
      </section>

      <UploadDialog open={uploading} onClose={() => setUploading(false)} games={games.data} game={game} />
      <AnalyseDialog recording={analysing} onClose={() => setAnalysing(null)} />
    </div>
  );
}
