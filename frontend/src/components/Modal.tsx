import { useEffect, useRef, type ReactNode } from "react";

type Props = {
  open: boolean;
  onClose: () => void;
  label: string;
  className?: string;
  /** While true (an upload in flight), Esc and the backdrop do not close it. */
  locked?: boolean;
  children: ReactNode;
};

/** A modal dialog: Esc and a click on the backdrop close it, focus stays inside while it is open. Focus starts on the
 *  element marked `data-autofocus`, if there is one. */
export function Modal({ open, onClose, label, className = "", locked = false, children }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const el = dialog.current;
    if (!el) return;
    if (open && !el.open) {
      el.showModal?.();
      el.querySelector<HTMLElement>("[data-autofocus]")?.focus();
    }
    if (!open && el.open) el.close?.();
  }, [open]);

  return (
    <dialog
      ref={dialog}
      className={`modal ${className}`}
      aria-label={label}
      onClose={onClose}
      onCancel={(e) => locked && e.preventDefault()}
      onClick={(e) => e.target === e.currentTarget && !locked && onClose()}
    >
      {open && children}
    </dialog>
  );
}
