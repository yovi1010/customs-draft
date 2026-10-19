import { cx } from "./cx";
import styles from "./ValueLedger.module.css";

export type LedgerRow = {
  label: string;
  /** Already formatted through format.ts. */
  amount: string;
  /** A muted second line, e.g. the rate's source and date. */
  note?: string;
  /** A result line (customs value, statistical value): ruled above, bold. */
  total?: boolean;
};

/** The value detail: item price, through additions, to the customs value (DESIGN.md §6). */
export function ValueLedger({ title, rows, empty }: { title: string; rows: LedgerRow[]; empty?: string }) {
  return (
    <section className={styles.ledger} aria-label={title}>
      <h3 className={styles.title}>{title}</h3>
      {rows.length === 0 ? (
        <p className={styles.empty}>{empty}</p>
      ) : (
        <dl className={styles.rows}>
          {rows.map((row, index) => (
            <div key={`${index}:${row.label}`} className={cx(styles.row, row.total && styles.total)}>
              <dt className={styles.label}>
                {row.label}
                {row.note && <span className={styles.note}>{row.note}</span>}
              </dt>
              <dd className={styles.amount}>{row.amount}</dd>
            </div>
          ))}
        </dl>
      )}
    </section>
  );
}
