import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api, body, ICON_TYPES, setGameIcon, type Game } from "../api/client";
import { useObjectUrl } from "../hooks";
import { href } from "../router";
import { FileDrop } from "./FileDrop";
import { Icon } from "./icons";
import { Modal } from "./Modal";

type Props = { open: boolean; onClose: () => void; games: Game[] };

/** Add a game: its icon beside its name, the way it will show; a click or a dropped image sets the icon. The new
 *  game's page opens. */
export function AddGameDialog({ open, onClose, games }: Props) {
  const queryClient = useQueryClient();
  const [name, setName] = useState("");
  const [icon, setIcon] = useState<File>();
  const [refused, setRefused] = useState(false);
  const preview = useObjectUrl(icon);
  const typed = name.trim();
  const taken = games.find((g) => g.name.toLowerCase() === typed.toLowerCase());

  const add = useMutation({
    mutationFn: async () => {
      const game = await body(api.POST("/games", { body: { name: typed } }));
      return icon ? setGameIcon(game.id, icon) : game;
    },
    onSuccess: (game) => {
      queryClient.invalidateQueries({ queryKey: ["games"] });
      // Not `close()`: the add still counts as pending here, and `close` waits for it.
      clear();
      onClose();
      window.location.hash = href.game(game.id);
    },
  });

  function pick(file: File) {
    // The API takes these types only, and would refuse the icon after the game is made.
    const fits = ICON_TYPES.includes(file.type);
    setRefused(!fits);
    if (fits) setIcon(file);
  }
  function clear() {
    setName("");
    setIcon(undefined);
    setRefused(false);
    add.reset();
  }
  function close() {
    if (add.isPending) return;
    clear();
    onClose();
  }

  return (
    <Modal open={open} onClose={close} label="Add a game" className="form-dialog" locked={add.isPending}>
      <form
        className="form"
        onSubmit={(e) => {
          e.preventDefault();
          add.mutate();
        }}
      >
        <h2>Add a game</h2>
        <div className="game-form">
          <div className="icon-slot">
            <FileDrop
              className={`icon-pick${preview ? " has-icon" : ""}`}
              accept={ICON_TYPES.join(",")}
              label={icon ? "Change the icon" : "Add an icon"}
              disabled={add.isPending}
              onPick={pick}
            >
              {preview ? (
                <img src={preview} alt="" />
              ) : (
                <>
                  <Icon.Frame size={20} />
                  <span>Add an icon</span>
                </>
              )}
            </FileDrop>
            {icon && (
              <button
                type="button"
                className="icon-remove"
                aria-label="Remove the icon"
                disabled={add.isPending}
                onClick={() => setIcon(undefined)}
              >
                <Icon.Close size={12} />
              </button>
            )}
          </div>
          <div className="game-fields">
            <label>
              Name
              <input
                className="text-input large"
                value={name}
                disabled={add.isPending}
                data-autofocus
                onChange={(e) => setName(e.target.value)}
              />
            </label>
            {taken && (
              <p className="muted">
                <a href={href.game(taken.id)} onClick={close}>
                  {taken.name}
                </a>{" "}
                is already here.
              </p>
            )}
            {refused && <p className="error-text">An icon must be a PNG, JPEG, WebP or GIF image.</p>}
          </div>
        </div>
        {add.error && <p className="error-text">{add.error.message}</p>}
        <div className="head-actions">
          <button type="button" className="btn" disabled={add.isPending} onClick={close}>
            <span>Cancel</span>
          </button>
          <button type="submit" className="btn primary" disabled={!typed || !!taken || add.isPending}>
            <span>{add.isPending ? "Adding" : "Add"}</span>
          </button>
        </div>
      </form>
    </Modal>
  );
}
