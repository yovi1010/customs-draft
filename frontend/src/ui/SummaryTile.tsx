import { cx } from "./cx";
import styles from "./SummaryTile.module.css";

export type SummaryTileProps = {
  label: string;
  value: string;
  sub: string;
  /** Adds the amber bar: something in this group needs input. */
  attention?: boolean;
  selected?: boolean;
  /** Documents are still being read and nothing is known yet: skeleton lines (DESIGN.md §6). */
  loading?: boolean;
  onOpen?: () => void;
};

/** A header group in the tile strip; opening it shows its fields in the inspector. */
export function SummaryTile({
  label,
  value,
  sub,
  attention,
  selected,
  loading = false,
  onOpen,
}: SummaryTileProps) {
  return (
    <button
      type="button"
      className={cx(
        styles.tile,
        attention && !loading && styles.attention,
        selected && styles.selected,
      )}
      aria-pressed={selected ?? false}
      aria-busy={loading}
      onClick={onOpen}
    >
      <span className={styles.label}>{label} ›</span>
      {loading ? (
        <>
          <span className={styles.skeletonValue} />
          <span className={styles.skeletonSub} />
        </>
      ) : (
        <>
          <span className={styles.value}>{value}</span>
          <span className={styles.sub}>{sub}</span>
        </>
      )}
    </button>
  );
}
