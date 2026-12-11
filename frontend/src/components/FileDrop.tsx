import { useState, type ReactNode } from "react";

type Props = {
  /** The file types the picker offers, as the input's `accept`. */
  accept: string;
  /** What choosing does, as the control's name ("Add an icon", "Change the recording"). */
  label: string;
  disabled?: boolean;
  onPick: (file: File) => void;
  className?: string;
  children: ReactNode;
};

/** A file picker drawn as a drop target: a click opens the browser's picker, a file dropped on it is picked too, and it
 *  lights up while one is dragged over. What it shows is the caller's. */
export function FileDrop({ accept, label, disabled = false, onPick, className = "", children }: Props) {
  const [over, setOver] = useState(false);
  return (
    <label
      className={`file-drop ${className}${over ? " over" : ""}`}
      onDragOver={(e) => {
        e.preventDefault();
        if (!disabled) setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => {
        e.preventDefault();
        setOver(false);
        const file = e.dataTransfer.files[0];
        if (file && !disabled) onPick(file);
      }}
    >
      <input
        className="visually-hidden"
        type="file"
        accept={accept}
        aria-label={label}
        disabled={disabled}
        onChange={(e) => {
          const file = e.target.files?.[0];
          if (file) onPick(file);
          // The same file picked again still counts.
          e.target.value = "";
        }}
      />
      {children}
    </label>
  );
}
