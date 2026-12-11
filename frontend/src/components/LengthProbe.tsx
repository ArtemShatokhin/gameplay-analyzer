import { playbackUrl, type Recording } from "../api/client";

/** Reads a recording's length in the browser: a recording no run has read yet has none on file. Loads the file's
 *  metadata only and shows nothing; reports 0 when the browser can't read it. */
export function LengthProbe({ recording, onLength }: { recording: Recording; onLength: (seconds: number) => void }) {
  return (
    <video
      hidden
      muted
      preload="metadata"
      src={playbackUrl(recording.id)}
      onLoadedMetadata={(e) => onLength(Number.isFinite(e.currentTarget.duration) ? e.currentTarget.duration : 0)}
      onError={() => onLength(0)}
    />
  );
}
