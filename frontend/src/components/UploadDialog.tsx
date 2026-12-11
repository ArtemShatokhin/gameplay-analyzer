import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api, body, uploadRecording, type Game } from "../api/client";
import { fileSize } from "../format";
import { href } from "../router";
import { FileDrop } from "./FileDrop";
import { FileName } from "./FileName";
import { GameField } from "./GameField";
import { Icon } from "./icons";
import { Modal } from "./Modal";

type Props = {
  open: boolean;
  onClose: () => void;
  games: Game[];
  /** The game the recording goes to unless the reviewer picks another (the game page preselects its own). */
  game?: Game;
};

/** Upload a recording: choose or drop the file, pick a game or type a new one; the file goes straight to storage. */
export function UploadDialog({ open, onClose, games, game }: Props) {
  const queryClient = useQueryClient();
  const [file, setFile] = useState<File>();
  const [name, setName] = useState(game?.name ?? "");
  const [progress, setProgress] = useState<number>();
  const [refused, setRefused] = useState(false);
  const typed = name.trim();
  const existing = games.find((g) => g.name.toLowerCase() === typed.toLowerCase());

  const upload = useMutation({
    mutationFn: async () => {
      const target = existing ?? (await body(api.POST("/games", { body: { name: typed } })));
      setProgress(0);
      await uploadRecording(file!, target.id, setProgress);
      return target;
    },
    onSuccess: (target) => {
      queryClient.invalidateQueries({ queryKey: ["games"] });
      queryClient.invalidateQueries({ queryKey: ["videos"] });
      clear();
      onClose();
      window.location.hash = href.game(target.id);
    },
    onSettled: () => setProgress(undefined),
  });

  function pick(picked: File) {
    // The picker offers videos only; a drop can be anything. A file the browser can't type goes through: the run's first
    // step reads it and says if it isn't a video.
    const fits = !picked.type || picked.type.startsWith("video/");
    setRefused(!fits);
    if (fits) setFile(picked);
  }
  function clear() {
    setFile(undefined);
    setRefused(false);
    setName(game?.name ?? "");
    upload.reset();
  }
  function close() {
    if (upload.isPending) return;
    clear();
    onClose();
  }

  return (
    <Modal
      open={open}
      onClose={close}
      label="Upload a recording"
      className="form-dialog upload-dialog"
      locked={upload.isPending}
    >
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          upload.mutate();
        }}
      >
        <h2>Upload a recording</h2>
        <FileDrop
          className={`recording-drop${file ? " has-file" : ""}`}
          accept="video/*"
          label={file ? "Change the recording" : "Choose a recording"}
          disabled={upload.isPending}
          onPick={pick}
        >
          <span className="drop-thumb">{file ? <Icon.Film size={18} /> : <Icon.Upload size={18} />}</span>
          {file ? (
            <>
              <span className="drop-file">
                <FileName name={file.name} />
                {progress === undefined ? (
                  <span className="mono muted">{fileSize(file.size)}</span>
                ) : (
                  <span className="progress-row">
                    <progress value={progress} max={1} aria-label="Upload progress" />
                    <span className="mono">{Math.round(progress * 100)}%</span>
                  </span>
                )}
              </span>
              {!upload.isPending && <span className="drop-change">Change</span>}
            </>
          ) : (
            <span className="drop-text">
              <b>Choose a recording</b>
              <span className="muted">or drop it here</span>
            </span>
          )}
        </FileDrop>
        {refused && <p className="error-text">That file isn’t a video.</p>}
        <GameField games={games} value={name} onChange={setName} disabled={upload.isPending} />
        {upload.error && <p className="error-text">{upload.error.message}</p>}
        <div className="head-actions">
          <button type="button" className="btn" disabled={upload.isPending} onClick={close}>
            <span>Cancel</span>
          </button>
          <button type="submit" className="btn primary" disabled={!file || !typed || upload.isPending}>
            <Icon.Upload size={14} />
            <span>{upload.isPending ? "Uploading" : "Upload"}</span>
          </button>
        </div>
      </form>
    </Modal>
  );
}
