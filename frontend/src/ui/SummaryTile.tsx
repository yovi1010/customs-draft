import { cx } from "./cx";
import styles from "./SummaryTile.module.css";

export type SummaryTileProps = {
  label: string;
  value: string;
  sub: string;
  /** Adds the amber bar: something in this group needs input. */
  attention?: boolean;
  selected?: boolean;
  onOpen?: () => void;
};

/** A header group in the tile strip; opening it shows its fields in the inspector. */
export function SummaryTile({ label, value, sub, attention, selected, onOpen }: SummaryTileProps) {
  return (
    <button
      type="button"
      className={cx(styles.tile, attention && styles.attention, selected && styles.selected)}
      aria-pressed={selected ?? false}
      onClick={onOpen}
    >
      <span className={styles.label}>{label} ›</span>
      <span className={styles.value}>{value}</span>
      <span className={styles.sub}>{sub}</span>
    </button>
  );
}
