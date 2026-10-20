import { cx } from "./cx";
import { needsInput, type FieldDisplayStatus } from "./status";
import { StatusDot } from "./StatusDot";
import styles from "./ValueChip.module.css";

export type ValueChipProps = {
  /** Already formatted through format.ts; null shows an em dash. */
  value: string | null;
  /**
   * "from invoice p1", "suggestion · 82%", "edited by you" … (already translated). Empty
   * when the column header already names the source; `title` then keeps it on hover.
   */
  provenance: string;
  title?: string;
  /** The column header already says the whole column needs input: no bar, no fill. */
  flaggedInHeader?: boolean;
  status: FieldDisplayStatus;
  /** Codes (CN/TARIC, EORI, LRN, document numbers) use the mono font. */
  mono?: boolean;
  /** "end" right-aligns the text, for numbers in a table column. */
  align?: "start" | "end";
  selected?: boolean;
  loading?: boolean;
  onSelect?: () => void;
};

/** The core pattern: value on top, provenance underneath, status dot on the left. */
export function ValueChip({
  value,
  provenance,
  status,
  mono = false,
  align = "start",
  selected = false,
  loading = false,
  title,
  flaggedInHeader = false,
  onSelect,
}: ValueChipProps) {
  if (loading) {
    return (
      <span className={cx(styles.chip, styles.loading)} aria-busy="true">
        <span className={styles.skeletonValue} />
        <span className={styles.skeletonProvenance} />
      </span>
    );
  }
  return (
    <button
      type="button"
      className={cx(
        styles.chip,
        needsInput(status) && !flaggedInHeader && styles.attention,
        align === "end" && styles.end,
        selected && styles.selected,
      )}
      aria-pressed={selected}
      title={title}
      onClick={onSelect}
    >
      <StatusDot status={status} />
      <span className={styles.text}>
        <span className={cx(styles.value, mono && styles.mono)}>{value ?? "—"}</span>
        {provenance && <span className={styles.provenance}>{provenance}</span>}
      </span>
    </button>
  );
}
