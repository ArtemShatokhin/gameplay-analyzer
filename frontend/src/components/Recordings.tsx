import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { api, body, done, type Game, type Job, type Recording, type RunSummary } from "../api/client";
import { clock, money, when } from "../format";
import { href } from "../router";
import { STATUS_WORD } from "../runs";
import { useStepTitle } from "../steps";
import { FileName } from "./FileName";
import { Icon } from "./icons";
import { LengthProbe } from "./LengthProbe";
import { Modal } from "./Modal";

/** A recording's state from its latest run: not analysed, queued, running (with its step), analysed (date and cost),
 *  failed. `job` is that run in full when the page has it, for the running step. */
export function RunBadge({ run, job }: { run?: RunSummary | null; job?: Job }) {
  const title = useStepTitle();
  if (!run)
    return (
      <span className="pill">
        <span>Not analysed</span>
      </span>
    );
  const step = [...(job?.steps ?? [])].reverse().find((s) => s.status === "running");
  return (
    <span className="badge-line">
      <span className={`pill ${run.status}`}>
        <span>{STATUS_WORD[run.status]}</span>
      </span>
      {run.status === "running" && step && <span className="muted">{title(step.slot)}</span>}
      {run.status === "succeeded" && (
        <span className="mono muted">
          {when(run.finished_at)} · {money(run.cost_usd)}
        </span>
      )}
    </span>
  );
}

type Props = {
  recordings: Recording[];
  jobs?: Job[];
  onAnalyse: (recording: Recording) => void;
  /** Recordings outside any game get a picker that puts them in one. */
  games?: Game[];
};

/** Recordings with their state. One with a run opens that run (its progress, error or results); one without offers
 *  to analyse it. Each row's menu renames the recording in place or deletes it. */
export function RecordingsTable({ recordings, jobs, onAnalyse, games }: Props) {
  const [renaming, setRenaming] = useState<string>();
  const [deleting, setDeleting] = useState<Recording>();
  return (
    <>
      <table className="table stack recordings">
        <thead>
          <tr>
            <th>Recording</th>
            <th className="right">Length</th>
            <th>State</th>
            <th className="visually-hidden">Actions</th>
          </tr>
        </thead>
        <tbody>
          {recordings.map((r) => (
            <tr key={r.id}>
              <td className="name-cell">
                {renaming === r.id ? (
                  <RenameForm recording={r} onDone={() => setRenaming(undefined)} />
                ) : r.latest_run ? (
                  <a className="row-link" href={href.run(r.latest_run.id)}>
                    <span className="rec-glyph">
                      <Icon.Film />
                    </span>
                    <FileName name={r.filename} />
                  </a>
                ) : (
                  <span className="row-link">
                    <span className="rec-glyph">
                      <Icon.Film />
                    </span>
                    <FileName name={r.filename} />
                  </span>
                )}
              </td>
              <td className="right mono length-cell">
                <Length recording={r} />
              </td>
              <td className="state-cell">
                <RunBadge run={r.latest_run} job={jobs?.find((j) => j.id === r.latest_run?.id)} />
              </td>
              <td className="right actions-cell">
                <span className="row-actions">
                  {games && <MoveToGame recording={r} games={games} />}
                  {!r.latest_run && (
                    <button className="btn small primary" onClick={() => onAnalyse(r)}>
                      <span>Analyse</span>
                    </button>
                  )}
                  <RowMenu recording={r} onRename={() => setRenaming(r.id)} onDelete={() => setDeleting(r)} />
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <DeleteDialog recording={deleting} onClose={() => setDeleting(undefined)} />
    </>
  );
}

/** A row's menu: Rename and Delete. Opens on its button; Esc, a click elsewhere or a choice closes it. The arrow keys
 *  move between the two. */
function RowMenu({
  recording,
  onRename,
  onDelete,
}: {
  recording: Recording;
  onRename: () => void;
  onDelete: () => void;
}) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLSpanElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!open) return;
    box.current?.querySelector<HTMLElement>("[role=menuitem]")?.focus();
    const away = (e: PointerEvent) => !box.current?.contains(e.target as Node) && setOpen(false);
    document.addEventListener("pointerdown", away);
    return () => document.removeEventListener("pointerdown", away);
  }, [open]);
  function pick(action: () => void) {
    setOpen(false);
    action();
  }
  return (
    <span className="menu-anchor" ref={box}>
      <button
        ref={trigger}
        className="btn small icon bare"
        aria-label={`More for ${recording.filename}`}
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
      >
        <Icon.More />
      </button>
      {open && (
        <ul
          className="menu"
          role="menu"
          aria-label={recording.filename}
          onKeyDown={(e) => {
            const items = [...e.currentTarget.querySelectorAll<HTMLElement>("[role=menuitem]")];
            const at = items.indexOf(document.activeElement as HTMLElement);
            if (e.key === "ArrowDown" || e.key === "ArrowUp") {
              e.preventDefault();
              items[(at + (e.key === "ArrowDown" ? 1 : items.length - 1)) % items.length]?.focus();
            } else if (e.key === "Escape") {
              // Closes the menu, not a dialog around it.
              e.stopPropagation();
              setOpen(false);
              trigger.current?.focus();
            }
          }}
        >
          <li role="none">
            <button role="menuitem" onClick={() => pick(onRename)}>
              <Icon.Pencil size={14} />
              <span>Rename</span>
            </button>
          </li>
          <li role="none">
            <button role="menuitem" className="danger" onClick={() => pick(onDelete)}>
              <Icon.Trash size={14} />
              <span>Delete</span>
            </button>
          </li>
        </ul>
      )}
    </span>
  );
}

