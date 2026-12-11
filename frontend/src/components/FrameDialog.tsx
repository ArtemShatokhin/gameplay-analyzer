import { frameUrl, type FrameRef } from "../api/client";
import { clock } from "../format";
import { Icon } from "./icons";
import { Modal } from "./Modal";

type Props = { frame: FrameRef | null; onClose: () => void; onSeek: (t: number) => void };

/** A proof frame at full size, with a jump to its moment in the recording. */
export function FrameDialog({ frame, onClose, onSeek }: Props) {
  return (
    <Modal open={!!frame} onClose={onClose} label={frame ? `Frame at ${clock(frame.t)}` : "Frame"} className="frame-dialog">
      {frame && (
        <>
          <img src={frameUrl(frame.video_id, frame.t, "full")} alt={`Frame at ${clock(frame.t)}`} />
          <div className="bar">
            <span className="mono">{clock(frame.t)}</span>
            <div className="head-actions">
              <button
                className="btn primary"
                onClick={() => {
                  onSeek(frame.t);
                  onClose();
                }}
              >
                <Icon.Play size={13} />
                <span>Go to {clock(frame.t)}</span>
              </button>
              <button className="btn" onClick={onClose}>
                <span>Close</span>
                <kbd className="kbd">Esc</kbd>
              </button>
            </div>
          </div>
        </>
      )}
    </Modal>
  );
}
