import { useId, useState } from "react";
import type { Game } from "../api/client";
import { plural } from "../format";

type Props = { games: Game[]; value: string; onChange: (name: string) => void; disabled?: boolean };

/** The game field: type a name, and the games whose names hold it show in a list under the field to pick from, by
 *  mouse or by the arrow keys and Enter. A name that's no game yet makes a new one. */
export function GameField({ games, value, onChange, disabled = false }: Props) {
  const id = useId();
  const listId = `${id}-games`;
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const typed = value.trim().toLowerCase();
  const matches = games.filter((g) => g.name.toLowerCase().includes(typed));
  // Nothing to pick when the one match is what's typed already.
  const shown = open && matches.length > 0 && !(matches.length === 1 && matches[0].name.toLowerCase() === typed);

  function choose(game: Game) {
    onChange(game.name);
    setOpen(false);
    setActive(-1);
  }

  return (
    <div className="form-field">
      <label htmlFor={id}>Game</label>
      <div className="combo">
        <input
          id={id}
          className="text-input large"
          role="combobox"
          aria-expanded={shown}
          aria-controls={shown ? listId : undefined}
          aria-autocomplete="list"
          aria-activedescendant={shown && active >= 0 ? `${listId}-${active}` : undefined}
          autoComplete="off"
          value={value}
          disabled={disabled}
          onFocus={() => setOpen(true)}
          onBlur={() => setOpen(false)}
          onChange={(e) => {
            onChange(e.target.value);
            setOpen(true);
            setActive(-1);
          }}
          onKeyDown={(e) => {
            if (e.key === "ArrowDown" || e.key === "ArrowUp") {
              e.preventDefault();
              setOpen(true);
              const step = e.key === "ArrowDown" ? 1 : -1;
              setActive((a) => Math.min(Math.max(a + step, 0), matches.length - 1));
            } else if (e.key === "Enter" && shown && active >= 0) {
              e.preventDefault();
              choose(matches[active]);
            } else if (e.key === "Escape" && shown) {
              // Closes the list, not the dialog.
              e.preventDefault();
              e.stopPropagation();
              setOpen(false);
            }
          }}
        />
        {shown && (
          <ul className="combo-list" id={listId} role="listbox" aria-label="Games">
            {matches.map((g, i) => (
              <li
                key={g.id}
                id={`${listId}-${i}`}
                role="option"
                aria-selected={i === active}
                className={i === active ? "active" : undefined}
                // Keeps focus in the field, so picking doesn't close the list before the click lands.
                onMouseDown={(e) => e.preventDefault()}
                onMouseEnter={() => setActive(i)}
                onClick={() => choose(g)}
              >
                <span className="combo-name">
                  <Match name={g.name} typed={typed} />
                </span>
                <span className="mono muted">{plural(g.recordings, "recording")}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

/** The name with the typed part in bold. */
function Match({ name, typed }: { name: string; typed: string }) {
  const at = typed ? name.toLowerCase().indexOf(typed) : -1;
  if (at < 0) return <>{name}</>;
  return (
    <>
      {name.slice(0, at)}
      <b>{name.slice(at, at + typed.length)}</b>
      {name.slice(at + typed.length)}
    </>
  );
}
