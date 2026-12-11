import { useImperativeHandle, useRef, useState, type Ref, type SyntheticEvent } from "react";
import { frameUrl, playbackUrl } from "../api/client";
import { clock } from "../format";
import { Icon } from "./icons";

export type PlayerHandle = { seek: (t: number) => void };

type Props = {
  ref?: Ref<PlayerHandle>;
  videoId: string;
  t: number;
  onTime: (t: number) => void;
  /** Key frame times, sorted: the previous and next buttons step through them. */
  keyTimes: number[];
};

/** MediaError.MEDIA_ERR_NETWORK: the browser could not fetch the recording's data. */
const NETWORK_ERROR = 2;

type VideoEvent = SyntheticEvent<HTMLVideoElement>;

/** The recording. Plays it from the bucket; if the browser can't, shows the frame at the playhead instead. */
export function Player({ ref, videoId, t, onTime, keyTimes }: Props) {
  const video = useRef<HTMLVideoElement>(null);
  const [failed, setFailed] = useState(false);
  // The browser follows the playback route's redirect once and then fetches the signed bucket link directly, so a
  // seek after that link expires fails. Asking the playback route again (a new query so the browser does not reuse the
  // old redirect) gives a fresh link; the player then returns to where it was.
  const [reloadedAt, setReloadedAt] = useState<number>();
  const position = useRef(0);
  const playing = useRef(false);
  const loaded = useRef(false);

  const seek = (time: number) => {
    position.current = time;
    if (video.current) video.current.currentTime = time;
    onTime(time);
  };
  useImperativeHandle(ref, () => ({ seek }));

  const onError = (e: VideoEvent) => {
    // Reload only a recording that has loaded since the last reload, so a link that keeps failing ends in frames.
    if (e.currentTarget.error?.code === NETWORK_ERROR && loaded.current) {
      loaded.current = false;
      setReloadedAt(Date.now());
    } else setFailed(true);
  };
  const onLoaded = (e: VideoEvent) => {
    const v = e.currentTarget;
    if (reloadedAt !== undefined) {
      v.currentTime = position.current;
      // Autoplay rules can refuse to resume; the controls then show play and the reviewer presses it.
      if (playing.current) v.play()?.catch(() => undefined);
    }
    loaded.current = true;
  };
  const onTimeUpdate = (e: VideoEvent) => {
    // A reload starts the new source at 0:00; that is not where the reviewer is.
    if (!loaded.current) return;
    position.current = e.currentTarget.currentTime;
    onTime(position.current);
  };

  const prev = [...keyTimes].reverse().find((k) => k < t - 0.05);
  const next = keyTimes.find((k) => k > t + 0.05);
  const src = playbackUrl(videoId) + (reloadedAt === undefined ? "" : `?r=${reloadedAt}`);

  return (
    <section className="card player" aria-label="Player">
      <div className="screen">
        {failed ? (
          <>
            <img src={frameUrl(videoId, t, "full")} alt={`Recording at ${clock(t)}`} />
            <span className="screen-time">{clock(t)}</span>
            <span className="screen-note">This browser can’t play this recording, so it shows frames instead.</span>
          </>
        ) : (
          <video
            ref={video}
            src={src}
            controls
            preload="metadata"
            aria-label="Recording"
            onLoadedMetadata={onLoaded}
            onTimeUpdate={onTimeUpdate}
            onPlay={() => (playing.current = true)}
            onPause={(e) => {
              // A failed fetch or a reload can pause the video; that is not the reviewer pausing it.
              if (loaded.current && !e.currentTarget.error) playing.current = false;
            }}
            onError={onError}
          />
        )}
      </div>
      <div className="player-bar">
        <div className="step-controls" role="group" aria-label="Key frames">
          <button
            className="btn small icon"
            aria-label="Previous key frame"
            title="Previous key frame"
            disabled={prev === undefined}
            onClick={() => prev !== undefined && seek(prev)}
          >
            <Icon.Back size={14} />
          </button>
          <span className="label">Key frame</span>
          <button
            className="btn small icon"
            aria-label="Next key frame"
            title="Next key frame"
            disabled={next === undefined}
            onClick={() => next !== undefined && seek(next)}
          >
            <Icon.Forward size={14} />
          </button>
        </div>
      </div>
    </section>
  );
}
