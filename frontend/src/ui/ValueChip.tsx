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
  /** "lg": the goods table's larger cell text (`--text-cell`). */
  size?: "base" | "lg";
  /** Long text (the goods description): wraps up to three lines, set in semibold. */
  wrap?: boolean;
  selected?: boolean;
  loading?: boolean;
  /** Nothing to select or change (a template, calculated or generated value): plain text. */
  readOnly?: boolean;
  onSelect?: () => void;
};

/** The core pattern: value on top, provenance underneath, status dot on the left. */
export function ValueChip({
  value,
  provenance,
  status,
  mono = false,
  align = "start",
  size = "base",
  wrap = false,
  selected = false,
  loading = false,
  title,
  flaggedInHeader = false,
  readOnly = false,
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
  const className = cx(
    styles.chip,
    needsInput(status) && !flaggedInHeader && styles.attention,
    align === "end" && styles.end,
    size === "lg" && styles.large,
    wrap && styles.wrap,
    wrap && styles.strong,
    selected && styles.selected,
    readOnly && styles.readOnly,
  );
  const content = (
    <>
      <StatusDot status={status} />
      <span className={styles.text}>
        <span className={cx(styles.value, mono && styles.mono)}>{value ?? "—"}</span>
        {provenance && <span className={styles.provenance}>{provenance}</span>}
      </span>
    </>
  );
  if (readOnly) {
    return (
      <span className={className} title={title}>
        {content}
      </span>
    );
  }
  return (
    <button type="button" className={className} aria-pressed={selected} title={title} onClick={onSelect}>
      {content}
    </button>
  );
}
