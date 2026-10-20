import { X } from "lucide-react";
import { useEffect, useRef, type ReactNode } from "react";
import { useT } from "../i18n/i18n";
import { Button } from "./Button";
import { cx } from "./cx";
import styles from "./Dialog.module.css";

/**
 * A modal dialog (DESIGN.md §6): only for Export and destructive confirmations. A native
 * <dialog> shown modally, so focus stays inside and Escape closes it. `inline` renders it
 * in the page flow, open, for the /design catalogue.
 */
export function Dialog({
  title,
  open,
  onClose,
  children,
  inline = false,
  wide = false,
}: {
  title: string;
  open: boolean;
  onClose: () => void;
  children: ReactNode;
  inline?: boolean;
  /** Most of the window, for reading a document page (DESIGN.md §6 DocumentDialog). */
  wide?: boolean;
}) {
  const t = useT();
  const ref = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog || inline) return;
    if (!open || dialog.open) return;
    // Without showModal (older engines, jsdom) it still shows, just not modally.
    if (typeof dialog.showModal === "function") dialog.showModal();
    else dialog.setAttribute("open", "");
  }, [open, inline]);

  if (!open) return null;
  return (
    <dialog
      ref={ref}
      className={cx(inline ? styles.inline : styles.dialog, wide && styles.wide)}
      aria-labelledby="dialog-title"
      open={inline ? true : undefined}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
    >
      <header className={styles.header}>
        <h2 id="dialog-title" className={styles.title}>
          {title}
        </h2>
        <Button size="sm" variant="ghost" icon={X} aria-label={t("dialog.close")} onClick={onClose} />
      </header>
      <div className={styles.body}>{children}</div>
    </dialog>
  );
}