/** The recording's name as a field, in its row: Enter or leaving the field saves, Esc cancels. The name before the
 *  extension starts selected, so typing replaces it and keeps the extension. */
function RenameForm({ recording, onDone }: { recording: Recording; onDone: () => void }) {
  const queryClient = useQueryClient();
  const field = useRef<HTMLInputElement>(null);
  const [name, setName] = useState(recording.filename);
  const rename = useMutation({
    mutationFn: (filename: string) =>
      body(api.PATCH("/videos/{video_id}", { params: { path: { video_id: recording.id } }, body: { filename } })),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["videos"] });
      queryClient.invalidateQueries({ queryKey: ["video"] });
      onDone();
    },
  });
  useEffect(() => {
    const el = field.current;
    if (!el) return;
    el.focus();
    const dot = recording.filename.lastIndexOf(".");
    el.setSelectionRange(0, dot > 0 ? dot : recording.filename.length);
  }, [recording.filename]);
  function save() {
    if (rename.isPending) return;
    const typed = name.trim();
    if (!typed || typed === recording.filename) return onDone();
    rename.mutate(typed);
  }
  return (
    <form
      className="rename-form"
      onSubmit={(e) => {
        e.preventDefault();
        save();
      }}
    >
      <span className="rec-glyph">
        <Icon.Film />
      </span>
      <input
        ref={field}
        className="text-input"
        aria-label={`New name for ${recording.filename}`}
        value={name}
        disabled={rename.isPending}
        onChange={(e) => setName(e.target.value)}
        onBlur={save}
        onKeyDown={(e) => {
          if (e.key === "Escape") {
            e.preventDefault();
            onDone();
          }
        }}
      />
      {rename.error && <span className="error-text">{rename.error.message}</span>}
    </form>
  );
}

