import { useState } from "react";
import { frameUrl, gameIconUrl, type Game, type Recording } from "../api/client";
import { Icon } from "./icons";
import { LengthProbe } from "./LengthProbe";

type Props = {
  game: Pick<Game, "id" | "icon_key">;
  recording?: Recording;
  className?: string;
  /** A large card wants the full frame; a small tile does with the thumbnail. */
  size?: "thumb" | "full";
};

/** A game's cover: its uploaded icon, else a frame from its first recording, else a plain tile. Either fills the
 *  cover. The frame comes from the middle of the recording: the first seconds are usually a loading screen or a
 *  screen recorder's splash. A recording no run has read yet has no length on file, so the browser reads it. */
export function GameCover({ game, recording, className = "", size = "full" }: Props) {
  const [broken, setBroken] = useState(false);
  const [probed, setProbed] = useState<number>();
  const length = recording?.duration ?? probed;
  const src = game.icon_key
    ? gameIconUrl(game)
    : recording && length !== undefined
      ? frameUrl(recording.id, Math.round(length / 2), size)
      : undefined;
  return (
    <span className={`cover ${className}`}>
      {src && !broken ? (
        <img src={src} alt="" loading="lazy" onError={() => setBroken(true)} />
      ) : (
        <Icon.Games size={22} />
      )}
      {!game.icon_key && recording && length === undefined && (
        <LengthProbe recording={recording} onLength={setProbed} />
      )}
    </span>
  );
}
