import { X } from "lucide-react";
import { Button } from "./Button";
import styles from "./ShortcutList.module.css";

/** One key as printed on the keyboard, e.g. J, 1, Enter, ? */
export function Kbd({ children }: { children: string }) {
  return <kbd className={styles.kbd}>{children}</kbd>;
}

export type Shortcut = { keys: readonly string[]; label: string };

export type ShortcutListProps = {
  title: string;
  shortcuts: readonly Shortcut[];
  closeLabel?: string;
  onClose?: () => void;
};

/** The keyboard shortcuts of a pane (DESIGN.md §6, §9): keys on the left, what they do. */
export function ShortcutList({ title, shortcuts, closeLabel, onClose }: ShortcutListProps) {
  return (
    <section className={styles.list} aria-label={title}>
      <header className={styles.header}>
        <h3 className={styles.title}>{title}</h3>
        {onClose && closeLabel && (
          <Button size="sm" variant="ghost" icon={X} aria-label={closeLabel} onClick={onClose} />
        )}
      </header>
      <dl className={styles.rows}>
        {shortcuts.map((shortcut) => (
          <div key={shortcut.label} className={styles.row}>
            <dt className={styles.keys}>
              {shortcut.keys.map((key) => (
                <Kbd key={key}>{key}</Kbd>
              ))}
            </dt>
            <dd className={styles.label}>{shortcut.label}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}
