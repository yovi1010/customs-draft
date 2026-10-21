import { useEffect, useRef, type ReactNode } from "react";
import { cx } from "./cx";
import styles from "./Popover.module.css";

/**
 * A small panel anchored under the element it belongs to (DESIGN.md §6 Popover): the
 * pop-up value editor, the document list. Not modal: the page stays usable; Escape or a
 * click outside closes it. The parent is the anchor (`position: relative`). `inline`
 * renders it in the page flow for the /design catalogue.
 */
export function Popover({
  label,
  onClose,
  children,
  align = "start",
  wide = false,
  inline = false,
}: {
  label: string;
  onClose: () => void;
  children: ReactNode;
  /** start / end: aligned to that edge of the anchor; stretch: as wide as the anchor. */
  align?: "start" | "end" | "stretch";
  wide?: boolean;
  inline?: boolean;
}) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (inline) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      event.preventDefault(); // the workspace's own Escape (close the inspector) stays out of it
      onClose();
    };
    const onPointer = (event: PointerEvent) => {
      if (ref.current && !ref.current.contains(event.target as Node)) onClose();
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("pointerdown", onPointer);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("pointerdown", onPointer);
    };
  }, [inline, onClose]);

  return (
    <div
      ref={ref}
      role="dialog"
      aria-label={label}
      className={cx(styles.popover, styles[align], wide && styles.wide, inline && styles.inline)}
    >
      {children}
    </div>
  );
}