/** "Delete this recording?": the file, and that its runs go with it when it has any. */
function DeleteDialog({ recording, onClose }: { recording?: Recording; onClose: () => void }) {
  const queryClient = useQueryClient();
  const remove = useMutation({
    mutationFn: (videoId: string) =>
      done(api.DELETE("/videos/{video_id}", { params: { path: { video_id: videoId } } })),
    onSuccess: () => {
      for (const key of ["videos", "games", "jobs"]) queryClient.invalidateQueries({ queryKey: [key] });
      // Not `close()`: the delete still counts as pending here, and `close` waits for it.
      remove.reset();
      onClose();
    },
  });
  function close() {
    if (remove.isPending) return;
    remove.reset();
    onClose();
  }
  return (
    <Modal
      open={!!recording}
      onClose={close}
      label="Delete this recording?"
      className="form-dialog"
      locked={remove.isPending}
    >
      {recording && (
        <div className="form">
          <h2>Delete this recording?</h2>
          <p className="dialog-file">
            <FileName name={recording.filename} />
            {recording.duration ? <span className="mono muted">{clock(recording.duration)}</span> : null}
          </p>
          {recording.latest_run && <p className="muted">Its runs, findings and chats go with it.</p>}
          {remove.error && <p className="error-text">{remove.error.message}</p>}
          <div className="head-actions">
            <button type="button" className="btn" disabled={remove.isPending} onClick={close}>
              <span>Cancel</span>
            </button>
            <button
              type="button"
              className="btn danger"
              disabled={remove.isPending}
              onClick={() => remove.mutate(recording.id)}
            >
              <Icon.Trash size={14} />
              <span>{remove.isPending ? "Deleting" : "Delete"}</span>
            </button>
          </div>
        </div>
      )}
    </Modal>
  );
}

/** The recording's length: on file once a run has read it, else read in the browser. */
function Length({ recording }: { recording: Recording }) {
  const [probed, setProbed] = useState<number>();
  const length = recording.duration ?? probed;
  if (length === undefined) return <LengthProbe recording={recording} onLength={setProbed} />;
  return length ? clock(length) : null;
}

/** The value of the picker's "New game…" choice; a game id is never empty. */
const NEW_GAME = "";

/** Puts a recording outside any game into one, or into a new game named here. */
function MoveToGame({ recording, games }: { recording: Recording; games: Game[] }) {
  const queryClient = useQueryClient();
  const [naming, setNaming] = useState(false);
  const [name, setName] = useState("");
  const move = useMutation({
    mutationFn: async (target: { gameId: string } | { name: string }) => {
      const gameId = "gameId" in target ? target.gameId : (await body(api.POST("/games", { body: target }))).id;
      return body(
        api.PATCH("/videos/{video_id}", { params: { path: { video_id: recording.id } }, body: { game_id: gameId } }),
      );
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["videos"] });
      queryClient.invalidateQueries({ queryKey: ["games"] });
    },
  });

  return (
    <>
      {naming ? (
        <form
          className="inline-form"
          onSubmit={(e) => {
            e.preventDefault();
            if (name.trim()) move.mutate({ name: name.trim() });
          }}
        >
          <input
            className="text-input small"
            aria-label={`Name of the new game for ${recording.filename}`}
            placeholder="Game name"
            value={name}
            autoFocus
            onChange={(e) => setName(e.target.value)}
          />
          <button className="btn small primary" disabled={!name.trim() || move.isPending}>
            <span>Add</span>
          </button>
          <button type="button" className="btn small ghost" onClick={() => setNaming(false)}>
            <span>Cancel</span>
          </button>
        </form>
      ) : (
        <select
          className="select small"
          aria-label={`Add ${recording.filename} to a game`}
          value="choose"
          disabled={move.isPending}
          onChange={(e) => (e.target.value === NEW_GAME ? setNaming(true) : move.mutate({ gameId: e.target.value }))}
        >
          <option value="choose" disabled>
            Add to a game
          </option>
          {games.map((g) => (
            <option key={g.id} value={g.id}>
              {g.name}
            </option>
          ))}
          <option value={NEW_GAME}>New game…</option>
        </select>
      )}
      {move.error && <span className="error-text">{move.error.message}</span>}
    </>
  );
}
