import styles from "./AttentionRail.module.css";
import { StatusDot } from "./StatusDot";

/**
 * The attention pane folded to a narrow rail while the inspector shows a value (DESIGN.md §5):
 * the open count, its severity dot and the pane's name; a click opens the pane again.
 */
export function AttentionRail({
  count,
  decisions,
  title,
  expandLabel,
  onExpand,
}: {
  count: string;
  /** Any decision open: a filled dot; only checks: a ring. */
  decisions: boolean;
  title: string;
  /** The button's accessible name ("Show the attention pane"). */
  expandLabel: string;
  onExpand: () => void;
}) {
  return (
    <aside className={styles.rail} aria-label={title}>
      <button type="button" className={styles.button} aria-label={expandLabel} title={expandLabel} onClick={onExpand}>
        <StatusDot status={decisions ? "decision" : "check"} />
        <span className={styles.count}>{count}</span>
      </button>
      <span aria-hidden className={styles.title}>
        {title}
      </span>
    </aside>
  );
}
